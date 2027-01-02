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


def _material(bpy, name, color, roughness=0.85, texture_strength=0.22):
    """Create a lightweight procedural PBR material (no external texture downloads)."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        tex = nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = 5.5
        tex.inputs["Detail"].default_value = 3.0
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.18
        ramp.color_ramp.elements[1].position = 0.82
        low = tuple(max(0.0, v * (1.0 - texture_strength)) for v in color) + (1.0,)
        high = tuple(min(1.0, v * (1.0 + texture_strength)) for v in color) + (1.0,)
        ramp.color_ramp.elements[0].color = low
        ramp.color_ramp.elements[1].color = high
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.16
        bump.inputs["Distance"].default_value = 0.045
        links.new(tex.outputs["Fac"], ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        links.new(tex.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _make_pillar(bpy, name, x, y, height, material, seed):
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.48, depth=height, location=(x, y, height / 2))
    pillar = bpy.context.object
    pillar.name = name
    pillar.data.materials.append(material)
    pillar.rotation_euler[2] = (seed % 7) * 0.11
    bevel = pillar.modifiers.new("weathered_edges", "BEVEL")
    bevel.width = 0.09
    bevel.segments = 2
    pillar.modifiers.new("weighted_normals", "WEIGHTED_NORMAL")
    for z, radius in ((0.18, 0.72), (height - 0.16, 0.68)):
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=radius, depth=0.28, location=(x, y, z))
        cap = bpy.context.object
        cap.name = name + "_carved_cap"
        cap.data.materials.append(material)
        cap.modifiers.new("soft_edges", "BEVEL").width = 0.045
    return pillar


def _make_grass_patch(bpy, x, y, material, seed):
    # Deterministic procedural instancing: a compact tuft made from repeated blades.
    for blade in range(5):
        angle = (blade * 2.399 + seed * 0.17) % (2 * math.pi)
        bpy.ops.mesh.primitive_cone_add(vertices=5, radius1=0.055, radius2=0.008, depth=0.42,
                                        location=(x + math.cos(angle) * 0.09, y + math.sin(angle) * 0.09, 0.2))
        obj = bpy.context.object
        obj.name = "instanced_grass_blade"
        obj.rotation_euler[1] = math.cos(angle) * 0.22
        obj.rotation_euler[0] = math.sin(angle) * 0.22
        obj.data.materials.append(material)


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
    elif action == "idle":
        # Even a pause should feel alive: restrained breathing and head movement.
        mid = (frame_start + frame_end) // 2
        _key(torso, frame_start, location=(0, 0, 1.12))
        _key(torso, mid, location=(0, 0, 1.18))
        _key(torso, frame_end, location=(0, 0, 1.12))
        _key(head, frame_start, rotation=(0, 0, -0.035))
        _key(head, mid, rotation=(0, 0, 0.035))
        _key(head, frame_end, rotation=(0, 0, -0.035))
        _key(arm_l, frame_start, rotation=(0, 0, -0.08))
        _key(arm_l, mid, rotation=(0, 0, -0.16))
        _key(arm_l, frame_end, rotation=(0, 0, -0.08))
        _key(arm_r, frame_start, rotation=(0, 0, 0.08))
        _key(arm_r, mid, rotation=(0, 0, 0.16))
        _key(arm_r, frame_end, rotation=(0, 0, 0.08))
    elif action == "talk":
        # Alternating gestures and small nods instead of one static arm lift.
        mid = (frame_start + frame_end) // 2
        q1 = frame_start + (mid - frame_start) // 2
        q3 = mid + (frame_end - mid) // 2
        _key(arm_r, frame_start, rotation=(0, 0, -0.12))
        _key(arm_r, q1, rotation=(0, 0, -0.68))
        _key(arm_r, mid, rotation=(0, 0, -0.28))
        _key(arm_r, q3, rotation=(0, 0, -0.78))
        _key(arm_r, frame_end, rotation=(0, 0, -0.12))
        _key(arm_l, frame_start, rotation=(0, 0, 0.08))
        _key(arm_l, mid, rotation=(0, 0, 0.42))
        _key(arm_l, frame_end, rotation=(0, 0, 0.08))
        _key(head, frame_start, rotation=(0, 0, -0.04))
        _key(head, mid, rotation=(0, 0, 0.06))
        _key(head, frame_end, rotation=(0, 0, -0.04))
        _key(torso, frame_start, location=(0, 0, 1.12))
        _key(torso, mid, location=(0, 0, 1.18))
        _key(torso, frame_end, location=(0, 0, 1.12))
    elif action == "react":
        mid = (frame_start + frame_end) // 2
        _key(torso, frame_start, location=(0, 0, 1.15), rotation=(0, 0, 0))
        _key(torso, mid, location=(0, -0.08, 1.22), rotation=(0.12, 0, 0))
        _key(torso, frame_end, location=(0, 0, 1.15), rotation=(0, 0, 0))
        _key(arm_l, frame_start, rotation=(0, 0, -0.1))
        _key(arm_l, mid, rotation=(0, 0, -0.95))
        _key(arm_l, frame_end, rotation=(0, 0, -0.2))
        _key(arm_r, frame_start, rotation=(0, 0, 0.1))
        _key(arm_r, mid, rotation=(0, 0, 0.95))
        _key(arm_r, frame_end, rotation=(0, 0, 0.2))
        _key(head, frame_start, rotation=(0, 0, 0))
        _key(head, mid, rotation=(0, 0, -0.12))
        _key(head, frame_end, rotation=(0, 0, 0.04))
    elif action == "celebrate":
        mid = (frame_start + frame_end) // 2
        _key(torso, frame_start, location=(0, 0, 1.15))
        _key(torso, mid, location=(0, 0, 1.42))
        _key(torso, frame_end, location=(0, 0, 1.15))
        for arm, sign in ((arm_l, -1), (arm_r, 1)):
            _key(arm, frame_start, rotation=(0, 0, sign * 0.15))
            _key(arm, mid, rotation=(0, 0, sign * 1.15))
            _key(arm, frame_end, rotation=(0, 0, sign * 0.15))
        _key(head, mid, rotation=(0, 0, 0.12))
    elif action == "point":
        _key(arm_r, frame_start, rotation=(0, 0, -0.1))
        _key(arm_r, (frame_start + frame_end) // 2, rotation=(0, 0, -1.05))
        _key(arm_r, frame_end, rotation=(0, 0, -0.9))
        _key(head, frame_start, rotation=(0, 0, 0))
        _key(head, frame_end, rotation=(0, 0, -0.12))
    elif action == "wave":
        frames = max(2, frame_end - frame_start)
        for i in range(5):
            frame = frame_start + round(frames * i / 4)
            angle = -0.2 if i in (0, 4) else (-0.95 if i % 2 else -0.55)
            _key(arm_r, frame, rotation=(0, 0, angle))
        _key(head, frame_start, rotation=(0, 0, -0.04))
        _key(head, frame_end, rotation=(0, 0, 0.08))
    elif action == "think":
        mid = (frame_start + frame_end) // 2
        _key(arm_r, frame_start, rotation=(0, 0, -0.12))
        _key(arm_r, mid, rotation=(0, 0, -0.55))
        _key(arm_r, frame_end, rotation=(0, 0, -0.45))
        _key(head, frame_start, rotation=(0, 0, 0))
        _key(head, mid, rotation=(0, 0, 0.16))
        _key(head, frame_end, rotation=(0, 0, 0.1))
    elif action == "crouch":
        mid = (frame_start + frame_end) // 2
        _key(torso, frame_start, location=(0, 0, 1.15))
        _key(torso, mid, location=(0, 0, 0.78))
        _key(torso, frame_end, location=(0, 0, 0.78))
        _key(leg_l, mid, rotation=(0.38, 0, 0))
        _key(leg_r, mid, rotation=(-0.38, 0, 0))
        _key(arm_l, mid, rotation=(0, 0, -0.35))
        _key(arm_r, mid, rotation=(0, 0, 0.35))
    elif action == "jump":
        mid = (frame_start + frame_end) // 2
        _key(torso, frame_start, location=(0, 0, 1.15))
        _key(torso, mid, location=(0, 0, 1.75))
        _key(torso, frame_end, location=(0, 0, 1.15))
        _key(arm_l, frame_start, rotation=(0, 0, -0.1))
        _key(arm_l, mid, rotation=(0, 0, -0.9))
        _key(arm_l, frame_end, rotation=(0, 0, -0.1))
        _key(arm_r, frame_start, rotation=(0, 0, 0.1))
        _key(arm_r, mid, rotation=(0, 0, 0.9))
        _key(arm_r, frame_end, rotation=(0, 0, 0.1))


def _build_environment(bpy, mats, kind, seed):
    _cube(bpy, "ground", (0, 0, -0.18), (22, 22, 0.3), mats["grass"] if natural else mats["floor"], 0.02)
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
        _cube(bpy, "table", (1.7, 0.8, 0.85), (2.5, 1.1, 0.12), mats["wood"])
        for x in (0.7, 2.7):
            for y in (0.45, 1.15):
                _cube(bpy, "table_leg", (x, y, 0.4), (0.12, 0.12, 0.8), mats["wood"])
    elif kind == "park":
        for x, y in ((-3, 2), (3, 3), (-4, -1), (4, -1)):
            _cube(bpy, "tree_trunk", (x, y, 0.8), (0.35, 0.35, 1.6), mats["wood"])
            _cube(bpy, "tree_crown", (x, y, 2.1), (1.4, 1.4, 1.3), mats["grass"], 0.1)
    if kind in {"canyon", "ruins", "temple"}:
        # Layered canyon walls, eroded rock masses and carved pillar silhouettes.
        rock = mats["rock"]
        for side in (-1, 1):
            for i in range(4):
                x = side * (4.8 + (i % 2) * 0.7)
                y = -1.5 + i * 3.0
                height = 3.8 + ((i + seed) % 3) * 1.1
                bpy.ops.mesh.primitive_cone_add(vertices=7, radius1=2.2, radius2=1.15,
                                                depth=height, location=(x, y, height / 2 - 0.05))
                cliff = bpy.context.object
                cliff.name = "layered_canyon_rock"
                cliff.data.materials.append(rock)
                cliff.rotation_euler[1] = side * 0.12
        for i in range(5):
            x = -3.2 + i * 1.6
            _make_pillar(bpy, f"carved_pillar_{i}", x, 3.8 + (i % 2) * 0.8,
                         2.8 + (i % 3) * 0.45, mats["stone"], seed + i)
    if kind in {"meadow", "forest", "park", "canyon"}:
        for i in range(34):
            x = ((i * 37 + seed * 13) % 120) / 10 - 6
            y = ((i * 19 + seed * 7) % 120) / 10 - 6
            if abs(x) > 1.0:
                _make_grass_patch(bpy, x, y, mats["grass"], seed + i)
    # Cracked paving and weathered stones provide foreground detail.
    if kind in {"ruins", "temple", "canyon"}:
        for i in range(14):
            x = ((i * 17 + seed * 3) % 90) / 10 - 4.5
            y = ((i * 23 + seed * 5) % 70) / 10 - 3.5
            tile = _cube(bpy, f"cracked_stone_tile_{i}", (x, y, 0.015), (0.82, 0.82, 0.08), mats["stone"], 0.025)
            tile.rotation_euler[2] = (i % 4) * 0.08
    if kind in {"canyon", "ruins", "temple"}:
        # A warm emissive brazier gives nearby geometry a fire-lit focal point.
        fire = _material(bpy, "warm_fire_emission", (1.0, 0.19, 0.025), 0.35)
        fire.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (1.0, 0.12, 0.015, 1.0)
        fire.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 3.5
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.28, location=(2.4, 1.8, 0.8))
        flame = bpy.context.object
        flame.name = "emissive_fire"
        flame.data.materials.append(fire)


def _camera(bpy, scene, camera_type, frame_start, frame_end):
    bpy.ops.object.camera_add(location=(0, -8.5, 3.1))
    camera = bpy.context.object
    camera.name = "shot_camera"
    camera.rotation_euler = (math.radians(90), 0, 0)
    # Aim using track quaternion for stable framing.
    from mathutils import Vector
    target = Vector((0, 1.0, 1.0))
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.lens = {"wide": 32, "medium": 48, "close": 62, "tracking": 42, "low_angle": 40}.get(camera_type, 48)
    scene.camera = camera
    camera.keyframe_insert(data_path="location", frame=frame_start)
    end_loc = (0.45, -8.0, 3.25) if camera_type == "tracking" else (0, -7.9, 3.25)
    camera.location = end_loc
    camera.keyframe_insert(data_path="location", frame=frame_end)
    return camera


def _setup_compositor(scene, bpy):
    """Configure bloom across Blender 4.x and 5.x compositor APIs."""
    try:
        if hasattr(scene, "compositing_node_group"):
            # Blender 5.0 removed Scene.node_tree in favor of a node-group datablock.
            tree = bpy.data.node_groups.new("FacelessStudioCompositor", "CompositorNodeTree")
            scene.compositing_node_group = tree
            tree.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
            render_layers = tree.nodes.new(type="CompositorNodeRLayers")
            glare = tree.nodes.new(type="CompositorNodeGlare")
            glare.glare_type = "FOG_GLOW"
            glare.threshold = 1.8
            glare.quality = "MEDIUM"
            output = tree.nodes.new(type="NodeGroupOutput")
            tree.links.new(render_layers.outputs["Image"], glare.inputs["Image"])
            tree.links.new(glare.outputs["Image"], output.inputs[0])
        else:
            # Blender 4.x legacy compositor API.
            scene.use_nodes = True
            tree = scene.node_tree
            tree.nodes.clear()
            render_layers = tree.nodes.new("CompositorNodeRLayers")
            glare = tree.nodes.new("CompositorNodeGlare")
            glare.glare_type = "FOG_GLOW"
            glare.threshold = 1.8
            glare.quality = "MEDIUM"
            composite = tree.nodes.new("CompositorNodeComposite")
            tree.links.new(render_layers.outputs["Image"], glare.inputs["Image"])
            tree.links.new(glare.outputs["Image"], composite.inputs["Image"])
        if hasattr(scene.render, "use_compositing"):
            scene.render.use_compositing = True
    except Exception as exc:
        # A compositor incompatibility must not prevent the actual 3D render.
        print(f"Compositor bloom disabled: {exc}")
        if hasattr(scene.render, "use_compositing"):
            scene.render.use_compositing = False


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
        "door": _material(bpy, "door_teal", (0.12, 0.48, 0.48)),
        "wall": _material(bpy, "room_wall", (0.78, 0.8, 0.84)),
        "wood": _material(bpy, "wood", (0.38, 0.22, 0.12), 0.72, 0.28),
        "rock": _material(bpy, "weathered_rock_pbr", (0.34, 0.31, 0.28), 0.92, 0.38),
        "stone": _material(bpy, "cracked_stone_pbr", (0.43, 0.41, 0.37), 0.88, 0.32),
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
        scene.world.use_nodes = True
        world_bg = scene.world.node_tree.nodes.get("Background")
        if world_bg:
            world_bg.inputs["Color"].default_value = (0.16, 0.28, 0.48, 1.0)
            world_bg.inputs["Strength"].default_value = 0.55
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
        scene.view_settings.exposure = 0.15
        scene.view_settings.gamma = 1
        _setup_compositor(scene, bpy)
        scene.render.image_settings.color_mode = "RGB"
        scene.render.use_file_extension = True
        if hasattr(scene, "eevee"):
            scene.eevee.taa_render_samples = max(1, min(samples, 32))
        scene.frame_start = 1
        duration = max(0.5, float(shot["end"]) - float(shot["start"]))
        frames = max(2, round(duration * fps))
        scene.frame_end = frames
        _build_environment(bpy, mats, shot.get("environment", "town"), index)
        position = tuple(shot.get("position", (0.0, 0.0, 0.0)))
        avatar = _build_avatar(bpy, mats, scene, fps, position=position)
        _animate_avatar(avatar, shot.get("action", "walk"), 1, frames, fps, position=position)
        _camera(bpy, scene, shot.get("camera", "medium"), 1, frames)
        # Camera aims at the avatar; animation remains readable in a vertical crop.
        sun_data = bpy.data.lights.new(name="golden_hour_sun", type="SUN")
        sun_data.energy = 2.2
        sun_data.angle = math.radians(12)
        sun_obj = bpy.data.objects.new("golden_hour_sun", sun_data)
        scene.collection.objects.link(sun_obj)
        sun_obj.location = (-4.0, -5.0, 8.0)
        sun_obj.rotation_euler = (math.radians(28), 0, math.radians(-32))
        fill_data = bpy.data.lights.new(name="sky_fill", type="AREA")
        fill_data.energy = 360
        fill_data.shape = "DISK"
        fill_data.size = 8
        fill_obj = bpy.data.objects.new("sky_fill", fill_data)
        scene.collection.objects.link(fill_obj)
        fill_obj.location = (3.5, -4.5, 6.5)
        fill_obj.rotation_euler = (math.radians(22), 0, math.radians(35))
        if hasattr(scene, "eevee") and hasattr(scene.eevee, "use_gtao"):
            scene.eevee.use_gtao = True
            scene.eevee.gtao_distance = 3
            scene.eevee.gtao_factor = 1.25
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
