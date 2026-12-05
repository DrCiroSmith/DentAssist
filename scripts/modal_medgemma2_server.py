"""Ephemeral auto-zero Modal L4 server for google/medgemma-2-E4B-it (gemma4, transformers>=5.15.0)."""

import base64
import io
import json
import re
import threading
import time
import uuid
from typing import Any

import modal

APP_NAME = "dentassist-medgemma2"
MODEL_ID = "google/medgemma-2-E4B-it"

app = modal.App(APP_NAME)

hf_cache = modal.Volume.from_name("medgemma2-hf-cache", create_if_missing=True)
hf_secret = modal.Secret.from_name("huggingface-secret-medgemma2")

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install(
        "torch",
        "torchvision",
        "accelerate",
        "pillow",
        "fastapi[standard]",
        "uvicorn",
        "huggingface_hub",
        "httpx",
    )
    .run_commands(
        "pip install -U 'transformers>=5.15.0' || pip install -U git+https://github.com/huggingface/transformers.git",
        "python -c \"import transformers; v=transformers.__version__; print('transformers:', v); assert tuple(int(x) for x in v.split('.')[:2]) >= (5, 15)\"",
    )
)

_THOUGHT_RE = re.compile(r"<\|channel>thought.*?<channel\|>", re.DOTALL)


_SPECIAL_TOK_RE = re.compile(r"<end_of_turn>|<turn\|>|<eos>|<bos>|<pad>")
_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)\s*```", re.IGNORECASE)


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
    """Extract the first balanced JSON object from text."""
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
            if ch == "\\" and in_str:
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
                        candidate = text[start : idx + 1]
                        try:
                            parsed = json.loads(candidate)
                            if isinstance(parsed, dict):
                                return parsed
                        except json.JSONDecodeError:
                            break
        start = text.find("{", start + 1)
    return None


def _decode_image_url(url: str):
    import httpx
    from PIL import Image

    if url.startswith("data:image/"):
        _, b64_data = url.split(",", 1)
        raw = base64.b64decode(b64_data)
        img = Image.open(io.BytesIO(raw)).convert("RGB")
        img.thumbnail((1024, 1024))
        return img
    resp = httpx.get(url, follow_redirects=True, timeout=30.0)
    resp.raise_for_status()
    img = Image.open(io.BytesIO(resp.content)).convert("RGB")
    img.thumbnail((1024, 1024))
    return img


def _convert_openai_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize OpenAI messages (including tool/tool_calls) and place image BEFORE text."""
    converted: list[dict[str, Any]] = []
    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role == "tool":
            tool_name = msg.get("name") or "tool"
            converted.append(
                {
                    "role": "user",
                    "content": [{"type": "text", "text": f"Tool output ({tool_name}): {content}"}],
                }
            )
            continue
        if role == "assistant" and msg.get("tool_calls"):
            calls = msg["tool_calls"]
            summary = ", ".join(
                f"{c.get('function', {}).get('name', 'tool')}({c.get('function', {}).get('arguments', '{}')})"
                for c in calls
            )
            converted.append(
                {
                    "role": "assistant",
                    "content": [{"type": "text", "text": f"Called tool: {summary}"}],
                }
            )
            continue
        if isinstance(content, str):
            converted.append({"role": role, "content": [{"type": "text", "text": content}]})
            continue
        images: list[dict[str, Any]] = []
        texts: list[dict[str, Any]] = []
        for part in content or []:
            ptype = part.get("type")
            if ptype == "image_url":
                url = part.get("image_url", {}).get("url", "")
                if url:
                    images.append({"type": "image", "image": _decode_image_url(url)})
            elif ptype == "text":
                texts.append({"type": "text", "text": part.get("text", "")})
        converted.append({"role": role, "content": images + texts})
    return converted


@app.cls(
    gpu="A100",
    scaledown_window=60,
    min_containers=0,
    max_containers=4,
    timeout=900,
    image=image,
    volumes={"/root/.cache/huggingface": hf_cache},
    secrets=[hf_secret],
)
@modal.concurrent(max_inputs=1)
class MedGemma2Server:
    @modal.enter()
    def load_model(self) -> None:
        import os
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor

        self._gpu_lock = threading.Lock()

        token = os.environ.get("HF_TOKEN")
        self.processor = AutoProcessor.from_pretrained(MODEL_ID, token=token)
        self.model = AutoModelForImageTextToText.from_pretrained(
            MODEL_ID,
            torch_dtype=torch.bfloat16,
            device_map={"": "cuda:0"},
            attn_implementation="eager",
            token=token,
        ).eval()
        tok = self.processor.tokenizer
        stop_ids = [tok.eos_token_id] if tok.eos_token_id is not None else []
        for s in ("<end_of_turn>", "<turn|>"):
            tid = tok.convert_tokens_to_ids(s)
            if isinstance(tid, int) and tid >= 0 and tid != tok.unk_token_id and tid not in stop_ids:
                stop_ids.append(tid)
        self.stop_token_ids = stop_ids

    @modal.asgi_app()
    def web(self):
        import traceback
        import torch
        from fastapi import FastAPI, HTTPException

        api = FastAPI(title="DentAssist MedGemma 2 E4B OpenAI Server")

        @api.get("/v1/models")
        def list_models() -> dict[str, Any]:
            return {
                "object": "list",
                "data": [{"id": MODEL_ID, "object": "model", "owned_by": "google"}],
            }

        @api.post("/v1/chat/completions")
        def chat_completions(req: dict[str, Any]) -> dict[str, Any]:
            t0 = time.perf_counter()
            try:
                messages = _convert_openai_messages(req.get("messages", []))
                tools = req.get("tools")
                max_tokens = int(req.get("max_tokens", 220))

                if tools and not (messages and messages[-1].get("role") == "tool"):
                    tool_desc = json.dumps(tools)
                    messages.insert(
                        0,
                        {
                            "role": "system",
                            "content": [
                                {
                                    "type": "text",
                                    "text": (
                                        "You have access to these tools. If a tool is needed, respond ONLY "
                                        f"with JSON {{\"name\": \"<tool>\", \"arguments\": {{...}}}}: {tool_desc}"
                                    ),
                                }
                            ],
                        },
                    )

                with self._gpu_lock:
                    raw_inputs = self.processor.apply_chat_template(
                        messages,
                        add_generation_prompt=True,
                        tokenize=True,
                        return_dict=True,
                        return_tensors="pt",
                        enable_thinking=False,
                    )
                    inputs = {
                        k: v.to(self.model.device, dtype=torch.bfloat16)
                        if torch.is_floating_point(v)
                        else v.to(self.model.device)
                        for k, v in raw_inputs.items()
                    }

                    input_len = inputs["input_ids"].shape[-1]
                    max_new = min(int(max_tokens or 512), 512)
                    gen_kwargs: dict[str, Any] = {
                        "max_new_tokens": max_new,
                        "do_sample": False,
                        "use_cache": True,
                    }
                    if self.stop_token_ids:
                        gen_kwargs["eos_token_id"] = self.stop_token_ids

                    with torch.inference_mode():
                        output_ids = self.model.generate(**inputs, **gen_kwargs)

                    generated = output_ids[0][input_len:]
                    raw_text = self.processor.decode(generated, skip_special_tokens=False)
            except Exception as exc:
                traceback.print_exc()
                raise HTTPException(status_code=500, detail=repr(exc)) from exc
            clean_text = _strip_thoughts(raw_text)

            message_obj: dict[str, Any] = {"role": "assistant", "content": clean_text}
            finish_reason = "stop"
            if tools and '"name"' in clean_text:
                parsed = _extract_balanced_json(clean_text)
                if isinstance(parsed, dict) and "name" in parsed:
                    message_obj = {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": f"call_{uuid.uuid4().hex[:12]}",
                                    "type": "function",
                                    "function": {
                                        "name": parsed["name"],
                                        "arguments": json.dumps(parsed.get("arguments", {})),
                                    },
                                }
                            ],
                        }
                    finish_reason = "tool_calls"

            return {
                "id": f"chatcmpl-{uuid.uuid4().hex[:16]}",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": MODEL_ID,
                "choices": [
                    {
                        "index": 0,
                        "message": message_obj,
                        "finish_reason": finish_reason,
                    }
                ],
                "usage": {
                    "prompt_tokens": int(input_len),
                    "completion_tokens": int(generated.shape[-1]),
                    "total_tokens": int(input_len + generated.shape[-1]),
                },
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            }

        return api
