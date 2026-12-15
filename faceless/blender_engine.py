"""Host-side Blender process launcher.

Install Blender separately, then call render_with_blender(plan, output_dir).
Blender is optional and is never imported into the main application process.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .sceneplan import ScenePlan, save_scene_plan


def render_with_blender(
    plan: ScenePlan,
    output_dir: str | Path,
    *,
    blender_bin: str = "blender",
    samples: int = 8,
    timeout: int | None = None,
) -> list[Path]:
    executable = shutil.which(blender_bin)
    if executable is None:
        raise FileNotFoundError(
            "Blender executable not found. Install Blender and ensure 'blender' is on PATH."
        )
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    plan_path = save_scene_plan(plan, output / "scene_plan.json")
    script = Path(__file__).with_name("blender_render.py")
    command = [
        executable, "-b", "--python", str(script), "--",
        "--plan", str(plan_path), "--output", str(output),
        "--samples", str(max(1, min(samples, 32))),
    ]
    completed = subprocess.run(
        command, check=False, capture_output=True, text=True, timeout=timeout
    )
    (output / "blender.log").write_text(
        (completed.stdout or "") + "\n" + (completed.stderr or ""), encoding="utf-8"
    )
    if completed.returncode:
        raise RuntimeError(
            f"Blender failed with exit code {completed.returncode}; see {output / 'blender.log'}"
        )
    clips = sorted(output.glob("clip_*.mp4"))
    if len(clips) != len(plan.scenes):
        raise RuntimeError(
            f"Blender produced {len(clips)} clips for {len(plan.scenes)} planned scenes"
        )
    return clips
