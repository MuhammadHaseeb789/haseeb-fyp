"""Second read-only report on the plant model: how growth states, visibility
and materials are organised. Run it through Blender:

    blender --background <file.blend> --python scripts\\inspect_blend_detail.py

It prints a summary between two marker lines and never saves the file.
"""

import re
from collections import Counter, defaultdict

import bpy
from mathutils import Vector

STATE_PATTERN = re.compile(r"State_(\d+)")


def safe(label, function):
    try:
        function()
    except Exception as error:      # noqa: BLE001 - report and continue
        print(f"[{label}] could not be read: {type(error).__name__}: {error}")


def shorten(items, limit=25):
    items = list(items)
    for item in items[:limit]:
        print(item)
    if len(items) > limit:
        print(f"  ... and {len(items) - limit} more")


def custom_properties(block):
    result = {}
    for key in block.keys():
        if key in {"_RNA_UI", "cycles"}:
            continue
        value = block[key]
        try:
            value = list(value)
        except TypeError:
            pass
        text = repr(value)
        result[key] = text if len(text) <= 60 else text[:57] + "..."
    return result


def state_collections():
    found = []
    for collection in bpy.data.collections:
        match = STATE_PATTERN.search(collection.name)
        if match:
            found.append((int(match.group(1)), collection))
    return sorted(found, key=lambda item: item[0])


def world_matrix(obj):
    """World transform from stored values, valid for hidden objects too."""
    if obj.parent:
        return world_matrix(obj.parent) @ obj.matrix_parent_inverse @ obj.matrix_basis
    return obj.matrix_basis


def world_box(objects):
    low = Vector((float("inf"),) * 3)
    high = Vector((float("-inf"),) * 3)
    for obj in objects:
        for corner in obj.bound_box:
            point = world_matrix(obj) @ Vector(corner)
            low = Vector(map(min, low, point))
            high = Vector(map(max, high, point))
    return low, high


def action_curves(action):
    curves = []
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                curves.extend(bag.fcurves)
    if not curves and hasattr(action, "fcurves"):
        curves = list(action.fcurves)
    return curves


def section_texts():
    if not bpy.data.texts:
        print("  no text blocks stored in the file")
    for text in bpy.data.texts:
        print(f"  text '{text.name}': {len(text.lines)} lines")
        for line in text.lines[:4]:
            print(f"      {line.body[:100]}")


def section_properties():
    scene = bpy.context.scene
    print(f"  scene: {custom_properties(scene)}")
    for obj in bpy.data.objects:
        properties = custom_properties(obj)
        if properties and obj.type != "MESH":
            print(f"  {obj.type} {obj.name}: {properties}")
    with_properties = [o for o in bpy.data.objects
                       if o.type == "MESH" and custom_properties(o)]
    print(f"  meshes with custom properties: {len(with_properties)}")
    for obj in with_properties[:3]:
        print(f"    {obj.name}: {custom_properties(obj)}")
    for _, collection in state_collections()[:2]:
        print(f"  collection {collection.name}: {custom_properties(collection)}")


def section_animation():
    for action in bpy.data.actions:
        curves = action_curves(action)
        print(f"  action {action.name}: {len(curves)} animated channels")
        for curve in curves[:20]:
            points = curve.keyframe_points
            first, last = points[0].co, points[-1].co
            print(f"    {curve.data_path}[{curve.array_index}]: {len(points)} keys, "
                  f"frame {first[0]:g} value {first[1]:g} -> "
                  f"frame {last[0]:g} value {last[1]:g}")
    drivers = []
    groups = (bpy.data.objects, bpy.data.materials, bpy.data.scenes,
              bpy.data.meshes, bpy.data.collections, bpy.data.worlds)
    for group in groups:
        for block in group:
            holders = [block]
            if getattr(block, "node_tree", None):
                holders.append(block.node_tree)
            for holder in holders:
                data = getattr(holder, "animation_data", None)
                for curve in (data.drivers if data else []):
                    drivers.append((block, curve))
    print(f"  drivers: {len(drivers)}")
    print(f"  driven properties: {dict(Counter(c.data_path for _, c in drivers))}")
    for block, curve in drivers[:4]:
        driver = curve.driver
        variables = [(v.name, v.targets[0].id.name if v.targets[0].id else None,
                      v.targets[0].data_path) for v in driver.variables]
        print(f"    {block.name}.{curve.data_path}: type {driver.type}, "
              f"expression '{driver.expression}', variables {variables}")


def section_layers():
    def walk(layer, depth):
        collection = layer.collection
        flags = []
        if layer.exclude:
            flags.append("excluded")
        if layer.hide_viewport or collection.hide_viewport:
            flags.append("hidden in viewport")
        if collection.hide_render:
            flags.append("hidden in render")
        yield f"  {'  ' * depth}{collection.name}: {', '.join(flags) or 'visible'}"
        for child in layer.children:
            yield from walk(child, depth + 1)
    shorten(walk(bpy.context.view_layer.layer_collection, 0), limit=30)


def section_states():
    scene = bpy.context.scene
    states = state_collections()
    print("  state: objects, vertices, height (top z), width x depth, hidden flags")
    for number, collection in states:
        meshes = [o for o in collection.objects if o.type == "MESH"]
        low, high = world_box(meshes) if meshes else (Vector(), Vector())
        vertices = sum(len(o.data.vertices) for o in meshes)
        hidden_view = sum(1 for o in meshes if o.hide_viewport)
        hidden_render = sum(1 for o in meshes if o.hide_render)
        print(f"  {number:02d}: {len(meshes)} objects, {vertices:,} verts, "
              f"top z={high.z:.3f}, {high.x - low.x:.2f} x {high.y - low.y:.2f}, "
              f"hide_viewport {hidden_view}, hide_render {hidden_render}")
    print("  which states are render-visible at sample frames:")
    start, end = scene.frame_start, scene.frame_end
    for step in range(9):
        frame = round(start + (end - start) * step / 8)
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        shown = [number for number, collection in states
                 if any(not o.hide_render for o in collection.objects)
                 and not collection.hide_render]
        scales = {round(o.scale.z, 3) for number, c in states if number in shown
                  for o in list(c.objects)[:1]}
        print(f"    frame {frame}: states {shown}, sample scale {sorted(scales)}")
    scene.frame_set(start)


def section_layout():
    states = state_collections()
    first = [o for o in states[0][1].objects if o.type == "MESH"] if states else []
    print(f"  plant positions in state {states[0][0]:02d} (x, y, z):")
    shorten((f"    {o.name}: ({o.location.x:.3f}, {o.location.y:.3f}, "
             f"{o.location.z:.3f})" for o in sorted(first, key=lambda o: o.name)), 6)
    print("  the same plant slot across states (name, location, height):")
    for number, collection in states[::3]:
        meshes = sorted((o for o in collection.objects if o.type == "MESH"),
                        key=lambda o: o.name)
        if meshes:
            o = meshes[0]
            print(f"    {o.name}: ({o.location.x:.3f}, {o.location.y:.3f}, "
                  f"{o.location.z:.3f}), height {o.dimensions.z:.3f}")
    state_objects = {o.name for _, c in states for o in c.objects}
    print("  meshes outside the state collections:")
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj.name not in state_objects:
            homes = [c.name for c in obj.users_collection]
            size = obj.dimensions
            print(f"    {obj.name} in {homes}: size ({size.x:.3f}, {size.y:.3f}, "
                  f"{size.z:.3f}), verts {len(obj.data.vertices)}, "
                  f"materials {[s.material.name if s.material else None for s in obj.material_slots]}")


def section_materials():
    names = [m.name for m in bpy.data.materials]
    kinds = Counter(n.split("_")[1] if n.count("_") else n for n in names)
    endings = Counter(n.rsplit("_", 1)[-1] for n in names)
    print(f"  material kinds (second word of name): {dict(kinds)}")
    print(f"  material endings (last word of name): {dict(endings.most_common(12))}")
    print(f"  unused materials (0 users): {sum(1 for m in bpy.data.materials if m.users == 0)}")
    print(f"  example names: {names[:1] + names[len(names) // 2:len(names) // 2 + 1] + names[-1:]}")
    states = state_collections()
    if states:
        middle = sorted((o for o in states[len(states) // 2][1].objects
                         if o.type == "MESH"), key=lambda o: o.name)[0]
        faces = Counter(p.material_index for p in middle.data.polygons)
        print(f"  slots on {middle.name}:")
        for index, slot in enumerate(middle.material_slots):
            print(f"    {index}: {slot.material.name if slot.material else None} "
                  f"({faces.get(index, 0)} faces)")
    seen = set()
    for material in bpy.data.materials:
        kind = material.name.split("_")[1] if material.name.count("_") else material.name
        if kind in seen or not material.node_tree:
            continue
        seen.add(kind)
        print(f"  node detail for '{material.name}':")
        for node in material.node_tree.nodes:
            if node.bl_idname == "ShaderNodeBsdfPrincipled":
                for name in ("Base Color", "Roughness", "Alpha", "Normal"):
                    socket = node.inputs.get(name)
                    if socket is None:
                        continue
                    if socket.is_linked:
                        source = socket.links[0].from_node
                        print(f"    {name}: from {source.bl_idname.replace('ShaderNode', '')}")
                    else:
                        value = socket.default_value
                        try:
                            value = [round(v, 3) for v in value]
                        except TypeError:
                            value = round(value, 3)
                        print(f"    {name}: fixed {value}")
            elif node.bl_idname == "ShaderNodeValToRGB":
                stops = [(round(e.position, 2), [round(c, 3) for c in e.color[:3]])
                         for e in node.color_ramp.elements]
                print(f"    colour ramp stops: {stops}")
            elif node.bl_idname == "ShaderNodeTexNoise":
                print(f"    noise scale: {node.inputs['Scale'].default_value:g}")
        if len(seen) >= 8:
            break


print("=== DETAIL REPORT START ===")
for title, function in (
        ("TEXT BLOCKS", section_texts),
        ("CUSTOM PROPERTIES", section_properties),
        ("ANIMATION AND DRIVERS", section_animation),
        ("COLLECTION VISIBILITY", section_layers),
        ("GROWTH STATES", section_states),
        ("LAYOUT", section_layout),
        ("MATERIALS", section_materials)):
    print(f"--- {title} ---")
    safe(title, function)
print("=== DETAIL REPORT END ===")
