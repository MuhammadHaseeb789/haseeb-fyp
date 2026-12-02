"""Export the Blender greenhouse + growing plant bed for the 3D web walk-through.

Run with Blender (no window needed):

  blender -b -P tools/export_web_assets.py -- <path to buckwheat_greenhouse_digital_twin_ALL_IN_ONE.py> <output folder> [SCENARIO ...]

Example (from the web_twin3d folder):

  "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" -b -P tools/export_web_assets.py -- ^
      ../buckwheat_greenhouse_digital_twin_ALL_IN_ONE.py assets OPTIMAL COMBINED_STRESS

It writes:
  greenhouse.glb               the greenhouse, devices and sensors (no plants)
  plants_<SCENARIO>.glb        the baked growth states (PlantState_00 ... _15)
  growth_<SCENARIO>.json       day / stage / growth / health for every state
  scene_meta.json              basin, door, sensor anchor points for the web page

The web page only needs these files; Blender is not needed to use it.
"""
import json
import math
import os
import sys
import time

import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
SCRIPT = os.path.abspath(argv[0])
OUT = os.path.abspath(argv[1])
SCENARIOS = argv[2:] or ["OPTIMAL"]
os.makedirs(OUT, exist_ok=True)


def lin(c):
    return [float(c[0]), float(c[1]), float(c[2])]


def load_namespace():
    """Load the all-in-one script WITHOUT running main(), so the plant
    generator's material functions can be wrapped first."""
    ns = {"__name__": "web_export", "__file__": SCRIPT}
    with open(SCRIPT, encoding="utf-8") as f:
        exec(compile(f.read(), SCRIPT, "exec"), ns)     # functions share THIS dict as globals
    original_leaf = ns["make_leaf_material"]
    original_flower = ns["make_flower_material"]

    def leaf(color_dark=None, color_light=None, vein_color=None, name="PlantLeaf", **kw):
        mat = original_leaf(color_dark, color_light, vein_color, name=name, **kw)
        d = color_dark or ns["LEAF_COLOR_DARK"]
        l = color_light or ns["LEAF_COLOR_LIGHT"]
        mat["web_color"] = [0.62 * d[i] + 0.38 * l[i] for i in range(3)]
        return mat

    def flower(color=None, name="PlantFlower"):
        mat = original_flower(color, name=name)
        mat["web_color"] = lin(color or ns["FLOWER_COLOR"])
        return mat

    ns["make_leaf_material"] = leaf
    ns["make_flower_material"] = flower
    return ns


def flatten_materials():
    """glTF keeps only plain colours, so procedural base colours are replaced
    by one representative colour (the web page re-adds textures by name)."""
    for mat in bpy.data.materials:
        if not mat.use_nodes or mat.node_tree is None:
            continue
        bsdf = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if bsdf is None:
            continue
        base = bsdf.inputs["Base Color"]
        if base.is_linked:
            col = mat.get("web_color")
            col = list(col) if col is not None else list(mat.diffuse_color)[:3]
            for link in list(base.links):
                mat.node_tree.links.remove(link)
            base.default_value = (col[0], col[1], col[2], 1.0)
        for name in ("Normal",):
            sock = bsdf.inputs.get(name)
            if sock is not None:
                for link in list(sock.links):
                    mat.node_tree.links.remove(link)


def curves_to_meshes():
    """Cables (bevelled curves) and text labels become ordinary meshes."""
    dg = bpy.context.evaluated_depsgraph_get()
    for obj in [o for o in bpy.data.objects if o.type in {'CURVE', 'FONT'}]:
        ev = obj.evaluated_get(dg)
        me = bpy.data.meshes.new_from_object(ev)
        if len(me.vertices) == 0:
            bpy.data.meshes.remove(me)
            continue
        new = bpy.data.objects.new(obj.name, me)
        for coll in obj.users_collection:
            coll.objects.link(new)
        new.parent = obj.parent
        new.matrix_parent_inverse = obj.matrix_parent_inverse.copy()
        new.matrix_world = obj.matrix_world.copy()
        name = obj.name
        bpy.data.objects.remove(obj, do_unlink=True)
        new.name = name


def show_everything():
    for c in bpy.data.collections:
        c.hide_viewport = False
        c.hide_render = False
    for o in bpy.data.objects:
        o.hide_set(False) if bpy.context.view_layer.objects.get(o.name) else None
        o.hide_viewport = False
        o.hide_render = False


def select_only(objs):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in objs:
        if bpy.context.view_layer.objects.get(o.name):
            o.select_set(True)


def export(path, objs, draco=False):
    select_only(objs)
    kwargs = dict(filepath=path, export_format='GLB', use_selection=True, export_yup=True,
                  export_apply=True, export_animations=False, export_cameras=False,
                  export_lights=False, export_extras=False)
    if draco:   # compressed geometry (the page ships the Draco decoder)
        kwargs.update(export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6,
                      export_draco_position_quantization=14, export_draco_normal_quantization=10,
                      export_draco_texcoord_quantization=12)
    try:
        bpy.ops.export_scene.gltf(**kwargs)
    except Exception as exc:
        if not draco:
            raise
        print(f"  (Draco compression not available here: {exc}; writing uncompressed)")
        export(path, objs, draco=False)
        return
    print(f"  wrote {os.path.basename(path)}  {os.path.getsize(path) / 1e6:.1f} MB")


def plant_objects(ns):
    """Only the baked plants (not the generator's own soil square or lights)."""
    out = []
    for name in ns["_STATE_COLLECTION_NAMES"]:
        out += list(bpy.data.collections[name].all_objects)
    return out


def strip_drivers_and_keys():
    for o in bpy.data.objects:
        if o.animation_data:
            o.animation_data_clear()


def state_metadata(ns):
    out = []
    frames = list(ns["_STATE_FRAMES"])
    count = ns["PLANT_COUNT"]
    for i, frame in enumerate(frames):
        day = float(ns["day_for_frame"](frame))
        gf, quality = ns["get_growth_and_quality_for_day"](day)
        healths = []
        if ns.get("HEALTH_ENABLED", False):
            for k in range(count):
                seed = ns["resolve_plant_params"](k)["seed"]
                healths.append(ns["get_plant_health_sample"](seed, day)["health"])
        h = sum(healths) / len(healths) if healths else None
        out.append(dict(index=i, frame=int(frame), day=round(day, 2), growth=round(float(gf), 4),
                        quality=round(float(quality), 4), stage=ns["get_stage_name"](gf),
                        environment=ns["_environment_label_for_day"](day),
                        health=None if h is None else round(h, 3),
                        health_state=None if h is None else ns["health_state_name"](h)))
    return out


def group_states(ns):
    """One empty per growth state so the web page can switch them."""
    anchor = bpy.data.objects.get("GH_PlantAnchor")
    coll = bpy.data.collections.get("GeneratedPlant")
    groups = []
    for i, name in enumerate(ns["_STATE_COLLECTION_NAMES"]):
        sc = bpy.data.collections[name]
        e = bpy.data.objects.new(f"PlantState_{i:02d}", None)
        coll.objects.link(e)
        if anchor is not None:
            e.parent = anchor
        bpy.context.view_layer.update()        # e.matrix_world must be valid before re-parenting
        for o in list(sc.objects):
            mw = o.matrix_world.copy()
            o.parent = e
            o.matrix_world = mw
        groups.append(e)
    bpy.context.view_layer.update()
    return groups


def main():
    t0 = time.time()
    meta = {}
    for n, scenario in enumerate(SCENARIOS):
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        ns = load_namespace()
        ns["PLANT_MODE"] = "ANIMATION"
        ns["PLANT_SCENARIO"] = scenario
        ns["TOUR_ENABLED"] = False
        ns["FAN_SPIN"] = False
        ns["main"]()
        bpy.context.scene.frame_set(1)
        strip_drivers_and_keys()
        show_everything()
        flatten_materials()
        curves_to_meshes()
        groups = group_states(ns)
        anchor = bpy.data.objects.get("GH_PlantAnchor")
        plants = plant_objects(ns) + groups + ([anchor] if anchor else [])
        print(f"[{scenario}]")
        export(os.path.join(OUT, f"plants_{scenario}.glb"), plants, draco=True)
        with open(os.path.join(OUT, f"growth_{scenario}.json"), "w") as f:
            json.dump(dict(scenario=scenario, days_to_maturity=ns.get("DAYS_TO_MATURITY"),
                           states=state_metadata(ns)), f, indent=1)
        if n == 0:
            root = bpy.data.collections.get("GeneratedPlant")
            skip = set(plants) | (set(root.all_objects) if root else set())
            gh = [o for o in bpy.data.objects if o not in skip and o.type in {'MESH', 'EMPTY'}
                  and not o.name.startswith("BW_")]
            export(os.path.join(OUT, "greenhouse.glb"), gh)
            lay = ns["layout"]()
            def wp(name):
                o = bpy.data.objects.get("GH_" + name)
                return None if o is None else [round(v, 4) for v in o.matrix_world.translation]
            meta = dict(
                units="metres, Blender Z-up (the page converts)",
                greenhouse=dict(length=ns["GH_LENGTH"], width=ns["GH_WIDTH"], eave=ns["EAVE_HEIGHT"],
                                ridge=ns["RIDGE_HEIGHT"], base=ns["BASE_HEIGHT"]),
                door=dict(x0=ns["DOOR_X0"], width=ns["DOOR_WIDTH"], top=ns["DOOR_TOP"],
                          hinge=wp("DoorHinge"), max_angle_deg=ns["DOOR_MAX_ANGLE_DEG"]),
                basin=dict(center=list(ns["BASIN_CENTER"]), radius=ns["BASIN_OUTER_RADIUS"],
                           height=ns["BASIN_HEIGHT"], soil=ns["SOIL_LEVEL"]),
                table=dict(center=list(lay["table"]), size=[0.80, 0.42]),
                stool=dict(center=list(lay["stool"]), size=[0.36, 0.36]),
                battery=dict(center=list(lay["battery"])),
                can=dict(center=list(lay["can"])),
                solar=dict(size=list(ns["SOLAR_PANEL_SIZE"])),
                anchors={k: wp(k) for k in ("SHT45", "SoilTemp1", "SoilTemp2", "SoilMoisture1", "SoilMoisture2",
                                            "NPK_pH_EC", "PAR_Sensor", "CO2_MHZ19C", "RaspberryPi",
                                            "ESP32_ControlStack", "ChargeController", "Battery", "FanA", "FanB",
                                            "PiCamera", "Router")},
            )
            with open(os.path.join(OUT, "scene_meta.json"), "w") as f:
                json.dump(meta, f, indent=1)
    print(f"Done in {time.time() - t0:.0f}s -> {OUT}")


main()
