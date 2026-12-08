"""Generate and AST-validate Kaggle 2x T4 and Colab 1x T4 NF4 tunnel notebooks."""

from __future__ import annotations

import ast
import json
from pathlib import Path
import shutil


def _md_cell(source: str) -> dict:
    return {
        "cell_type": "markdown",
        "metadata": {},
        "source": [line + "\n" for line in source.splitlines()],
    }


def _code_cell(source: str) -> dict:
    ast.parse(source)
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": [line + "\n" for line in source.splitlines()],
    }


def _notebook(cells: list[dict]) -> dict:
    return {
        "cells": cells,
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {
                "name": "python",
                "version": "3.12.0",
            },
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }


SERVER_CELL = '''import base64
import io
import json
import re
import threading
import time
import uuid
from typing import Any

import torch
from fastapi import FastAPI, HTTPException
from PIL import Image

_THOUGHT_RE = re.compile(r"<\\|channel>thought.*?<channel\\|>", re.DOTALL)
_SPECIAL_TOK_RE = re.compile(r"<end_of_turn>|<turn\\|>|<eos>|<bos>|<pad>")
_FENCE_RE = re.compile(r"```(?:json)?\\s*([\\s\\S]*?)\\s*```", re.IGNORECASE)
_GPU_LOCK = threading.Lock()
_REQ_LOG_PATH = "/tmp/medgemma_requests.log"


def _log_request(line: str) -> None:
    """Append one completed-request line and flush so Cell 5 can tail live progress."""
    stamp = time.strftime("%H:%M:%S")
    with open(_REQ_LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(f"[{stamp}] {line}\\n")
        fh.flush()


def _strip_thoughts(text: str) -> str:
    cleaned = _THOUGHT_RE.sub("", text)
    if "<|channel>thought" in cleaned:
        cleaned = cleaned.split("<|channel>thought", 1)[0]
    cleaned = _SPECIAL_TOK_RE.sub("", cleaned).strip()
    fence_match = _FENCE_RE.search(cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    return cleaned


def _extract_balanced_json(text: str) -> dict[str, Any] | None:
    start = text.find("{")
    while start != -1:
        depth = 0
        in_str = False
        escape = False
        for idx in range(start, len(text)):
            ch = text[idx]
            if escape:
                escape = False
                continue
            if ch == "\\\\" and in_str:
                escape = True
                continue
            if ch == '"':
                in_str = not in_str
                continue
            if not in_str:
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        try:
                            parsed = json.loads(text[start : idx + 1])
                            if isinstance(parsed, dict):
                                return parsed
                        except json.JSONDecodeError:
                            break
        start = text.find("{", start + 1)
    return None


def _decode_image_url(url: str) -> Image.Image:
    import httpx

    if url.startswith("data:image/"):
        _, b64_data = url.split(",", 1)
        raw = base64.b64decode(b64_data)
        img = Image.open(io.BytesIO(raw)).convert("RGB")
    else:
        resp = httpx.get(url, follow_redirects=True, timeout=30.0)
        resp.raise_for_status()
        img = Image.open(io.BytesIO(resp.content)).convert("RGB")
    img.thumbnail((1024, 1024))
    return img


_GEMMA_OPEN = "<|tool_call>call:"
_GEMMA_CLOSE = "<tool_call|>"
_BARE_KEY_RE = re.compile(r"([{,]\\s*)([A-Za-z_][A-Za-z0-9_]*)\\s*:")


def _serialize_tool_calls(tool_calls: list[dict[str, Any]]) -> str:
    """Render assistant tool_calls as the same JSON shape the model is asked to emit."""
    rendered = []
    for call in tool_calls:
        fn = call.get("function", {}) or {}
        raw_args = fn.get("arguments", "{}")
        if isinstance(raw_args, str):
            try:
                args = json.loads(raw_args)
            except json.JSONDecodeError:
                args = {"raw": raw_args}
        else:
            args = raw_args or {}
        rendered.append(json.dumps({"name": fn.get("name", ""), "arguments": args}))
    return "\\n".join(rendered)


def _parse_native_gemma_calls(text: str) -> list[dict[str, Any]]:
    """Parse native Gemma 4 <|tool_call>call:fn{...}<tool_call|> blocks."""
    calls: list[dict[str, Any]] = []
    pos = 0
    while True:
        start = text.find(_GEMMA_OPEN, pos)
        if start == -1:
            break
        end = text.find(_GEMMA_CLOSE, start)
        if end == -1:
            break
        pos = end + len(_GEMMA_CLOSE)
        body = text[start + len(_GEMMA_OPEN) : end]
        brace = body.find("{")
        if brace == -1:
            continue
        name = body[:brace].strip()
        raw_args = body[brace:].replace('<|"|>', '"')
        args = _extract_balanced_json(raw_args)
        if args is None:
            args = _extract_balanced_json(_BARE_KEY_RE.sub(r'\\1"\\2":', raw_args))
        if name:
            calls.append({"name": name, "arguments": args if isinstance(args, dict) else {"raw": raw_args}})
    return calls


def _convert_openai_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert OpenAI chat messages into Gemma chat-template turns.

    Guarantees: no empty assistant turn (tool_calls are serialized into text), tool results map
    to user turns, and consecutive turns with the same role are merged so apply_chat_template
    never sees two user (or two assistant) turns in a row.
    """
    converted: list[dict[str, Any]] = []
    for msg in messages:
        orig_role = msg.get("role", "user")
        role = "user" if orig_role == "tool" else orig_role
        content = msg.get("content")
        parts: list[dict[str, Any]] = []
        if isinstance(content, str):
            if content.strip():
                parts.append({"type": "text", "text": content})
        elif isinstance(content, list):
            images = []
            texts = []
            for item in content:
                if item.get("type") == "image_url":
                    url = item.get("image_url", {}).get("url", "")
                    if url:
                        images.append({"type": "image", "image": _decode_image_url(url)})
                elif item.get("type") == "text" and item.get("text"):
                    texts.append({"type": "text", "text": item.get("text", "")})
            parts = images + texts
        if orig_role == "tool":
            body = "".join(p["text"] for p in parts if p.get("type") == "text") or "{}"
            parts = [{"type": "text", "text": "Tool result: " + body}]
        tool_calls = msg.get("tool_calls") or []
        if role == "assistant" and tool_calls:
            parts.append({"type": "text", "text": _serialize_tool_calls(tool_calls)})
        if not parts:
            parts = [{"type": "text", "text": "(no content)"}]
        if converted and converted[-1]["role"] == role:
            converted[-1]["content"].append({"type": "text", "text": "\\n\\n"})
            converted[-1]["content"].extend(parts)
        else:
            converted.append({"role": role, "content": parts})
    return converted


def _append_empty_thought(inputs: dict[str, Any]) -> dict[str, Any]:
    """Prefill a closed, empty reasoning block after the generation prompt."""
    ids = tokenizer("<|channel>thought\\n<channel|>", add_special_tokens=False, return_tensors="pt")["input_ids"]
    ids = ids.to(inputs["input_ids"].device)
    seq_len = inputs["input_ids"].shape[1]
    out = {}
    for key, value in inputs.items():
        if value.ndim == 2 and value.shape[1] == seq_len:
            if key == "input_ids":
                tail = ids
            else:
                tail = torch.full_like(ids, 1 if key == "attention_mask" else 0).to(value.dtype)
            value = torch.cat([value, tail], dim=1)
        out[key] = value
    return out


api = FastAPI(title="DentAssist & OralCell Unified OpenAI Server")


@api.get("/v1/models")
def list_models() -> dict[str, Any]:
    return {
        "object": "list",
        "data": [
            {
                "id": ACTIVE_MODEL,
                "object": "model",
                "owned_by": "google",
                "quantization": QUANTIZATION_MODE,
            }
        ],
    }


@api.post("/v1/chat/completions")
def chat_completions(req: dict[str, Any]) -> dict[str, Any]:
    t0 = time.perf_counter()
    try:
        raw_messages = req.get("messages", [])
        last_is_tool = bool(raw_messages and raw_messages[-1].get("role") == "tool")
        messages = _convert_openai_messages(raw_messages)
        tools = req.get("tools")
        max_tokens = min(int(req.get("max_tokens", 2048) or 2048), 2048)

        if tools and not last_is_tool:
            tool_desc = json.dumps(tools)
            tool_part = {
                "type": "text",
                "text": (
                    "You have access to these tools. If a tool is needed, respond ONLY "
                    f"with JSON {{\\"name\\": \\"<tool>\\", \\"arguments\\": {{...}}}}: {tool_desc}"
                ),
            }
            if messages and messages[0]["role"] == "system":
                messages[0]["content"] = [tool_part, {"type": "text", "text": "\\n\\n"}] + messages[0]["content"]
            else:
                messages.insert(0, {"role": "system", "content": [tool_part]})

        with _GPU_LOCK:
            torch.cuda.empty_cache()
            raw_inputs = processor.apply_chat_template(
                messages,
                add_generation_prompt=True,
                tokenize=True,
                return_dict=True,
                return_tensors="pt",
                enable_thinking=False,
            )
            inputs = {
                k: v.to(model.device, dtype=torch.bfloat16)
                if torch.is_floating_point(v)
                else v.to(model.device)
                for k, v in raw_inputs.items()
            }
            if req.get("empty_thought"):  # opt-in experiment only; the benchmark default keeps thinking
                inputs = _append_empty_thought(inputs)
            input_len = inputs["input_ids"].shape[-1]
            gen_kwargs: dict[str, Any] = {
                "max_new_tokens": max_tokens,
                "do_sample": False,
                "use_cache": True,
            }
            if stop_token_ids:
                gen_kwargs["eos_token_id"] = stop_token_ids
            with torch.inference_mode():
                output_ids = model.generate(**inputs, **gen_kwargs)
            generated = output_ids[0][input_len:]
            raw_text = processor.decode(generated, skip_special_tokens=False)
    except Exception as exc:
        _log_request(f"POST /v1/chat/completions 500 {time.perf_counter() - t0:.2f}s {type(exc).__name__}")
        raise HTTPException(status_code=500, detail=repr(exc)) from exc

    clean_text = _strip_thoughts(raw_text)
    message_obj: dict[str, Any] = {"role": "assistant", "content": clean_text}
    # Report truncation honestly so the benchmark can record cut-off answers.
    hit_cap = len(generated) >= max_tokens and int(generated[-1]) not in set(stop_token_ids)
    finish_reason = "length" if hit_cap else "stop"
    if tools:
        parsed_calls: list[dict[str, Any]] = []
        if _GEMMA_OPEN in raw_text:
            parsed_calls = _parse_native_gemma_calls(raw_text)
        if not parsed_calls and '"name"' in clean_text:
            parsed = _extract_balanced_json(clean_text)
            if isinstance(parsed, dict) and parsed.get("name"):
                parsed_calls = [{"name": parsed["name"], "arguments": parsed.get("arguments", {})}]
        if parsed_calls:
            message_obj = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": f"call_{uuid.uuid4().hex[:12]}",
                        "type": "function",
                        "function": {
                            "name": c["name"],
                            "arguments": json.dumps(c.get("arguments") or {}),
                        },
                    }
                    for c in parsed_calls
                ],
            }
            finish_reason = "tool_calls"

    dt = time.perf_counter() - t0
    _log_request(
        f"POST /v1/chat/completions 200 {dt:.2f}s prompt_tokens={int(input_len)} "
        f"completion_tokens={int(len(generated))} finish={finish_reason}"
    )
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex[:16]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": ACTIVE_MODEL,
        "raw_text": raw_text,
        "empty_thought": bool(req.get("empty_thought")),
        "choices": [{"index": 0, "message": message_obj, "finish_reason": finish_reason}],
        "usage": {"prompt_tokens": int(input_len), "completion_tokens": int(len(generated))},
    }


_JOBS: dict[str, dict[str, Any]] = {}


def _run_job(job_id: str, req: dict[str, Any]) -> None:
    try:
        _JOBS[job_id] = {"status": "done", "response": chat_completions(req)}
    except Exception as exc:
        _JOBS[job_id] = {"status": "error", "detail": str(getattr(exc, "detail", repr(exc)))}


@api.post("/v1/jobs")
def submit_job(req: dict[str, Any]) -> dict[str, Any]:
    """Queue a chat completion and return at once; poll GET /v1/jobs/{job_id} for the result."""
    job_id = uuid.uuid4().hex
    _JOBS[job_id] = {"status": "running"}
    threading.Thread(target=_run_job, args=(job_id, req), daemon=True).start()
    return {"job_id": job_id}


@api.get("/v1/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    if job_id not in _JOBS:
        raise HTTPException(status_code=404, detail="unknown job")
    return _JOBS[job_id]


@api.post("/v1/completions")
def completions(req: dict[str, Any]) -> dict[str, Any]:
    t0 = time.perf_counter()
    try:
        raw_prompt = req.get("prompt", "")
        prompts = raw_prompt if isinstance(raw_prompt, list) else [str(raw_prompt)]
        max_tokens = int(req.get("max_tokens", 1024) or 1024)
        temperature = float(req.get("temperature", 0.0) or 0.0)
        top_p = float(req.get("top_p", 1.0) or 1.0)
        stop = req.get("stop")

        choices = []
        total_prompt_tokens = 0
        total_completion_tokens = 0

        with _GPU_LOCK:
            for idx, p_text in enumerate(prompts):
                inputs = tokenizer(p_text, return_tensors="pt").to(model.device)
                p_len = int(inputs["input_ids"].shape[1])
                total_prompt_tokens += p_len
                do_sample = temperature > 0.0
                gen_kwargs: dict[str, Any] = {
                    "max_new_tokens": max_tokens,
                    "do_sample": do_sample,
                    "pad_token_id": tokenizer.eos_token_id,
                }
                if do_sample:
                    gen_kwargs["temperature"] = temperature
                    gen_kwargs["top_p"] = top_p
                with torch.inference_mode():
                    out_ids = model.generate(**inputs, **gen_kwargs)
                new_ids = out_ids[0, p_len:]
                total_completion_tokens += int(new_ids.shape[0])
                text = tokenizer.decode(new_ids, skip_special_tokens=False)
                if stop:
                    for s_seq in stop:
                        if s_seq and s_seq in text:
                            text = text.split(s_seq, 1)[0]
                choices.append(
                    {
                        "text": text,
                        "index": idx,
                        "logprobs": None,
                        "finish_reason": "stop",
                    }
                )
    except Exception as exc:
        _log_request(f"POST /v1/completions 500 {time.perf_counter() - t0:.2f}s {type(exc).__name__}")
        raise HTTPException(status_code=500, detail=repr(exc)) from exc

    dt = time.perf_counter() - t0
    _log_request(f"POST /v1/completions 200 {dt:.2f}s completion_tokens={total_completion_tokens}")
    return {
        "id": f"cmpl-{uuid.uuid4().hex[:12]}",
        "object": "text_completion",
        "created": int(time.time()),
        "model": ACTIVE_MODEL,
        "choices": choices,
        "usage": {
            "prompt_tokens": total_prompt_tokens,
            "completion_tokens": total_completion_tokens,
            "total_tokens": total_prompt_tokens + total_completion_tokens,
        },
    }
'''

TUNNEL_CELL = '''import re
import subprocess
import threading
import time

import httpx
import uvicorn

LOCAL = "http://127.0.0.1:8000"
CF_LOG_PATH = "/tmp/cloudflared.log"
REQ_LOG_PATH = "/tmp/medgemma_requests.log"
TRYCF_RE = re.compile(r"https://(?!api[.])[a-z0-9-]+[.]trycloudflare[.]com")


def _local_ok() -> bool:
    try:
        return httpx.get(f"{LOCAL}/v1/models", timeout=3.0).status_code == 200
    except Exception:
        return False


# a) Idempotent server: only start uvicorn when :8000 is not already serving (safe to re-run this cell).
if _local_ok():
    print("Server already serving on :8000, reusing it.", flush=True)
else:
    def _run_uvicorn() -> None:
        uvicorn.run(api, host="127.0.0.1", port=8000, log_level="warning")

    threading.Thread(target=_run_uvicorn, daemon=True).start()
    for _ in range(60):
        if _local_ok():
            break
        time.sleep(0.5)
    else:
        raise RuntimeError("Local server did not come up on :8000 within 30 s.")
print("Local /v1/models OK:", httpx.get(f"{LOCAL}/v1/models", timeout=5.0).json(), flush=True)

# b) Local 1-turn chat smoke check before exposing the tunnel.
t0 = time.perf_counter()
r1 = httpx.post(
    f"{LOCAL}/v1/chat/completions",
    json={"model": ACTIVE_MODEL, "messages": [{"role": "user", "content": "Reply with OK."}], "max_tokens": 8},
    timeout=300.0,
)
print(f"Local chat smoke: HTTP {r1.status_code} in {time.perf_counter() - t0:.2f}s", flush=True)
r1.raise_for_status()

# Vision smoke gate: both sizes must return HTTP 200 before any URL is announced.
if "medgemma" in ACTIVE_MODEL.lower():
    import base64
    import io

    from PIL import Image

    for size in ((768, 768), (3000, 1500)):
        buf = io.BytesIO()
        Image.new("RGB", size, (40, 40, 40)).save(buf, format="JPEG")
        url = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        t0 = time.perf_counter()
        rv0 = httpx.post(
            f"{LOCAL}/v1/chat/completions",
            json={"model": ACTIVE_MODEL, "max_tokens": 16, "messages": [{"role": "user", "content": [
                {"type": "text", "text": "Reply with OK."},
                {"type": "image_url", "image_url": {"url": url}},
            ]}]},
            timeout=300.0,
        )
        print(f"Local vision smoke {size[0]}x{size[1]}: HTTP {rv0.status_code} in {time.perf_counter() - t0:.2f}s", flush=True)
        if rv0.status_code != 200:
            print(rv0.text[:2000], flush=True)
        rv0.raise_for_status()

# c) Quick tunnel over TCP 443 with HTTP/2 (Kaggle blocks outbound UDP, so QUIC would hang).
#    Output goes straight to a file: no PIPE buffering. A live tunnel from an earlier run is reused.
url_found = None
if "proc" in globals() and proc.poll() is None and globals().get("READY_URL"):
    url_found = READY_URL
    print("Reusing running tunnel.", flush=True)
else:
    cf_log = open(CF_LOG_PATH, "w")
    proc = subprocess.Popen(
        ["/tmp/cloudflared", "tunnel", "--no-autoupdate", "--protocol", "http2", "--url", LOCAL],
        stdout=cf_log,
        stderr=subprocess.STDOUT,
    )
    # d) Poll the log every 0.5 s for the trycloudflare URL.
    t_start = time.time()
    shown_wait = False
    while url_found is None:
        if proc.poll() is not None:
            print(open(CF_LOG_PATH).read()[-3000:], flush=True)
            raise RuntimeError(f"cloudflared exited with code {proc.returncode}")
        m = TRYCF_RE.search(open(CF_LOG_PATH).read())
        if m:
            url_found = m.group(0)
            break
        waited = time.time() - t_start
        if waited > 10 and not shown_wait:
            shown_wait = True
            print("Still waiting for the tunnel URL. Last cloudflared lines:", flush=True)
            print("".join(open(CF_LOG_PATH).readlines()[-8:]), flush=True)
        if waited > 120:
            raise RuntimeError("No trycloudflare URL after 120 s; see /tmp/cloudflared.log")
        time.sleep(0.5)

# Verify end to end through the tunnel (DNS for a new quick tunnel can take a few seconds).
time.sleep(5.0)
for attempt in range(1, 41):
    try:
        rv = httpx.get(f"{url_found}/v1/models", timeout=15.0)
        if rv.status_code == 200:
            break
        print(f"Tunnel check {attempt}: HTTP {rv.status_code}", flush=True)
    except Exception as exc:
        print(f"Tunnel check {attempt}: {type(exc).__name__}", flush=True)
    time.sleep(3.0)
else:
    raise RuntimeError(f"{url_found}/v1/models never returned HTTP 200")

READY_URL = url_found
print("=" * 72, flush=True)
print(f"READY_API_BASE={READY_URL}/v1", flush=True)
print("=" * 72, flush=True)

# Keep the cell alive and show live request progress while the tunnel runs.
open(REQ_LOG_PATH, "a").close()
with open(REQ_LOG_PATH, encoding="utf-8") as fh:
    fh.seek(0, 2)
    n_done = 0
    try:
        while proc.poll() is None:
            line = fh.readline()
            if line:
                n_done += 1
                print(f"#{n_done} {line.rstrip()}", flush=True)
            else:
                time.sleep(1.0)
    except KeyboardInterrupt:
        print("Stopped tailing; the server and tunnel keep running.", flush=True)
if proc.poll() is not None:
    print(f"cloudflared exited with code {proc.returncode}; re-run this cell to open a new tunnel.", flush=True)
'''


def build_kaggle_notebook() -> dict:
    c1 = _md_cell(
        """# Free Kaggle 2x T4 (32 GB VRAM) OpenAI-Compatible Cloud Server

1. In Kaggle right sidebar: **Settings -> Accelerator -> GPU T4 x2** (`32 GB` total VRAM) and **Internet -> On**.
2. In **Add-ons -> Secrets**: add `HF_TOKEN` (your read-only Hugging Face token; optional; the model loads anonymously without it).
3. Set `ACTIVE_MODEL = "google/medgemma-2-E4B-it"` (for `DentAssist`) or `"google/cellgemma-e4b"` (for `OralCell-Perturb-Bench`) and click **Run All** -> copy the printed `https://....trycloudflare.com/v1` URL."""
    )
    c2 = _code_cell(
        '''import os
import subprocess
import sys
import urllib.request

ACTIVE_MODEL = "google/medgemma-2-E4B-it"
QUANTIZATION_MODE = "bfloat16_2xt4"

os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"  # set before torch is imported

pkgs = ["accelerate", "fastapi", "uvicorn", "pillow", "safetensors", "httpx", "transformers>=5.15.0"]
try:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", *pkgs])
except subprocess.CalledProcessError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "git+https://github.com/huggingface/transformers.git", *pkgs[:-1]])

cf_path = "/tmp/cloudflared"
if not os.path.exists(cf_path):
    urllib.request.urlretrieve(
        "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64",
        cf_path,
    )
    os.chmod(cf_path, 0o755)
print("Dependencies and cloudflared ready.")'''
    )
    c3 = _code_cell(
        '''import gc
import os
import torch
from transformers import AutoModelForCausalLM, AutoModelForImageTextToText, AutoProcessor, AutoTokenizer

hf_token = None
try:
    from kaggle_secrets import UserSecretsClient
    hf_token = UserSecretsClient().get_secret("HF_TOKEN")
except Exception:
    pass

hf_token = hf_token or os.environ.get("HF_TOKEN") or None  # never prompt: Run All must stay unattended

# Skip the caching allocator warmup: on 15 GB T4s it can pre-reserve VRAM the vision tower needs.
import transformers.modeling_utils as _mu
_mu.caching_allocator_warmup = lambda *args, **kwargs: None

tokenizer = AutoTokenizer.from_pretrained(ACTIVE_MODEL, token=hf_token or None)
try:
    processor = AutoProcessor.from_pretrained(ACTIVE_MODEL, token=hf_token or None)
except Exception:
    processor = tokenizer

model_cls = AutoModelForImageTextToText if "medgemma" in ACTIVE_MODEL.lower() else AutoModelForCausalLM
import transformers
from packaging.version import Version

# transformers >= 4.56 takes dtype=; older releases take torch_dtype=.
dtype_kw = "dtype" if Version(transformers.__version__) >= Version("4.56.0") else "torch_dtype"
def _load(**kwargs):
    """No attn_implementation by default: transformers picks SDPA per submodel and eager where SDPA is unsupported.
    A global "sdpa" raises ValueError for Gemma4AudioModel."""
    try:
        return model_cls.from_pretrained(ACTIVE_MODEL, **kwargs)
    except ValueError as exc:
        if "attention" not in str(exc).lower():
            raise
        print(f"Default attention rejected ({exc}); falling back to eager.")
        return model_cls.from_pretrained(ACTIVE_MODEL, attn_implementation="eager", **kwargs)

model = _load(
    token=hf_token,
    device_map="auto",
    # Weights are about 16 GB: keep GPU 0 light so vision activations fit (Track D radiographs).
    max_memory={0: "8.5GiB", 1: "13.5GiB"},
    low_cpu_mem_usage=True,
    **{dtype_kw: torch.bfloat16},
)
model.eval()
inner = getattr(model, "model", None)
for name in ("text_config", "vision_config", "audio_config"):
    sub_cfg = getattr(model.config, name, None)
    if sub_cfg is not None:
        print(f"{name}: attention = {getattr(sub_cfg, '_attn_implementation', 'unknown')}")
print(f"model: attention = {getattr(model.config, '_attn_implementation', 'unknown')}")
if "medgemma" in ACTIVE_MODEL.lower() and getattr(inner, "audio_tower", None) is not None:
    del model.model.audio_tower  # the benchmark sends no audio
    model.model.audio_tower = None
    gc.collect()
    torch.cuda.empty_cache()
    print("Freed the unused audio encoder.")
for i in range(torch.cuda.device_count()):
    free, total = torch.cuda.mem_get_info(i)
    print(f"GPU {i}: {free / 2**30:.2f} GiB free of {total / 2**30:.2f} GiB")
stop_token_ids = [
    tid for tid in [tokenizer.eos_token_id, tokenizer.convert_tokens_to_ids("<end_of_turn>")]
    if isinstance(tid, int) and tid >= 0
]
print(f"Loaded {ACTIVE_MODEL} across 2x T4 in bfloat16.")'''
    )
    c4 = _code_cell(SERVER_CELL)
    c5 = _code_cell(TUNNEL_CELL)
    return _notebook([c1, c2, c3, c4, c5])


def build_colab_notebook() -> dict:
    c1 = _md_cell(
        """# Free Google Colab 1x T4 (16 GB VRAM, NF4 4-bit) Fallback Cloud Server

1. In Colab: **Runtime -> Change runtime type -> T4 GPU**.
2. In **Secrets** (key icon): add `HF_TOKEN` (optional; the model loads anonymously without it).
3. Set `ACTIVE_MODEL = "google/medgemma-2-E4B-it"` (for `DentAssist`) or `"google/cellgemma-e4b"` (for `OralCell-Perturb-Bench`) and click **Run All**."""
    )
    c2 = _code_cell(
        '''import os
import subprocess
import sys
import urllib.request

ACTIVE_MODEL = "google/medgemma-2-E4B-it"
QUANTIZATION_MODE = "nf4_4bit"

pkgs = ["accelerate", "bitsandbytes>=0.45.0", "fastapi", "uvicorn", "pillow", "safetensors", "httpx", "transformers>=5.15.0"]
try:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", *pkgs])
except subprocess.CalledProcessError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "git+https://github.com/huggingface/transformers.git", *pkgs[:-1]])

cf_path = "/tmp/cloudflared"
if not os.path.exists(cf_path):
    urllib.request.urlretrieve(
        "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64",
        cf_path,
    )
    os.chmod(cf_path, 0o755)
print("Dependencies and cloudflared ready.")'''
    )
    c3 = _code_cell(
        '''import gc
import os
import torch
from transformers import AutoModelForCausalLM, AutoModelForImageTextToText, AutoProcessor, AutoTokenizer, BitsAndBytesConfig

hf_token = None
try:
    from google.colab import userdata
    hf_token = userdata.get("HF_TOKEN")
except Exception:
    pass

hf_token = hf_token or os.environ.get("HF_TOKEN") or None  # never prompt: Run All must stay unattended

bnb_config = BitsAndBytesConfig(
    load_in_4bit=True,
    bnb_4bit_quant_type="nf4",
    bnb_4bit_compute_dtype=torch.bfloat16,
)
# Skip the caching allocator warmup: on 15 GB T4s it can pre-reserve VRAM the vision tower needs.
import transformers.modeling_utils as _mu
_mu.caching_allocator_warmup = lambda *args, **kwargs: None

tokenizer = AutoTokenizer.from_pretrained(ACTIVE_MODEL, token=hf_token or None)
try:
    processor = AutoProcessor.from_pretrained(ACTIVE_MODEL, token=hf_token or None)
except Exception:
    processor = tokenizer

model_cls = AutoModelForImageTextToText if "medgemma" in ACTIVE_MODEL.lower() else AutoModelForCausalLM
def _load(**kwargs):
    """No attn_implementation by default: transformers picks SDPA per submodel and eager where SDPA is unsupported.
    A global "sdpa" raises ValueError for Gemma4AudioModel."""
    try:
        return model_cls.from_pretrained(ACTIVE_MODEL, **kwargs)
    except ValueError as exc:
        if "attention" not in str(exc).lower():
            raise
        print(f"Default attention rejected ({exc}); falling back to eager.")
        return model_cls.from_pretrained(ACTIVE_MODEL, attn_implementation="eager", **kwargs)

model = _load(
    token=hf_token,
    quantization_config=bnb_config,
    device_map="auto",
    low_cpu_mem_usage=True,
)
model.eval()
inner = getattr(model, "model", None)
for name in ("text_config", "vision_config", "audio_config"):
    sub_cfg = getattr(model.config, name, None)
    if sub_cfg is not None:
        print(f"{name}: attention = {getattr(sub_cfg, '_attn_implementation', 'unknown')}")
print(f"model: attention = {getattr(model.config, '_attn_implementation', 'unknown')}")
if "medgemma" in ACTIVE_MODEL.lower() and getattr(inner, "audio_tower", None) is not None:
    del model.model.audio_tower  # the benchmark sends no audio
    model.model.audio_tower = None
    gc.collect()
    torch.cuda.empty_cache()
    print("Freed the unused audio encoder.")
for i in range(torch.cuda.device_count()):
    free, total = torch.cuda.mem_get_info(i)
    print(f"GPU {i}: {free / 2**30:.2f} GiB free of {total / 2**30:.2f} GiB")
stop_token_ids = [
    tid for tid in [tokenizer.eos_token_id, tokenizer.convert_tokens_to_ids("<end_of_turn>")]
    if isinstance(tid, int) and tid >= 0
]
print(f"Loaded {ACTIVE_MODEL} on 1x T4 in NF4 4-bit.")'''
    )
    c4 = _code_cell(SERVER_CELL)
    c5 = _code_cell(TUNNEL_CELL)
    return _notebook([c1, c2, c3, c4, c5])


def main() -> int:
    out_dir = Path("notebooks")
    out_dir.mkdir(parents=True, exist_ok=True)
    win_dir = Path("/mnt/c/dev/free_gpu_notebooks")
    win_dir.mkdir(parents=True, exist_ok=True)

    specs = [
        ("kaggle_free_2xt4_cloud_server.ipynb", build_kaggle_notebook()),
        ("colab_free_t4_nf4_fallback.ipynb", build_colab_notebook()),
    ]
    for name, nb in specs:
        p = out_dir / name
        p.write_text(json.dumps(nb, indent=2) + "\n", encoding="utf-8")
        # Re-read and AST-validate every code cell
        loaded = json.loads(p.read_text(encoding="utf-8"))
        for cell in loaded["cells"]:
            if cell["cell_type"] == "code":
                ast.parse("".join(cell["source"]))
        shutil.copy2(p, win_dir / name)
        print(f"Validated and copied {p} -> {win_dir / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
