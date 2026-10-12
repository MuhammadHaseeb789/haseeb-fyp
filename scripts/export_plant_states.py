"""Build the plant bed with the project's generator and export it as GLB files.

Run it through Blender (it does not open or touch buckwheat_model.blend):

    blender --background --factory-startup --python scripts\\export_plant_states.py -- --scenario OPTIMAL
    blender --background --factory-startup --python scripts\\export_plant_states.py -- --job <job.json>

--scenario exports one of the generator's presets as 16 states over the
whole life of the bed. --job exports a custom scenario for chosen days; the
desktop application writes the job file and starts Blender itself.

What it does:
  1. Starts from an empty Blender scene.
  2. Runs assets\\buckwheat_generator.py in memory with the chosen conditions.
  3. Replaces the procedural materials, which GLB cannot store, with one
     flat colour each (taken from the material's own colour ramp).
  4. Writes one GLB per state, one for the soil, and a manifest.json
     describing every state, into assets\\exported\\<folder>\\.

The generator's growth and health figures are rule-based assumptions written
into that script. The manifest records them as such; they are not
measurements and not machine-learning predictions.
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path

import bpy

PROJECT_ROOT = Path(__file__).resolve().parents[1]
GENERATOR = PROJECT_ROOT / "assets" / "buckwheat_generator.py"
DEFAULT_OUT = PROJECT_ROOT / "assets" / "exported"
STATE_PATTERN = re.compile(r"State_(\d+)$")


def parse_arguments():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Export plant growth states to GLB")
    parser.add_argument("--scenario", default="OPTIMAL")
    parser.add_argument("--onset-day", type=int, default=None,
                        help="simulated day on which the scenario's stress starts")
    parser.add_argument("--job", type=Path, default=None,
                        help="JSON file describing a custom scenario and the days to export")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    return parser.parse_args(argv)


def replace_setting(text, name, value):
    text, count = re.subn(rf"^{name}\s*=\s*[^#\n]+", f"{name} = {value}",
                          text, count=1, flags=re.M)
    if count != 1:
        raise SystemExit(f"Setting {name} was not found in the generator")
    return text


def load_generator(settings, run_main):
    """Execute the generator in memory with some settings replaced.

    With run_main the generator bakes its own 16 states. Without it, only its
    functions are defined and the caller builds the states it wants."""
    source = GENERATOR.read_text(encoding="utf-8")
    for name, value in settings.items():
        source = replace_setting(source, name, value)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    namespace = {"__name__": "__main__" if run_main else "buckwheat_generator"}
    exec(compile(source, str(GENERATOR), "exec"), namespace)
    return namespace


def known_scenarios():
    source = GENERATOR.read_text(encoding="utf-8")
    presets = re.search(r"^SCENARIO_PRESETS\s*=\s*\{(.*?)^\}", source, re.M | re.S)
    return re.findall(r'"([A-Z_]+)"\s*:', presets.group(1)) if presets else []


def flat_colour(material):
    """One representative colour for a procedural material, or None."""
    tree = material.node_tree
    if tree is None:
        return None
    shader = next((n for n in tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)
    if shader is None:
        return None
    socket = shader.inputs["Base Color"]
    if not socket.is_linked:
        return None
    # The generator stores each material's intended plain colour in
    # diffuse_color. Leaves are the exception: it stores only the darkest
    # blade tone there, so the two blade tones of the ramp are averaged.
    ramps = [n for n in tree.nodes if n.bl_idname == "ShaderNodeValToRGB"]
    if "leaf" in material.name.lower() and ramps:
        stops = [tuple(e.color) for e in ramps[0].color_ramp.elements][:2]
        return tuple(sum(c[i] for c in stops) / len(stops) for i in range(4))
    return tuple(material.diffuse_color)


def flatten_materials():
    """Make every material exportable. Returns {name: [r, g, b]} (linear RGB)."""
    colours = {}
    for material in bpy.data.materials:
        tree = material.node_tree
        if tree is None:
            continue
        shader = next((n for n in tree.nodes
                       if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)
        if shader is None:
            continue
        colour = flat_colour(material)
        for input_name in ("Base Color", "Normal", "Roughness"):
            socket = shader.inputs[input_name]
            for link in list(socket.links):
                tree.links.remove(link)
        if colour is not None:
            shader.inputs["Base Color"].default_value = (*colour[:3], 1.0)
        value = shader.inputs["Base Color"].default_value
        colours[material.name] = [round(value[i], 4) for i in range(3)]
    return colours


def export_visible(path):
    bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", check_existing=False,
        use_visible=True, export_apply=True, export_yup=True,
        export_texcoords=False, export_normals=True, export_tangents=False,
        export_materials="EXPORT", export_vertex_color="NONE",
        export_animations=False, export_skins=False, export_morph=False,
        export_cameras=False, export_lights=False, export_extras=False)


def preset_states(namespace):
    """(collection, simulated day) for the states the generator baked itself."""
    found = []
    for collection in bpy.data.collections:
        match = STATE_PATTERN.search(collection.name)
        if match:
            found.append((int(match.group(1)), collection))
    frames = namespace["_state_frames"]()
    return [(collection, namespace["day_for_frame"](frame))
            for (_, collection), frame in zip(sorted(found, key=lambda item: item[0]), frames)]


def custom_states(namespace, days):
    """Build one bed per requested day, the way the generator's animation mode does."""
    namespace["cleanup_previous"]()
    root = namespace["_new_collection"](namespace["COLLECTION_NAME"])
    namespace["build_environment"](root)
    states = []
    for index, day in enumerate(days):
        growth, quality = namespace["get_growth_and_quality_for_day"](day)
        collection = namespace["_new_collection"](
            f"{namespace['COLLECTION_NAME']}_State_{index:02d}", parent=root)
        namespace["build_bed"](collection, growth, quality, label=f"_S{index:02d}",
                               health_day=day)
        states.append((collection, float(day)))
    return states


def export_library(namespace, states, out_dir, manifest_extra):
    out_dir.mkdir(parents=True, exist_ok=True)
    colours = flatten_materials()
    if not states:
        raise SystemExit("The generator produced no growth states")

    # Everything that is not a plant or the soil is hidden for the export.
    plants = {o.name for collection, _ in states for o in collection.objects}
    soil = [o for o in bpy.data.objects if o.type == "MESH" and o.name not in plants]
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            obj.hide_viewport = True

    state_records = []
    for number, (collection, day) in enumerate(states):
        for other, _ in states:
            other.hide_viewport = other is not collection
            other.hide_render = other is not collection
        for obj in soil:
            obj.hide_viewport = True
        bpy.context.view_layer.update()
        path = out_dir / f"state_{number:02d}.glb"
        export_visible(path)

        growth, quality = namespace["get_growth_and_quality_for_day"](day)
        environment = namespace["environment_for_day"](day, namespace["_get_cached_timeline"]())
        meshes = [o for o in collection.objects if o.type == "MESH"]
        health = []
        for index in range(namespace["PLANT_COUNT"]):
            seed = namespace["resolve_plant_params"](index)["seed"]
            sample = namespace["get_plant_health_sample"](seed, day)
            if sample:
                health.append(sample)
        record = {
            "index": number,
            "file": path.name,
            "file_bytes": path.stat().st_size,
            "simulated_day": round(day, 2),
            "growth_factor": round(growth, 4),
            "quality_factor": round(quality, 4),
            "stage": namespace["get_stage_name"](growth),
            "plants": len(meshes),
            "vertices": sum(len(o.data.vertices) for o in meshes),
            "tallest_plant_m": round(max((o.dimensions.z for o in meshes), default=0.0), 4),
            "environment": {k: round(v, 2) for k, v in environment.items()
                            if isinstance(v, (int, float))},
        }
        if health:
            values = [s["health"] for s in health]
            record["health_mean"] = round(sum(values) / len(values), 3)
            record["health_min"] = round(min(values), 3)
            record["health_state"] = namespace["health_state_name"](record["health_mean"])
            record["dead_plants"] = sum(1 for s in health if s["dead"])
            dominant = [s["dominant"] for s in health]
            record["dominant_stress"] = max(set(dominant), key=dominant.count)
        state_records.append(record)
        print(f"  state {number:02d}: day {record['simulated_day']:5.1f}, "
              f"{record['stage']}, {record['vertices']:,} vertices, "
              f"{record['file_bytes'] / 1_048_576:.1f} MB")

    for collection, _ in states:
        collection.hide_viewport = True
        collection.hide_render = True
    for obj in soil:
        obj.hide_viewport = False
    bpy.context.view_layer.update()
    soil_path = out_dir / "soil.glb"
    export_visible(soil_path)

    manifest = {
        "kind": "plant_state_library",
        **manifest_extra,
        "provenance": {
            "source": "rule-based generator (assets/buckwheat_generator.py)",
            "data_class": "hypothetical simulation",
            "note": ("Growth and health values come from assumed response "
                     "curves in the generator. They are not measurements "
                     "and not machine-learning predictions."),
            "blender": bpy.app.version_string,
            "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        },
        "generator_settings": {
            "days_to_maturity": namespace["DAYS_TO_MATURITY"],
            "plant_count": namespace["PLANT_COUNT"],
            "seed": namespace["SEED"],
            "stage_names": namespace["STAGE_NAMES"],
            "stage_thresholds": namespace["STAGE_THRESHOLDS"],
            "baseline_environment": namespace["_BASELINE_ENV_DEFAULTS"],
        },
        "colour_note": "flat colours in linear RGB, approximating procedural materials",
        "material_colours": colours,
        "soil_file": soil_path.name,
        "states": state_records,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    total = sum(r["file_bytes"] for r in state_records) + soil_path.stat().st_size
    return len(state_records), total, len(colours)


def main():
    arguments = parse_arguments()
    started = time.time()
    if arguments.job is not None:
        job = json.loads(arguments.job.read_text(encoding="utf-8"))
        scenario = "CUSTOM"
        namespace = load_generator({
            "ENVIRONMENT_TIMELINE": repr(job["events"]), "MODE": '"ANIMATION"',
            "DEBUG_HEALTH": "False"}, run_main=False)
        states = custom_states(namespace, job["days"])
        out_dir = arguments.out / job["folder"]
        extra = {"scenario": scenario, "title": job.get("title", "Custom scenario"),
                 "description": job.get("description", ""), "timeline": job["events"],
                 "stress_onset_day": None, "scenario_changes": {}}
    else:
        scenario = arguments.scenario.upper()
        known = known_scenarios()
        if known and scenario not in known:
            raise SystemExit(f"Unknown scenario '{scenario}'. Choose one of: {known}")
        settings = {"SCENARIO": f'"{scenario}"', "SCENARIO_ENABLED": "True",
                    "MODE": '"ANIMATION"', "DEBUG_HEALTH": "False"}
        if arguments.onset_day is not None:
            settings["STRESS_ONSET_DAY"] = str(arguments.onset_day)
        namespace = load_generator(settings, run_main=True)
        states = preset_states(namespace)
        out_dir = arguments.out / scenario.lower()
        extra = {"scenario": scenario,
                 "stress_onset_day": namespace["STRESS_ONSET_DAY"] if scenario != "OPTIMAL" else None,
                 "scenario_changes": namespace["SCENARIO_PRESETS"].get(scenario, {})}

    count, total, materials = export_library(namespace, states, out_dir, extra)
    print("=== EXPORT REPORT ===")
    print(f"scenario      : {scenario}")
    print(f"output folder : {out_dir}")
    print(f"files         : {count} states + soil.glb + manifest.json")
    print(f"total size    : {total / 1_048_576:.1f} MB")
    print(f"materials     : {materials}")
    print(f"time          : {time.time() - started:.1f} s")
    print("=== EXPORT REPORT END ===")


main()
