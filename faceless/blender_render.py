"""Low-poly Blender renderer for faceless-studio scene plans.

Run with:
  blender -b --python faceless/blender_render.py -- --plan out/scene_plan.json --output out/blender
Blender is optional. This renderer creates one animated MP4 per scene; the
existing MoviePy editor remains responsible for narration, captions and final
assembly. Designed for CPU-friendly Eevee and modest hardware.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path


def _args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--samples", type=int, default=8)
    parser.add_argument("--engine", choices=("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"), default="BLENDER_EEVEE_NEXT")
    return parser.parse_args(argv)


def _material(bpy, name, color, roughness=0.85):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
    return mat


def _cube(bpy, name, loc, scale, material, bevel=0.035):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if material:
        obj.data.materials.append(material)
    if bevel:
        mod = obj.modifiers.new("soft_block_edges", "BEVEL")
        mod.width = bevel
        mod.segments = 1
        obj.modifiers.new("weighted_normals", "WEIGHTED_NORMAL")
    return obj


def _key(obj, frame, location=None, rotation=None):
    if location is not None:
        obj.location = location
        obj.keyframe_insert(data_path="location", frame=frame)
    if rotation is not None:
        obj.rotation_euler = rotation
        obj.keyframe_insert(data_path="rotation_euler", frame=frame)


def _build_avatar(bpy, mats, scene, fps, position=(0.0, 0.0, 0.0)):
    parts = []
    parts.append(_cube(bpy, "avatar_torso", (0, 0, 1.15), (0.72, 0.42, 0.8), mats["shirt"]))
    parts.append(_cube(bpy, "avatar_head", (0, 0, 1.85), (0.58, 0.55, 0.58), mats["skin"], 0.06))
    parts.append(_cube(bpy, "avatar_left_arm", (-0.48, 0, 1.2), (0.22, 0.28, 0.72), mats["skin"]))
    parts.append(_cube(bpy, "avatar_right_arm", (0.48, 0, 1.2), (0.22, 0.28, 0.72), mats["skin"]))
    parts.append(_cube(bpy, "avatar_left_leg", (-0.2, 0, 0.48), (0.25, 0.32, 0.75), mats["pants"]))
    parts.append(_cube(bpy, "avatar_right_leg", (0.2, 0, 0.48), (0.25, 0.32, 0.75), mats["pants"]))
    # Eyes face toward the camera (camera is on negative Y).
    parts.append(_cube(bpy, "avatar_eye_l", (-0.13, -0.282, 1.93), (0.055, 0.025, 0.07), mats["ink"], 0.005))
    parts.append(_cube(bpy, "avatar_eye_r", (0.13, -0.282, 1.93), (0.055, 0.025, 0.07), mats["ink"], 0.005))
    for obj in parts:
        obj["avatar_part"] = True
    root = bpy.data.objects.new("avatar_root", None)
    scene.collection.objects.link(root)
    root.location = position
    for obj in parts:
        obj.parent = root
    parts.append(root)
    return parts


def _animate_avatar(parts, action, frame_start, frame_end, fps, position=(0.0, 0.0, 0.0)):
    torso, head, arm_l, arm_r, leg_l, leg_r = parts[:6]
    root = parts[-1]
    for obj in parts:
        obj.rotation_mode = "XYZ"
    _key(torso, frame_start, location=(0, 0, 1.15))
    _key(torso, frame_end, location=(0, 0, 1.15))
    _key(head, frame_start, location=(0, 0, 1.85))
    _key(head, frame_end, location=(0, 0, 1.85))
    if action in {"walk", "run", "dribble"}:
        travel = 1.25 if action == "run" else (0.75 if action == "walk" else 0.45)
        _key(root, frame_start, location=(position[0] - travel, position[1], position[2]))
        _key(root, frame_end, location=(position[0] + travel, position[1], position[2]))
        cycles = 2 if action == "walk" else 4
        if action == "dribble":
            cycles = 3
        frames = max(2, frame_end - frame_start)
        for i in range(0, frames + 1, max(1, frames // (cycles * 2))):
            f = frame_start + i
            phase = 2 * math.pi * cycles * i / frames
            swing = math.sin(phase) * (0.42 if action == "run" else 0.28)
            _key(leg_l, f, rotation=(swing, 0, 0))
            _key(leg_r, f, rotation=(-swing, 0, 0))
            _key(arm_l, f, rotation=(-swing * 0.8, 0, 0))
            _key(arm_r, f, rotation=(swing * 0.8, 0, 0))
            if action == "dribble":
                _key(torso, f, location=(0, 0, 1.15 + abs(math.sin(phase)) * 0.04))
    elif action in {"talk", "react"}:
        _key(arm_r, frame_start, rotation=(0, 0, -0.15))
        _key(arm_r, (frame_start + frame_end) // 2, rotation=(0, 0, -0.75))
        _key(arm_r, frame_end, rotation=(0, 0, -0.15))
        _key(head, frame_start, rotation=(0, 0, -0.04))
        _key(head, frame_end, rotation=(0, 0, 0.04))
    elif action == "jump":
        mid = (frame_start + frame_end) // 2
        _key(torso, frame_start, location=(0, 0, 1.15))
        _key(torso, mid, location=(0, 0, 1.75))
        _key(torso, frame_end, location=(0, 0, 1.15))
        _key(arm_l, mid, rotation=(0, 0, -0.9))
        _key(arm_r, mid, rotation=(0, 0, 0.9))


def _build_environment(bpy, mats, kind, seed):
    _cube(bpy, "ground", (0, 0, -0.18), (18, 18, 0.3), mats["grass"] if kind in {"town", "park"} else mats["floor"], 0.02)
    if kind in {"town", "street"}:
        _cube(bpy, "road", (0, 2.2, -0.015), (18, 3.1, 0.05), mats["road"], 0.01)
        for side in (-1, 1):
            for i in range(3):
                x = side * (3.4 + i * 2.8)
                height = 2.2 + ((i + (1 if side > 0 else 0)) % 2) * 1.2
                _cube(bpy, f"house_{side}_{i}", (x, 3.2, height / 2), (2.1, 2.0, height), mats["house_a"] if i % 2 == 0 else mats["house_b"])
                _cube(bpy, f"roof_{side}_{i}", (x, 3.2, height + 0.18), (2.25, 2.1, 0.25), mats["roof"])
                _cube(bpy, f"door_{side}_{i}", (x, 2.17, 0.65), (0.48, 0.05, 1.3), mats["door"], 0.01)
    elif kind == "room":
        _cube(bpy, "back_wall", (0, 5, 2.2), (12, 0.25, 4.4), mats["wall"])
        _cube(bpy, "side_wall", (-5.8, 0, 2.2), (0.25, 10, 4.4), mats["wall"])
        # Keep the central sightline clear for narrative props such as doors.
        _cube(bpy, "table", (-2.8, 0.8, 0.85), (2.0, 1.0, 0.12), mats["wood"])
        for x in (-3.5, -2.1):
            for y in (0.45, 1.15):
                _cube(bpy, "table_leg", (x, y, 0.4), (0.12, 0.12, 0.8), mats["wood"])
    elif kind == "park":
        for x, y in ((-3, 2), (3, 3), (-4, -1), (4, -1)):
            _cube(bpy, "tree_trunk", (x, y, 0.8), (0.35, 0.35, 1.6), mats["wood"])
            _cube(bpy, "tree_crown", (x, y, 2.1), (1.4, 1.4, 1.3), mats["grass"], 0.1)


def _build_story_props(bpy, mats, shot):
    """Add prominent props named in the narration."""
    narration = (str(shot.get("narration", "")) + " " + str(shot.get("event", ""))).lower()
    if any(word in narration for word in ("porte", "door", "entrée", "entree", "serrure")):
        _cube(bpy, "story_red_door_frame", (1.55, 1.85, 1.22), (1.62, 0.20, 2.55), mats["door_frame"], 0.025)
        _cube(bpy, "story_red_door", (1.55, 1.70, 1.22), (1.34, 0.12, 2.30), mats["door"], 0.025)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.075, location=(2.05, 1.60, 1.15))
        handle = bpy.context.object
        handle.name = "story_red_door_handle"
        handle.data.materials.append(mats["door_handle"])
        _cube(bpy, "story_door_threshold", (1.55, 1.40, 0.08), (1.75, 0.65, 0.12), mats["door_frame"], 0.02)


def _apply_scene_mood(scene, shot, light_data):
    time_of_day = shot.get("time_of_day", "day")
    emotion = shot.get("emotion", "neutral")
    palette = shot.get("palette", "bright_saturated")
    if time_of_day == "night" or palette == "midnight_blue":
        scene.world.color = (0.018, 0.028, 0.075)
        light_data.energy = 300
        scene.view_settings.look = "High Contrast"
    elif time_of_day == "sunset" or palette == "warm_dusk":
        scene.world.color = (0.20, 0.075, 0.035)
        light_data.energy = 430
    elif time_of_day == "sunrise" or palette == "soft_dawn":
        scene.world.color = (0.16, 0.12, 0.10)
        light_data.energy = 470
    elif emotion == "sad" or palette == "muted_cool":
        scene.world.color = (0.045, 0.075, 0.12)
        light_data.energy = 380
    else:
        scene.world.color = (0.12, 0.12, 0.12)
        light_data.energy = 520


def _camera(bpy, scene, camera_type, frame_start, frame_end, shot=None):
    bpy.ops.object.camera_add(location=(0, -8.5, 3.1))
    camera = bpy.context.object
    camera.name = "shot_camera"
    camera.rotation_euler = (math.radians(90), 0, 0)
    # Aim using track quaternion for stable framing.
    from mathutils import Vector
    has_door = any(word in (str((shot or {}).get("narration", "")) + " " + str((shot or {}).get("event", ""))).lower() for word in ("porte", "door", "entrée", "entree", "serrure"))
    # A door shot must frame the whole door and the avatar together in 9:16.
    target = Vector((0.65, 1.65, 1.35) if has_door else (0, 1.0, 1.0))
    if has_door:
        camera.location = (0.55, -9.5, 3.35)
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.lens = 34 if has_door else {"wide": 32, "medium": 48, "close": 62, "tracking": 42, "low_angle": 40}.get(camera_type, 48)
    scene.camera = camera
    camera.keyframe_insert(data_path="location", frame=frame_start)
    end_loc = (0.45, -8.0, 3.25) if camera_type == "tracking" else (0, -7.9, 3.25)
    camera.location = end_loc
    camera.keyframe_insert(data_path="location", frame=frame_end)
    return camera


def render_plan(plan_path: Path, output_dir: Path, samples: int = 8, engine: str = "BLENDER_EEVEE_NEXT"):
    import bpy

    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    output_dir.mkdir(parents=True, exist_ok=True)
    width, height, fps = int(plan["width"]), int(plan["height"]), int(plan["fps"])
    mats = {
        "shirt": _material(bpy, "shirt_blue", (0.06, 0.28, 0.85)),
        "skin": _material(bpy, "skin_warm", (0.95, 0.68, 0.48)),
        "pants": _material(bpy, "pants_navy", (0.08, 0.1, 0.18)),
        "ink": _material(bpy, "eye_ink", (0.015, 0.015, 0.02)),
        "grass": _material(bpy, "grass_green", (0.25, 0.62, 0.28)),
        "floor": _material(bpy, "floor_concrete", (0.48, 0.5, 0.54)),
        "road": _material(bpy, "road_gray", (0.22, 0.24, 0.27)),
        "house_a": _material(bpy, "house_yellow", (0.96, 0.66, 0.24)),
        "house_b": _material(bpy, "house_coral", (0.85, 0.29, 0.23)),
        "roof": _material(bpy, "roof_dark", (0.25, 0.16, 0.2)),
        "door": _material(bpy, "door_red", (0.78, 0.025, 0.035)),
        "door_frame": _material(bpy, "door_frame_dark", (0.12, 0.055, 0.045)),
        "door_handle": _material(bpy, "door_handle_gold", (0.95, 0.62, 0.12)),
        "wall": _material(bpy, "room_wall", (0.78, 0.8, 0.84)),
        "wood": _material(bpy, "wood", (0.38, 0.22, 0.12)),
    }
    for index, shot in enumerate(plan["scenes"], start=1):
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.object.delete(use_global=False)
        scene = bpy.context.scene
        try:
            scene.render.engine = engine
        except (TypeError, ValueError):
            # Blender 3.x uses BLENDER_EEVEE; Blender 4.x uses EEVEE_NEXT.
            scene.render.engine = "BLENDER_EEVEE"
        scene.render.resolution_x = width
        scene.render.resolution_y = height
        scene.render.resolution_percentage = 100
        scene.render.fps = fps
        # Blender 5.0+ separates image and video media types.
        if hasattr(scene.render.image_settings, "media_type"):
            scene.render.image_settings.media_type = "VIDEO"
        scene.render.image_settings.file_format = "FFMPEG"
        scene.render.ffmpeg.format = "MPEG4"
        scene.render.ffmpeg.codec = "H264"
        scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
        scene.render.ffmpeg.ffmpeg_preset = "REALTIME"
        scene.render.filepath = str(output_dir / f"clip_{index:02d}.mp4")
        scene.render.image_settings.color_mode = "RGB"
        scene.render.film_transparent = False
        scene.render.resolution_percentage = 100
        scene.render.image_settings.color_depth = "8"
        scene.world.color = (0.12, 0.12, 0.12)
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "Medium High Contrast"
        scene.view_settings.exposure = 0
        scene.view_settings.gamma = 1
        scene.render.image_settings.color_mode = "RGB"
        scene.render.use_file_extension = True
        if hasattr(scene, "eevee"):
            scene.eevee.taa_render_samples = max(1, min(samples, 32))
        scene.frame_start = 1
        duration = max(0.5, float(shot["end"]) - float(shot["start"]))
        frames = max(2, round(duration * fps))
        scene.frame_end = frames
        _build_environment(bpy, mats, shot.get("environment", "town"), index)
        _build_story_props(bpy, mats, shot)
        position = tuple(shot.get("position", (0.0, 0.0, 0.0)))
        avatar = _build_avatar(bpy, mats, scene, fps, position=position)
        _animate_avatar(avatar, shot.get("action", "walk"), 1, frames, fps, position=position)
        _camera(bpy, scene, shot.get("camera", "medium"), 1, frames, shot)
        # Camera aims at the avatar; animation remains readable in a vertical crop.
        light_data = bpy.data.lights.new(name="key_light", type="AREA")
        light_data.energy = 520
        light_data.shape = "DISK"
        light_data.size = 7
        light_obj = bpy.data.objects.new("key_light", light_data)
        scene.collection.objects.link(light_obj)
        light_obj.location = (-3.5, -4.5, 7)
        light_obj.rotation_euler = (math.radians(25), 0, math.radians(-25))
        _apply_scene_mood(scene, shot, light_data)
        scene.camera.data.lens = max(32, scene.camera.data.lens)
        # Blender 5.0+ separates image and video media types.
        if hasattr(scene.render.image_settings, "media_type"):
            scene.render.image_settings.media_type = "VIDEO"
        scene.render.image_settings.file_format = "FFMPEG"
        scene.render.ffmpeg.audio_codec = "NONE"
        scene.render.ffmpeg.format = "MPEG4"
        scene.frame_set(1)
        bpy.ops.render.render(animation=True)
        print(f"Rendered {index}/{len(plan['scenes'])}: {scene.render.filepath}")


if __name__ == "__main__":
    args = _args()
    render_plan(Path(args.plan), Path(args.output), args.samples, args.engine)
