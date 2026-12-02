"""Read-only report on a .blend file. Run it through Blender, not Python:

    blender --background <file.blend> --python scripts\\inspect_blend.py

It prints a summary between two marker lines and never saves the file.
"""

import os
from collections import Counter

import bpy
from mathutils import Vector

LIMIT = 40          # maximum lines printed per list


def safe(label, function):
    """Run one section; a failure in it must not hide the other sections."""
    try:
        function()
    except Exception as error:      # noqa: BLE001 - report and continue
        print(f"[{label}] could not be read: {type(error).__name__}: {error}")


def shorten(items, limit=LIMIT):
    items = list(items)
    for item in items[:limit]:
        print(item)
    if len(items) > limit:
        print(f"  ... and {len(items) - limit} more")


def section_file():
    path = bpy.data.filepath
    print(f"file              : {path}")
    print(f"file size         : {os.path.getsize(path):,} bytes")
    print(f"saved by Blender  : {'.'.join(str(n) for n in bpy.data.version)}")
    print(f"opened in Blender : {bpy.app.version_string}")
    print(f"unsaved changes   : {bpy.data.is_dirty}")
    print(f"linked libraries  : {[lib.filepath for lib in bpy.data.libraries]}")


def section_scenes():
    for scene in bpy.data.scenes:
        units = scene.unit_settings
        print(f"scene '{scene.name}': objects {len(scene.objects)}, "
              f"frames {scene.frame_start}-{scene.frame_end} at {scene.render.fps} fps, "
              f"engine {scene.render.engine}, units {units.system} "
              f"scale {units.scale_length:g}")
    print("collections:")
    shorten(f"  {c.name}: {len(c.objects)} objects" for c in bpy.data.collections)


def section_counts():
    print(f"object types      : {dict(Counter(o.type for o in bpy.data.objects))}")
    print(f"meshes {len(bpy.data.meshes)}, materials {len(bpy.data.materials)}, "
          f"images {len(bpy.data.images)}, armatures {len(bpy.data.armatures)}, "
          f"actions {len(bpy.data.actions)}, shape-key sets {len(bpy.data.shape_keys)}, "
          f"node groups {len(bpy.data.node_groups)}, "
          f"particle settings {len(bpy.data.particles)}")


def section_objects():
    lines = []
    for obj in sorted(bpy.data.objects, key=lambda o: (o.type, o.name)):
        parts = [f"  {obj.type:<9} {obj.name}"]
        if obj.parent:
            parts.append(f"parent={obj.parent.name}")
        size = obj.dimensions
        parts.append(f"size=({size.x:.3f}, {size.y:.3f}, {size.z:.3f})")
        if obj.type == "MESH":
            mesh = obj.data
            parts.append(f"verts={len(mesh.vertices)} faces={len(mesh.polygons)}")
            parts.append(f"materials={len(obj.material_slots)}")
            parts.append(f"uv_maps={len(mesh.uv_layers)}")
            if mesh.shape_keys:
                parts.append(f"shape_keys={len(mesh.shape_keys.key_blocks)}")
        if obj.modifiers:
            parts.append("modifiers=" + ",".join(m.type for m in obj.modifiers))
        if obj.particle_systems:
            parts.append(f"particle_systems={len(obj.particle_systems)}")
        if obj.animation_data and obj.animation_data.action:
            parts.append(f"action={obj.animation_data.action.name}")
        if obj.instance_type != "NONE":
            parts.append(f"instancing={obj.instance_type}")
        if obj.hide_render or obj.hide_viewport:
            parts.append("hidden")
        lines.append("  ".join(parts))
    shorten(lines)


def section_export_size():
    """Geometry as it would be exported: modifiers applied, world space."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    vertices = triangles = 0
    low = Vector((float("inf"),) * 3)
    high = Vector((float("-inf"),) * 3)
    for instance in depsgraph.object_instances:
        obj = instance.object
        if obj.type != "MESH" or obj.data is None:
            continue
        mesh = obj.data
        vertices += len(mesh.vertices)
        triangles += sum(len(p.vertices) - 2 for p in mesh.polygons)
        for corner in obj.bound_box:
            point = instance.matrix_world @ Vector(corner)
            low = Vector(map(min, low, point))
            high = Vector(map(max, high, point))
    print(f"with modifiers applied: {vertices:,} vertices, {triangles:,} triangles")
    if vertices:
        size = high - low
        print(f"overall size (x, y, z): ({size.x:.3f}, {size.y:.3f}, {size.z:.3f}) "
              f"scene units, lowest point z={low.z:.3f}")


def section_materials():
    lines = []
    for material in bpy.data.materials:
        nodes = material.node_tree.nodes if material.node_tree else []
        kinds = Counter(node.bl_idname.replace("ShaderNode", "") for node in nodes)
        kinds.pop("OutputMaterial", None)
        lines.append(f"  {material.name} (users {material.users}): {dict(kinds)}")
    shorten(lines)


def section_images():
    lines = []
    for image in bpy.data.images:
        if image.source in {"VIEWER", "GENERATED"} and not image.filepath:
            continue
        path = bpy.path.abspath(image.filepath) if image.filepath else ""
        where = "packed in file" if image.packed_file else (
            "on disk" if path and os.path.exists(path) else "MISSING on disk")
        lines.append(f"  {image.name}: {image.size[0]}x{image.size[1]}, {where}, "
                     f"path={image.filepath or '-'}")
    shorten(lines)


def section_animation():
    for armature in bpy.data.armatures:
        print(f"  armature {armature.name}: {len(armature.bones)} bones")
    for action in bpy.data.actions:
        start, end = action.frame_range
        print(f"  action {action.name}: frames {start:g}-{end:g}, users {action.users}")
    for key in bpy.data.shape_keys:
        names = [block.name for block in key.key_blocks]
        print(f"  shape keys on {key.user.name}: {names[:12]}"
              + (f" ... {len(names)} total" if len(names) > 12 else ""))
    for group in bpy.data.node_groups:
        print(f"  node group {group.name}: {group.bl_idname}, {len(group.nodes)} nodes")
    if not (bpy.data.armatures or bpy.data.actions or bpy.data.shape_keys
            or bpy.data.node_groups):
        print("  none")


print("=== MODEL REPORT START ===")
for title, function in (
        ("FILE", section_file),
        ("SCENES", section_scenes),
        ("COUNTS", section_counts),
        ("OBJECTS", section_objects),
        ("EXPORT SIZE", section_export_size),
        ("MATERIALS", section_materials),
        ("IMAGES", section_images),
        ("ANIMATION AND RIGGING", section_animation)):
    print(f"--- {title} ---")
    safe(title, function)
print("=== MODEL REPORT END ===")
