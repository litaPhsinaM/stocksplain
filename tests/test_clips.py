import json
import shutil
import subprocess

import pytest

from digest import clips

HIST = [[f"2026-{9 + i // 22:02d}-{1 + i % 22:02d}", 100 + i * 0.5 - (i % 5)] for i in range(63)]
MOVE = {"symbol": "MU", "name": "Micron", "change_pct": -6.2, "vs_market": -7.7, "date": "2026-12-18", "lesson": "l24",
        "price": 121.0, "hist3m": HIST,
        "reason": {"title": "Micron earnings and outlook weigh on AI-driven tech rally, sending memory chip stocks lower",
                   "text": "Strong revenue, weak outlook.", "why": "Micron is a bellwether for AI chips.",
                   "links": [{"source": "CNBC", "url": "u"}]}}


def test_hook_uses_real_numbers():
    assert clips.hook_text(MOVE, "today") == "Micron just dropped 6.2%."
    assert clips.hook_text(MOVE, "on Dec 18") == "Micron dropped 6.2%."
    assert clips.when_label(MOVE, today="2026-12-18") == "today"
    assert clips.when_label(MOVE, today="2026-12-21") == "on Dec 18"


def test_everything_stays_in_the_safe_area():
    long = {**MOVE, "name": "Cheesecake Factory Incorpor",
            "reason": {**MOVE["reason"], "title": "A very long headline " * 8}}
    for m in (MOVE, long):
        scenes, header = clips.build_scenes(m, "Fri, Dec 18", "today")
        assert clips.safe_violations(scenes, header) == []


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_smoke_render(tmp_path):
    out = tmp_path / "clip.mp4"
    clips.render(MOVE, "Fri, Dec 18", out, duration=2, fps=30, cover=tmp_path / "clip.jpg")
    assert out.exists() and out.stat().st_size > 10_000 and (tmp_path / "clip.jpg").exists()
    if shutil.which("ffprobe"):
        p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height,r_frame_rate", "-of", "json", str(out)], capture_output=True, text=True)
        s = json.loads(p.stdout)["streams"][0]
        assert (s["width"], s["height"], s["r_frame_rate"]) == (1080, 1920, "30/1")
