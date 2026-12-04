"""OralAgent-Bench evaluation tracks."""

from dentassist_bench.tracks.track_a_ehr import run_track_a
from dentassist_bench.tracks.track_b_calc import run_track_b
from dentassist_bench.tracks.track_c_citations import run_track_c
from dentassist_bench.tracks.track_d_vision import run_track_d

__all__ = ["run_track_a", "run_track_b", "run_track_c", "run_track_d"]
