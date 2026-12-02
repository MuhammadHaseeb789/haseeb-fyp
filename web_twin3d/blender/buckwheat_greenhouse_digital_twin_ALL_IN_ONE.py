"""
Buckwheat greenhouse digital twin - ONE script: greenhouse + growing plants
==========================================================================

This single file contains everything:
  PART 1  settings (greenhouse + the main plant switches)        <- start here
  PART 2  your buckwheat growth + health generator (pasted in whole)
  PART 3  the greenhouse builder, cameras and main()
No second file is needed.

What this builds
----------------
A 3D copy of the real greenhouse rig from the walkthrough video
(6 ft x 6 ft footprint, 7 ft to the ridge):

  * OUTSIDE: gable-roof polycarbonate greenhouse on a white block plinth,
    aluminium corner trims, a door with hasp and padlock, the 6 ft x 2 ft
    solar panel on its red angle-iron stand (with its cable to the
    greenhouse), lawn, bushes and the building wall with the AC unit.
  * INSIDE (layout taken from the video):
      - back wall: TWO black exhaust fans high up (blades spin on the
        timeline), the PWM "Smart Battery Charger" with its LCD, buttons,
        USB ports and terminal strip, wired with orange/black cable to the
        battery (red/black clamps, yellow sticker) on concrete blocks,
        the white cable trunking and the socket box with red/black switches;
      - back-right corner: the green watering can;
      - back-left corner: the two-tier white table on square legs with a
        slotted-angle upper shelf. Lower top: Raspberry Pi in its red/white
        case, the stainless-steel sensor with flange and cable gland, the
        white dome sensor, the 2-channel relay module, the gold gas-sensor
        module and a small breakout board. Upper shelf: the ESP32 control
        stack (carrier PCB, ESP32 DevKit, terminal blocks, heatsink,
        jumper wires), a power bank and the Pi camera aimed at the bed;
      - next to the table: the wooden stool with the router and the
        extension board with plugged-in adapters;
      - middle: the round white basin with the real sensors from the product
        photos: SHT45 on a rim rod, 2 x DS18B20 and 2 x SEN0308 probes and the
        7-in-1 NPK/pH/EC probe pushed into the soil; cables up the table leg.
  * PLANTS: the buckwheat generator in PART 2 (your growth + health
    script) grows the 30-plant bed inside the basin, so plants, growth and
    health look exactly as before (same leaf, stem, flower colours).
  * A HINGED DOOR you can open from a slider, five ready cameras and an
    animated walk-through: approach -> door opens -> walk in -> look at the
    bed.

Colours were sampled from the video frames (median sRGB of each surface,
converted to Blender's linear values). Edit COLORS below to fine-tune.

How to run
----------
  1. (Nothing to put next to it - this file is self-contained.)
  2. Blender 3.6 - 5.x -> Scripting tab -> Open this file -> Run Script.
     Re-running is safe: everything from the previous run is removed first.
  3. Look around:
       * Numpad 0 shows the active camera. Cameras: GH_Cam_Outside,
         GH_Cam_Door, GH_Cam_Inside, GH_Cam_Electronics (table close-up),
         GH_Cam_Power (charger + battery), GH_Cam_BedTop, GH_Cam_Growth,
         GH_Cam_Tour.
         Select one, then View > Cameras > Set Active Object as Camera.
       * Walk freely: hover the 3D view, press Shift + ` (backtick) for
         Walk Navigation. W/A/S/D moves, the mouse looks, Q/E go down/up,
         the mouse wheel changes speed, left-click confirms, Esc cancels.
       * Open/close the door: select GH_DoorControl and drag its
         "door_open" property (Object Properties > Custom Properties),
         0 = closed, 1 = open. (The walk-through animation keys it for you.)
       * Cut-away view: hide the GH_Roof collection in the Outliner.
       * Press Space to play the walk-through (GH_Cam_Tour is active).

Playing the plant GROWTH animation
----------------------------------
  1. PLANT_MODE = "ANIMATION" is already set below. For healthy green
     plants set PLANT_SCENARIO = "OPTIMAL" (or SCENARIO in PART 2).
  2. Run this script. The generator bakes its growth states (germination
     at frame 1 ... mature at frame 250) and registers its frame handler.
     GH_Cam_Growth (a slow orbit around the basin) becomes the active
     camera and the timeline is set to the growth length.
  3. Hover the 3D view, press Numpad 0 (camera view) and then Space, or drag
     the playhead along the Timeline. Plants change stage as frames pass.
     Shift+Left jumps back to frame 1. Ctrl+F12 renders the animation.
  4. To watch the walk-through instead, make GH_Cam_Tour the active camera.
  5. After reopening a saved .blend in a NEW Blender session, run this
     script again once so the growth handler is registered again.

Performance notes
-----------------
  * Repeated parts (posts, legs, boards, bricks...) share ONE unit-cube or
    unit-cylinder mesh; only the object transform differs. A few hundred
    objects, but only a handful of mesh datablocks.
  * All grass blades are a single mesh (a few thousand triangles), not
    particles. No subdivision modifiers. All materials are procedural
    (no image files) and created once.
  * The polycarbonate's twin-wall ribs are drawn by the shader, not by
    geometry. Panels do not cast shadows, so the inside stays bright like
    the real greenhouse and Eevee does not need extra shadow passes.
  * Plant geometry is built by your generator exactly as before.
  * Typical build time is a few seconds plus the plant generator's time.

Measurements
------------
Footprint 6 ft x 6 ft (1.829 m) and ridge 7 ft (2.134 m) as measured; the
solar panel is 6 ft x 2 ft. Smaller sizes (eave, table, plinth...) are
estimates from the video - edit the DIMENSIONS block if needed; parts are
placed relative to those numbers.
"""

import bpy
import bmesh
import math
import os
import random
import time
from mathutils import Vector, Euler, Matrix

# =====================================================================
# 1. SETTINGS
# =====================================================================

# --- plants (the generator is PART 2 of this same file) ---------------
PLANT_MODE = "ANIMATION"       # "ANIMATION" = plants grow on the timeline (frames 1-250),
                               # "STATIC" = one snapshot at SIMULATION_DAY, "NONE" = empty basin
PLANT_SIMULATION_DAY = None    # None = keep SIMULATION_DAY from PART 2 (used by STATIC mode)
PLANT_SCENARIO = None          # None = keep SCENARIO from PART 2; e.g. "OPTIMAL" for healthy green
                               # plants, "DROUGHT", "COMBINED_STRESS"...
FIT_PLANTS_TO_ROUND_BASIN = True   # rearrange the 30 plants to fill the round basin
USE_PLANT_SCRIPT_SOIL = False      # False = brown soil sampled from the video; True = your script's potting-mix soil
PLANT_LAYOUT_RADIUS = 0.36     # m, outer radius of that round layout

# --- what to build ----------------------------------------------------
BUILD_SURROUNDINGS = True      # building wall, AC unit, bushes, solar panel
BUILD_GRASS_BLADES = True      # single-mesh grass tufts inside and outside
TOUR_ENABLED = True            # animated walk-through camera
TOUR_FRAMES = 360              # length of the walk-through (24 fps = 15 s)
GROWTH_CAMERA = True           # with PLANT_MODE="ANIMATION": orbit camera on the bed becomes active
FAN_SPIN = True                # fan blades turn when the timeline plays
RENDER_ENGINE = "EEVEE"        # "EEVEE" or "CYCLES"
EXPORT_GLB_PATH = r""          # e.g. r"D:\haseeb-fyp\greenhouse.glb" (best with PLANT_MODE="STATIC")
SEED = 11

# --- DIMENSIONS (metres) ---------------------------------------------
FT = 0.3048
GH_LENGTH = 6 * FT    # 1.829 m along X (front wall with the door)
GH_WIDTH = 6 * FT     # 1.829 m along Y (gable / triangle ends)
BASE_HEIGHT = 0.25    # white block plinth
EAVE_HEIGHT = 6 * FT  # 1.829 m, top of the walls
RIDGE_HEIGHT = 7 * FT # 2.134 m, top of the roof
ROOF_OVERHANG = 0.04
FRAME_SIZE = 0.035    # square brown frame members
PANEL_THICKNESS = 0.008
PANEL_OPACITY = 0.72  # 1 = opaque; the real twin-wall sheets are milky

DOOR_X0 = -0.78       # left edge of the door opening (front wall, y = -W/2)
DOOR_WIDTH = 0.70
DOOR_TOP = 1.76
DOOR_MAX_ANGLE_DEG = 100.0

BASIN_CENTER = (0.12, -0.12)  # round white basin (middle, towards the door side)
BASIN_OUTER_RADIUS = 0.53
BASIN_HEIGHT = 0.29
SOIL_LEVEL = 0.235            # soil surface height inside the basin

SOLAR_PANEL_SIZE = (6 * FT, 2 * FT)   # 1.829 m x 0.610 m
SOLAR_TILT_DEG = 25.0

# --- COLOURS (linear RGB, sampled from the video frames) --------------
COLORS = {
    "panel":        (0.56, 0.54, 0.51),   # twin-wall polycarbonate (milky grey)
    "frame_brown":  (0.067, 0.035, 0.026),
    "aluminium":    (0.62, 0.62, 0.63),
    "base_white":   (0.49, 0.47, 0.46),
    "floor_dirt":   (0.195, 0.144, 0.117),
    "grass":        (0.061, 0.075, 0.024),
    "lawn":         (0.045, 0.085, 0.020),
    "basin_white":  (0.59, 0.50, 0.47),
    "pot_soil":     (0.067, 0.045, 0.016),
    "table_white":  (0.59, 0.52, 0.50),
    "pipe_white":   (0.70, 0.68, 0.66),
    "stool_wood":   (0.075, 0.032, 0.024),
    "fan_black":    (0.020, 0.018, 0.018),
    "fan_blade":    (0.75, 0.60, 0.25),
    "battery":      (0.17, 0.18, 0.20),
    "battery_label": (0.020, 0.080, 0.35),
    "battery_top":  (0.012, 0.012, 0.014),
    "terminal_red": (0.55, 0.02, 0.02),
    "controller":   (0.78, 0.78, 0.80),
    "screen":       (0.04, 0.10, 0.20),
    "can_green":    (0.010, 0.10, 0.013),
    "wire_red":     (0.45, 0.03, 0.02),
    "wire_orange":  (0.70, 0.17, 0.02),
    "wire_black":   (0.010, 0.010, 0.010),
    "wire_white":   (0.80, 0.80, 0.80),
    "wire_blue":    (0.05, 0.20, 0.55),
    "pcb_green":    (0.02, 0.15, 0.05),
    "pi_red":       (0.45, 0.02, 0.04),
    "steel":        (0.55, 0.55, 0.56),
    "router_black": (0.015, 0.015, 0.017),
    "sensor_blue":  (0.03, 0.18, 0.60),
    "brick":        (0.30, 0.28, 0.26),
    "building":     (0.61, 0.55, 0.46),
    "window":       (0.05, 0.06, 0.07),
    "ac_white":     (0.80, 0.80, 0.78),
    "solar_cell":   (0.010, 0.035, 0.170),   # blue poly cells
    "bush":         (0.020, 0.075, 0.012),
    "bark":         (0.08, 0.05, 0.03),
    "sky_top":      (0.20, 0.42, 0.85),
    "sky_horizon":  (0.75, 0.82, 0.90),
    # electronics detail colours (from the close-up frames)
    "pi_white":     (0.80, 0.80, 0.79),
    "pcb_black":    (0.010, 0.011, 0.013),
    "pcb_blue":     (0.010, 0.040, 0.22),
    "header_black": (0.008, 0.008, 0.008),
    "gold":         (0.80, 0.56, 0.22),
    "brass":        (0.62, 0.45, 0.18),
    "terminal_green": (0.015, 0.22, 0.05),
    "relay_blue":   (0.015, 0.10, 0.60),
    "shield":       (0.72, 0.72, 0.74),
    "rubber":       (0.018, 0.018, 0.018),
    "lcd_bg":       (0.010, 0.030, 0.075),
    "lcd_digit":    (0.55, 0.80, 1.00),
    "led_red":      (1.00, 0.05, 0.02),
    "led_green":    (0.10, 1.00, 0.15),
    "label_yellow": (0.85, 0.66, 0.04),
    "ctrl_blue":    (0.015, 0.20, 0.70),
    "gas_gold":     (0.50, 0.36, 0.13),
    "clamp_red":    (0.55, 0.015, 0.015),
    "concrete":     (0.46, 0.45, 0.43),
    "dome_white":   (0.86, 0.86, 0.84),
    "pvc_white":    (0.74, 0.73, 0.70),
    "copper":       (0.72, 0.35, 0.15),
    "ribbon":       (0.80, 0.76, 0.68),
    "slotted":      (0.42, 0.42, 0.43),
    "cap_blue":     (0.03, 0.10, 0.45),
    "backsheet":    (0.80, 0.80, 0.80),
    "cell_gap":     (0.060, 0.085, 0.190),   # thin blue-grey gaps between cells
}

ROOT_NAME = "GH_Greenhouse"
PREFIX = "GH_"


# #####################################################################
# #####################################################################
#
#   PART 2 - BUCKWHEAT PLANT GENERATOR  (your growth + health script)
#
#   This is your buckwheat_growth_simulation_health.py pasted in whole,
#   so ONE file now builds the greenhouse AND grows the plants. Only two
#   names were renamed because the greenhouse part already uses them:
#       SEED -> PLANT_SEED        main() -> plant_main()
#   Everything else (SCENARIO, SIMULATION_DAY, FRAME_*, BAKE_STEPS,
#   health model, colours...) is exactly as in your script - edit the
#   plant settings right here as before. MODE / SIMULATION_DAY /
#   SCENARIO can also be overridden from PART 1 (PLANT_MODE etc.).
#
# #####################################################################
# #####################################################################

"""
Procedural buckwheat plant-bed generator with a digital-twin growth cycle
AND a digital-twin PLANT-HEALTH cycle (stress / disease / death / recovery).

=============================================================================
 v5 — HEALTH / STRESS / DISEASE EXTENSION
=============================================================================
This file is v4 (the performance rewrite) PLUS a new health layer. Every
v4 behaviour - one mesh per plant, cached organ geometry, baked growth
states, visibility-only playback, full cleanup - is preserved exactly.
Nothing about the healthy-plant look changes: run this with optimal
environmental values and you get pixel-for-pixel the same plant v4 made.

WHY A SEPARATE HEALTH LAYER INSTEAD OF TOUCHING GROWTH
-------------------------------------------------------
v4's GROWTH_FACTOR / QUALITY_FACTOR already make the plant respond to the
environment (slower growth, smaller organs in poor conditions), but the
plant can never look sick or die - it just grows to a smaller, sparser,
still-perfectly-healthy-looking version of itself. This file adds a second,
independent axis - HEALTH - representing accumulated physiological damage
over time. Growth answers "how big/mature is the plant". Health answers
"how much has this plant suffered, and does it look like it".

HOW HEALTH IS MODELLED (see section 5b)
----------------------------------------
1. Each of the 7 existing sensor inputs is turned into 0..1 "stress"
   readings for up to 9 distinct stress *categories* (drought,
   waterlogging, heat, cold, low light, high light, pH, EC, humidity),
   each using the plant's own optimal/min/max envelope from section 4.
2. Because a real greenhouse's conditions do not "start" the day the
   script is run, health is simulated day-by-day from day 0 up to the day
   being visualised (SIMULATION_DAY for STATIC mode, or an equivalent
   day worked out from the animation frame - see day_for_frame()).
   Every day the instantaneous stress is smoothed into a CURRENT_STRESS
   value (this smoothing IS the "memory": a one-day dip does not matter,
   sustained stress does), which then nudges a recoverable HEALTH value
   and, once severe, an irreversible DAMAGE value. This directly answers
   requirement of duration-dependent, continuous (not if/else) health.
3. An optional ENVIRONMENT_TIMELINE lets you script the environment
   changing over the course of the simulated days (e.g. bad for 20 days,
   then fixed) without touching the main sensor variables, which is what
   makes a "gradual recovery, permanent partial damage" test possible.
4. A small, separate, fully optional DISEASE model (leaf-spot-like /
   powdery-mildew-like) can be layered on top. This is explicitly a
   *simulated visualisation state*, not a diagnosis - see section 5b.
5. CO2 is wired in as a inert, disabled-by-default input (section 4) so a
   future CO2 sensor slots in without changing any other code.

HOW HEALTH REACHES THE 3D MODEL (see sections 7 and 11)
--------------------------------------------------------
Health/damage/dominant-stress-type/disease are all properties of ONE PLANT
AT ONE BAKED STATE - not of an individual leaf. Baking them per-vertex into
extra UV layers (the way per-organ local coordinates already are, see
OrganXY/OrganZR) would only be useful if two leaves on the same plant, at
the same state, needed different colours from a single shared material -
they don't here. So:
  * COLOUR is handled by building a plant-and-state-specific variant of the
    existing leaf/stem/petiole/flower materials (get_plant_materials() is
    already cached per plant index for colour overrides in v4 - this file
    just extends that cache key with a bucketed health/damage/stress/
    disease signature). This re-uses 100% of the existing shader graphs
    and their organ-local-coordinate machinery; the only new shader nodes
    are two small optional ones for leaf-spot / mildew patterns, added to
    make_leaf_material() and driven by ordinary Python floats baked in at
    material-build time (no live shader uniforms needed, since health does
    not change between bakes of the same state).
  * GEOMETRY is handled the way it always is in this script: different
    Python-side decisions in build_single_plant() - fewer leaves actually
    added, extra droop/curl on the ones that remain, fewer/smaller
    flowers, a bent/collapsed upper stem for severe wilting. This is what
    gives HETEROGENEITY (some leaves gone, the rest stressed-but-present)
    that a purely material-based approach could not.
This keeps the mesh/UV structure of v4 completely untouched.

PERFORMANCE
-----------
The health simulation itself is pure Python arithmetic over at most a few
dozen days for a few dozen plants (tens of thousands of float ops, well
under a second) - it runs once per baked state at BUILD time, exactly like
growth already does, and adds nothing to the frame handler, which still
only flips collection visibility. See section 16.

HOW TO RUN
----------
  1. Blender 3.6+ / 4.x / 5.x -> Scripting tab -> Open this file -> Run Script.
  2. MODE = "STATIC"    -> one bed at the current SIMULATION_DAY / environment.
     MODE = "ANIMATION" -> bakes growth+health states, then press Play or scrub.
  3. Headless also works:
       blender --background --python buckwheat_growth_simulation_health.py
  4. Set DEBUG_HEALTH = True to print the full stress/health/damage
     breakdown to the console (Window > Toggle System Console on Windows).

=============================================================================
 v6 — ENVIRONMENT-TIMELINE-DRIVEN GROWTH ENGINE  (THIS UPDATE)
=============================================================================
THE BUG THIS FIXES
-------------------
Changing SCENARIO (or hand-editing ENVIRONMENT_TIMELINE) used to have ZERO
effect on ANIMATION mode: growth_factor_for_frame() read a fixed frame ->
stage lookup table that never looked at the sensor values at all. Even
STATIC mode only ever considered ONE constant environment for the plant's
ENTIRE life (SIMULATION_DAY * a single rate multiplier), so a scripted
mid-life change was invisible to growth. Only HEALTH already read the
timeline correctly, one simulated day at a time (section 5b).

On top of that, SCENARIO used to overwrite AIR_TEMPERATURE / SOIL_MOISTURE
/ etc. directly and PERMANENTLY the moment the script loaded - so
`SCENARIO = "DROUGHT"` meant the plant was in drought from the literal
first day of its life, with no "normal childhood" possible.

THE FIX, IN ONE SENTENCE
------------------------
Section 5c below adds a day-by-day ACCUMULATION of growth, built exactly
like section 5b already builds health: for every simulated day from 0 up
to the day being shown, look up THAT day's environment from the SAME
timeline health uses (environment_for_day / _get_cached_timeline - one
environment per day, one source of truth, shared by both systems), turn it
into a growth RATE for that single day (0.30x in harsh conditions, up to
1.0x when ideal - see calculate_growth_rate_multiplier), and add that rate
to a running total ("accumulated developmental days"). growth_factor is
then read off that running total, not off "day number x one constant
rate". Two consequences fall out of this for free:
  * A plant that spent its first 25 days in good conditions KEEPS all of
    that progress once stress begins - growth never resets or jumps
    backward, it just slows down. This is the "memory" the project needs:
    Normal growth -> stage reached -> environment changes -> plant responds
    from THERE onward, not from scratch.
  * SCENARIO = "OPTIMAL" still produces EXACTLY the old v4/v5 output, byte
    for byte, because with a constant environment "the sum of 25 identical
    daily rates" and "25 x that one rate" are the same number.

Meanwhile SCENARIO no longer touches AIR_TEMPERATURE/SOIL_MOISTURE/etc at
all. Instead it (optionally) BUILDS an ENVIRONMENT_TIMELINE for you: day 0
= fully optimal, day STRESS_ONSET_DAY = that scenario's stressed sensor
value(s), held for the rest of the plant's life. Setting ENVIRONMENT_TIMELINE
yourself always wins over SCENARIO - see section 2b/2c below.

THE 3 KNOBS YOU NORMALLY NEED (full detail lives next to each one)
-------------------------------------------------------------------
  SCENARIO           (section 2b) "OPTIMAL" / "DROUGHT" / "WATERLOGGING" /
                      "HEAT_STRESS" / "COLD_STRESS" / "LOW_LIGHT" /
                      "PH_STRESS" / "EC_STRESS" / "COMBINED_STRESS".
  STRESS_ONSET_DAY    (section 2b) which simulated day the SCENARIO's
                      stress actually begins. Default 25 lines up with the
                      Branching Growth stage at the default
                      DAYS_TO_MATURITY = 50.
  ENVIRONMENT_TIMELINE (section 2c) hand-write your own list of
                      {"day": N, "SENSOR": value} events for anything the
                      two knobs above can't express (multiple stress
                      events, a recovery, an unusual sensor mix). Setting
                      this to anything other than None ALWAYS overrides
                      SCENARIO/STRESS_ONSET_DAY.

WHERE TO LOOK FOR WHAT
------------------------
  * Want a different scenario / onset day / custom timeline?
    -> sections 2b and 2c. You should not need to read any further.
  * Want to understand or change HOW an environment turns into a growth
    RATE, or how that rate accumulates into a growth STAGE?
    -> section 5c ("PLANT GROWTH TRAJECTORY").
  * Want to change how stress turns into visible drooping / curling / leaf
    loss / colour?
    -> section 5b (unchanged from v5) and section 11 (build_single_plant).
  * Materials, mesh building, organ geometry, bed layout, soil/camera
    (sections 7-14) are UNCHANGED by this update.

WORKED TEST CASES (see sections 2b/2c for the exact lines to edit)
---------------------------------------------------------------------
  Test 1 - OPTIMAL:               SCENARIO = "OPTIMAL"
  Test 2 - Drought after branch:  SCENARIO = "DROUGHT";  STRESS_ONSET_DAY = 25
  Test 3 - Heat after branch:     SCENARIO = "HEAT_STRESS"; STRESS_ONSET_DAY = 25
  Test 4 - Waterlog after branch: SCENARIO = "WATERLOGGING"; STRESS_ONSET_DAY = 25
  Test 5 - Stress then recovery:  ENVIRONMENT_TIMELINE = [
                                      {"day": 0,  "SOIL_MOISTURE": 70.0},
                                      {"day": 25, "SOIL_MOISTURE": 15.0},
                                      {"day": 38, "SOIL_MOISTURE": 70.0},
                                  ]
                                  (this OVERRIDES SCENARIO automatically)
"""

import bpy
import math
import random
import time
from mathutils import Vector, Matrix
from bpy.app.handlers import persistent


# ============================================================
# 0. LOW-LEVEL MATH HELPERS
# ============================================================

def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def smoothstep(t):
    """Classic S-curve ease: 0 at t=0, 1 at t=1, flat tangents at both ends."""
    t = clamp(t)
    return t * t * (3.0 - 2.0 * t)


def piecewise_linear(x, points):
    """Interpolates x through (x_i, y_i) control points with smoothstep easing
    inside each segment. Clamped outside the first/last point."""
    pts = sorted(points, key=lambda p: p[0])
    if x <= pts[0][0]:
        return pts[0][1]
    if x >= pts[-1][0]:
        return pts[-1][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= x <= x1:
            t = 0.0 if x1 <= x0 else (x - x0) / (x1 - x0)
            return y0 + (y1 - y0) * smoothstep(t)
    return pts[-1][1]


def optimal_response(value, optimal, min_val, max_val, curve_power=1.6):
    """Environmental suitability curve: 0 at/outside min/max, 1 at optimal."""
    if max_val <= min_val:
        return 1.0
    if value <= min_val or value >= max_val:
        return 0.0
    if value <= optimal:
        span = max(optimal - min_val, 1e-9)
        return clamp(((value - min_val) / span) ** curve_power)
    span = max(max_val - optimal, 1e-9)
    return clamp(((max_val - value) / span) ** curve_power)


def lerp(a, b, t):
    return a + (b - a) * clamp(t)


def _lerp_color(a, b, t):
    """Per-channel lerp of two RGBA tuples."""
    t = clamp(t)
    return tuple(lerp(a[i], b[i], t) for i in range(4))


def safe_perp(v):
    """A unit vector perpendicular to v, stable even when v is near +/-Z."""
    ref = Vector((0.0, 0.0, 1.0)) if abs(v.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    perp = v.cross(ref)
    if perp.length < 1e-6:
        perp = Vector((1.0, 0.0, 0.0))
    return perp.normalized()


def _bucket(v, n):
    """Quantises v (0..1) to the nearest of n+1 evenly spaced levels, so
    health-driven materials are cached and re-used across many plants/states
    instead of building a unique material for every float value."""
    n = max(1, int(n))
    return round(clamp(v) * n) / n


# ============================================================
# 1. CONFIGURATION
# ============================================================
PLANT_SEED              = 7        # change for a completely different bed/layout

# --- how many plants, and where ---
PLANT_COUNT       = 30       # biggest single performance lever

ROWS, COLS = 5, 6
ROW_SPACING    = 0.13        # metres between rows
COLUMN_SPACING = 0.15        # metres between plants within a row

PLANT_SCALE = 1.0            # uniform per-plant multiplier

PLANT_POSITIONS = [
    (col * COLUMN_SPACING - (COLS - 1) * COLUMN_SPACING / 2,
     row * ROW_SPACING - (ROWS - 1) * ROW_SPACING / 2)
    for row in range(ROWS)
    for col in range(COLS)
]

MIN_PLANT_SPACING = 0.22     # only used when PLANT_POSITIONS is empty
SOIL_EDGE_MARGIN  = 0.10

# --- per-plant look AT FULL MATURITY (growth_factor = 1.0) ---
PLANT_HEIGHT      = 0.30     # mature stem height above the soil (m)
NODE_COUNT        = 12       # mature leaves along the main stem
LEAF_MAX_LENGTH   = 0.062    # mature biggest blade length (m)
SIDE_BRANCHES     = 8        # mature side branches per plant
APEX_LEAF_COUNT   = 5        # mature tiny leaves at the growing tip

# --- flowers: mature target counts ---
FLOWER_ENABLED           = True
FLOWER_COUNT             = 25      # terminal cluster target
FLOWER_SIZE              = 0.008   # fully-open flower diameter (m)
FLOWER_COLOR             = (0.93, 0.80, 0.83, 1.0)
FLOWER_COUNT_JITTER      = 8
FLOWER_AT_AXILS          = True
FLOWER_AXIL_COUNT        = 10      # how many side branches bear a cluster
FLOWER_AXIL_CLUSTER_SIZE = 12
FLOWER_AXIL_SIZE_RATIO   = 0.6
FLOWER_PEDUNCLE_LENGTH_MIN = 0.10  # thin taper at a flowering branch's tip,
FLOWER_PEDUNCLE_LENGTH_MAX = 0.18  # as a fraction of the branch's length

# --- flower clustering ---
FLOWERS_PER_CLUSTER_MIN   = 4
FLOWERS_PER_CLUSTER_MAX   = 9
FLOWER_SPACING            = 0.006  # m between rachis nodes
FLOWER_SPACING_TIP_FACTOR = 0.45
FLOWER_SPREAD             = 0.010
PEDICEL_LENGTH            = 0.009
PEDICEL_LENGTH_JITTER     = 0.45
FLOWER_SIZE_VARIATION     = 0.30
ROTATION_VARIATION        = 1.0
CLUSTER_MAX_NODES         = 10

# --- natural variation between plants ---
RANDOMIZE_PLANTS     = True
PLANT_HEIGHT_JITTER  = 0.18
NODE_COUNT_JITTER    = 2
LEAF_SIZE_JITTER     = 0.15
SIDE_BRANCHES_JITTER = 3
APEX_LEAF_JITTER     = 2
GROWTH_VARIATION_JITTER = 0.03

# --- independent per-plant control (see v3 docs; unchanged) -------------
# Keys: position, rotation_deg, seed, height, node_count, leaf_max_length,
#       side_branches, apex_leaf_count, flowers_enabled, num_flowers,
#       stem_color, petiole_color, leaf_color_dark, leaf_color_light,
#       leaf_color_vein, flower_color, stamen_color
PLANT_OVERRIDES = {}

GLOBAL_SCALE      = 1.0
SETUP_SCENE       = True
COLLECTION_NAME   = "GeneratedPlant"

# ---- finer plant-shape parameters (mature values) ----
STEM_BASE_RADIUS  = 0.0028
STEM_TIP_RADIUS   = 0.0007
STEM_LEAN         = 0.025
ZIGZAG_STRENGTH   = 0.0045
LEAF_WIDTH_RATIO  = 0.92
LEAF_CURL         = 0.12
LEAF_DROOP        = 0.30
FLOWER_THROAT_SCALE = 55.0
FLOWER_BLOOM_NOISE  = 0.15
PEDUNCLE_BASE_RADIUS = 0.0010
RACHIS_BASE_RADIUS   = 0.00060
PEDICEL_RADIUS       = 0.00035
STAMEN_COLOR = (0.80, 0.62, 0.12, 1.0)

# ---- leaf texture tuning ----
LEAF_COLOR_DARK   = (0.050, 0.160, 0.045, 1.0)
LEAF_COLOR_LIGHT  = (0.115, 0.280, 0.090, 1.0)
LEAF_COLOR_VEIN   = (0.60, 0.66, 0.38, 1.0)
LEAF_MOTTLE_SCALE       = 80.0
LEAF_MIDRIB_WIDTH       = 0.0022
LEAF_VEIN_WIDTH         = 0.0016
LEAF_VEIN_CELL_SCALE    = 260.0
LEAF_TEXTURE_VARIATION_SCALE   = 45.0
FLOWER_TEXTURE_VARIATION_SCALE = 30.0

PETIOLE_COLOR    = (0.30, 0.04, 0.05, 1.0)
STEM_COLOR       = (0.30, 0.04, 0.05, 1.0)

SOIL_SIZE        = 1.2192   # 4 feet in metres
SOIL_SUBDIV      = 44
SOIL_THICKNESS   = 0.06
SOIL_BUMP        = 0.008
SOIL_ROUGHNESS   = 0.003

CAMERA_DISTANCE  = 1.9
CAMERA_HEIGHT    = 0.55

# ============================================================
# 1b. PERFORMANCE / LEVEL-OF-DETAIL SETTINGS
# ============================================================
# All stalks are swept tubes now, not bevelled NURBS curves. These control
# how many polygons each one costs.
TUBE_SEGMENTS      = 5    # radial segments around a stalk (5-8 looks fine)
TUBE_SUBDIV_LONG   = 1    # lengthwise smoothing for stems/branches (dense pts)
TUBE_SUBDIV_SHORT  = 2    # lengthwise smoothing for petioles/pedicels
TUBE_CAPS          = True # close tube ends so you cannot see inside them

# Organ geometry is generated once per "variant" and then re-used with a
# different transform, instead of being rebuilt per organ.
LEAF_VARIANTS      = 4    # distinct blade outlines in circulation
FLOWER_VARIANTS    = 3    # distinct petal arrangements per bloom bucket
FLOWER_BLOOM_BUCKETS = 6  # how finely bud -> open is quantised

# Health-driven MATERIAL variants are likewise bucketed so a handful of
# distinct colour blends are re-used across all 30 plants x BAKE_STEPS
# states, instead of building a brand-new material per exact float value.
HEALTH_COLOR_BUCKETS  = 10   # health resolution used for material caching
DAMAGE_COLOR_BUCKETS  = 6
DISEASE_COLOR_BUCKETS = 6

# ANIMATION: number of growth states baked up front. More = smoother growth
# but more memory. 16 over a 250-frame range holds each state ~16 frames.
BAKE_STEPS         = 16

GEN_PREFIX = "BW_"        # every datablock this script creates is prefixed,
                          # which is what makes cleanup reliable.

# Material slot indices inside every plant mesh.
MAT_STEM, MAT_PETIOLE, MAT_LEAF, MAT_FLOWER, MAT_STAMEN = 0, 1, 2, 3, 4

# UV layers carrying baked organ-local coordinates + per-organ random value.
UV_LOCAL_XY = "OrganXY"   # u = organ-local x, v = organ-local y
UV_LOCAL_ZR = "OrganZR"   # u = organ-local z, v = per-organ random 0-1

# Half outline of the leaf blade (x = half-width, y = base->tip), unit length.
LEAF_HALF_OUTLINE = [
    (0.000, 0.000),
    (0.130, -0.045),
    (0.300,  0.010),
    (0.415,  0.100),
    (0.430,  0.200),
    (0.395,  0.320),
    (0.320,  0.470),
    (0.220,  0.630),
    (0.120,  0.800),
    (0.050,  0.920),
    (0.000,  1.000),
]

PETAL_HALF_OUTLINE = [
    (0.000, 0.000),
    (0.300, 0.120),
    (0.420, 0.350),
    (0.380, 0.600),
    (0.220, 0.820),
    (0.000, 1.000),
]

GOLDEN_ANGLE = math.radians(137.5)


# ============================================================
# 2. DIGITAL TWIN INPUT PARAMETERS  (the 7 existing sensor readings)
# ============================================================
MODE = "ANIMATION"        # "STATIC" or "ANIMATION"

AIR_TEMPERATURE  = 25.0     # deg C
AIR_HUMIDITY     = 65.0     # % RH
SOIL_MOISTURE    = 70.0     # %
SOIL_TEMPERATURE = 22.0     # deg C
LIGHT_INTENSITY  = 700.0    # umol/m^2/s
SOIL_PH          = 6.5
SOIL_EC          = 1.2      # dS/m

# ---- v6: captured HERE, before any scenario logic can touch the globals
# above, so there is always a known-good "everything optimal" baseline to
# build an automatic before/after timeline from (see
# _scenario_environment_timeline() in section 2b). If you change the
# numbers above, this baseline changes with them - it always mirrors
# "the environment on day 0, before SCENARIO/ENVIRONMENT_TIMELINE do
# anything". You should not need to edit this dict directly - edit the
# sensor values above instead.
_BASELINE_ENV_DEFAULTS = {
    "AIR_TEMPERATURE": AIR_TEMPERATURE, "AIR_HUMIDITY": AIR_HUMIDITY,
    "SOIL_MOISTURE": SOIL_MOISTURE, "SOIL_TEMPERATURE": SOIL_TEMPERATURE,
    "LIGHT_INTENSITY": LIGHT_INTENSITY, "SOIL_PH": SOIL_PH, "SOIL_EC": SOIL_EC,
}

SIMULATION_DAY   = 30
DAYS_TO_MATURITY = 50

GROWTH_STAGE = None         # 0-5 to force a stage, None = simulate

FRAME_GERMINATION = 1
FRAME_SEEDLING    = 50
FRAME_VEGETATIVE  = 100
FRAME_BRANCHING   = 150
FRAME_FLOWERING   = 200
FRAME_MATURE      = 250


# ============================================================
# 2b. SCENARIO SYSTEM  (v6: builds a TIMELINE, no longer a permanent
#      override of the sensor globals)
# ============================================================
# READ THIS FIRST - it is the main thing you'll want to change.
#
#   SCENARIO = "OPTIMAL"
#       -> the plant never experiences stress. Grows through Germination,
#          Seedling, Vegetative, Branching, Flowering, Mature exactly like
#          the original v4/v5 script.
#
#   SCENARIO = "DROUGHT"   (or WATERLOGGING / HEAT_STRESS / COLD_STRESS /
#                            LOW_LIGHT / PH_STRESS / EC_STRESS /
#                            COMBINED_STRESS)
#       -> the plant grows NORMALLY (optimal environment) from day 0 until
#          STRESS_ONSET_DAY, then the environment switches to that
#          scenario's preset sensor value(s) below and STAYS there for the
#          rest of the plant's life. This is what fixes the original bug
#          where every scenario was stressful from literally day 0.
#
#   STRESS_ONSET_DAY = 25
#       -> the simulated day the switch above happens. Raise/lower this to
#          move "how many healthy days before stress begins". 25 lines up
#          with roughly the Branching Growth stage when DAYS_TO_MATURITY
#          is left at its default of 50 (see section 3's DAY_FRACTIONS /
#          STAGE_GROWTH_FACTORS tables if you change DAYS_TO_MATURITY and
#          want onset to still land on a particular stage).
#
#   SCENARIO_ENABLED = False
#       -> ignore SCENARIO/STRESS_ONSET_DAY completely and just hand-edit
#          AIR_TEMPERATURE / SOIL_MOISTURE / etc. in section 2 yourself;
#          the plant then experiences that ONE fixed environment for its
#          entire life (the original v4 behaviour, no timeline at all).
#
#   ENVIRONMENT_TIMELINE = [...]   (section 2c, just below this one)
#       -> setting this list YOURSELF always wins over SCENARIO/
#          STRESS_ONSET_DAY entirely - use it for anything the presets
#          can't express: several sequential events, a recovery, a custom
#          sensor mix. See section 2c for worked examples (drought/heat/
#          waterlogging after branching, stress-then-recovery).
STRESS_ONSET_DAY  = 19
SCENARIO_ENABLED  = True
SCENARIO = "COMBINED_STRESS"   # OPTIMAL / DROUGHT / WATERLOGGING / HEAT_STRESS /
                       # COLD_STRESS / LOW_LIGHT / PH_STRESS / EC_STRESS /
                       # COMBINED_STRESS

# Each preset is a set of DELTAS applied on top of the optimal baseline at
# STRESS_ONSET_DAY - NOT a full replacement environment, and (as of v6) NOT
# applied for the plant's whole life anymore. Any sensor not listed here
# simply keeps its optimal/baseline value throughout.
SCENARIO_PRESETS = {
    "OPTIMAL":         {},  # no stress event is ever generated for this one
    "DROUGHT":         {"SOIL_MOISTURE": 15.0},
    "WATERLOGGING":    {"SOIL_MOISTURE": 96.0},
    "HEAT_STRESS":     {"AIR_TEMPERATURE": 40.0},
    "COLD_STRESS":     {"AIR_TEMPERATURE": 10.0, "SOIL_TEMPERATURE": 10.0},
    "LOW_LIGHT":       {"LIGHT_INTENSITY": 150.0},
    "PH_STRESS":       {"SOIL_PH": 4.7},
    "EC_STRESS":       {"SOIL_EC": 2.8},
    "COMBINED_STRESS": {"SOIL_MOISTURE": 20.0, "AIR_TEMPERATURE": 37.0, "SOIL_PH": 5.0},
}


def _scenario_environment_timeline():
    """Turns SCENARIO + STRESS_ONSET_DAY into a 2-event ENVIRONMENT_TIMELINE:
    optimal baseline from day 0, the scenario's preset value(s) from
    STRESS_ONSET_DAY onward. Returns None when there is nothing to script
    (SCENARIO disabled, "OPTIMAL", or an empty/unknown preset), so the
    caller (the resolution block at the bottom of section 2c) falls back to
    whatever ENVIRONMENT_TIMELINE / plain sensor globals you already set.

    IMPORTANT: this function NEVER writes to AIR_TEMPERATURE / SOIL_MOISTURE
    / etc. directly. That direct-overwrite was the root cause of the
    original bug ("scenario stresses the plant from day 0 forever") - this
    just returns a timeline, exactly like one you could have typed by hand
    in section 2c below."""
    if not SCENARIO_ENABLED or SCENARIO == "OPTIMAL":
        return None
    preset = SCENARIO_PRESETS.get(SCENARIO)
    if not preset:
        return None
    return [
        {"day": 0, **_BASELINE_ENV_DEFAULTS},
        {"day": STRESS_ONSET_DAY, **preset},
    ]


# ============================================================
# 2c. HEALTH / DISEASE / CO2 CONFIGURATION  (the digital-twin layer)
# ============================================================
HEALTH_ENABLED  = True        # master switch. False = literally v4 behaviour.
HEALTH_MODE     = "SIMULATED" # reserved for a future "SENSOR_LOG" mode where
                              # ENVIRONMENT_TIMELINE is populated directly
                              # from real logged sensor readings instead of
                              # being held constant / hand-scripted.
HEALTH_INITIAL  = 1.0

# --- how fast health responds (per simulated day) ------------------------
STRESS_RESPONSE_RATE      = 0.35   # 0-1: how quickly CURRENT_STRESS chases
                                    # the instantaneous reading (the "memory")
STRESS_ACCUMULATION_RATE  = 0.05   # HEALTH lost per day at maximum stress
RECOVERY_RATE             = 0.06   # HEALTH regained per day once stress is low
DAMAGE_ACCUMULATION_RATE  = 0.035  # permanent DAMAGE gained per day once
                                    # stress is severe
RECOVERY_STRESS_THRESHOLD = 0.15   # below this, the plant is "recovering"
SEVERE_DAMAGE_THRESHOLD   = 0.55   # above this, permanent DAMAGE accrues
DEATH_THRESHOLD           = 0.05   # HEALTH at/below this = plant is dead

# --- per-stress-type sensitivity (global baseline; 1.0 = normal) ---------
DROUGHT_SENSITIVITY        = 1.0
WATERLOGGING_SENSITIVITY   = 1.0
HEAT_SENSITIVITY           = 1.0
COLD_SENSITIVITY           = 1.0
LIGHT_STRESS_SENSITIVITY   = 1.0
PH_STRESS_SENSITIVITY      = 1.0
EC_STRESS_SENSITIVITY      = 1.0
HUMIDITY_STRESS_SENSITIVITY = 0.55  # humidity is a secondary contributor

PLANT_SENSITIVITY_JITTER = 0.15   # +/- per-plant subtle variation (req. 12):
                                    # "plant 3 more drought-sensitive" etc,
                                    # deterministic per SEED, kept subtle.

# --- optional simulated disease overlay (NOT a diagnosis - see section 5b)
DISEASE_ENABLED          = False
DISEASE_TYPE             = "LEAF_SPOT"   # "LEAF_SPOT" or "POWDERY_MILDEW"
DISEASE_ONSET_DAY        = 20            # independent of STRESS_ONSET_DAY -
                                          # disease and environmental stress
                                          # are two separate optional timers.
DISEASE_PROGRESSION_RATE = 0.045   # severity gained per day after onset
DISEASE_MAX_SEVERITY     = 1.0
DISEASE_HEALTH_IMPACT    = 0.15    # how much disease also drags down HEALTH

# --- optional environment-over-time script (for recovery-style tests) ----
# None (default) = let SCENARIO + STRESS_ONSET_DAY above build the timeline
# automatically (see _scenario_environment_timeline() in section 2b), or -
# if SCENARIO_ENABLED is False - hold the sensor values in section 2
# constant for the plant's entire life, exactly as the original v4/v5
# script implicitly assumed.
#
# SET THIS YOURSELF to any non-None list to override the scenario system
# COMPLETELY - this always takes priority (see the resolution block at the
# bottom of this section). Any sensor key left out of an event keeps its
# previously-scripted value (or the baseline value, for the very first
# event). Worked examples:
#
#   Drought after branching (equivalent to SCENARIO="DROUGHT" + onset 25):
#     ENVIRONMENT_TIMELINE = [
#         {"day": 0,  "SOIL_MOISTURE": 70.0},
#         {"day": 25, "SOIL_MOISTURE": 15.0},
#     ]
#
#   Heat stress after branching:
#     ENVIRONMENT_TIMELINE = [
#         {"day": 0,  "AIR_TEMPERATURE": 25.0},
#         {"day": 25, "AIR_TEMPERATURE": 40.0},
#     ]
#
#   Waterlogging after branching:
#     ENVIRONMENT_TIMELINE = [
#         {"day": 0,  "SOIL_MOISTURE": 70.0},
#         {"day": 25, "SOIL_MOISTURE": 96.0},
#     ]
#
#   Low light after vegetative growth:
#     ENVIRONMENT_TIMELINE = [
#         {"day": 0,  "LIGHT_INTENSITY": 750.0},
#         {"day": 20, "LIGHT_INTENSITY": 150.0},
#     ]
#
#   Stress followed by recovery (damage should NOT vanish - see section 5b):
#     ENVIRONMENT_TIMELINE = [
#         {"day": 0,  "SOIL_MOISTURE": 70.0},
#         {"day": 25, "SOIL_MOISTURE": 15.0},
#         {"day": 38, "SOIL_MOISTURE": 70.0},
#     ]
ENVIRONMENT_TIMELINE = None

# --- CO2 (no sensor yet; wired in disabled so it can be added later) -----
CO2_ENABLED       = False
CO2_CONCENTRATION = 800.0
CO2_OPTIMAL, CO2_MIN, CO2_MAX = 900.0, 250.0, 1600.0

# --- diagnostics -----------------------------------------------------------
DEBUG_HEALTH = True


# ---- v6: resolve the FINAL ENVIRONMENT_TIMELINE ---------------------------
# Do this LAST in this section, once SCENARIO, STRESS_ONSET_DAY and your own
# (possibly still-None) ENVIRONMENT_TIMELINE above all have their final
# values. Precedence, highest to lowest:
#   1. An ENVIRONMENT_TIMELINE you set explicitly above - left completely
#      untouched (this is how "manual overrides the preset" is guaranteed).
#   2. An automatic 2-event timeline built from SCENARIO + STRESS_ONSET_DAY
#      (section 2b) - only used when you left ENVIRONMENT_TIMELINE as None.
#   3. Still None -> _build_environment_timeline_lookup() (section 5b)
#      falls back to holding section 2's plain sensor globals constant for
#      the whole run, exactly like the original v4/v5 script.
# `_ENV_TIMELINE_SOURCE` just records which of the 3 happened, purely for
# nicer debug-log labelling (see _environment_label_for_day in section 5c).
if ENVIRONMENT_TIMELINE is not None:
    _ENV_TIMELINE_SOURCE = "manual"
else:
    _auto_timeline = _scenario_environment_timeline()
    if _auto_timeline is not None:
        ENVIRONMENT_TIMELINE = _auto_timeline
        _ENV_TIMELINE_SOURCE = "scenario"
    else:
        _ENV_TIMELINE_SOURCE = "constant"


# ============================================================
# 3. GROWTH STAGE PARAMETERS
# ============================================================
STAGE_NAMES = [
    "Germination", "Seedling", "Vegetative Growth",
    "Branching Growth", "Flowering", "Full Flowering / Mature",
]
STAGE_THRESHOLDS     = [0.0, 0.2, 0.5, 0.7, 0.85, 1.0]
STAGE_GROWTH_FACTORS = STAGE_THRESHOLDS
STAGE_FRAMES = [FRAME_GERMINATION, FRAME_SEEDLING, FRAME_VEGETATIVE,
                FRAME_BRANCHING, FRAME_FLOWERING, FRAME_MATURE]

# Fraction of "accumulated developmental days / DAYS_TO_MATURITY" at which
# each stage threshold above is reached UNDER OPTIMAL CONDITIONS (rate
# multiplier = 1.0 every day, so accumulated days == calendar days). This
# is what section 5c's growth_factor_from_accumulated_days() maps through -
# under stress, MORE calendar days are needed to accumulate the same
# fraction, which is exactly how "growth slows down" falls out of the
# day-by-day integration instead of needing a special case.
DAY_FRACTIONS = [0.02, 0.14, 0.30, 0.50, 0.70, 1.00]

HEIGHT_FRACTION_TABLE = [
    (0.00, 0.035), (0.20, 0.15), (0.50, 0.48), (0.70, 0.72), (0.85, 0.93), (1.00, 1.00),
]
STEM_RADIUS_FRACTION_TABLE = [
    (0.00, 0.20), (0.20, 0.35), (0.50, 0.60), (0.70, 0.80), (0.85, 0.95), (1.00, 1.00),
]
LEAF_SIZE_FRACTION_TABLE = [
    (0.00, 0.20), (0.20, 0.40), (0.50, 0.65), (0.70, 0.82), (0.85, 0.94), (1.00, 1.00),
]
LEAF_COUNT_FRACTION_TABLE = [
    (0.00, 0.0), (0.20, 0.35), (0.50, 0.75), (0.70, 0.90), (0.85, 0.97), (1.00, 1.00),
]
BRANCH_COUNT_FRACTION_TABLE = [
    (0.00, 0.0), (0.20, 0.0), (0.50, 0.15), (0.70, 0.55), (0.85, 0.85), (1.00, 1.00),
]
APEX_COUNT_FRACTION_TABLE = [
    (0.00, 0.55), (0.20, 0.80), (0.50, 1.00), (0.70, 1.00), (0.85, 1.00), (1.00, 1.00),
]

GERMINATION_MIN_LEAVES = 2
SEEDLING_MIN_LEAVES    = 4

BUD_START       = 0.60
FLOWERING_START = 0.75


# ============================================================
# 4. ENVIRONMENTAL RESPONSE FUNCTIONS
# ============================================================
TEMP_OPTIMAL, TEMP_MIN, TEMP_MAX                = 25.0, 8.0, 42.0
SOIL_TEMP_OPTIMAL, SOIL_TEMP_MIN, SOIL_TEMP_MAX = 22.0, 8.0, 38.0
MOISTURE_OPTIMAL, MOISTURE_MIN, MOISTURE_MAX    = 70.0, 15.0, 95.0
LIGHT_OPTIMAL, LIGHT_MIN, LIGHT_MAX             = 750.0, 100.0, 1600.0
PH_OPTIMAL, PH_MIN, PH_MAX                      = 6.5, 4.5, 8.5
HUMIDITY_OPTIMAL, HUMIDITY_MIN, HUMIDITY_MAX    = 65.0, 25.0, 95.0
EC_OPTIMAL, EC_MIN, EC_MAX                      = 1.2, 0.2, 3.0


def _env_from_globals():
    """The 7 sensor readings as a plain dict, taken from whatever the
    module-level globals currently hold. Used as the fallback environment
    for any of the factor functions below when called with NO explicit
    `env` argument - e.g. quick manual testing in Blender's Python console,
    or the SCENARIO_ENABLED = False "just hand-edit the globals" workflow.
    Everywhere that cares about a SPECIFIC simulated day (growth, health,
    debug output) instead builds its `env` dict via
    environment_for_day(day, _get_cached_timeline()) - see sections 5b/5c -
    and passes that in explicitly, which is what actually fixes the
    "scenario doesn't affect the animation" bug."""
    return {
        "AIR_TEMPERATURE": AIR_TEMPERATURE, "AIR_HUMIDITY": AIR_HUMIDITY,
        "SOIL_MOISTURE": SOIL_MOISTURE, "SOIL_TEMPERATURE": SOIL_TEMPERATURE,
        "LIGHT_INTENSITY": LIGHT_INTENSITY, "SOIL_PH": SOIL_PH, "SOIL_EC": SOIL_EC,
    }


def calculate_temperature_factor(env=None):
    e = env if env is not None else _env_from_globals()
    air_f = optimal_response(e["AIR_TEMPERATURE"], TEMP_OPTIMAL, TEMP_MIN, TEMP_MAX)
    soil_f = optimal_response(e["SOIL_TEMPERATURE"], SOIL_TEMP_OPTIMAL, SOIL_TEMP_MIN, SOIL_TEMP_MAX)
    return clamp(0.6 * air_f + 0.4 * soil_f)


def calculate_moisture_factor(env=None):
    e = env if env is not None else _env_from_globals()
    return optimal_response(e["SOIL_MOISTURE"], MOISTURE_OPTIMAL, MOISTURE_MIN, MOISTURE_MAX)


def calculate_light_factor(env=None):
    e = env if env is not None else _env_from_globals()
    return optimal_response(e["LIGHT_INTENSITY"], LIGHT_OPTIMAL, LIGHT_MIN, LIGHT_MAX)


def calculate_ph_factor(env=None):
    e = env if env is not None else _env_from_globals()
    return optimal_response(e["SOIL_PH"], PH_OPTIMAL, PH_MIN, PH_MAX)


def calculate_humidity_factor(env=None):
    e = env if env is not None else _env_from_globals()
    return optimal_response(e["AIR_HUMIDITY"], HUMIDITY_OPTIMAL, HUMIDITY_MIN, HUMIDITY_MAX)


def calculate_ec_factor(env=None):
    e = env if env is not None else _env_from_globals()
    return optimal_response(e["SOIL_EC"], EC_OPTIMAL, EC_MIN, EC_MAX)


def compute_co2_factor(concentration=None):
    """1.0 (neutral, no effect) while CO2_ENABLED is False, so this can be
    switched on later without touching anything else. When enabled, acts
    like the other environmental factors: 0..1 suitability."""
    if not CO2_ENABLED:
        return 1.0
    c = CO2_CONCENTRATION if concentration is None else concentration
    return optimal_response(c, CO2_OPTIMAL, CO2_MIN, CO2_MAX, curve_power=1.0)


def calculate_overall_growth_factor(env=None):
    """Weighted ENVIRONMENT_FACTOR (0 = hostile, 1 = ideal) for a SPECIFIC
    environment dict. Pass the result of
    environment_for_day(day, _get_cached_timeline()) to get THAT simulated
    day's factor - this is what section 5c's day-by-day growth
    accumulation (and section 5b's health simulation) call once per
    simulated day, which is the fix for both systems finally agreeing on
    "what is the environment on day N". Called with no argument, this
    falls back to the plain current globals (_env_from_globals()), exactly
    like the original v4/v5 zero-arg version - kept for anything that still
    calls it that way."""
    e = env if env is not None else _env_from_globals()
    weights = {"temperature": 0.28, "moisture": 0.24, "light": 0.20,
               "humidity": 0.12, "ph": 0.10, "ec": 0.06}
    factors = {"temperature": calculate_temperature_factor(e),
               "moisture": calculate_moisture_factor(e),
               "light": calculate_light_factor(e),
               "humidity": calculate_humidity_factor(e),
               "ph": calculate_ph_factor(e),
               "ec": calculate_ec_factor(e)}
    if CO2_ENABLED:
        # Folded in as an extra, small factor; weights re-normalise via the
        # `total` division below, so nothing else needs to change.
        weights = dict(weights)
        weights["co2"] = 0.08
        factors["co2"] = compute_co2_factor(e.get("CO2_CONCENTRATION", CO2_CONCENTRATION))
    total = sum(weights.values())
    return clamp(sum(factors[k] * weights[k] for k in weights) / total)


# ============================================================
# 5. GROWTH CALCULATION
# ============================================================

def calculate_growth_rate_multiplier(env_factor=None):
    """Effective developmental days per calendar day: ~0.30x in harsh
    conditions, up to 1.0x in ideal conditions. Pass a SPECIFIC day's
    env_factor (i.e. calculate_overall_growth_factor(that_days_env)) to get
    THAT day's rate - section 5c's simulate_growth_trajectory() calls this
    once per simulated day, which is what turns a changing environment into
    a changing growth speed over time instead of one constant speed for the
    plant's whole life. The zero-arg form (env_factor=None) is kept only
    for backward compatibility with anything that still calls this with no
    arguments."""
    if env_factor is None:
        env_factor = calculate_overall_growth_factor()
    return 0.30 + 0.70 * env_factor


def calculate_age_factor():
    """LEGACY NAME, kept for backward compatibility. v6 note: this now
    routes through the accumulated, environment-timeline-aware pipeline in
    section 5c (get_growth_and_quality_for_day) instead of the old
    single-shot 'SIMULATION_DAY * one constant rate' shortcut - so it
    always agrees with the rest of the script even if some other code still
    calls this function directly. STATIC mode itself calls
    get_growth_and_quality_for_day() directly (see run_static_mode, section
    15) rather than going through this wrapper."""
    gf, _quality = get_growth_and_quality_for_day(SIMULATION_DAY)
    return gf


def calculate_effective_growth():
    return calculate_age_factor()


def compute_quality_factor(env_factor=None):
    """0.55 (harsh) - 1.0 (ideal): affects SIZE and DENSITY of organs grown
    RIGHT NOW, not developmental timing (that's growth_factor's job - see
    section 5c). Pass the specific day's env_factor (from
    calculate_overall_growth_factor(environment_for_day(day, ...))) so
    quality reflects THAT day's conditions. The zero-arg form reads the
    plain current globals, kept for backward compatibility."""
    if env_factor is None:
        env_factor = calculate_overall_growth_factor()
    return clamp(0.55 + 0.45 * env_factor)


def resolve_growth_factor():
    """LEGACY NAME, kept working correctly (now via
    get_growth_and_quality_for_day, section 5c) for anything that still
    calls it. STATIC mode itself no longer calls this directly - see
    run_static_mode in section 15."""
    if GROWTH_STAGE is not None:
        idx = int(clamp(GROWTH_STAGE, 0, len(STAGE_GROWTH_FACTORS) - 1))
        return STAGE_GROWTH_FACTORS[idx]
    return calculate_effective_growth()


def growth_factor_for_frame(frame):
    """LEGACY NAME. v6 note: this used to be a pure frame -> stage lookup
    table (list(zip(STAGE_FRAMES, STAGE_GROWTH_FACTORS))), completely blind
    to SCENARIO/ENVIRONMENT_TIMELINE - THAT disconnect was the main bug
    this update fixes. It now converts the frame to a simulated day
    (day_for_frame, section 5b) and reads the ACCUMULATED growth trajectory
    for that day (get_growth_and_quality_for_day, section 5c), so anything
    that still calls this function gets the corrected, environment-aware
    answer. run_animation_mode() (section 16) calls day_for_frame() +
    get_growth_and_quality_for_day() directly instead, so it can also get
    the matching quality_factor from the same lookup."""
    day = day_for_frame(frame)
    gf, _quality = get_growth_and_quality_for_day(day)
    return gf


def get_stage_name(growth_factor):
    gf = clamp(growth_factor)
    idx = 0
    for i, threshold in enumerate(STAGE_THRESHOLDS):
        if gf >= threshold:
            idx = i
    return STAGE_NAMES[idx]


def compute_leaf_count(growth_factor, mature_count):
    frac = piecewise_linear(growth_factor, LEAF_COUNT_FRACTION_TABLE)
    count = round(mature_count * frac)
    if growth_factor < STAGE_THRESHOLDS[1]:
        count = max(count, GERMINATION_MIN_LEAVES if growth_factor > 0.0 else 0)
    else:
        count = max(count, SEEDLING_MIN_LEAVES)
    return max(0, min(mature_count, count))


def compute_branch_count(growth_factor, mature_count):
    frac = piecewise_linear(growth_factor, BRANCH_COUNT_FRACTION_TABLE)
    return max(0, min(mature_count, round(mature_count * frac)))


def compute_apex_leaf_count(growth_factor, mature_count):
    if mature_count <= 0:
        return 0
    frac = piecewise_linear(growth_factor, APEX_COUNT_FRACTION_TABLE)
    return max(1 if growth_factor > 0.0 else 0, round(mature_count * frac))


def compute_flower_count(growth_factor, mature_count):
    if mature_count <= 0 or growth_factor < BUD_START:
        return 0
    if growth_factor < FLOWERING_START:
        t = (growth_factor - BUD_START) / max(FLOWERING_START - BUD_START, 1e-6)
        return max(0, round(mature_count * 0.15 * smoothstep(t)))
    t = clamp((growth_factor - FLOWERING_START) / max(1.0 - FLOWERING_START, 1e-6))
    return max(1, round(mature_count * (0.15 + 0.85 * smoothstep(t))))


def compute_flower_size_scale(growth_factor):
    if growth_factor < BUD_START:
        return 0.4
    if growth_factor < FLOWERING_START:
        t = (growth_factor - BUD_START) / max(FLOWERING_START - BUD_START, 1e-6)
        return lerp(0.4, 0.65, smoothstep(t))
    t = clamp((growth_factor - FLOWERING_START) / max(1.0 - FLOWERING_START, 1e-6))
    return lerp(0.65, 1.0, smoothstep(t))


def compute_bloom_scale(growth_factor):
    if growth_factor < FLOWERING_START:
        return 0.15
    t = clamp((growth_factor - FLOWERING_START) / max(1.0 - FLOWERING_START, 1e-6))
    return lerp(0.25, 1.0, smoothstep(t))


# NOTE (v6): the module-level ENVIRONMENT_FACTOR / QUALITY_FACTOR /
# GROWTH_FACTOR quick-inspection globals that used to be computed right
# here have MOVED to the very end of section 5c below. They need
# get_growth_and_quality_for_day() and _get_cached_timeline() (both defined
# further down this file) to already exist before they can be computed
# using the new environment-timeline-aware pipeline - nothing else in the
# script reads these three globals, they exist purely so you can eyeball
# SIMULATION_DAY's numbers right after "Run Script" without calling a
# function yourself.


# ============================================================
# 5b. PLANT HEALTH / STRESS / DISEASE SYSTEM
# ============================================================
# This section turns the 7 sensor readings into a continuous, time-aware
# HEALTH value (0..1, recoverable) plus a separate DAMAGE value (0..1,
# permanent) for each plant, following the architecture described at the
# top of this file:
#
#   sensor reading -> per-category stress (0..1) -> smoothed CURRENT_STRESS
#   -> HEALTH (day-by-day integration, with memory) -> DAMAGE (permanent)
#   -> a small dict of *visual* modifiers consumed by geometry (section 11)
#      and materials (section 7).
#
# IMPORTANT: this is a *simulation* of physiological decline, not a plant-
# disease diagnostic tool. DISEASE_TYPE ("LEAF_SPOT" / "POWDERY_MILDEW") is
# an explicitly artificial, user-toggled visual state for demonstrating
# that a Digital Twin *could* carry disease information - it is derived
# from a simple onset-day/progression-rate script, not from any sensor,
# and nothing here claims to identify a real pathogen from air/soil data.
#
# v6 note: this whole section is UNCHANGED - it already did the right thing
# (day-by-day, environment-timeline-aware simulation). Section 5c below
# just gives GROWTH the same treatment, reusing the exact same
# environment_for_day() / _get_cached_timeline() this section defines, so
# there is still only ONE environment per simulated day, shared by both
# systems.

def stress_drought(soil_moisture, sens=1.0):
    if soil_moisture >= MOISTURE_OPTIMAL:
        return 0.0
    span = max(MOISTURE_OPTIMAL - MOISTURE_MIN, 1e-6)
    raw = clamp((MOISTURE_OPTIMAL - soil_moisture) / span)
    return clamp(raw ** 1.3 * sens)


def stress_waterlogging(soil_moisture, sens=1.0):
    if soil_moisture <= MOISTURE_OPTIMAL:
        return 0.0
    span = max(MOISTURE_MAX - MOISTURE_OPTIMAL, 1e-6)
    raw = clamp((soil_moisture - MOISTURE_OPTIMAL) / span)
    return clamp(raw ** 1.3 * sens)


def stress_heat(air_temp, soil_temp, sens=1.0):
    span_air = max(TEMP_MAX - TEMP_OPTIMAL, 1e-6)
    raw_air = clamp((air_temp - TEMP_OPTIMAL) / span_air) if air_temp > TEMP_OPTIMAL else 0.0
    span_soil = max(SOIL_TEMP_MAX - SOIL_TEMP_OPTIMAL, 1e-6)
    raw_soil = clamp((soil_temp - SOIL_TEMP_OPTIMAL) / span_soil) if soil_temp > SOIL_TEMP_OPTIMAL else 0.0
    raw = clamp(0.7 * raw_air + 0.3 * raw_soil)
    return clamp(raw ** 1.4 * sens)


def stress_cold(air_temp, soil_temp, sens=1.0):
    span_air = max(TEMP_OPTIMAL - TEMP_MIN, 1e-6)
    raw_air = clamp((TEMP_OPTIMAL - air_temp) / span_air) if air_temp < TEMP_OPTIMAL else 0.0
    span_soil = max(SOIL_TEMP_OPTIMAL - SOIL_TEMP_MIN, 1e-6)
    raw_soil = clamp((SOIL_TEMP_OPTIMAL - soil_temp) / span_soil) if soil_temp < SOIL_TEMP_OPTIMAL else 0.0
    raw = clamp(0.7 * raw_air + 0.3 * raw_soil)
    return clamp(raw ** 1.4 * sens)


def stress_light_low(light, sens=1.0):
    if light >= LIGHT_OPTIMAL:
        return 0.0
    span = max(LIGHT_OPTIMAL - LIGHT_MIN, 1e-6)
    raw = clamp((LIGHT_OPTIMAL - light) / span)
    return clamp(raw ** 1.2 * sens)


def stress_light_high(light, sens=1.0):
    if light <= LIGHT_OPTIMAL:
        return 0.0
    span = max(LIGHT_MAX - LIGHT_OPTIMAL, 1e-6)
    raw = clamp((light - LIGHT_OPTIMAL) / span)
    return clamp(raw ** 1.2 * sens)


def stress_ph(ph, sens=1.0):
    raw = 1.0 - optimal_response(ph, PH_OPTIMAL, PH_MIN, PH_MAX, curve_power=1.0)
    return clamp(raw * sens)


def stress_ec(ec, sens=1.0):
    raw = 1.0 - optimal_response(ec, EC_OPTIMAL, EC_MIN, EC_MAX, curve_power=1.0)
    return clamp(raw * sens)


def stress_humidity(humidity, sens=1.0):
    if humidity <= HUMIDITY_OPTIMAL:
        span = max(HUMIDITY_OPTIMAL - HUMIDITY_MIN, 1e-6)
        raw = clamp((HUMIDITY_OPTIMAL - humidity) / span)
    else:
        span = max(HUMIDITY_MAX - HUMIDITY_OPTIMAL, 1e-6)
        raw = clamp((humidity - HUMIDITY_OPTIMAL) / span)
    return clamp(raw ** 1.3 * sens)


def combine_stress(components):
    """Overall instantaneous severity from a dict of named 0..1 stresses:
    mostly driven by whichever stress is worst, with a smaller contribution
    from the rest (so two moderate problems are worse than one)."""
    if not components:
        return 0.0
    values = list(components.values())
    dominant = max(values)
    avg = sum(values) / len(values)
    return clamp(0.75 * dominant + 0.25 * avg)


def resolve_plant_health_sensitivities(seed_i):
    """Deterministic, subtle per-plant susceptibility variation (req. 12):
    same seed -> same sensitivities every time, independent of the main
    procedural-geometry RNG stream so toggling health on/off never changes
    the geometry's random sequence."""
    hp_rng = random.Random((seed_i * 7919 + 13) & 0xFFFFFFFF)

    def jitter(base):
        return clamp(base * (1.0 + hp_rng.uniform(-PLANT_SENSITIVITY_JITTER,
                                                   PLANT_SENSITIVITY_JITTER)), 0.3, 2.0)

    return {
        "drought": jitter(DROUGHT_SENSITIVITY),
        "waterlogging": jitter(WATERLOGGING_SENSITIVITY),
        "heat": jitter(HEAT_SENSITIVITY),
        "cold": jitter(COLD_SENSITIVITY),
        "light_low": jitter(LIGHT_STRESS_SENSITIVITY),
        "light_high": jitter(LIGHT_STRESS_SENSITIVITY),
        "ph": jitter(PH_STRESS_SENSITIVITY),
        "ec": jitter(EC_STRESS_SENSITIVITY),
        "humidity": jitter(HUMIDITY_STRESS_SENSITIVITY),
    }


def compute_daily_stress_components(env, sens):
    """The 8 named environmental stress categories for one day's readings."""
    return {
        "DROUGHT": stress_drought(env["SOIL_MOISTURE"], sens["drought"]),
        "WATERLOGGING": stress_waterlogging(env["SOIL_MOISTURE"], sens["waterlogging"]),
        "HEAT_STRESS": stress_heat(env["AIR_TEMPERATURE"], env["SOIL_TEMPERATURE"], sens["heat"]),
        "COLD_STRESS": stress_cold(env["AIR_TEMPERATURE"], env["SOIL_TEMPERATURE"], sens["cold"]),
        "LIGHT_LOW": stress_light_low(env["LIGHT_INTENSITY"], sens["light_low"]),
        "LIGHT_HIGH": stress_light_high(env["LIGHT_INTENSITY"], sens["light_high"]),
        "PH_STRESS": stress_ph(env["SOIL_PH"], sens["ph"]),
        "EC_STRESS": stress_ec(env["SOIL_EC"], sens["ec"]),
        "HUMIDITY_STRESS": stress_humidity(env["AIR_HUMIDITY"], sens["humidity"]),
    }


def _build_environment_timeline_lookup():
    """Turns ENVIRONMENT_TIMELINE (or, if None, the constant sensor globals)
    into a sorted list of (day, full_environment_dict) steps that hold their
    value until the next entry - a simple, easy-to-read step function.

    v6 note: this function itself is UNCHANGED. What changed is WHO
    populates ENVIRONMENT_TIMELINE before this ever runs - see the
    resolution block at the bottom of section 2c (manual override, or the
    SCENARIO/STRESS_ONSET_DAY auto-timeline, or neither). This function
    doesn't need to know or care which of those happened; it just reads
    whatever ENVIRONMENT_TIMELINE ends up holding."""
    base = {
        "AIR_TEMPERATURE": AIR_TEMPERATURE, "AIR_HUMIDITY": AIR_HUMIDITY,
        "SOIL_MOISTURE": SOIL_MOISTURE, "SOIL_TEMPERATURE": SOIL_TEMPERATURE,
        "LIGHT_INTENSITY": LIGHT_INTENSITY, "SOIL_PH": SOIL_PH, "SOIL_EC": SOIL_EC,
    }
    if not ENVIRONMENT_TIMELINE:
        return [(0, dict(base))]
    events = sorted(ENVIRONMENT_TIMELINE, key=lambda e: e.get("day", 0))
    out = []
    current = dict(base)
    for ev in events:
        current = dict(current)
        for k, v in ev.items():
            if k != "day":
                current[k] = v
        out.append((ev.get("day", 0), current))
    if not out or out[0][0] > 0:
        out.insert(0, (0, dict(base)))
    return out


def environment_for_day(day, timeline_lookup):
    """THE single source of truth for 'what is the environment on simulated
    day X' - both the health system (below) and the growth system (section
    5c) call this and nothing else, so they can never disagree about a
    given day's conditions."""
    result = timeline_lookup[0][1]
    for day_start, values in timeline_lookup:
        if day_start <= day:
            result = values
        else:
            break
    return result


def simulate_health_trajectory(seed_i, max_day, timeline_lookup):
    """Day-by-day integration of one plant's HEALTH/DAMAGE/DISEASE from day 0
    to max_day. Pure Python floats - cheap enough to simply re-run whenever
    a state needs sampling (see build_bed()); no Blender calls happen here.
    Returns {day: {...}} so any earlier day can be read back directly.
    """
    sens = resolve_plant_health_sensitivities(seed_i)
    max_day = max(0, int(math.ceil(max_day)))
    current_stress = 0.0
    health = HEALTH_INITIAL
    damage = 0.0
    disease = 0.0
    dead = False
    traj = {}

    for day in range(0, max_day + 1):
        env = environment_for_day(day, timeline_lookup)
        components = compute_daily_stress_components(env, sens)

        components_for_stress = dict(components)
        if DISEASE_ENABLED and day >= DISEASE_ONSET_DAY:
            # Powdery mildew is loosely biased by high humidity; leaf-spot is
            # not. Both are otherwise a simple onset+ramp script, NOT derived
            # from the sensors as a diagnosis (see the section 5b docstring).
            bias = 1.0
            if DISEASE_TYPE == "POWDERY_MILDEW":
                bias = 1.0 + 0.5 * stress_humidity(env["AIR_HUMIDITY"], 1.0)
            disease = clamp(disease + DISEASE_PROGRESSION_RATE * bias, 0.0, DISEASE_MAX_SEVERITY)
            components_for_stress["DISEASE"] = disease * DISEASE_HEALTH_IMPACT

        co2_bonus = 0.15 * (compute_co2_factor(env.get("CO2_CONCENTRATION", CO2_CONCENTRATION)) - 0.5) \
            if CO2_ENABLED else 0.0

        instantaneous = clamp(combine_stress(components_for_stress) - co2_bonus)
        current_stress += (instantaneous - current_stress) * STRESS_RESPONSE_RATE

        if not dead:
            if current_stress > RECOVERY_STRESS_THRESHOLD:
                health -= STRESS_ACCUMULATION_RATE * (current_stress - RECOVERY_STRESS_THRESHOLD)
            else:
                ceiling = 1.0 - damage
                health += RECOVERY_RATE * (ceiling - health)
            health = clamp(health, 0.0, 1.0 - damage)

            if current_stress > SEVERE_DAMAGE_THRESHOLD:
                damage = clamp(damage + DAMAGE_ACCUMULATION_RATE * (current_stress - SEVERE_DAMAGE_THRESHOLD))

            if health <= DEATH_THRESHOLD:
                dead = True

        if dead:
            health = 0.0
            damage = 1.0

        dominant = "NONE"
        if components:
            dominant_key = max(components, key=components.get)
            if components[dominant_key] > 0.05:
                dominant = dominant_key

        traj[day] = {
            "health": health, "damage": damage, "stress": current_stress,
            "components": components, "dominant": dominant,
            "disease": disease, "dead": dead,
        }

    return traj


def sample_health(traj, day):
    if not traj:
        return {"health": 1.0, "damage": 0.0, "stress": 0.0, "dominant": "NONE",
                "disease": 0.0, "dead": False, "components": {}}
    d = int(round(clamp(day, 0, max(traj.keys()))))
    return traj[d]


_TIMELINE_CACHE = {"lookup": None}


def _get_cached_timeline():
    if _TIMELINE_CACHE["lookup"] is None:
        _TIMELINE_CACHE["lookup"] = _build_environment_timeline_lookup()
    return _TIMELINE_CACHE["lookup"]


def get_plant_health_sample(seed_i, day):
    """The single entry point used by both bed-building and debug printing:
    returns None if health is disabled or no day was requested (so callers
    can treat "no health system" and "day not applicable" identically)."""
    if not HEALTH_ENABLED or day is None:
        return None
    traj = simulate_health_trajectory(seed_i, day, _get_cached_timeline())
    return sample_health(traj, day)


# --- named health states (requirement 19) ---------------------------------
HEALTH_STATE_THRESHOLDS = [
    (0.90, "HEALTHY"),
    (0.70, "MILD_STRESS"),
    (0.50, "MODERATE_STRESS"),
    (0.30, "SEVERE_STRESS"),
    (0.05, "CRITICAL"),
    (0.00, "DEAD"),
]


def health_state_name(health):
    for threshold, name in HEALTH_STATE_THRESHOLDS:
        if health >= threshold:
            return name
    return "DEAD"


# --- health day <-> STATIC/ANIMATION timeline mapping ----------------------

def health_day_for_frame(frame):
    """Mirrors growth_factor_for_frame(): the animation always dramatises a
    full 0 -> DAYS_TO_MATURITY life regardless of SIMULATION_DAY, so growth
    and health share one timeline (requirement 17). SIMULATION_DAY is only
    used for STATIC mode, exactly like the existing growth system."""
    span_f = max(FRAME_MATURE - FRAME_GERMINATION, 1)
    frac = clamp((frame - FRAME_GERMINATION) / span_f)
    return frac * DAYS_TO_MATURITY


# v6: `day_for_frame` is the name section 5c (growth) and the animation
# baking loop (section 16) use - it's an alias for the exact same function.
# Earlier versions of this script only used this day-mapping for the HEALTH
# system; growth now uses it too, so a given animation frame always means
# exactly one simulated day for BOTH systems (no more "health thinks it's
# day 30 but growth thinks it's frame 200" mismatches).
day_for_frame = health_day_for_frame


# --- health -> geometry modifiers (requirement 6) --------------------------
HEALTH_GEOM_WEIGHT_BY_STRESS = {
    "DROUGHT": 1.00, "HEAT_STRESS": 1.00, "WATERLOGGING": 0.65,
    "COLD_STRESS": 0.55, "LIGHT_LOW": 0.45, "LIGHT_HIGH": 0.75,
    "PH_STRESS": 0.30, "EC_STRESS": 0.30, "HUMIDITY_STRESS": 0.40,
    "NONE": 0.50,
}


def compute_health_visual_modifiers(health, damage, dominant):
    """Turns (health, damage, dominant stress type) into the concrete knobs
    build_single_plant() uses to bend geometry - droop/curl amount, what
    fraction of leaves/branches are simply omitted, and how much flowers
    shrink/vanish. `severity` is 0 at full health, 1 when dead."""
    severity = clamp(1.0 - health)
    geom_weight = HEALTH_GEOM_WEIGHT_BY_STRESS.get(dominant, 0.5)

    droop_extra_deg = 50.0 * severity * geom_weight
    curl_extra = clamp(0.55 * severity * (1.0 if dominant in ("DROUGHT", "HEAT_STRESS") else 0.35))
    leaf_size_mult = lerp(1.0, 0.55, severity)
    leaf_drop_fraction = clamp(severity * 0.9 + damage * 0.35, 0.0, 0.88)
    branch_drop_fraction = clamp(severity * 0.75 + damage * 0.40, 0.0, 0.85)
    flower_count_mult = clamp(1.0 - severity * 1.3)
    flower_size_mult = clamp(1.0 - severity * 0.7, 0.25, 1.0)
    bloom_mult = clamp(1.0 - severity * 1.1)
    stem_droop_extra = clamp(severity ** 1.6, 0.0, 1.0)

    return {
        "droop_extra_deg": droop_extra_deg, "curl_extra": curl_extra,
        "leaf_size_mult": leaf_size_mult, "leaf_drop_fraction": leaf_drop_fraction,
        "branch_drop_fraction": branch_drop_fraction, "flower_count_mult": flower_count_mult,
        "flower_size_mult": flower_size_mult, "bloom_mult": bloom_mult,
        "stem_droop_extra": stem_droop_extra,
    }


def build_health_vis(sample):
    """Packages one health sample into everything the geometry/material code
    needs, or returns None for a plant that is indistinguishable from fully
    healthy - which guarantees the optimal-environment case renders exactly
    like the original v4 script (requirement 1)."""
    if sample is None:
        return None
    if sample["health"] >= 0.97 and sample["damage"] < 0.02 and sample["disease"] < 0.02:
        return None

    return {
        "health": sample["health"], "damage": sample["damage"], "dominant": sample["dominant"],
        "disease_intensity": sample["disease"],
        "disease_type": DISEASE_TYPE if (DISEASE_ENABLED and sample["disease"] > 0.02) else None,
        "health_bucket": _bucket(sample["health"], HEALTH_COLOR_BUCKETS),
        "damage_bucket": _bucket(sample["damage"], DAMAGE_COLOR_BUCKETS),
        "disease_bucket": _bucket(sample["disease"], DISEASE_COLOR_BUCKETS),
        "state_name": health_state_name(sample["health"]),
        "modifiers": compute_health_visual_modifiers(sample["health"], sample["damage"], sample["dominant"]),
    }


# ============================================================
# 5c. PLANT GROWTH TRAJECTORY  (environment-aware, day-by-day accumulation)
# ============================================================
# THIS SECTION IS THE MAIN FIX for "changing SCENARIO doesn't change the
# animation". See the big v6 explanation at the very top of this file for
# the full story; in short: this mirrors section 5b's day-by-day health
# simulation, but accumulates DEVELOPMENTAL PROGRESS instead of damage.
#
# WHAT YOU CAN TUNE HERE
# -----------------------
# Nothing in THIS section normally needs editing. The numbers that actually
# shape the response live in:
#   - section 2b (SCENARIO, STRESS_ONSET_DAY, SCENARIO_PRESETS)
#   - section 2c (ENVIRONMENT_TIMELINE, for custom experiments)
#   - section 4  (the *_OPTIMAL/_MIN/_MAX envelopes + the weights inside
#                 calculate_overall_growth_factor - how "harsh" a given
#                 sensor reading is considered)
#   - calculate_growth_rate_multiplier (section 5) - how strongly a harsh
#                 environment slows growth down (currently 0.30x..1.0x)
# This section just wires those numbers into a day-by-day integral instead
# of the old single multiplication, so edit THOSE, not this section.

def simulate_growth_trajectory(max_day, timeline_lookup):
    """Day-by-day integration of accumulated developmental progress, from
    day 0 to max_day, using the SAME timeline every health calculation
    already uses (environment_for_day / timeline_lookup, section 5b).
    Cheap pure-Python float arithmetic - same performance profile as
    simulate_health_trajectory, safe to call once per bake.

    NOTE: unlike health, this does NOT depend on any per-plant sensitivity
    (only the HEALTH system varies stress sensitivity per plant - see
    requirement 12 in the original design) - so a single shared trajectory
    is reused by every plant in the bed (see _get_cached_growth_trajectory
    below), instead of being recomputed per plant like health is.
    """
    max_day = max(0, int(math.ceil(max_day)))
    accumulated_days = 0.0   # running total of "effective developmental days"
    traj = {}
    for day in range(0, max_day + 1):
        env = environment_for_day(day, timeline_lookup)
        env_factor = calculate_overall_growth_factor(env)
        rate_mult = calculate_growth_rate_multiplier(env_factor)
        accumulated_days += rate_mult
        traj[day] = {
            "accumulated_days": accumulated_days,
            "env_factor": env_factor,
            "rate_mult": rate_mult,
        }
    return traj


def sample_growth(traj, day):
    if not traj:
        return {"accumulated_days": 0.0, "env_factor": 1.0, "rate_mult": 1.0}
    d = int(round(clamp(day, 0, max(traj.keys()))))
    return traj[d]


def growth_factor_from_accumulated_days(accumulated_days):
    """Converts total accumulated developmental days into the 0..1
    growth_factor via the exact same DAY_FRACTIONS -> STAGE_GROWTH_FACTORS
    curve the original script used for a single day (section 3). The ONLY
    difference from the old calculate_age_factor() is that
    `accumulated_days` here is a running day-by-day SUM of each day's own
    rate, not (SIMULATION_DAY * one constant rate). Under a constant
    environment the two are mathematically identical - 25 days at rate 1.0
    sums to 25, same as 25 x 1.0 - which is exactly why SCENARIO = "OPTIMAL"
    still looks pixel-identical to earlier versions of this script. Under a
    CHANGING environment they diverge, in exactly the way this update was
    meant to fix: days spent in good conditions are "banked" and are never
    un-earned by later stress."""
    eff = clamp(accumulated_days / max(DAYS_TO_MATURITY, 1e-6), 0.0, 1.5)
    return clamp(piecewise_linear(eff, list(zip(DAY_FRACTIONS, STAGE_GROWTH_FACTORS))))


_GROWTH_TRAJECTORY_CACHE = {"traj": None, "max_day_built": -1}


def _get_cached_growth_trajectory(max_day):
    """Builds the shared growth trajectory once per run (or extends it if a
    later call needs a day beyond what has already been simulated), then
    reuses it for every plant and every baked animation state - mirroring
    _get_cached_timeline()'s pattern just above in section 5b."""
    cache = _GROWTH_TRAJECTORY_CACHE
    max_day_i = max(0, int(math.ceil(max_day)))
    if cache["traj"] is None or max_day_i > cache["max_day_built"]:
        cache["traj"] = simulate_growth_trajectory(max_day_i, _get_cached_timeline())
        cache["max_day_built"] = max_day_i
    return cache["traj"]


def get_growth_and_quality_for_day(day):
    """THE single entry point for 'how developed / how big should the
    plant be on simulated day X' - used by BOTH run_static_mode() (section
    15) and run_animation_mode() (section 16) now, so the two modes can
    never disagree about what a given day looks like, and so a
    SCENARIO/ENVIRONMENT_TIMELINE edit affects BOTH modes identically.

    Returns (growth_factor, quality_factor):
      growth_factor  - 0..1 developmental stage (Germination..Mature), read
                       off the ACCUMULATED growth-rate integral up to `day`
                       (simulate_growth_trajectory above) rather than a
                       naive day/DAYS_TO_MATURITY ratio. This is what gives
                       the "grew normally for 25 days, then slowed down"
                       memory effect instead of a sudden jump or reset.
      quality_factor - 0.55..1.0 instantaneous size/density multiplier for
                       organs grown TODAY (see compute_quality_factor) - no
                       memory needed here: a plant in good conditions today
                       grows normal-size new leaves today, regardless of
                       yesterday's weather.

    If GROWTH_STAGE is set (an int 0-5), it always wins, exactly as before -
    useful for freezing a single fixed pose regardless of any environment
    settings, e.g. while tweaking leaf/flower geometry.
    """
    if GROWTH_STAGE is not None:
        idx = int(clamp(GROWTH_STAGE, 0, len(STAGE_GROWTH_FACTORS) - 1))
        gf = STAGE_GROWTH_FACTORS[idx]
        env_today = environment_for_day(day if day is not None else 0.0, _get_cached_timeline())
        quality = compute_quality_factor(calculate_overall_growth_factor(env_today))
        return gf, quality

    day = 0.0 if day is None else day
    traj = _get_cached_growth_trajectory(day)
    sample = sample_growth(traj, day)
    gf = growth_factor_from_accumulated_days(sample["accumulated_days"])
    quality = compute_quality_factor(sample["env_factor"])
    return gf, quality


def _environment_label_for_day(day):
    """Human-readable label for debug output ONLY - describes which "phase"
    of the configured scenario/timeline is active on this day. Purely
    cosmetic bookkeeping; environment_for_day() (section 5b) is always the
    actual source of truth for the numbers themselves - this function never
    influences growth or health, only what gets printed to the console."""
    if _ENV_TIMELINE_SOURCE == "manual":
        return "CUSTOM_TIMELINE"
    if _ENV_TIMELINE_SOURCE == "constant":
        return "OPTIMAL" if (not SCENARIO_ENABLED or SCENARIO == "OPTIMAL") else SCENARIO
    # _ENV_TIMELINE_SOURCE == "scenario": the automatic 2-step
    # SCENARIO/STRESS_ONSET_DAY timeline from section 2b.
    return "OPTIMAL (pre-onset)" if day < STRESS_ONSET_DAY else SCENARIO


def _print_growth_health_debug(day, frame=None, indent="  "):
    """Compact per-state debug block, in the shape requested when this
    feature was built: Frame / Day / Environment / Environment Factor /
    Growth Factor / Health / Stage. Used by run_animation_mode() (section
    16) once per baked state, so you can scrub the printed log and see
    exactly when the environment changes and how growth/health respond -
    e.g. compare the "Day: 24.0" block against the "Day: 27.0" block right
    after STRESS_ONSET_DAY to confirm the environment (and therefore growth
    rate and health) actually changed where you expect."""
    if not DEBUG_HEALTH:
        return
    env = environment_for_day(day, _get_cached_timeline())
    env_factor = calculate_overall_growth_factor(env)
    gf, quality = get_growth_and_quality_for_day(day)
    stage = get_stage_name(gf)
    label = _environment_label_for_day(day)

    print(f"{indent}Frame: {frame if frame is not None else 'N/A (static)'}")
    print(f"{indent}Day: {day:.1f}")
    print(f"{indent}Environment: {label}")
    print(f"{indent}Environment Factor: {env_factor:.3f}")
    print(f"{indent}Growth Factor: {gf:.3f}")
    if HEALTH_ENABLED:
        params0 = resolve_plant_params(0)
        sample = get_plant_health_sample(params0['seed'], day)
        print(f"{indent}Health: {sample['health']:.3f}  "
              f"(Damage: {sample['damage']:.3f}, Stress: {sample['stress']:.3f}, "
              f"Dominant: {sample['dominant']})")
    print(f"{indent}Stage: {stage}")
    print(f"{indent}Quality Factor (size/density): {quality:.3f}")


# ---- quick-inspection globals (informational only) ------------------------
# Nothing else in this script reads these three - they exist purely so you
# can select "Run Script" and immediately eyeball SIMULATION_DAY's numbers
# (e.g. in Blender's Python console / a variable watch) without calling any
# function yourself. Computed LAST in this file's config/calculation chain,
# now that the full environment-timeline-aware pipeline above is completely
# defined (this is also why they moved here from section 5 - see the NOTE
# left in section 5 explaining the relocation).
ENVIRONMENT_FACTOR = calculate_overall_growth_factor(
    environment_for_day(SIMULATION_DAY, _get_cached_timeline()))
GROWTH_FACTOR, QUALITY_FACTOR = get_growth_and_quality_for_day(SIMULATION_DAY)


# ============================================================
# 6. CLEANUP  (fixes the v3 datablock leak)
# ============================================================

def _remove_collection_tree(coll):
    for child in list(coll.children):
        _remove_collection_tree(child)
    for obj in list(coll.objects):
        try:
            bpy.data.objects.remove(obj, do_unlink=True)
        except Exception:
            pass
    try:
        bpy.data.collections.remove(coll)
    except Exception:
        pass


def _purge_orphans():
    """Remove zero-user datablocks this script created. v3 never did this,
    which is why memory climbed every frame."""
    for store in (bpy.data.meshes, bpy.data.curves, bpy.data.materials,
                  bpy.data.lights, bpy.data.cameras):
        for block in list(store):
            if block.name.startswith(GEN_PREFIX) and block.users == 0:
                try:
                    store.remove(block)
                except Exception:
                    pass


def cleanup_previous():
    """Full reset before a run: unregister handlers, delete generated
    collections and objects, then purge the datablocks they owned."""
    unregister_growth_handler()
    for name in (COLLECTION_NAME, "GrowthController"):
        coll = bpy.data.collections.get(name)
        if coll is not None:
            _remove_collection_tree(coll)
    _purge_orphans()
    _MATERIAL_CACHE.clear()
    _LEAF_GEO_CACHE.clear()
    _FLOWER_GEO_CACHE.clear()
    _TIMELINE_CACHE["lookup"] = None
    _GROWTH_TRAJECTORY_CACHE["traj"] = None
    _GROWTH_TRAJECTORY_CACHE["max_day_built"] = -1


def _new_collection(name, parent=None):
    coll = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(coll)
    return coll


# ============================================================
# 7. MATERIALS
# ============================================================
# Built ONCE per run per distinct look and shared by every plant/state that
# needs that exact look. v3 rebuilt all of these on every single frame.

_MATERIAL_CACHE = {}


def _organ_coord_nodes(nt, loc=(-1750, 0)):
    """
    Rebuilds each organ's LOCAL coordinate vector and its per-organ random
    value from the two baked UV layers (see the module docstring for why
    UVs are used here instead of Object Info > Random).
    Returns (local_vector_socket, local_x_socket, random_socket).
    """
    uv_xy = nt.nodes.new("ShaderNodeUVMap")
    uv_xy.location = loc
    uv_xy.uv_map = UV_LOCAL_XY

    uv_zr = nt.nodes.new("ShaderNodeUVMap")
    uv_zr.location = (loc[0], loc[1] - 180)
    uv_zr.uv_map = UV_LOCAL_ZR

    sep_xy = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_xy.location = (loc[0] + 190, loc[1])
    nt.links.new(uv_xy.outputs["UV"], sep_xy.inputs["Vector"])

    sep_zr = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_zr.location = (loc[0] + 190, loc[1] - 180)
    nt.links.new(uv_zr.outputs["UV"], sep_zr.inputs["Vector"])

    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    comb.location = (loc[0] + 380, loc[1] - 60)
    nt.links.new(sep_xy.outputs["X"], comb.inputs["X"])
    nt.links.new(sep_xy.outputs["Y"], comb.inputs["Y"])
    nt.links.new(sep_zr.outputs["X"], comb.inputs["Z"])

    return comb.outputs["Vector"], sep_xy.outputs["X"], sep_zr.outputs["Y"]


def _random_offset(nt, coord_socket, rand_socket, offset_scale, loc=(-1150, -420)):
    """coord + (random * offset_scale) on all three axes, so organs sharing
    one material still sample different points in noise space."""
    scaled = nt.nodes.new("ShaderNodeMath")
    scaled.location = loc
    scaled.operation = 'MULTIPLY'
    scaled.inputs[1].default_value = offset_scale
    nt.links.new(rand_socket, scaled.inputs[0])

    vec = nt.nodes.new("ShaderNodeCombineXYZ")
    vec.location = (loc[0] + 180, loc[1])
    nt.links.new(scaled.outputs[0], vec.inputs["X"])
    nt.links.new(scaled.outputs[0], vec.inputs["Y"])
    nt.links.new(scaled.outputs[0], vec.inputs["Z"])

    add = nt.nodes.new("ShaderNodeVectorMath")
    add.location = (loc[0] + 360, loc[1])
    add.operation = 'ADD'
    nt.links.new(coord_socket, add.inputs[0])
    nt.links.new(vec.outputs["Vector"], add.inputs[1])
    return add.outputs["Vector"]


def _mix_rgba(nt, fac_socket, color_a, color_b, loc):
    """Blends two colours by fac_socket (0 -> color_a, 1 -> color_b). Either
    colour can be a plain RGBA tuple or an existing output socket.

    Blender 4.x replaced ShaderNodeMixRGB with the generic ShaderNodeMix
    (data_type='RGBA'), whose socket names differ ("A"/"B" vs "Color1"/
    "Color2"). Both are tried so this works on 3.6, 4.x and 5.x alike."""
    try:
        node = nt.nodes.new("ShaderNodeMix")
        node.data_type = 'RGBA'
        in_a, in_b = node.inputs["A"], node.inputs["B"]
        in_fac, out_res = node.inputs["Factor"], node.outputs["Result"]
    except Exception:
        node = nt.nodes.new("ShaderNodeMixRGB")
        in_a, in_b = node.inputs["Color1"], node.inputs["Color2"]
        in_fac, out_res = node.inputs["Fac"], node.outputs["Color"]

    node.location = loc
    if isinstance(color_a, tuple):
        in_a.default_value = color_a
    else:
        nt.links.new(color_a, in_a)
    if isinstance(color_b, tuple):
        in_b.default_value = color_b
    else:
        nt.links.new(color_b, in_b)
    nt.links.new(fac_socket, in_fac)
    return out_res


def make_material(name, color, roughness=0.55):
    """Plain single-colour material (stems, petioles, stamens)."""
    mat = bpy.data.materials.new(GEN_PREFIX + name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = roughness
    mat.diffuse_color = color
    return mat


def make_leaf_material(color_dark=None, color_light=None, vein_color=None, name="PlantLeaf",
                       disease_type=None, disease_intensity=0.0):
    """Mottling + midrib/secondary veins + surface bump, driven by the baked
    organ-local coordinates (X across the blade, Y base->tip).

    disease_type / disease_intensity optionally layer a simulated leaf-spot
    or powdery-mildew pattern on top (section 5b). Both are ordinary Python
    floats baked into fixed node values at material-build time - since a
    given material instance always represents one plant at one baked state,
    there is no need for a live shader input here."""
    color_dark = color_dark or LEAF_COLOR_DARK
    color_light = color_light or LEAF_COLOR_LIGHT
    vein_color = vein_color or LEAF_COLOR_VEIN

    mat = bpy.data.materials.new(GEN_PREFIX + name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.4

    local_vec, local_x, rand_sock = _organ_coord_nodes(nt, loc=(-1750, 120))
    randomized = _random_offset(nt, local_vec, rand_sock,
                                LEAF_TEXTURE_VARIATION_SCALE, loc=(-1150, -520))

    # 1. colour mottling
    noise_col = nt.nodes.new("ShaderNodeTexNoise")
    noise_col.location = (-950, 280)
    noise_col.inputs["Scale"].default_value = LEAF_MOTTLE_SCALE
    noise_col.inputs["Detail"].default_value = 8.0
    nt.links.new(randomized, noise_col.inputs["Vector"])

    # 2a. central midrib, locked to the blade's own X = 0 centreline
    midrib_abs = nt.nodes.new("ShaderNodeMath")
    midrib_abs.location = (-950, 60)
    midrib_abs.operation = 'ABSOLUTE'
    nt.links.new(local_x, midrib_abs.inputs[0])

    midrib_mask = nt.nodes.new("ShaderNodeMath")
    midrib_mask.location = (-750, 60)
    midrib_mask.operation = 'LESS_THAN'
    midrib_mask.inputs[1].default_value = LEAF_MIDRIB_WIDTH
    nt.links.new(midrib_abs.outputs[0], midrib_mask.inputs[0])

    # 2b. secondary veins from Voronoi cell edges
    vein_voronoi = nt.nodes.new("ShaderNodeTexVoronoi")
    vein_voronoi.location = (-950, -160)
    vein_voronoi.inputs["Scale"].default_value = LEAF_VEIN_CELL_SCALE
    if hasattr(vein_voronoi, "feature"):
        vein_voronoi.feature = 'DISTANCE_TO_EDGE'
    nt.links.new(randomized, vein_voronoi.inputs["Vector"])

    vein_mask_fine = nt.nodes.new("ShaderNodeMath")
    vein_mask_fine.location = (-750, -160)
    vein_mask_fine.operation = 'LESS_THAN'
    vein_mask_fine.inputs[1].default_value = LEAF_VEIN_WIDTH
    nt.links.new(vein_voronoi.outputs["Distance"], vein_mask_fine.inputs[0])

    vein_mask = nt.nodes.new("ShaderNodeMath")
    vein_mask.location = (-550, -50)
    vein_mask.operation = 'MAXIMUM'
    nt.links.new(midrib_mask.outputs[0], vein_mask.inputs[0])
    nt.links.new(vein_mask_fine.outputs[0], vein_mask.inputs[1])

    vein_fac_push = nt.nodes.new("ShaderNodeMath")
    vein_fac_push.location = (-350, 160)
    vein_fac_push.operation = 'MULTIPLY'
    vein_fac_push.inputs[1].default_value = 0.97
    nt.links.new(vein_mask.outputs[0], vein_fac_push.inputs[0])

    combined_fac = nt.nodes.new("ShaderNodeMath")
    combined_fac.location = (-150, 230)
    combined_fac.operation = 'MAXIMUM'
    nt.links.new(noise_col.outputs["Fac"], combined_fac.inputs[0])
    nt.links.new(vein_fac_push.outputs[0], combined_fac.inputs[1])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (50, 230)
    cr = ramp.color_ramp
    cr.elements[0].position = 0.30
    cr.elements[0].color = color_dark
    cr.elements[1].position = 0.68
    cr.elements[1].color = color_light
    cr.elements.new(0.92).color = vein_color
    nt.links.new(combined_fac.outputs[0], ramp.inputs["Fac"])

    base_color_socket = ramp.outputs["Color"]

    # 2c. optional simulated disease overlay (section 5b)
    if disease_type and disease_intensity > 0.001:
        intensity = clamp(disease_intensity)
        if disease_type == "LEAF_SPOT":
            spot_scale = lerp(35.0, 130.0, intensity)
            spot_thresh = lerp(0.10, 0.28, intensity)

            spot_vor = nt.nodes.new("ShaderNodeTexVoronoi")
            spot_vor.location = (-950, -680)
            spot_vor.inputs["Scale"].default_value = spot_scale
            nt.links.new(randomized, spot_vor.inputs["Vector"])

            spot_core = nt.nodes.new("ShaderNodeMath")
            spot_core.location = (-700, -680)
            spot_core.operation = 'LESS_THAN'
            spot_core.inputs[1].default_value = spot_thresh
            nt.links.new(spot_vor.outputs["Distance"], spot_core.inputs[0])

            halo_outer = nt.nodes.new("ShaderNodeMath")
            halo_outer.location = (-700, -820)
            halo_outer.operation = 'LESS_THAN'
            halo_outer.inputs[1].default_value = spot_thresh + 0.09
            nt.links.new(spot_vor.outputs["Distance"], halo_outer.inputs[0])

            halo_ring = nt.nodes.new("ShaderNodeMath")
            halo_ring.location = (-500, -750)
            halo_ring.operation = 'SUBTRACT'
            nt.links.new(halo_outer.outputs[0], halo_ring.inputs[0])
            nt.links.new(spot_core.outputs[0], halo_ring.inputs[1])

            with_halo = _mix_rgba(nt, halo_ring.outputs[0], base_color_socket,
                                  (0.55, 0.45, 0.12, 1.0), loc=(-300, -700))
            base_color_socket = _mix_rgba(nt, spot_core.outputs[0], with_halo,
                                          (0.15, 0.09, 0.05, 1.0), loc=(-100, -700))

        elif disease_type == "POWDERY_MILDEW":
            mildew_noise = nt.nodes.new("ShaderNodeTexNoise")
            mildew_noise.location = (-950, -680)
            mildew_noise.inputs["Scale"].default_value = 18.0
            mildew_noise.inputs["Detail"].default_value = 3.0
            nt.links.new(randomized, mildew_noise.inputs["Vector"])

            mildew_mask = nt.nodes.new("ShaderNodeMath")
            mildew_mask.location = (-700, -680)
            mildew_mask.operation = 'GREATER_THAN'
            mildew_mask.inputs[1].default_value = clamp(1.0 - 0.85 * intensity)
            nt.links.new(mildew_noise.outputs["Fac"], mildew_mask.inputs[0])

            base_color_socket = _mix_rgba(nt, mildew_mask.outputs[0], base_color_socket,
                                          (0.80, 0.80, 0.72, 1.0), loc=(-450, -700))

    nt.links.new(base_color_socket, bsdf.inputs["Base Color"])

    # 3. surface bump
    noise_bump = nt.nodes.new("ShaderNodeTexNoise")
    noise_bump.location = (-950, -430)
    noise_bump.inputs["Scale"].default_value = 400.0
    noise_bump.inputs["Detail"].default_value = 6.0
    nt.links.new(randomized, noise_bump.inputs["Vector"])

    combine_bump = nt.nodes.new("ShaderNodeMath")
    combine_bump.location = (-350, -300)
    combine_bump.operation = 'MAXIMUM'
    nt.links.new(noise_bump.outputs["Fac"], combine_bump.inputs[0])
    nt.links.new(vein_mask.outputs[0], combine_bump.inputs[1])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (-150, -300)
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.0006
    nt.links.new(combine_bump.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    mat.diffuse_color = color_dark
    return mat


def make_flower_material(color=None, name="PlantFlower"):
    """Radial throat-to-tip gradient plus a fine petal bump."""
    color = color or FLOWER_COLOR

    mat = bpy.data.materials.new(GEN_PREFIX + name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.35

    local_vec, _local_x, rand_sock = _organ_coord_nodes(nt, loc=(-1500, 150))

    radial_len = nt.nodes.new("ShaderNodeVectorMath")
    radial_len.location = (-800, 220)
    radial_len.operation = 'LENGTH'
    nt.links.new(local_vec, radial_len.inputs[0])

    radial_scale = nt.nodes.new("ShaderNodeMath")
    radial_scale.location = (-600, 220)
    radial_scale.operation = 'MULTIPLY'
    radial_scale.inputs[1].default_value = FLOWER_THROAT_SCALE
    nt.links.new(radial_len.outputs["Value"], radial_scale.inputs[0])

    radial_ramp = nt.nodes.new("ShaderNodeValToRGB")
    radial_ramp.location = (-400, 220)
    radial_ramp.color_ramp.elements[0].position = 0.0
    radial_ramp.color_ramp.elements[0].color = (0.62, 0.55, 0.30, 1.0)
    radial_ramp.color_ramp.elements[1].position = 0.45
    radial_ramp.color_ramp.elements[1].color = color
    nt.links.new(radial_scale.outputs[0], radial_ramp.inputs["Fac"])
    nt.links.new(radial_ramp.outputs["Color"], bsdf.inputs["Base Color"])

    randomized = _random_offset(nt, local_vec, rand_sock,
                                FLOWER_TEXTURE_VARIATION_SCALE, loc=(-1000, -350))

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.location = (-600, -350)
    noise.inputs["Scale"].default_value = 60.0
    noise.inputs["Detail"].default_value = 4.0
    nt.links.new(randomized, noise.inputs["Vector"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (-400, -350)
    bump.inputs["Strength"].default_value = 0.25
    bump.inputs["Distance"].default_value = 0.0004
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    mat.diffuse_color = color
    return mat


def make_soil_material():
    """Dark potting mix with light flecks and a rough surface."""
    mat = bpy.data.materials.new(GEN_PREFIX + "Soil")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.95

    texco = nt.nodes.new("ShaderNodeTexCoord")
    texco.location = (-1150, 0)

    grain = nt.nodes.new("ShaderNodeTexNoise")
    grain.location = (-900, 220)
    grain.inputs["Scale"].default_value = 60.0
    grain.inputs["Detail"].default_value = 10.0

    grain_amt = nt.nodes.new("ShaderNodeMath")
    grain_amt.location = (-680, 260)
    grain_amt.operation = 'MULTIPLY'
    grain_amt.inputs[1].default_value = 0.55

    fleck = nt.nodes.new("ShaderNodeTexVoronoi")
    fleck.location = (-900, -40)
    fleck.inputs["Scale"].default_value = 180.0

    dots = nt.nodes.new("ShaderNodeMath")
    dots.location = (-680, 0)
    dots.operation = 'LESS_THAN'
    dots.inputs[1].default_value = 0.12

    combine = nt.nodes.new("ShaderNodeMath")
    combine.location = (-480, 140)
    combine.operation = 'MAXIMUM'

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-300, 140)
    cr = ramp.color_ramp
    cr.elements[0].position = 0.0
    cr.elements[0].color = (0.035, 0.026, 0.020, 1.0)
    cr.elements[1].position = 1.0
    cr.elements[1].color = (0.78, 0.77, 0.72, 1.0)
    cr.elements.new(0.55).color = (0.11, 0.085, 0.06, 1.0)
    cr.elements.new(0.90).color = (0.32, 0.28, 0.24, 1.0)

    bump_noise = nt.nodes.new("ShaderNodeTexNoise")
    bump_noise.location = (-900, -300)
    bump_noise.inputs["Scale"].default_value = 55.0
    bump_noise.inputs["Detail"].default_value = 12.0

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (-480, -300)
    bump.inputs["Strength"].default_value = 0.7
    bump.inputs["Distance"].default_value = 0.004

    nt.links.new(texco.outputs["Object"], grain.inputs["Vector"])
    nt.links.new(texco.outputs["Object"], fleck.inputs["Vector"])
    nt.links.new(texco.outputs["Object"], bump_noise.inputs["Vector"])
    nt.links.new(grain.outputs["Fac"], grain_amt.inputs[0])
    nt.links.new(fleck.outputs["Distance"], dots.inputs[0])
    nt.links.new(grain_amt.outputs[0], combine.inputs[0])
    nt.links.new(dots.outputs[0], combine.inputs[1])
    nt.links.new(combine.outputs[0], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bump_noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    mat.diffuse_color = (0.06, 0.045, 0.035, 1.0)
    return mat


def get_default_materials():
    """The five plant material slots, in MAT_* order. Created once."""
    mats = _MATERIAL_CACHE.get("default")
    if mats is None:
        mats = [
            make_material("PlantStem", STEM_COLOR, 0.55),
            make_material("PlantPetiole", PETIOLE_COLOR, 0.55),
            make_leaf_material(),
            make_flower_material(),
            make_material("FlowerStamen", STAMEN_COLOR, 0.4),
        ]
        _MATERIAL_CACHE["default"] = mats
    return mats


def get_soil_material():
    mat = _MATERIAL_CACHE.get("soil")
    if mat is None:
        mat = make_soil_material()
        _MATERIAL_CACHE["soil"] = mat
    return mat


# --- health-driven colour blending (section 5b / requirement 13) ----------
NECROSIS_COLOR     = (0.10, 0.06, 0.03, 1.0)
DEAD_LEAF_COLOR    = (0.17, 0.14, 0.10, 1.0)
DEAD_STEM_COLOR    = (0.15, 0.11, 0.08, 1.0)
FADED_FLOWER_COLOR = (0.55, 0.42, 0.40, 1.0)

STRESS_TARGET_COLORS = {
    "DROUGHT":         {"leaf_dark": (0.16, 0.13, 0.035, 1.0), "leaf_light": (0.44, 0.35, 0.09, 1.0), "leaf_vein": (0.55, 0.40, 0.15, 1.0)},
    "WATERLOGGING":    {"leaf_dark": (0.09, 0.13, 0.05, 1.0), "leaf_light": (0.47, 0.47, 0.19, 1.0), "leaf_vein": (0.55, 0.53, 0.30, 1.0)},
    "HEAT_STRESS":     {"leaf_dark": (0.14, 0.08, 0.03, 1.0), "leaf_light": (0.35, 0.19, 0.06, 1.0), "leaf_vein": (0.42, 0.27, 0.10, 1.0)},
    "COLD_STRESS":     {"leaf_dark": (0.08, 0.11, 0.10, 1.0), "leaf_light": (0.29, 0.31, 0.26, 1.0), "leaf_vein": (0.36, 0.37, 0.31, 1.0)},
    "LIGHT_LOW":       {"leaf_dark": (0.045, 0.11, 0.04, 1.0), "leaf_light": (0.19, 0.33, 0.15, 1.0), "leaf_vein": (0.45, 0.50, 0.30, 1.0)},
    "LIGHT_HIGH":      {"leaf_dark": (0.15, 0.10, 0.03, 1.0), "leaf_light": (0.39, 0.28, 0.08, 1.0), "leaf_vein": (0.46, 0.35, 0.12, 1.0)},
    "PH_STRESS":       {"leaf_dark": (0.13, 0.14, 0.035, 1.0), "leaf_light": (0.49, 0.47, 0.14, 1.0), "leaf_vein": (0.56, 0.53, 0.25, 1.0)},
    "EC_STRESS":       {"leaf_dark": (0.13, 0.14, 0.035, 1.0), "leaf_light": (0.49, 0.47, 0.14, 1.0), "leaf_vein": (0.56, 0.53, 0.25, 1.0)},
    "HUMIDITY_STRESS": {"leaf_dark": (0.10, 0.13, 0.06, 1.0), "leaf_light": (0.40, 0.42, 0.20, 1.0), "leaf_vein": (0.50, 0.48, 0.28, 1.0)},
    "NONE":            {"leaf_dark": LEAF_COLOR_DARK, "leaf_light": LEAF_COLOR_LIGHT, "leaf_vein": LEAF_COLOR_VEIN},
}


def compute_leaf_colors_for_health(base_dark, base_light, base_vein, health, damage, dominant):
    """Two-stage blend: healthy -> the dominant stress's characteristic tone
    as health falls, then further toward dark necrotic/dead brown as damage
    (or very low health) increases. This is what makes drought look
    different from waterlogging, heat, cold, etc (requirement 4)."""
    target = STRESS_TARGET_COLORS.get(dominant, STRESS_TARGET_COLORS["NONE"])
    t_stress = clamp((1.0 - health) / 0.6)
    dark = _lerp_color(base_dark, target["leaf_dark"], t_stress)
    light = _lerp_color(base_light, target["leaf_light"], t_stress)
    vein = _lerp_color(base_vein, target["leaf_vein"], t_stress)

    t_necrosis = clamp(max(damage, (1.0 - health - 0.35) / 0.65))
    dark = _lerp_color(dark, NECROSIS_COLOR, t_necrosis * 0.85)
    light = _lerp_color(light, DEAD_LEAF_COLOR, t_necrosis * 0.90)
    vein = _lerp_color(vein, NECROSIS_COLOR, t_necrosis * 0.70)
    return dark, light, vein


def compute_stem_color_for_health(base_color, health, damage):
    t = clamp((1.0 - health) * 0.6 + damage * 0.6)
    return _lerp_color(base_color, DEAD_STEM_COLOR, t)


def compute_flower_color_for_health(base_color, health):
    t = clamp((1.0 - health) * 1.2)
    return _lerp_color(base_color, FADED_FLOWER_COLOR, t)


def get_plant_materials(index, override, health_vis=None):
    """Per-plant colour overrides AND per-plant-per-state health colours,
    cached so each distinct combination is built once and re-used by every
    baked state / plant that needs the same look."""
    if health_vis is None:
        if not override:
            return get_default_materials()

        key = ("plant", index)
        mats = _MATERIAL_CACHE.get(key)
        if mats is not None:
            return mats

        mats = list(get_default_materials())

        if 'stem_color' in override or 'petiole_color' in override:
            stem_col = override.get('stem_color', STEM_COLOR)
            petiole_col = override.get('petiole_color', stem_col)
            mats[MAT_STEM] = make_material(f"PlantStem_{index}", stem_col, 0.55)
            mats[MAT_PETIOLE] = make_material(f"PlantPetiole_{index}", petiole_col, 0.55)

        if any(k in override for k in ('leaf_color_dark', 'leaf_color_light', 'leaf_color_vein')):
            mats[MAT_LEAF] = make_leaf_material(
                override.get('leaf_color_dark'), override.get('leaf_color_light'),
                override.get('leaf_color_vein'), name=f"PlantLeaf_{index}")

        if 'flower_color' in override:
            mats[MAT_FLOWER] = make_flower_material(
                override['flower_color'], name=f"PlantFlower_{index}")

        if 'stamen_color' in override:
            mats[MAT_STAMEN] = make_material(
                f"FlowerStamen_{index}", override['stamen_color'], 0.4)

        _MATERIAL_CACHE[key] = mats
        return mats

    # --- health-aware path -------------------------------------------------
    key = ("health", index, health_vis['health_bucket'], health_vis['damage_bucket'],
           health_vis['dominant'], health_vis.get('disease_type'), health_vis.get('disease_bucket'))
    mats = _MATERIAL_CACHE.get(key)
    if mats is not None:
        return mats

    baseline = get_plant_materials(index, override, None)

    base_dark = override.get('leaf_color_dark', LEAF_COLOR_DARK)
    base_light = override.get('leaf_color_light', LEAF_COLOR_LIGHT)
    base_vein = override.get('leaf_color_vein', LEAF_COLOR_VEIN)
    base_stem = override.get('stem_color', STEM_COLOR)
    base_petiole = override.get('petiole_color', base_stem)
    base_flower = override.get('flower_color', FLOWER_COLOR)

    dark, light, vein = compute_leaf_colors_for_health(
        base_dark, base_light, base_vein,
        health_vis['health'], health_vis['damage'], health_vis['dominant'])
    stem_col = compute_stem_color_for_health(base_stem, health_vis['health'], health_vis['damage'])
    petiole_col = compute_stem_color_for_health(base_petiole, health_vis['health'], health_vis['damage'])
    flower_col = compute_flower_color_for_health(base_flower, health_vis['health'])

    suffix = f"{index}_{health_vis['health_bucket']:.2f}_{health_vis['damage_bucket']:.2f}_{health_vis['dominant']}"
    mats = [
        make_material(f"StemH_{suffix}", stem_col, 0.6),
        make_material(f"PetioleH_{suffix}", petiole_col, 0.6),
        make_leaf_material(dark, light, vein, name=f"LeafH_{suffix}",
                           disease_type=health_vis.get('disease_type'),
                           disease_intensity=health_vis.get('disease_intensity', 0.0)),
        make_flower_material(flower_col, name=f"FlowerH_{suffix}"),
        baseline[MAT_STAMEN],
    ]
    _MATERIAL_CACHE[key] = mats
    return mats


# ============================================================
# 8. GEOMETRY ACCUMULATOR  (one mesh per plant)
# ============================================================

def _smooth_polyline(points, subdiv):
    """Catmull-Rom resample, replacing v3's NURBS + resolution_u=12."""
    pts = [Vector(p) for p in points]
    if subdiv <= 1 or len(pts) < 3:
        return pts
    padded = [pts[0]] + pts + [pts[-1]]
    out = []
    for i in range(len(pts) - 1):
        p0, p1, p2, p3 = padded[i], padded[i + 1], padded[i + 2], padded[i + 3]
        for s in range(subdiv):
            t = s / subdiv
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2.0 * p1)
                              + (-p0 + p2) * t
                              + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                              + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3))
    out.append(pts[-1])
    return out


def _resample_scalars(values, n):
    if n <= 1 or len(values) == 1:
        return [values[0]] * max(n, 1)
    out = []
    last = len(values) - 1
    for i in range(n):
        f = i / (n - 1) * last
        j = min(int(f), last - 1)
        out.append(values[j] + (values[j + 1] - values[j]) * (f - j))
    return out


def _tube_frames(pts):
    """Rotation-minimising frames along a polyline, so tubes do not twist."""
    n = len(pts)
    tangents = []
    for i in range(n):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        if t.length < 1e-12:
            t = Vector((0.0, 0.0, 1.0))
        tangents.append(t.normalized())

    normals = [safe_perp(tangents[0])]
    for i in range(1, n):
        prev, cur = tangents[i - 1], tangents[i]
        axis = prev.cross(cur)
        if axis.length < 1e-9:
            normals.append(normals[-1])
        else:
            ang = math.atan2(axis.length, prev.dot(cur))
            normals.append((Matrix.Rotation(ang, 3, axis.normalized()) @ normals[-1]))
    return tangents, normals


class PlantMesh:
    """Accumulates one plant's entire geometry, then hands it to Blender as a
    single mesh datablock."""

    __slots__ = ("verts", "faces", "face_mats", "ax", "ay", "az", "rnd")

    def __init__(self):
        self.verts = []
        self.faces = []
        self.face_mats = []
        self.ax = []       # organ-local x  -> UV0.u
        self.ay = []       # organ-local y  -> UV0.v
        self.az = []       # organ-local z  -> UV1.u
        self.rnd = []      # per-organ random -> UV1.v

    # -- stalks -----------------------------------------------------------
    def add_tube(self, points, radii_frac, base_radius, mat_index,
                 segments=TUBE_SEGMENTS, subdiv=TUBE_SUBDIV_SHORT, cap=TUBE_CAPS):
        if base_radius <= 0.0 or len(points) < 2:
            return
        pts = _smooth_polyline(points, subdiv)
        n = len(pts)
        radii = [max(r * base_radius, 1e-6) for r in _resample_scalars(list(radii_frac), n)]
        tangents, normals = _tube_frames(pts)

        base = len(self.verts)
        for i in range(n):
            t = tangents[i]
            nv = normals[i] - t * normals[i].dot(t)
            if nv.length < 1e-9:
                nv = safe_perp(t)
            nv.normalize()
            bv = t.cross(nv)
            r = radii[i]
            c = pts[i]
            for s in range(segments):
                a = 2.0 * math.pi * s / segments
                p = c + (nv * math.cos(a) + bv * math.sin(a)) * r
                self.verts.append((p.x, p.y, p.z))
                self.ax.append(0.0)
                self.ay.append(0.0)
                self.az.append(0.0)
                self.rnd.append(0.0)

        for i in range(n - 1):
            a0 = base + i * segments
            b0 = base + (i + 1) * segments
            for s in range(segments):
                s2 = (s + 1) % segments
                self.faces.append((a0 + s, a0 + s2, b0 + s2, b0 + s))
                self.face_mats.append(mat_index)

        if cap and segments >= 3:
            self.faces.append(tuple(reversed(range(base, base + segments))))
            self.face_mats.append(mat_index)
            tip = base + (n - 1) * segments
            self.faces.append(tuple(range(tip, tip + segments)))
            self.face_mats.append(mat_index)

    # -- leaves / flowers -------------------------------------------------
    def add_organ(self, verts_unit, faces, face_mats, world_m, local_m, rand):
        """`verts_unit` is cached unit-size geometry. `local_m` scales it to
        its real size (those coordinates get baked into the UVs so the shader
        still sees true organ-local millimetres), `world_m` then places it in
        plant space."""
        base = len(self.verts)
        for v in verts_unit:
            lv = local_m @ Vector(v)
            wv = world_m @ lv
            self.verts.append((wv.x, wv.y, wv.z))
            self.ax.append(lv.x)
            self.ay.append(lv.y)
            self.az.append(lv.z)
            self.rnd.append(rand)
        for f, m in zip(faces, face_mats):
            self.faces.append(tuple(base + i for i in f))
            self.face_mats.append(m)

    def vert_count(self):
        return len(self.verts)


def build_mesh_datablock(name, pm, materials):
    """Turns a PlantMesh into a real mesh, including the two baked UV layers."""
    mesh = bpy.data.meshes.new(GEN_PREFIX + name)
    mesh.from_pydata(pm.verts, [], pm.faces)
    for mat in materials:
        mesh.materials.append(mat)
    mesh.validate(verbose=False)

    polys = mesh.polygons
    if len(polys) == len(pm.face_mats):
        polys.foreach_set("material_index", pm.face_mats)
    else:  # validate() dropped something - fall back to a safe loop
        for poly, mi in zip(polys, pm.face_mats):
            poly.material_index = mi

    try:
        polys.foreach_set("use_smooth", [True] * len(polys))
    except Exception:
        try:
            mesh.shade_smooth()
        except Exception:
            pass

    n_loops = len(mesh.loops)
    if n_loops:
        loop_verts = [0] * n_loops
        mesh.loops.foreach_get("vertex_index", loop_verts)
        ax, ay, az, rnd = pm.ax, pm.ay, pm.az, pm.rnd
        flat_xy = [0.0] * (n_loops * 2)
        flat_zr = [0.0] * (n_loops * 2)
        for i, v in enumerate(loop_verts):
            j = i * 2
            flat_xy[j] = ax[v]
            flat_xy[j + 1] = ay[v]
            flat_zr[j] = az[v]
            flat_zr[j + 1] = rnd[v]
        mesh.uv_layers.new(name=UV_LOCAL_XY).data.foreach_set("uv", flat_xy)
        mesh.uv_layers.new(name=UV_LOCAL_ZR).data.foreach_set("uv", flat_zr)

    mesh.update()
    return mesh


# ============================================================
# 9. ORGAN GEOMETRY (cached, unit-sized)
# ============================================================

_LEAF_GEO_CACHE = {}
_FLOWER_GEO_CACHE = {}


def _build_leaf_geometry(rng):
    """Unit-length blade: base at origin, tip at +Y, X = across the blade."""
    wr = LEAF_WIDTH_RATIO * rng.uniform(0.9, 1.1)
    right = [(x * wr, y) for (x, y) in LEAF_HALF_OUTLINE]
    left = [(-x, y) for (x, y) in reversed(right[:-1])]
    outline = right + left
    half_w = max(x for x, _ in right)

    verts = []
    for (x, y) in [(0.0, 0.32)] + outline:
        z = (-LEAF_CURL * (x / max(half_w, 1e-9)) ** 2
             - LEAF_DROOP * max(y, 0.0) ** 2)
        verts.append((x, y, z))

    n = len(outline)
    faces = [(0, i, i + 1) for i in range(1, n)] + [(0, n, 1)]
    return verts, faces, [MAT_LEAF] * len(faces)


def get_leaf_geometry(variant):
    geo = _LEAF_GEO_CACHE.get(variant)
    if geo is None:
        geo = _build_leaf_geometry(random.Random(9001 + variant * 31))
        _LEAF_GEO_CACHE[variant] = geo
    return geo


def _build_flower_geometry(rng, bloom_amount, petal_count):
    """
    Unit-diameter 3D flower: real curved petals around a small stamen boss.
    """
    bloom_amount = clamp(bloom_amount)
    verts, faces, face_mats = [], [], []
    up = Vector((0.0, 0.0, 1.0))

    tilt = math.radians(12.0 + 66.0 * bloom_amount)
    petal_len = 0.5 * (0.55 + 0.45 * bloom_amount)
    petal_wid = petal_len * 0.55
    receptacle_r = 0.05

    for p in range(petal_count):
        base_angle = 2.0 * math.pi * p / petal_count + rng.uniform(-0.12, 0.12)
        outward = Vector((math.cos(base_angle), math.sin(base_angle), 0.0))
        width_dir = Vector((-math.sin(base_angle), math.cos(base_angle), 0.0))
        growth_dir = (up * math.cos(tilt) + outward * math.sin(tilt)).normalized()
        petal_normal = growth_dir.cross(width_dir).normalized()

        plen = petal_len * rng.uniform(0.92, 1.08)
        pwid = petal_wid * rng.uniform(0.9, 1.1)

        right = [(x * pwid, y * plen) for (x, y) in PETAL_HALF_OUTLINE]
        left = [(-x, y) for (x, y) in reversed(right[:-1])]
        outline = right + left
        half_w = max(x for x, _ in right)

        base_idx = len(verts)
        for (lx, ly) in [(0.0, 0.32 * plen)] + outline:
            curl = -0.16 * plen * (lx / max(half_w, 1e-9)) ** 2
            pos = (growth_dir * (receptacle_r + ly)
                   + width_dir * lx
                   + petal_normal * curl)
            verts.append((pos.x, pos.y, pos.z))

        n = len(outline)
        local_faces = [(0, i, i + 1) for i in range(1, n)] + [(0, n, 1)]
        faces.extend((base_idx + a, base_idx + b, base_idx + c) for (a, b, c) in local_faces)
        face_mats.extend([MAT_FLOWER] * len(local_faces))

    if bloom_amount > 0.27:
        boss_height = 0.22 * clamp((bloom_amount - 0.25) / 0.75)
        boss_radius = 0.10
        segs = 6
        ring_start = len(verts)
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            verts.append((boss_radius * math.cos(ang), boss_radius * math.sin(ang),
                          receptacle_r * 0.5))
        apex_idx = len(verts)
        verts.append((0.0, 0.0, receptacle_r * 0.5 + boss_height))
        cone = [(ring_start + s, ring_start + (s + 1) % segs, apex_idx) for s in range(segs)]
        faces.extend(cone)
        face_mats.extend([MAT_STAMEN] * len(cone))

    return verts, faces, face_mats


def get_flower_geometry(bloom_amount, variant, petal_count=5):
    bloom_q = round(clamp(bloom_amount) * FLOWER_BLOOM_BUCKETS) / FLOWER_BLOOM_BUCKETS
    key = (bloom_q, variant, petal_count)
    geo = _FLOWER_GEO_CACHE.get(key)
    if geo is None:
        geo = _build_flower_geometry(random.Random(hash(key) & 0xFFFF),
                                     bloom_q, petal_count)
        _FLOWER_GEO_CACHE[key] = geo
    return geo


# ============================================================
# 10. ORGAN PLACEMENT
# ============================================================

def _leaf_local_scale(leaf_len, curl_extra=0.0):
    """Uniform Matrix.Scale(leaf_len) when healthy; a mild anisotropic pinch
    when curl_extra > 0, so stressed leaves look narrower/shrivelled without
    needing a whole new cached leaf outline per stress level (requirement 14
    - curling/shrinking - achieved with zero extra geometry cost)."""
    curl_extra = clamp(curl_extra)
    if curl_extra <= 0.001:
        return Matrix.Scale(leaf_len, 4)
    m = Matrix.Identity(4)
    m[0][0] = leaf_len * (1.0 - 0.45 * curl_extra)
    m[1][1] = leaf_len * (1.0 - 0.12 * curl_extra)
    m[2][2] = leaf_len * (1.0 - 0.12 * curl_extra)
    return m


def add_leaf_with_petiole(pm, attach, azimuth, leaf_len, rng,
                          up_pitch_deg=None, blade_pitch_deg=None,
                          petiole_ratio=1.0, extra_droop_deg=0.0, curl_extra=0.0):
    """Petiole tube from `attach`, plus an oriented blade at its far end.
    extra_droop_deg / curl_extra are health-driven (0 = healthy look,
    unchanged from the original v4 geometry)."""
    up_base = up_pitch_deg if up_pitch_deg is not None else rng.uniform(10.0, 35.0)
    up = math.radians(max(-25.0, up_base - extra_droop_deg * 0.5))
    horiz = Vector((math.cos(azimuth), math.sin(azimuth), 0.0))
    plen = petiole_ratio * leaf_len * rng.uniform(0.85, 1.2)

    p0 = attach.copy()
    p3 = p0 + horiz * (plen * math.cos(up)) + Vector((0.0, 0.0, plen * math.sin(up)))
    p1 = p0.lerp(p3, 0.35) + Vector((0.0, 0.0, 0.06 * plen))
    p2 = p0.lerp(p3, 0.75) + Vector((0.0, 0.0, 0.03 * plen))
    pm.add_tube([p0, p1, p2, p3], [1.0, 0.95, 0.9, 0.82], 0.0007,
                MAT_PETIOLE, subdiv=TUBE_SUBDIV_SHORT)

    pitch_base = blade_pitch_deg if blade_pitch_deg is not None else rng.uniform(-35.0, -5.0)
    pitch = math.radians(pitch_base - extra_droop_deg)
    blade_dir = (horiz * math.cos(pitch) + Vector((0.0, 0.0, math.sin(pitch)))).normalized()

    verts, faces, fmats = get_leaf_geometry(rng.randrange(LEAF_VARIANTS))
    rot = blade_dir.to_track_quat('Y', 'Z').to_matrix().to_4x4()
    roll = Matrix.Rotation(rng.uniform(-0.3, 0.3), 4, 'Y')
    world_m = Matrix.Translation(p3) @ rot @ roll
    local_m = _leaf_local_scale(leaf_len, curl_extra)
    pm.add_organ(verts, faces, fmats, world_m, local_m, rng.random())


def add_flower_cluster(pm, attach, azimuth_base, rng, flower_size, count,
                       bloom_scale=1.0):
    """
    Dense terminal cluster growing from `attach` - only ever called at a true
    dead end (main stem tip, or a branch tip), so nothing continues past it.
    """
    if count <= 0:
        return

    avg_per_node = (FLOWERS_PER_CLUSTER_MIN + FLOWERS_PER_CLUSTER_MAX) / 2.0 / 3.0 + 1.3
    node_count = max(2, min(CLUSTER_MAX_NODES, round(count / max(avg_per_node, 1.0))))

    up = math.radians(rng.uniform(55.0, 80.0))
    horiz = Vector((math.cos(azimuth_base), math.sin(azimuth_base), 0.0))
    rachis_dir = (horiz * math.cos(up) + Vector((0.0, 0.0, math.sin(up)))).normalized()

    node_points = [attach.copy()]
    for i in range(node_count):
        frac = i / max(node_count - 1, 1)
        spacing = FLOWER_SPACING * (1.0 - (1.0 - FLOWER_SPACING_TIP_FACTOR) * frac)
        prev = node_points[-1]
        perp = safe_perp(rachis_dir)
        wobble = (perp * rng.uniform(-1.0, 1.0)
                  + rachis_dir.cross(perp) * rng.uniform(-1.0, 1.0)) * (spacing * 0.30)
        node_points.append(prev + rachis_dir * spacing + wobble)

    radii = [1.0 - 0.7 * (i / max(len(node_points) - 1, 1)) for i in range(len(node_points))]
    pm.add_tube(node_points, radii, RACHIS_BASE_RADIUS, MAT_STEM,
                subdiv=TUBE_SUBDIV_SHORT)

    for i, node in enumerate(node_points[1:], start=1):
        frac_to_tip = i / max(len(node_points) - 1, 1)
        n_here = rng.randint(1, 2) if frac_to_tip < 0.5 else rng.randint(2, 3)

        for _k in range(n_here):
            ped_az = rng.uniform(0.0, 2.0 * math.pi)
            ped_up = math.radians(rng.uniform(15.0, 75.0))
            outward = Vector((math.cos(ped_az), math.sin(ped_az), 0.0))
            ped_dir = (outward * math.cos(ped_up) + Vector((0.0, 0.0, math.sin(ped_up)))).normalized()
            if ped_dir.dot(rachis_dir) < -0.25:
                ped_dir = (ped_dir - rachis_dir * (ped_dir.dot(rachis_dir) + 0.25)).normalized()

            plen = flower_size * (PEDICEL_LENGTH / max(FLOWER_SIZE, 1e-9)) \
                   * (1.0 + rng.uniform(-PEDICEL_LENGTH_JITTER, PEDICEL_LENGTH_JITTER))
            plen = max(plen, flower_size * 0.35)

            spread_dir = safe_perp(ped_dir)
            spread_amt = FLOWER_SPREAD * rng.uniform(-1.0, 1.0) * 0.4

            p0 = node
            p1 = node + ped_dir * (plen * 0.5)
            centre = node + ped_dir * plen + spread_dir * spread_amt

            pm.add_tube([p0, p1, centre], [1.0, 0.85, 0.55], PEDICEL_RADIUS,
                        MAT_STEM, subdiv=TUBE_SUBDIV_SHORT)

            bloom_i = clamp(1.0 - frac_to_tip + rng.uniform(-FLOWER_BLOOM_NOISE, FLOWER_BLOOM_NOISE))
            bloom_i = clamp(bloom_i * clamp(bloom_scale))
            size_i = flower_size * (1.0 + rng.uniform(-FLOWER_SIZE_VARIATION, FLOWER_SIZE_VARIATION))

            verts, faces, fmats = get_flower_geometry(bloom_i, rng.randrange(FLOWER_VARIANTS))
            rot = ped_dir.to_track_quat('Z', 'Y').to_matrix().to_4x4()
            roll = Matrix.Rotation(rng.uniform(0.0, 2.0 * math.pi) * ROTATION_VARIATION, 4, 'Z')
            world_m = Matrix.Translation(centre) @ rot @ roll
            pm.add_organ(verts, faces, fmats, world_m,
                         Matrix.Scale(max(size_i, 1e-6), 4), rng.random())


def add_flowering_branch(pm, base, azimuth, rng, branch_length,
                         flower_size, flower_count, bloom_scale=1.0):
    """Thin tapering peduncle ending in a dense cluster at its far tip."""
    elev = math.radians(rng.uniform(45.0, 70.0))
    d = Vector((math.cos(azimuth) * math.cos(elev),
                math.sin(azimuth) * math.cos(elev),
                math.sin(elev)))
    steps = 5
    pts = [base + d * (branch_length * (i / steps))
           + Vector((0.0, 0.0, 0.08 * branch_length * (i / steps) ** 2))
           for i in range(steps + 1)]
    radii = [1.0 - 0.6 * (i / steps) for i in range(steps + 1)]
    pm.add_tube(pts, radii, PEDUNCLE_BASE_RADIUS, MAT_STEM, subdiv=TUBE_SUBDIV_LONG)

    add_flower_cluster(pm, pts[-1], azimuth, rng, flower_size, flower_count,
                       bloom_scale=bloom_scale)


def add_branch(pm, base, azimuth, length, rng, leaf_max_length,
               flower_size=0.0, flower_count=0, bloom_scale=1.0,
               extra_droop_deg=0.0, curl_extra=0.0):
    """Thin side branch with two smaller leaves, optionally ending in its own
    flower cluster at its true tip."""
    elev = math.radians(rng.uniform(45.0, 65.0))
    d = Vector((math.cos(azimuth) * math.cos(elev),
                math.sin(azimuth) * math.cos(elev),
                math.sin(elev)))
    steps = 6
    pts = [base + d * (length * (i / steps))
           + Vector((0.0, 0.0, 0.15 * length * (i / steps) ** 2))
           for i in range(steps + 1)]
    radii = [1.0 - 0.55 * (i / steps) for i in range(steps + 1)]
    pm.add_tube(pts, radii, 0.0012, MAT_STEM, subdiv=TUBE_SUBDIV_LONG)

    def branch_point(t):
        f = t * steps
        i = min(int(f), steps - 1)
        return pts[i].lerp(pts[i + 1], f - i)

    for j, t in enumerate((0.5, 0.85)):
        az = azimuth + math.radians(rng.uniform(-55.0, 55.0)) + j * math.pi * 0.5
        size = leaf_max_length * rng.uniform(0.35, 0.55)
        add_leaf_with_petiole(pm, branch_point(t), az, size, rng, petiole_ratio=0.8,
                              extra_droop_deg=extra_droop_deg, curl_extra=curl_extra)

    if flower_count > 0:
        tip_len = length * rng.uniform(FLOWER_PEDUNCLE_LENGTH_MIN, FLOWER_PEDUNCLE_LENGTH_MAX)
        add_flowering_branch(pm, pts[-1], azimuth, rng, tip_len,
                             flower_size, flower_count, bloom_scale=bloom_scale)


def _apply_stem_wilt(points, start_frac, axis, angle):
    """Bends the upper portion of a stem polyline around `axis`, in place, to
    show severe wilting/collapse (requirement 15). Leaves/branches attached
    via stem_point() droop together with the stem because they are
    positioned by interpolating this same (mutated) list afterwards."""
    if angle <= 1e-4 or len(points) < 3:
        return
    n = len(points)
    idx0 = max(1, min(n - 2, int(round(start_frac * (n - 1)))))
    pivot = points[idx0].copy()
    span = max(n - 1 - idx0, 1)
    for i in range(idx0 + 1, n):
        local_t = (i - idx0) / span
        local_rot = Matrix.Rotation(angle * local_t, 3, axis)
        rel = points[i] - pivot
        points[i] = pivot + (local_rot @ rel)


# ============================================================
# 11. PLANT GENERATION AT A GIVEN GROWTH FACTOR (+ HEALTH STATE)
# ============================================================

def build_single_plant(pm, rng,
                       plant_height, node_count, leaf_max_length,
                       side_branches, apex_leaf_count,
                       flower_count=0, flower_size=FLOWER_SIZE,
                       flower_axil_enabled=False, flower_axil_count=0,
                       flower_axil_cluster_size=0, flower_axil_size_ratio=0.6,
                       growth_factor=1.0, quality_factor=1.0,
                       health_vis=None, seed_i=0):
    """
    Writes one plant's geometry into `pm`, in plant-local space (base at the
    origin). All the count/size arguments are MATURE targets; growth_factor
    and quality_factor decide how many organs exist right now and how big
    each of them currently is, exactly as in v4 (v6 note: growth_factor now
    comes from the accumulated day-by-day trajectory in section 5c instead
    of a single constant-rate shortcut - this function itself is unchanged,
    it doesn't need to know or care where growth_factor came from).
    `health_vis` (see section 5b) then optionally trims/droops/curls/bends
    that same geometry to show accumulated stress and damage, on top of -
    never instead of - the growth/quality behaviour. health_vis=None
    reproduces v4 output exactly.
    """
    growth_factor = clamp(growth_factor)
    quality_factor = clamp(quality_factor)
    soil_z = 0.0

    mod = health_vis['modifiers'] if health_vis is not None else None
    drop_rng = random.Random((seed_i * 1000003 + 17) & 0xFFFFFFFF) if mod is not None else None

    quality_size_mult = 0.55 + 0.45 * quality_factor
    count_quality = 0.5 + 0.5 * quality_factor

    height_frac = piecewise_linear(growth_factor, HEIGHT_FRACTION_TABLE)
    stem_radius_frac = max(0.15, piecewise_linear(growth_factor, STEM_RADIUS_FRACTION_TABLE))
    leaf_size_frac = piecewise_linear(growth_factor, LEAF_SIZE_FRACTION_TABLE)

    effective_height = max(0.01, plant_height * height_frac * quality_size_mult)
    stem_base_radius_eff = STEM_BASE_RADIUS * stem_radius_frac * quality_size_mult
    stem_tip_radius_eff = STEM_TIP_RADIUS * stem_radius_frac * quality_size_mult
    leaf_max_length_eff = leaf_max_length * leaf_size_frac * (0.85 + 0.15 * quality_factor)
    if mod is not None:
        leaf_max_length_eff *= mod['leaf_size_mult']

    node_count_eff = min(node_count,
                         max(0, round(compute_leaf_count(growth_factor, node_count) * count_quality)))
    branches_eff = max(0, round(compute_branch_count(growth_factor, side_branches) * count_quality))
    if mod is not None:
        branches_eff = max(0, round(branches_eff * (1.0 - mod['branch_drop_fraction'])))
    apex_eff = max(0, round(compute_apex_leaf_count(growth_factor, apex_leaf_count) * count_quality))

    flower_count_raw = compute_flower_count(growth_factor, flower_count)
    flower_count_eff = max(0, round(flower_count_raw * count_quality)) if flower_count_raw > 0 else 0
    flower_size_eff = flower_size * compute_flower_size_scale(growth_factor)
    bloom_scale_eff = compute_bloom_scale(growth_factor)
    if mod is not None:
        flower_count_eff = max(0, round(flower_count_eff * mod['flower_count_mult']))
        flower_size_eff *= mod['flower_size_mult']
        bloom_scale_eff = clamp(bloom_scale_eff * mod['bloom_mult'])

    axil_raw = compute_flower_count(growth_factor, flower_axil_cluster_size)
    axil_cluster_eff = max(0, round(axil_raw * count_quality)) if axil_raw > 0 else 0
    if mod is not None:
        axil_cluster_eff = max(0, round(axil_cluster_eff * mod['flower_count_mult']))
    axil_enabled_eff = flower_axil_enabled and growth_factor >= BUD_START and branches_eff > 0
    axil_slots_eff = min(branches_eff, flower_axil_count) if axil_enabled_eff else 0

    # --- main stem, with the geniculate zigzag at each node ---------------
    steps = max(6, node_count * 2)
    lean_az = rng.uniform(0.0, 2.0 * math.pi)
    lean = Vector((math.cos(lean_az), math.sin(lean_az), 0.0))
    zig_dir = Vector((math.cos(lean_az + math.pi / 2.0),
                      math.sin(lean_az + math.pi / 2.0), 0.0))
    phase = rng.uniform(0.0, math.pi)

    base = Vector((0.0, 0.0, soil_z - 0.004))
    stem_pts = []
    for i in range(steps + 1):
        t = i / steps
        kink = ZIGZAG_STRENGTH * math.sin(node_count * math.pi * t + phase) * t
        stem_pts.append(base
                        + Vector((0.0, 0.0, effective_height * t))
                        + lean * (STEM_LEAN * t ** 1.5 * quality_size_mult)
                        + zig_dir * kink * quality_size_mult)

    if mod is not None and mod.get('stem_droop_extra', 0.0) > 0.02:
        _apply_stem_wilt(stem_pts, start_frac=0.55, axis=zig_dir,
                         angle=math.radians(75.0) * mod['stem_droop_extra'])

    def stem_point(t):
        f = clamp(t) * steps
        i = min(int(f), steps - 1)
        return stem_pts[i].lerp(stem_pts[i + 1], f - i)

    tip_ratio = stem_tip_radius_eff / max(stem_base_radius_eff, 1e-9)
    radii = [1.0 + (tip_ratio - 1.0) * (i / steps) ** 0.8 for i in range(steps + 1)]
    pm.add_tube(stem_pts, radii, stem_base_radius_eff, MAT_STEM,
                subdiv=TUBE_SUBDIV_LONG)

    # --- leaves along the stem, spiral phyllotaxy -------------------------
    azim0 = rng.uniform(0.0, 2.0 * math.pi)
    node_ts = [0.14 + (0.94 - 0.14) * i / max(node_count - 1, 1)
               + rng.uniform(-0.015, 0.015) for i in range(node_count)]
    node_az = [azim0 + i * GOLDEN_ANGLE + rng.uniform(-0.2, 0.2)
               for i in range(node_count)]

    leaf_droop = mod['droop_extra_deg'] if mod is not None else 0.0
    leaf_curl = mod['curl_extra'] if mod is not None else 0.0
    leaf_drop_p = mod['leaf_drop_fraction'] if mod is not None else 0.0

    for i in range(node_count_eff):
        if drop_rng is not None and leaf_drop_p > 0.0 and drop_rng.random() < leaf_drop_p:
            continue  # this leaf has withered and fallen off
        t, az = node_ts[i], node_az[i]
        profile = 0.30 + 0.70 * math.sin(math.pi * clamp((t - 0.05) / 0.95))
        size = leaf_max_length_eff * profile * rng.uniform(0.85, 1.10)
        add_leaf_with_petiole(pm, stem_point(t), az, size, rng,
                              extra_droop_deg=leaf_droop, curl_extra=leaf_curl)

    # --- side branches from lower/mid axils -------------------------------
    if branches_eff > 0 and node_count >= 3:
        candidates = list(range(max(1, node_count // 4), max(2, int(node_count * 0.65))))
        branch_idxs = sorted(rng.sample(candidates, min(branches_eff, len(candidates)))) \
            if candidates else []
        for k, idx in enumerate(branch_idxs):
            t = node_ts[idx]
            az = node_az[idx] + math.radians(25.0)
            blen = effective_height * rng.uniform(0.24, 0.36)
            branch_flowers = axil_cluster_eff if (axil_enabled_eff and k < axil_slots_eff) else 0
            add_branch(pm, stem_point(t), az, blen, rng, leaf_max_length_eff,
                       flower_size=flower_size_eff * flower_axil_size_ratio,
                       flower_count=branch_flowers, bloom_scale=bloom_scale_eff,
                       extra_droop_deg=leaf_droop * 0.7, curl_extra=leaf_curl * 0.6)

    # --- apex cluster of tiny young leaves --------------------------------
    top = stem_pts[-1]
    for i in range(max(0, apex_eff)):
        if drop_rng is not None and leaf_drop_p > 0.0 and drop_rng.random() < leaf_drop_p * 0.4:
            continue  # young growth is somewhat more resilient than mature leaves
        az = azim0 + i * (2.0 * math.pi / max(apex_eff, 1)) + rng.uniform(-0.3, 0.3)
        size = leaf_max_length_eff * rng.uniform(0.12, 0.28)
        add_leaf_with_petiole(pm, top, az, size, rng,
                              up_pitch_deg=rng.uniform(40, 65),
                              blade_pitch_deg=rng.uniform(5, 30),
                              petiole_ratio=0.5,
                              extra_droop_deg=leaf_droop * 0.5, curl_extra=leaf_curl * 0.5)

    # --- terminal flower cluster at the growing tip -----------------------
    if flower_count_eff > 0:
        add_flower_cluster(pm, top, azim0, rng, flower_size_eff, flower_count_eff,
                           bloom_scale=bloom_scale_eff)


# ============================================================
# 12. BED LAYOUT
# ============================================================

def generate_plant_positions(count, rng):
    if PLANT_POSITIONS:
        return [Vector((x, y, 0.0)) for (x, y) in PLANT_POSITIONS]

    half = max(0.01, SOIL_SIZE / 2.0 - SOIL_EDGE_MARGIN)
    positions = []
    for _ in range(count):
        placed = None
        for _attempt in range(400):
            cand = Vector((rng.uniform(-half, half), rng.uniform(-half, half), 0.0))
            if all((cand - p).length >= MIN_PLANT_SPACING for p in positions):
                placed = cand
                break
        positions.append(placed or Vector((rng.uniform(-half, half),
                                           rng.uniform(-half, half), 0.0)))
    return positions


def get_override(index):
    if isinstance(PLANT_OVERRIDES, dict):
        return PLANT_OVERRIDES.get(index, {}) or {}
    if isinstance(PLANT_OVERRIDES, (list, tuple)) and index < len(PLANT_OVERRIDES):
        return PLANT_OVERRIDES[index] or {}
    return {}


def resolve_plant_params(index):
    """Shared defaults -> per-plant jitter -> explicit override (wins).
    Deterministic per index, so every baked state describes the same plants."""
    override = get_override(index)
    seed_i = override.get('seed', (PLANT_SEED * 1_000_003) + index * 97 + 1)
    prng = random.Random(seed_i)

    if RANDOMIZE_PLANTS:
        height = PLANT_HEIGHT * (1.0 + prng.uniform(-PLANT_HEIGHT_JITTER, PLANT_HEIGHT_JITTER))
        nodes = max(4, NODE_COUNT + prng.randint(-NODE_COUNT_JITTER, NODE_COUNT_JITTER))
        leaf_max = LEAF_MAX_LENGTH * (1.0 + prng.uniform(-LEAF_SIZE_JITTER, LEAF_SIZE_JITTER))
        branches = max(0, SIDE_BRANCHES + prng.randint(-SIDE_BRANCHES_JITTER, SIDE_BRANCHES_JITTER))
        apex = max(0, APEX_LEAF_COUNT + prng.randint(-APEX_LEAF_JITTER, APEX_LEAF_JITTER))
        flowers = max(0, FLOWER_COUNT + prng.randint(-FLOWER_COUNT_JITTER, FLOWER_COUNT_JITTER))
    else:
        height, nodes, leaf_max, branches, apex, flowers = (
            PLANT_HEIGHT, NODE_COUNT, LEAF_MAX_LENGTH, SIDE_BRANCHES,
            APEX_LEAF_COUNT, FLOWER_COUNT)

    growth_offset = prng.uniform(-GROWTH_VARIATION_JITTER, GROWTH_VARIATION_JITTER)
    rot_z = math.radians(override['rotation_deg']) if 'rotation_deg' in override \
        else prng.uniform(0.0, 2.0 * math.pi)

    height = override.get('height', height)
    nodes = override.get('node_count', nodes)
    leaf_max = override.get('leaf_max_length', leaf_max)
    branches = override.get('side_branches', branches)
    apex = override.get('apex_leaf_count', apex)

    flowers_enabled = override.get('flowers_enabled', FLOWER_ENABLED)
    flowers = override.get('num_flowers', flowers if flowers_enabled else 0)
    if not flowers_enabled:
        flowers = 0

    return {
        'seed': seed_i, 'override': override, 'rot_z': rot_z,
        'growth_offset': growth_offset, 'height': height, 'nodes': nodes,
        'leaf_max': leaf_max, 'branches': branches, 'apex': apex,
        'flowers': flowers, 'flowers_enabled': flowers_enabled,
    }


# ============================================================
# 13. SOIL, LIGHTS, CAMERA  (built once, shared by every state)
# ============================================================

def make_soil_patch(name, size, mat, coll, rng):
    """Flat 4ft x 4ft bed with gentle undulation and fine lumps."""
    n = SOIL_SUBDIV
    half = size / 2.0
    verts, faces = [], []
    for iy in range(n + 1):
        for ix in range(n + 1):
            x = -half + size * ix / n
            y = -half + size * iy / n
            z = (math.sin(x * 9.0) * math.cos(y * 7.0) * SOIL_BUMP
                 + rng.uniform(-1.0, 1.0) * SOIL_ROUGHNESS)
            verts.append((x, y, z))
    for iy in range(n):
        for ix in range(n):
            a = iy * (n + 1) + ix
            faces.append((a, a + 1, a + n + 2, a + n + 1))

    mesh = bpy.data.meshes.new(GEN_PREFIX + name)
    mesh.from_pydata(verts, [], faces)
    mesh.validate(verbose=False)
    try:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    except Exception:
        pass
    mesh.materials.append(mat)
    mesh.update()

    obj = bpy.data.objects.new(GEN_PREFIX + name, mesh)
    coll.objects.link(obj)
    solid = obj.modifiers.new("Solidify", type='SOLIDIFY')
    solid.thickness = SOIL_THICKNESS
    solid.offset = -1.0
    return obj


def setup_scene(coll):
    """White world, soft lighting and a front camera framing the whole bed."""
    scene = bpy.context.scene

    world = scene.world
    if world is None:
        world = bpy.data.worlds.new(GEN_PREFIX + "PlantWorld")
        scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg is not None:
        bg.inputs[0].default_value = (1.0, 1.0, 1.0, 1.0)
        bg.inputs[1].default_value = 1.0

    sun_data = bpy.data.lights.new(GEN_PREFIX + "PlantSun", 'SUN')
    sun_data.energy = 3.0
    sun = bpy.data.objects.new(GEN_PREFIX + "PlantSun", sun_data)
    sun.rotation_euler = (math.radians(50), 0.0, math.radians(30))
    coll.objects.link(sun)

    s = GLOBAL_SCALE
    fill_data = bpy.data.lights.new(GEN_PREFIX + "PlantFill", 'AREA')
    fill_data.energy = 220.0 * s * s
    fill_data.size = SOIL_SIZE * s
    fill = bpy.data.objects.new(GEN_PREFIX + "PlantFill", fill_data)
    fill.location = Vector((0.0, -CAMERA_DISTANCE * 0.7, CAMERA_HEIGHT + 0.3)) * s
    target = Vector((0.0, 0.0, PLANT_HEIGHT * 0.35)) * s
    fill.rotation_euler = (target - fill.location).to_track_quat('-Z', 'Y').to_euler()
    coll.objects.link(fill)

    cam_data = bpy.data.cameras.new(GEN_PREFIX + "PlantCam")
    cam_data.lens = 35.0
    cam = bpy.data.objects.new(GEN_PREFIX + "PlantCam", cam_data)
    cam.location = Vector((0.0, -CAMERA_DISTANCE, CAMERA_HEIGHT)) * s
    cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
    coll.objects.link(cam)
    scene.camera = cam


# ============================================================
# 14. BED CONSTRUCTION
# ============================================================

def build_bed(coll, growth_factor, quality_factor, label="", health_day=None):
    """Builds one plant bed at a single growth (+ health) state: one mesh
    object per plant, linked into `coll`. `health_day` is the simulated day
    used to sample each plant's health trajectory for this state; pass None
    (or leave HEALTH_ENABLED False) to reproduce v4 behaviour exactly.
    Returns (plant_count, total_vertices)."""
    master_rng = random.Random(PLANT_SEED)
    plant_count = len(PLANT_POSITIONS) if PLANT_POSITIONS else max(0, PLANT_COUNT)
    positions = generate_plant_positions(plant_count, master_rng)

    total_verts = 0
    for i, pos in enumerate(positions):
        params = resolve_plant_params(i)
        override = params['override']
        rng = random.Random(params['seed'])

        plant_gf = clamp(growth_factor + params['growth_offset'])

        sample = get_plant_health_sample(params['seed'], health_day)
        health_vis = build_health_vis(sample)

        pm = PlantMesh()
        build_single_plant(
            pm, rng,
            plant_height=params['height'], node_count=params['nodes'],
            leaf_max_length=params['leaf_max'], side_branches=params['branches'],
            apex_leaf_count=params['apex'],
            flower_count=params['flowers'], flower_size=FLOWER_SIZE,
            flower_axil_enabled=FLOWER_AT_AXILS and params['flowers_enabled'],
            flower_axil_count=FLOWER_AXIL_COUNT,
            flower_axil_cluster_size=FLOWER_AXIL_CLUSTER_SIZE,
            flower_axil_size_ratio=FLOWER_AXIL_SIZE_RATIO,
            growth_factor=plant_gf, quality_factor=quality_factor,
            health_vis=health_vis, seed_i=params['seed'],
        )

        if not pm.faces:
            continue

        mats = get_plant_materials(i, override, health_vis)
        mesh = build_mesh_datablock(f"Plant{label}_{i:02d}", pm, mats)
        obj = bpy.data.objects.new(GEN_PREFIX + f"Plant{label}_{i:02d}", mesh)

        plant_pos = Vector((override['position'][0], override['position'][1], 0.0)) \
            if 'position' in override else pos
        obj.location = plant_pos * GLOBAL_SCALE
        obj.rotation_euler = (0.0, 0.0, params['rot_z'])
        s = PLANT_SCALE * GLOBAL_SCALE
        obj.scale = (s, s, s)
        coll.objects.link(obj)
        total_verts += pm.vert_count()

    return len(positions), total_verts


def build_environment(coll):
    """Soil, lights and camera - built once and always visible."""
    rng = random.Random(PLANT_SEED)
    soil = make_soil_patch("Soil", SOIL_SIZE, get_soil_material(), coll, rng)
    soil.scale = (GLOBAL_SCALE, GLOBAL_SCALE, GLOBAL_SCALE)
    if SETUP_SCENE:
        setup_scene(coll)
    return soil


# ============================================================
# 14b. DIAGNOSTIC / DEBUG OUTPUT  (requirement 18)
# ============================================================

def debug_print_environment_summary(day, frame=None):
    """Full diagnostic dump for one simulated day - used by STATIC mode
    (day = SIMULATION_DAY, frame=None). The shorter, per-baked-state prints
    inside run_animation_mode() (section 16) use _print_growth_health_debug
    (section 5c) instead, so the console doesn't get flooded once
    BAKE_STEPS is large.

    v6 note: now reports the ACTUAL environment for `day` (via
    environment_for_day / _get_cached_timeline), not the raw current
    globals - so this correctly reflects SCENARIO/ENVIRONMENT_TIMELINE
    instead of only ever showing day-0 conditions."""
    if not DEBUG_HEALTH:
        return
    env = environment_for_day(day, _get_cached_timeline())
    label = _environment_label_for_day(day)

    print(f"---- DIGITAL TWIN DEBUG: ENVIRONMENT & HEALTH "
          f"(reference: plant 0, day = {day:.1f}"
          f"{', frame = ' + str(frame) if frame is not None else ''}) ----")
    print(f"Environment:          {label}")
    print(f"Environment Factor:   {calculate_overall_growth_factor(env):.3f}")
    print(f"Temperature Factor:   {calculate_temperature_factor(env):.3f}")
    print(f"Moisture Factor:      {calculate_moisture_factor(env):.3f}")
    print(f"Light Factor:         {calculate_light_factor(env):.3f}")
    print(f"Humidity Factor:      {calculate_humidity_factor(env):.3f}")
    print(f"pH Factor:            {calculate_ph_factor(env):.3f}")
    print(f"EC Factor:            {calculate_ec_factor(env):.3f}")

    if HEALTH_ENABLED:
        params0 = resolve_plant_params(0)
        sample = get_plant_health_sample(params0['seed'], day)
        print(f"Overall Stress:       {sample['stress']:.3f}")
        for k, v in sample['components'].items():
            print(f"  {k:<16}: {v:.3f}")
        print(f"Health:               {sample['health']:.3f}")
        print(f"Damage:               {sample['damage']:.3f}")
        print(f"Disease State:        "
              f"{DISEASE_TYPE if DISEASE_ENABLED else 'disabled'} "
              f"(severity {sample['disease']:.3f})")
        print(f"Health State:         {health_state_name(sample['health'])}")
    else:
        print("Health system:        HEALTH_ENABLED = False")

    gf, quality = get_growth_and_quality_for_day(day)
    print(f"Growth Factor:        {gf:.3f}")
    print(f"Quality Factor:       {quality:.3f}")
    print(f"Current Stage:        {get_stage_name(gf)}")
    print("--------------------------------------------------------------------------")


# ============================================================
# 15. STATIC MODE
# ============================================================

def run_static_mode():
    cleanup_previous()
    t0 = time.time()

    # v6: both growth AND quality now come from the same day-based,
    # environment-timeline-aware lookup that ANIMATION mode uses (section
    # 5c) - previously STATIC mode used a different code path
    # (resolve_growth_factor -> calculate_age_factor) than ANIMATION mode
    # did, which was part of why the two could disagree.
    gf, quality = get_growth_and_quality_for_day(SIMULATION_DAY)
    health_day = SIMULATION_DAY if HEALTH_ENABLED else None

    debug_print_environment_summary(SIMULATION_DAY)

    root = _new_collection(COLLECTION_NAME)
    build_environment(root)
    plants, verts = build_bed(root, gf, quality, health_day=health_day)

    health_note = ""
    if HEALTH_ENABLED:
        params0 = resolve_plant_params(0)
        s0 = get_plant_health_sample(params0['seed'], SIMULATION_DAY)
        health_note = (f" HEALTH(plant0)={s0['health']:.3f} "
                       f"[{health_state_name(s0['health'])}], "
                       f"DAMAGE={s0['damage']:.3f}, dominant={s0['dominant']}.")

    env_factor = calculate_overall_growth_factor(
        environment_for_day(SIMULATION_DAY, _get_cached_timeline()))

    print(f"[STATIC] '{COLLECTION_NAME}': {plants} plant(s), {verts:,} verts, "
          f"{plants} plant object(s) + soil (seed {PLANT_SEED}) in {time.time() - t0:.1f}s. "
          f"SIMULATION_DAY={SIMULATION_DAY}/{DAYS_TO_MATURITY} -> "
          f"GROWTH_FACTOR={gf:.3f} ({get_stage_name(gf)}), "
          f"ENVIRONMENT_FACTOR={env_factor:.3f}, "
          f"QUALITY_FACTOR={quality:.3f}.{health_note} "
          f"Press Z -> Material Preview / Rendered to see the textures.")
    return root


# ============================================================
# 16. ANIMATION MODE  (bake once, then only toggle visibility)
# ============================================================

_STATE_COLLECTION_NAMES = []
_STATE_FRAMES = []
_ACTIVE_STATE = -1
_HANDLER_NAME = "_bw_growth_frame_handler"


def _state_frames():
    """The frames at which baked states switch over, evenly spread across the
    timeline. Growth (and health) hold at each baked value until the next."""
    steps = max(2, int(BAKE_STEPS))
    span = FRAME_MATURE - FRAME_GERMINATION
    return [int(round(FRAME_GERMINATION + span * i / (steps - 1))) for i in range(steps)]


def _state_index_for_frame(frame):
    idx = 0
    for i, f in enumerate(_STATE_FRAMES):
        if frame >= f:
            idx = i
    return idx


def _rediscover_states():
    """After reopening a saved .blend the handler is restored (it is
    @persistent) but the module-level state list is not, so rebuild it from
    the collections that are actually in the file."""
    global _STATE_COLLECTION_NAMES, _STATE_FRAMES
    prefix = COLLECTION_NAME + "_State_"
    names = sorted(c.name for c in bpy.data.collections if c.name.startswith(prefix))
    if not names:
        return False
    _STATE_COLLECTION_NAMES = names
    span = FRAME_MATURE - FRAME_GERMINATION
    n = max(2, len(names))
    _STATE_FRAMES = [int(round(FRAME_GERMINATION + span * i / (n - 1))) for i in range(n)]
    return True


@persistent
def _bw_growth_frame_handler(scene, depsgraph=None):
    global _ACTIVE_STATE
    if not _STATE_COLLECTION_NAMES and not _rediscover_states():
        return
    idx = _state_index_for_frame(scene.frame_current)
    if idx == _ACTIVE_STATE:
        return
    for i, name in enumerate(_STATE_COLLECTION_NAMES):
        coll = bpy.data.collections.get(name)
        if coll is None:
            continue
        hide = (i != idx)
        if coll.hide_viewport != hide:
            coll.hide_viewport = hide
        if coll.hide_render != hide:
            coll.hide_render = hide
    _ACTIVE_STATE = idx


_bw_growth_frame_handler.__name__ = _HANDLER_NAME


def unregister_growth_handler():
    """Remove handlers left over from a previous run. Each Run Script makes a
    new function object, so match by name rather than identity."""
    for handler_list in (bpy.app.handlers.frame_change_pre,
                         bpy.app.handlers.frame_change_post,
                         bpy.app.handlers.render_pre):
        for h in list(handler_list):
            if getattr(h, "__name__", "") == _HANDLER_NAME:
                try:
                    handler_list.remove(h)
                except Exception:
                    pass


def register_growth_handler():
    unregister_growth_handler()
    bpy.app.handlers.frame_change_pre.append(_bw_growth_frame_handler)
    bpy.app.handlers.render_pre.append(_bw_growth_frame_handler)


def _iter_action_fcurves(action):
    """Yields fcurves from either the classic Action.fcurves API or the newer
    layered-Action API (Blender 4.4+/5.x). Never raises."""
    try:
        for fc in action.fcurves:
            yield fc
        return
    except AttributeError:
        pass
    try:
        for layer in action.layers:
            for strip in layer.strips:
                for channelbag in getattr(strip, "channelbags", []):
                    for fc in channelbag.fcurves:
                        yield fc
    except Exception:
        return


def setup_growth_controller(frame_growth_pairs=None):
    """A small empty carrying real keyframes on a custom 'growth_factor'
    property, so the growth curve is visible and scrubbable in the Graph
    Editor and usable as a driver source. It does not drive the geometry -
    the baked states do.

    v6: `frame_growth_pairs` - an optional list of (frame, growth_factor)
    taken straight from the states actually baked this run (see
    run_animation_mode below) - keyframes the REAL, environment-aware curve
    instead of the old fixed STAGE_FRAMES/STAGE_GROWTH_FACTORS table. This
    means you can visually confirm in the Graph Editor that a SCENARIO /
    ENVIRONMENT_TIMELINE change actually bent the curve (a flat, steadily-
    rising line for OPTIMAL vs one that visibly flattens out after
    STRESS_ONSET_DAY for DROUGHT etc). Falls back to the old fixed table if
    not provided (e.g. if you ever call this yourself outside of
    run_animation_mode)."""
    ctrl_coll = bpy.data.collections.get("GrowthController")
    if ctrl_coll is None:
        ctrl_coll = _new_collection("GrowthController")

    ctrl = bpy.data.objects.get(GEN_PREFIX + "GrowthController")
    if ctrl is None:
        ctrl = bpy.data.objects.new(GEN_PREFIX + "GrowthController", None)
        ctrl.empty_display_size = 0.03
        ctrl_coll.objects.link(ctrl)

    if ctrl.animation_data:
        ctrl.animation_data_clear()

    pairs = frame_growth_pairs if frame_growth_pairs else list(zip(STAGE_FRAMES, STAGE_GROWTH_FACTORS))

    ctrl["growth_factor"] = 0.0
    for frame, gf in pairs:
        ctrl["growth_factor"] = gf
        ctrl.keyframe_insert(data_path='["growth_factor"]', frame=frame)

    if ctrl.animation_data and ctrl.animation_data.action:
        try:
            for fcurve in _iter_action_fcurves(ctrl.animation_data.action):
                for kp in fcurve.keyframe_points:
                    kp.interpolation = 'BEZIER'
                    kp.easing = 'EASE_IN_OUT'
        except Exception as e:
            print(f"[ANIMATION] Note: keyframe easing on GrowthController "
                  f"could not be set ({e}). Cosmetic only.")
    return ctrl


def run_animation_mode():
    global _STATE_COLLECTION_NAMES, _STATE_FRAMES, _ACTIVE_STATE

    cleanup_previous()
    t0 = time.time()

    scene = bpy.context.scene
    scene.frame_start = FRAME_GERMINATION
    scene.frame_end = FRAME_MATURE
    scene.frame_current = FRAME_GERMINATION

    root = _new_collection(COLLECTION_NAME)
    build_environment(root)

    _STATE_FRAMES = _state_frames()
    _STATE_COLLECTION_NAMES = []
    _ACTIVE_STATE = -1

    params0 = resolve_plant_params(0)
    total_verts = 0
    baked_frame_growth_pairs = []   # feeds setup_growth_controller() below

    print(f"[ANIMATION] Environment source: {_ENV_TIMELINE_SOURCE}  "
          f"(SCENARIO={SCENARIO if SCENARIO_ENABLED else 'disabled'}, "
          f"STRESS_ONSET_DAY={STRESS_ONSET_DAY})")

    for i, frame in enumerate(_STATE_FRAMES):
        # ---- v6: THIS is the fixed pipeline -------------------------------
        # frame -> simulated day -> that day's environment (from
        # ENVIRONMENT_TIMELINE/SCENARIO, section 2b/2c) -> growth & quality
        # for that day (section 5c). Both growth and health read the exact
        # same day and the exact same environment now - there is no second,
        # conflicting notion of "the environment on day N" anywhere in the
        # script.
        day = day_for_frame(frame)
        gf, quality = get_growth_and_quality_for_day(day)
        health_day = day if HEALTH_ENABLED else None

        name = f"{COLLECTION_NAME}_State_{i:02d}"
        state_coll = _new_collection(name, parent=root)
        plants, verts = build_bed(state_coll, gf, quality, label=f"_S{i:02d}",
                                  health_day=health_day)
        total_verts += verts
        hide = (i != 0)
        state_coll.hide_viewport = hide
        state_coll.hide_render = hide
        _STATE_COLLECTION_NAMES.append(name)
        baked_frame_growth_pairs.append((frame, gf))

        env = environment_for_day(day, _get_cached_timeline())
        env_factor = calculate_overall_growth_factor(env)
        env_label = _environment_label_for_day(day)

        health_txt = ""
        if HEALTH_ENABLED:
            s0 = get_plant_health_sample(params0['seed'], health_day)
            health_txt = (f", health={s0['health']:.2f} "
                         f"[{health_state_name(s0['health'])}]"
                         f"{', disease=' + format(s0['disease'], '.2f') if DISEASE_ENABLED else ''}")
        print(f"  baked state {i + 1}/{len(_STATE_FRAMES)} @frame {frame:>4}  "
              f"day={day:5.1f}  env={env_label:<18} envF={env_factor:.3f}  "
              f"gf={gf:.3f} ({get_stage_name(gf)}) - {plants} plants, "
              f"{verts:,} verts{health_txt}")

        if DEBUG_HEALTH:
            _print_growth_health_debug(day, frame=frame, indent="    ")

    _ACTIVE_STATE = 0
    setup_growth_controller(baked_frame_growth_pairs)
    register_growth_handler()

    print(f"[ANIMATION] Baked {len(_STATE_FRAMES)} growth+health states "
          f"({total_verts:,} verts total) in {time.time() - t0:.1f}s. "
          f"Timeline {FRAME_GERMINATION}-{FRAME_MATURE}; each state holds for "
          f"~{max(1, (FRAME_MATURE - FRAME_GERMINATION) // max(1, len(_STATE_FRAMES) - 1))} frames. "
          f"Stage frames: " + ", ".join(f"{n}@{f}" for n, f in zip(STAGE_NAMES, STAGE_FRAMES)) +
          f". Press Play or scrub - playback does no geometry work at all now. "
          f"HEALTH_ENABLED={HEALTH_ENABLED}. "
          f"Smoother growth/health: raise BAKE_STEPS. Less memory: lower BAKE_STEPS "
          f"or PLANT_COUNT.")


def plant_main():
    if MODE == "ANIMATION":
        run_animation_mode()
    else:
        run_static_mode()


# #####################################################################
# #####################################################################
#
#   PART 3 - GREENHOUSE BUILDER (structure, devices, cameras, main)
#
# #####################################################################
# #####################################################################

# =====================================================================
# 2. SMALL HELPERS
# =====================================================================

_MATS = {}
_MESHES = {}


def rgba(c, a=1.0):
    return (c[0], c[1], c[2], a)


def set_input(node, names, value):
    """Set the first input that exists (names differ between Blender versions)."""
    for n in names:
        sock = node.inputs.get(n)
        if sock is not None:
            sock.default_value = value
            return True
    return False


def principled(mat):
    for n in mat.node_tree.nodes:
        if n.type == 'BSDF_PRINCIPLED':
            return n
    return None


def new_collection(name, parent):
    coll = bpy.data.collections.new(PREFIX + name if not name.startswith(PREFIX) else name)
    parent.children.link(coll)
    return coll


def link(obj, coll):
    coll.objects.link(obj)
    return obj


def look_at_euler(loc, target, prev=None):
    q = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y')
    return q.to_euler('XYZ', prev) if prev is not None else q.to_euler('XYZ')


# Device groups: everything created inside "with group(...)" is parented to
# one empty, so a device is modelled in its own small local coordinates and
# can be moved/rotated as a unit (select the GH_<device> empty to move it).
_PARENT = []


def _adopt(obj):
    if _PARENT:
        obj.parent = _PARENT[-1]
    return obj


class group:
    def __init__(self, name, coll, loc=(0, 0, 0), rot=(0, 0, 0)):
        e = bpy.data.objects.new(PREFIX + name, None)
        e.empty_display_type = 'PLAIN_AXES'
        e.empty_display_size = 0.04
        e.location = loc
        e.rotation_euler = rot
        _adopt(e)
        coll.objects.link(e)
        self.obj = e

    def __enter__(self):
        _PARENT.append(self.obj)
        return self.obj

    def __exit__(self, *exc):
        _PARENT.pop()
        return False


# =====================================================================
# 3. MATERIALS  (procedural, created once)
# =====================================================================

def make_mat(key, color, rough=0.6, metal=0.0, alpha=1.0, spec=0.4):
    if key in _MATS:
        return _MATS[key]
    mat = bpy.data.materials.new(PREFIX + key)
    mat.use_nodes = True
    bsdf = principled(mat)
    set_input(bsdf, ["Base Color"], rgba(color))
    set_input(bsdf, ["Roughness"], rough)
    set_input(bsdf, ["Metallic"], metal)
    set_input(bsdf, ["Specular IOR Level", "Specular"], spec)
    mat.diffuse_color = rgba(color)
    if alpha < 1.0:
        set_input(bsdf, ["Alpha"], alpha)
        make_transparent(mat)
    _MATS[key] = mat
    return mat


def make_transparent(mat):
    """Alpha transparency that works in Eevee Legacy, Eevee Next and Cycles."""
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = 'DITHERED'
    if hasattr(mat, "blend_method"):
        try:
            mat.blend_method = 'HASHED'
        except Exception:
            pass
    if hasattr(mat, "shadow_method"):
        try:
            mat.shadow_method = 'NONE'
        except Exception:
            pass
    if hasattr(mat, "use_backface_culling"):
        mat.use_backface_culling = False


def _noise_mix(mat, color_a, color_b, scale=4.0, detail=6.0, bump=0.0):
    """Base colour = noise mix of two colours (world coordinates, so every
    object using it lines up and nothing depends on UVs)."""
    nt = mat.node_tree
    bsdf = principled(mat)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = detail
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = rgba(color_a)
    ramp.color_ramp.elements[1].color = rgba(color_b)
    ramp.color_ramp.elements[0].position = 0.35
    ramp.color_ramp.elements[1].position = 0.70
    nt.links.new(geo.outputs["Position"], nz.inputs["Vector"])
    nt.links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    if bump > 0:
        b = nt.nodes.new("ShaderNodeBump")
        b.inputs["Strength"].default_value = bump
        nt.links.new(nz.outputs["Fac"], b.inputs["Height"])
        nt.links.new(b.outputs["Normal"], bsdf.inputs["Normal"])


def mat_textured(key, color_a, color_b, rough=0.9, scale=4.0, bump=0.2):
    if key in _MATS:
        return _MATS[key]
    mat = make_mat(key, color_a, rough)
    _noise_mix(mat, color_a, color_b, scale=scale, bump=bump)
    return mat


def mat_polycarbonate():
    """Milky twin-wall polycarbonate: vertical ribs every ~12 mm drawn by a
    wave texture on world X+Y, so ribs stay vertical on every wall and run
    down the slope on the roof."""
    key = "Polycarbonate"
    if key in _MATS:
        return _MATS[key]
    mat = bpy.data.materials.new(PREFIX + key)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = principled(mat)
    set_input(bsdf, ["Base Color"], rgba(COLORS["panel"]))
    set_input(bsdf, ["Roughness"], 0.35)
    set_input(bsdf, ["Specular IOR Level", "Specular"], 0.5)
    set_input(bsdf, ["Alpha"], PANEL_OPACITY)

    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    add = nt.nodes.new("ShaderNodeMath")
    add.operation = 'ADD'
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = 'BANDS'
    wave.bands_direction = 'X'
    wave.inputs["Scale"].default_value = 26.0     # ~12 mm rib pitch
    wave.inputs["Distortion"].default_value = 0.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = rgba(COLORS["panel"])
    ramp.color_ramp.elements[1].color = rgba(tuple(c * 0.82 for c in COLORS["panel"]))
    ramp.color_ramp.elements[0].position = 0.55
    ramp.color_ramp.elements[1].position = 0.95
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    # world-space ribs (Geometry > Position), independent of object scale
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    nt.links.new(sep.outputs["X"], add.inputs[0])
    nt.links.new(sep.outputs["Y"], add.inputs[1])
    nt.links.new(add.outputs[0], comb.inputs["X"])
    nt.links.new(comb.outputs[0], wave.inputs["Vector"])
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mat.diffuse_color = rgba(COLORS["panel"], 0.5)
    make_transparent(mat)
    _MATS[key] = mat
    return mat


def mat_solar(nx=12, ny=4):
    """Mono/poly cell grid for a unit cube scaled to the panel: nx x ny
    cells with white gaps between them and 3 thin silver busbars per cell."""
    key = "SolarCells"
    if key in _MATS:
        return _MATS[key]
    mat = make_mat(key, COLORS["solar_cell"], rough=0.12, spec=0.9)
    nt = mat.node_tree
    bsdf = principled(mat)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])

    def math_node(op, a, b=None, val=None):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        if isinstance(a, (int, float)):
            n.inputs[0].default_value = a
        else:
            nt.links.new(a, n.inputs[0])
        if b is not None:
            if isinstance(b, (int, float)):
                n.inputs[1].default_value = b
            else:
                nt.links.new(b, n.inputs[1])
        return n.outputs[0]

    def line(coord, count, half_width):
        # 1 where |fract(coord*count + count/2) - 0.5| > 0.5 - half_width
        u = math_node('ADD', math_node('MULTIPLY', coord, count), count / 2)
        fr = math_node('FRACT', u)
        d = math_node('ABSOLUTE', math_node('SUBTRACT', fr, 0.5))
        return math_node('GREATER_THAN', d, 0.5 - half_width)

    gap = math_node('MAXIMUM', line(sep.outputs["X"], nx, 0.022), line(sep.outputs["Y"], ny, 0.024))
    bus = line(sep.outputs["X"], nx * 3, 0.03)
    val = math_node('MAXIMUM', gap, math_node('MULTIPLY', bus, 0.5))
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = 'CONSTANT'
    els = ramp.color_ramp.elements
    els[0].position = 0.0
    els[0].color = rgba(COLORS["solar_cell"])
    els[1].position = 0.9
    els[1].color = rgba(COLORS["cell_gap"])
    mid = els.new(0.4)
    mid.color = rgba((0.30, 0.34, 0.42))
    nt.links.new(val, ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def mat_emit(key, color, strength=3.0):
    if key in _MATS:
        return _MATS[key]
    mat = make_mat(key, color, rough=0.3)
    bsdf = principled(mat)
    set_input(bsdf, ["Emission Color", "Emission"], rgba(color))
    set_input(bsdf, ["Emission Strength"], strength)
    return mat


def mat_slotted():
    """Galvanised slotted angle: grey metal with dark punched slots every
    ~5 cm (stripes on world Z)."""
    key = "SlottedAngle"
    if key in _MATS:
        return _MATS[key]
    mat = make_mat(key, COLORS["slotted"], rough=0.45, metal=0.8)
    nt = mat.node_tree
    bsdf = principled(mat)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = 'BANDS'
    wave.bands_direction = 'Z'
    wave.inputs["Scale"].default_value = 16.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = 'CONSTANT'
    ramp.color_ramp.elements[0].color = rgba((0.02, 0.02, 0.02))
    ramp.color_ramp.elements[1].color = rgba(COLORS["slotted"])
    ramp.color_ramp.elements[1].position = 0.22
    nt.links.new(geo.outputs["Position"], wave.inputs["Vector"])
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def M(key):
    """Short-hand: plain material for a COLORS entry, with sensible finishes."""
    finishes = {
        "aluminium": dict(rough=0.30, metal=1.0),
        "steel": dict(rough=0.25, metal=1.0),
        "fan_black": dict(rough=0.45),
        "can_green": dict(rough=0.30, spec=0.6),
        "controller": dict(rough=0.35),
        "screen": dict(rough=0.10, spec=0.8),
        "window": dict(rough=0.05, spec=0.9),
        "pi_red": dict(rough=0.35),
        "router_black": dict(rough=0.18, spec=0.7),
        "fan_blade": dict(rough=0.35, alpha=0.80),
        "gold": dict(rough=0.30, metal=1.0),
        "brass": dict(rough=0.35, metal=1.0),
        "shield": dict(rough=0.30, metal=1.0),
        "copper": dict(rough=0.30, metal=1.0),
        "gas_gold": dict(rough=0.40, metal=0.85),
        "pcb_green": dict(rough=0.35, spec=0.6),
        "pcb_black": dict(rough=0.35, spec=0.6),
        "pcb_blue": dict(rough=0.35, spec=0.6),
        "relay_blue": dict(rough=0.30),
        "pi_white": dict(rough=0.30),
        "lcd_bg": dict(rough=0.08, spec=0.9),
        "rubber": dict(rough=0.75, spec=0.2),
        "concrete": dict(rough=0.95),
        "clamp_red": dict(rough=0.35),
        "dome_white": dict(rough=0.25),
        "pvc_white": dict(rough=0.40),
    }
    emissive = {"lcd_digit": 2.5, "led_red": 4.0, "led_green": 4.0}
    if key in _MATS:
        return _MATS[key]
    if key in emissive:
        return mat_emit(key, COLORS[key], emissive[key])
    return make_mat(key, COLORS[key], **finishes.get(key, {}))


def build_materials():
    mat_polycarbonate()
    mat_solar()
    mat_textured("Dirt", COLORS["floor_dirt"], tuple(c * 0.75 for c in COLORS["floor_dirt"]), scale=6.0, bump=0.3)
    mat_textured("Lawn", COLORS["lawn"], COLORS["floor_dirt"], scale=0.8, bump=0.1)
    mat_textured("Plinth", COLORS["base_white"], tuple(c * 0.85 for c in COLORS["base_white"]), rough=0.95, scale=9.0, bump=0.15)
    mat_textured("Basin", COLORS["basin_white"], tuple(c * 0.80 for c in COLORS["basin_white"]), rough=0.85, scale=12.0, bump=0.1)
    mat_textured("BuildingWall", COLORS["building"], tuple(c * 0.85 for c in COLORS["building"]), rough=0.95, scale=1.5, bump=0.05)
    mat_textured("GrassBlades", COLORS["grass"], COLORS["lawn"], rough=0.7, scale=3.0, bump=0.0)
    mat_textured("Bush", COLORS["bush"], tuple(c * 1.6 for c in COLORS["bush"]), rough=0.8, scale=7.0, bump=0.4)
    mat_textured("PotSoil", COLORS["pot_soil"], tuple(c * 1.8 for c in COLORS["pot_soil"]), rough=0.95, scale=40.0, bump=0.4)
    mat_textured("TableBoard", COLORS["table_white"], tuple(c * 0.78 for c in COLORS["table_white"]), rough=0.8, scale=18.0, bump=0.05)
    mat_textured("BrushedSteel", COLORS["steel"], tuple(c * 1.25 for c in COLORS["steel"]), rough=0.28, scale=60.0, bump=0.02)
    set_input(principled(_MATS["BrushedSteel"]), ["Metallic"], 1.0)
    mat_slotted()
    _MATS["GrassBlades"].use_backface_culling = False


# =====================================================================
# 4. SHARED MESHES AND PRIMITIVES
# =====================================================================

def _mesh(name, verts, faces, smooth=False, fix_normals=True):
    me = bpy.data.meshes.new(PREFIX + name)
    me.from_pydata(verts, [], faces)
    me.validate(verbose=False)
    if fix_normals:
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.update()
    return me


def unit_cube():
    if "cube" not in _MESHES:
        v = [(x, y, z) for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)]
        f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        _MESHES["cube"] = _mesh("UnitCube", v, f)
    return _MESHES["cube"]


def unit_cylinder(seg=20):
    key = f"cyl{seg}"
    if key not in _MESHES:
        v, f = [], []
        for i in range(seg):
            a = 2 * math.pi * i / seg
            v += [(0.5 * math.cos(a), 0.5 * math.sin(a), -0.5), (0.5 * math.cos(a), 0.5 * math.sin(a), 0.5)]
        for i in range(seg):
            j = (i + 1) % seg
            f.append((2 * i, 2 * j, 2 * j + 1, 2 * i + 1))
        f.append(tuple(2 * i for i in reversed(range(seg))))
        f.append(tuple(2 * i + 1 for i in range(seg)))
        me = _mesh(f"UnitCylinder{seg}", v, f)
        me.polygons.foreach_set("use_smooth", [True] * seg + [False, False])
        _MESHES[key] = me
    return _MESHES[key]


def _place(name, mesh, dims, loc, mat, coll, rot=(0, 0, 0), shadow=True):
    obj = bpy.data.objects.new(PREFIX + name, mesh)
    obj.scale = dims
    obj.location = loc
    obj.rotation_euler = rot
    if mat is not None:
        if not mesh.materials:
            mesh.materials.append(None)
        obj.material_slots[0].link = 'OBJECT'
        obj.material_slots[0].material = mat
    if not shadow and hasattr(obj, "visible_shadow"):
        obj.visible_shadow = False
    _adopt(obj)
    coll.objects.link(obj)
    return obj


def box(name, dims, loc, mat, coll, rot=(0, 0, 0), shadow=True):
    return _place(name, unit_cube(), dims, loc, mat, coll, rot, shadow)


def cyl(name, radius, height, loc, mat, coll, rot=(0, 0, 0), seg=20):
    return _place(name, unit_cylinder(seg), (2 * radius, 2 * radius, height), loc, mat, coll, rot)


def beam(name, p0, p1, size, mat, coll, round_=False):
    """A square (or round) member from point p0 to p1."""
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    rot = d.to_track_quat('Z', 'Y').to_euler()
    mid = (p0 + p1) / 2
    if round_:
        return cyl(name, size / 2, d.length, mid, mat, coll, rot, seg=12)
    return box(name, (size, size, d.length), mid, mat, coll, rot)


def wire(name, points, radius, mat, coll, flat=0.0):
    """Smooth cable through the given points (NURBS curve, bevelled).
    flat > 0 makes a flat ribbon of that half-width instead (camera ribbon)."""
    cu = bpy.data.curves.new(PREFIX + name, 'CURVE')
    cu.dimensions = '3D'
    if flat > 0:
        cu.extrude = flat
        cu.twist_mode = 'MINIMUM'
    else:
        cu.bevel_depth = radius
        cu.bevel_resolution = 2
    cu.resolution_u = 6
    sp = cu.splines.new('NURBS')
    sp.points.add(len(points) - 1)
    for p, co in zip(sp.points, points):
        p.co = (co[0], co[1], co[2], 1.0)
    sp.order_u = min(4, len(points))
    sp.use_endpoint_u = True
    cu.materials.append(mat)
    obj = bpy.data.objects.new(PREFIX + name, cu)
    _adopt(obj)
    coll.objects.link(obj)
    return obj


def lathe(name, profile, seg, mat, coll, loc, rot=(0, 0, 0)):
    """Revolve a (radius, z) profile around Z (basin, sensors, fan shroud).
    Identical calls share one mesh."""
    key = ("lathe", tuple(profile), seg)
    me = _MESHES.get(key)
    if me is None:
        v, f = [], []
        n = len(profile)
        for i in range(seg):
            a = 2 * math.pi * i / seg
            ca, sa = math.cos(a), math.sin(a)
            v += [(r * ca, r * sa, z) for r, z in profile]
        for i in range(seg):
            j = (i + 1) % seg
            for k in range(n - 1):
                f.append((i * n + k, j * n + k, j * n + k + 1, i * n + k + 1))
        me = _mesh(name, v, f, smooth=True)
        _MESHES[key] = me
    return _place(name, me, (1, 1, 1), loc, mat, coll, rot)


def disc(name, radius, rings, seg, z_noise, mat, coll, loc, rng):
    v = [(0.0, 0.0, 0.0)]
    f = []
    for r in range(1, rings + 1):
        rr = radius * r / rings
        for i in range(seg):
            a = 2 * math.pi * i / seg
            dz = 0.0 if r == rings else rng.uniform(-z_noise, z_noise)
            v.append((rr * math.cos(a), rr * math.sin(a), dz))
    for i in range(seg):
        f.append((0, 1 + i, 1 + (i + 1) % seg))
    for r in range(1, rings):
        b0, b1 = 1 + (r - 1) * seg, 1 + r * seg
        for i in range(seg):
            j = (i + 1) % seg
            f.append((b0 + i, b1 + i, b1 + j, b0 + j))
    me = _mesh(name, v, f, smooth=True)
    me.materials.append(mat)
    obj = bpy.data.objects.new(PREFIX + name, me)
    obj.location = loc
    _adopt(obj)
    coll.objects.link(obj)
    return obj


def _rrect(w, d, r, seg=4):
    r = max(0.0003, min(r, w / 2 - 1e-5, d / 2 - 1e-5))
    pts = []
    for cx, cy, a0 in ((w / 2 - r, d / 2 - r, 0), (-w / 2 + r, d / 2 - r, 90),
                       (-w / 2 + r, -d / 2 + r, 180), (w / 2 - r, -d / 2 + r, 270)):
        for i in range(seg + 1):
            a = math.radians(a0 + 90 * i / seg)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def rbox_mesh(w, d, h, r, bev):
    """Box with rounded vertical corners (radius r) and chamfered top and
    bottom edges (bev) - plastic cases, PCB-style parts, devices."""
    key = ("rbox", round(w, 4), round(d, 4), round(h, 4), round(r, 4), round(bev, 4))
    if key in _MESHES:
        return _MESHES[key]
    bev = min(bev, h / 2 - 1e-5, w / 4, d / 4)
    layers = [(-h / 2, bev), (-h / 2 + bev, 0.0), (h / 2 - bev, 0.0), (h / 2, bev)] if bev > 0 else \
        [(-h / 2, 0.0), (h / 2, 0.0)]
    v, f = [], []
    n = 0
    for z, ins in layers:
        pts = _rrect(w - 2 * ins, d - 2 * ins, r - ins)
        n = len(pts)
        v += [(x, y, z) for x, y in pts]
    for k in range(len(layers) - 1):
        for i in range(n):
            j = (i + 1) % n
            f.append((k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i))
    f.append(tuple(reversed(range(n))))
    top = (len(layers) - 1) * n
    f.append(tuple(top + i for i in range(n)))
    me = _mesh(f"RBox_{len(_MESHES)}", v, f)
    _MESHES[key] = me
    return me


def rbox(name, dims, loc, mat, coll, r=0.004, bev=0.0015, rot=(0, 0, 0)):
    return _place(name, rbox_mesh(dims[0], dims[1], dims[2], r, bev), (1, 1, 1), loc, mat, coll, rot)


def cubes_mesh(key, cubes):
    """ONE mesh made of many small boxes [((cx,cy,cz),(sx,sy,sz)), ...]:
    header pins, fins, vent slots, LCD digits... (cheap: one object)."""
    if key in _MESHES:
        return _MESHES[key]
    v, f = [], []
    for (cx, cy, cz), (sx, sy, sz) in cubes:
        i = len(v)
        for x in (-.5, .5):
            for y in (-.5, .5):
                for z in (-.5, .5):
                    v.append((cx + x * sx, cy + y * sy, cz + z * sz))
        for a, b, c, d in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
            f.append((i + a, i + b, i + c, i + d))
    me = _mesh(key, v, f)
    _MESHES[key] = me
    return me


def cyls_mesh(key, cyls, seg=12):
    """ONE mesh of many small Z-axis cylinders [((cx,cy,cz), r, h), ...]:
    screw heads, vent caps, capacitors, LEDs."""
    if key in _MESHES:
        return _MESHES[key]
    v, f = [], []
    for (cx, cy, cz), r, h in cyls:
        b = len(v)
        for i in range(seg):
            a = 2 * math.pi * i / seg
            x, y = cx + r * math.cos(a), cy + r * math.sin(a)
            v += [(x, y, cz - h / 2), (x, y, cz + h / 2)]
        for i in range(seg):
            j = (i + 1) % seg
            f.append((b + 2 * i, b + 2 * j, b + 2 * j + 1, b + 2 * i + 1))
        f.append(tuple(b + 2 * i for i in reversed(range(seg))))
        f.append(tuple(b + 2 * i + 1 for i in range(seg)))
    me = _mesh(key, v, f)
    _MESHES[key] = me
    return me


def part(name, mesh, loc, mat, coll, rot=(0, 0, 0)):
    return _place(name, mesh, (1, 1, 1), loc, mat, coll, rot)


def pin_row(n, pitch=0.00254, h=0.0085, z0=-0.003):
    """n square header pins along X (one mesh)."""
    return cubes_mesh(f"Pins{n}_{h}", [(((i - (n - 1) / 2) * pitch, 0, z0 + h / 2), (0.00064, 0.00064, h))
                                       for i in range(n)])


def seven_seg_digits(key, origins, w=0.0055, h=0.010, t=0.0011):
    """'8' glyphs (all 7 segments) in the X-Z plane, facing -Y, one mesh."""
    if key in _MESHES:
        return _MESHES[key]
    cubes = []
    for ox, oz in origins:
        for dz in (h / 2 - t / 2, 0.0, -h / 2 + t / 2):
            cubes.append(((ox, 0, oz + dz), (w - t, 0.0004, t)))
        for sx in (-1, 1):
            for sz in (-1, 1):
                cubes.append(((ox + sx * (w / 2 - t / 2), 0, oz + sz * h / 4), (t, 0.0004, h / 2 - t)))
    return cubes_mesh(key, cubes)


def plate_with_hole_mesh(size, hole_r, t, n=48):
    """Square plate with a round hole, in the X-Z plane, thickness along Y
    (exhaust-fan frame)."""
    key = ("plate", size, hole_r, t, n)
    if key in _MESHES:
        return _MESHES[key]
    sq, ci = [], []
    for i in range(n):
        a = 2 * math.pi * i / n
        c, s = math.cos(a), math.sin(a)
        k = (size / 2) / max(abs(c), abs(s))
        sq.append((c * k, s * k))
        ci.append((c * hole_r, s * hole_r))
    v = []
    for y in (-t / 2, t / 2):
        v += [(x, y, z) for x, z in sq] + [(x, y, z) for x, z in ci]
    f = []
    for i in range(n):
        j = (i + 1) % n
        fs_, fc, bs, bc = 0, n, 2 * n, 3 * n
        f.append((fs_ + i, fs_ + j, fc + j, fc + i))          # front ring
        f.append((bs + i, bc + i, bc + j, bs + j))            # back ring
        f.append((fs_ + i, bs + i, bs + j, fs_ + j))          # outer edge
        f.append((fc + i, fc + j, bc + j, bc + i))            # inside of the hole
    me = _mesh("FanFramePlate", v, f)
    _MESHES[key] = me
    return me


def fan_blade_mesh(r0=0.035, r1=0.150, w0=0.045, w1=0.085, pitch_deg=28.0):
    """One twisted, swept fan blade along +Z, axis of rotation = Y."""
    key = ("blade", r0, r1, w0, w1, pitch_deg)
    if key in _MESHES:
        return _MESHES[key]
    R, C = 6, 4
    v, f = [], []
    for i in range(R):
        t = i / (R - 1)
        r = r0 + (r1 - r0) * t
        w = (w0 + (w1 - w0) * math.sin(t * math.pi * 0.62)) * (0.75 if i == R - 1 else 1.0)
        pit = math.radians(pitch_deg * (1.0 - 0.45 * t))
        sweep = 0.025 * t * t
        for j in range(C):
            u = (j / (C - 1) - 0.5) * w
            v.append((u * math.cos(pit) + sweep, u * math.sin(pit), r))
    for i in range(R - 1):
        for j in range(C - 1):
            a = i * C + j
            f.append((a, a + 1, a + C + 1, a + C))
    me = _mesh("FanBlade", v, f, smooth=True)
    _MESHES[key] = me
    return me


def text(name, body, size, loc, mat, coll, rot=(math.pi / 2, 0, 0), align='CENTER'):
    """Flat text label; default orientation faces -Y (front of a device)."""
    cu = bpy.data.curves.new(PREFIX + name, 'FONT')
    cu.body = body
    cu.size = size
    try:
        cu.align_x = align
        cu.align_y = 'CENTER'
    except Exception:
        pass
    cu.materials.append(mat)
    obj = bpy.data.objects.new(PREFIX + name, cu)
    obj.location = loc
    obj.rotation_euler = rot
    _adopt(obj)
    coll.objects.link(obj)
    return obj


# =====================================================================
# 5. GREENHOUSE STRUCTURE
# =====================================================================

def roof_z(y):
    """Height of the roof surface above a point at distance y from the ridge line."""
    hw = GH_WIDTH / 2
    return EAVE_HEIGHT + (RIDGE_HEIGHT - EAVE_HEIGHT) * (1 - abs(y) / hw)


def build_structure(coll, roof_coll):
    L, W = GH_LENGTH, GH_WIDTH
    hl, hw = L / 2, W / 2
    fs = FRAME_SIZE
    brown = M("frame_brown")
    alu = M("aluminium")
    poly = mat_polycarbonate()
    plinth = _MATS["Plinth"]
    wall_h = EAVE_HEIGHT - BASE_HEIGHT
    inset = fs / 2 + PANEL_THICKNESS

    # --- white block plinth (with a gap under the door only if wanted) -----
    pt = 0.10
    box("Plinth_Back", (L + 2 * pt, pt, BASE_HEIGHT), (0, hw + pt / 2 - 0.02, BASE_HEIGHT / 2), plinth, coll)
    box("Plinth_Front", (L + 2 * pt, pt, BASE_HEIGHT), (0, -hw - pt / 2 + 0.02, BASE_HEIGHT / 2), plinth, coll)
    for sx in (-1, 1):
        box(f"Plinth_Side{sx}", (pt, W, BASE_HEIGHT), (sx * (hl + pt / 2 - 0.02), 0, BASE_HEIGHT / 2), plinth, coll)

    # --- post positions ------------------------------------------------
    door_x0, door_x1 = DOOR_X0, DOOR_X0 + DOOR_WIDTH
    front_posts = sorted({-hl, door_x0, door_x1, hl} | ({0.0} if not (door_x0 - 0.15 < 0 < door_x1 + 0.15) else set()))
    for a, b in list(zip(front_posts, front_posts[1:])):     # split wide bays like the real frame
        if b - a > 0.75 and not (abs(a - door_x0) < 1e-6 and abs(b - door_x1) < 1e-6):
            front_posts.append((a + b) / 2)
    front_posts.sort()
    back_posts = [-hl, 0.0, hl]
    gable_posts = [-hw, 0.0, hw]

    def post(name, x, y, top):
        box(name, (fs, fs, top - BASE_HEIGHT), (x, y, (top + BASE_HEIGHT) / 2), brown, coll)

    # long walls
    for side, ys, posts in (("Front", -hw, front_posts), ("Back", hw, back_posts)):
        yin = ys - math.copysign(inset, ys)
        for i, x in enumerate(posts):
            xi = max(-hl + fs / 2, min(hl - fs / 2, x))
            post(f"Post_{side}_{i}", xi, yin, EAVE_HEIGHT)
        # sill and eave beams
        box(f"Sill_{side}", (L, fs, fs), (0, yin, BASE_HEIGHT + fs / 2), brown, coll)
        box(f"Eave_{side}", (L, fs, fs), (0, yin, EAVE_HEIGHT - fs / 2), brown, coll)
        # panels between posts (skip the door bay on the front)
        for i in range(len(posts) - 1):
            x0, x1 = posts[i], posts[i + 1]
            if side == "Front" and abs(x0 - door_x0) < 1e-6 and abs(x1 - door_x1) < 1e-6:
                above = EAVE_HEIGHT - DOOR_TOP
                if above > 0.01:
                    box("Panel_AboveDoor", (x1 - x0, PANEL_THICKNESS, above),
                        ((x0 + x1) / 2, ys, DOOR_TOP + above / 2), poly, coll, shadow=False)
                continue
            box(f"Panel_{side}_{i}", (x1 - x0, PANEL_THICKNESS, wall_h),
                ((x0 + x1) / 2, ys, BASE_HEIGHT + wall_h / 2), poly, coll, shadow=False)
        # exterior aluminium corner trims and top trim
        yout = ys + math.copysign(0.012, ys)
        for sx in (-1, 1):
            box(f"Trim_{side}_{sx}", (0.045, 0.012, EAVE_HEIGHT - BASE_HEIGHT + 0.02),
                (sx * (hl - 0.0225), yout, (EAVE_HEIGHT + BASE_HEIGHT) / 2), alu, coll)
        box(f"TrimTop_{side}", (L + 0.03, 0.012, 0.035), (0, yout, EAVE_HEIGHT - 0.0175), alu, coll)
        box(f"TrimBottom_{side}", (L + 0.03, 0.012, 0.03), (0, yout, BASE_HEIGHT + 0.015), alu, coll)

    # gable walls (rectangle + triangle), mid post up to the ridge
    for sx in (-1, 1):
        x = sx * hl
        xin = x - sx * inset
        for i, y in enumerate(gable_posts):
            top = roof_z(y)
            yi = max(-hw + fs / 2, min(hw - fs / 2, y))
            post(f"Post_Gable{sx}_{i}", xin, yi, top)
        box(f"Sill_Gable{sx}", (fs, W, fs), (xin, 0, BASE_HEIGHT + fs / 2), brown, coll)
        box(f"Eave_Gable{sx}", (fs, W, fs), (xin, 0, EAVE_HEIGHT - fs / 2), brown, coll)
        for i in range(len(gable_posts) - 1):
            y0, y1 = gable_posts[i], gable_posts[i + 1]
            box(f"Panel_Gable{sx}_{i}", (PANEL_THICKNESS, y1 - y0, wall_h),
                (x, (y0 + y1) / 2, BASE_HEIGHT + wall_h / 2), poly, coll, rot=(0, 0, 0), shadow=False)
        # triangle panel
        t = PANEL_THICKNESS / 2
        verts = [(x - t, -hw, EAVE_HEIGHT), (x - t, hw, EAVE_HEIGHT), (x - t, 0, RIDGE_HEIGHT),
                 (x + t, -hw, EAVE_HEIGHT), (x + t, hw, EAVE_HEIGHT), (x + t, 0, RIDGE_HEIGHT)]
        faces = [(0, 1, 2), (3, 5, 4), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)]
        me = _mesh(f"GableTriangle{sx}", verts, faces)
        me.materials.append(poly)
        tri = bpy.data.objects.new(PREFIX + f"GableTriangle{sx}", me)
        if hasattr(tri, "visible_shadow"):
            tri.visible_shadow = False
        roof_coll.objects.link(tri)
        # rafters along the gable edge (inside) and aluminium trims (outside)
        for sy in (-1, 1):
            beam(f"Rafter_Gable{sx}_{sy}", (xin, sy * hw, EAVE_HEIGHT), (xin, 0, RIDGE_HEIGHT), fs, brown, roof_coll)
            beam(f"TrimRake{sx}_{sy}", (x + sx * 0.012, sy * (hw + ROOF_OVERHANG), EAVE_HEIGHT - 0.01),
                 (x + sx * 0.012, 0, RIDGE_HEIGHT + 0.012), 0.03, alu, roof_coll)
            box(f"TrimCorner_Gable{sx}_{sy}", (0.012, 0.045, EAVE_HEIGHT - BASE_HEIGHT + 0.02),
                (x + sx * 0.012, sy * (hw - 0.0225), (EAVE_HEIGHT + BASE_HEIGHT) / 2), alu, coll)

    # mid rafters + ridge beam
    for sy in (-1, 1):
        beam(f"Rafter_Mid_{sy}", (0, sy * (hw - inset), EAVE_HEIGHT), (0, 0, RIDGE_HEIGHT - fs / 2), fs, brown, roof_coll)
    box("RidgeBeam", (L, fs, fs), (0, 0, RIDGE_HEIGHT - fs), brown, roof_coll)

    # roof panels (one per side, with overhang) and the aluminium ridge cap
    rise = RIDGE_HEIGHT - EAVE_HEIGHT
    slope_len = math.hypot(hw + ROOF_OVERHANG, rise * (hw + ROOF_OVERHANG) / hw)
    ang = math.atan2(rise, hw)
    for sy in (-1, 1):
        yc = sy * (hw + ROOF_OVERHANG) / 2
        zc = RIDGE_HEIGHT - rise * ((hw + ROOF_OVERHANG) / 2) / hw + 0.006
        box(f"RoofPanel_{sy}", (L + 2 * ROOF_OVERHANG, slope_len, PANEL_THICKNESS),
            (0, yc, zc), poly, roof_coll, rot=(-sy * ang, 0, 0), shadow=False)
        box(f"RoofEdgeTrim_{sy}", (L + 2 * ROOF_OVERHANG + 0.02, 0.03, 0.03),
            (0, sy * (hw + ROOF_OVERHANG), EAVE_HEIGHT - rise * ROOF_OVERHANG / hw), alu, roof_coll)
    box("RidgeCap", (L + 2 * ROOF_OVERHANG + 0.02, 0.10, 0.012), (0, 0, RIDGE_HEIGHT + 0.012), alu, roof_coll)


def build_door(coll):
    """Hinged door: GH_DoorControl['door_open'] (0..1) drives the hinge."""
    hw = GH_WIDTH / 2
    fs = FRAME_SIZE
    brown = M("frame_brown")
    alu = M("aluminium")
    poly = mat_polycarbonate()
    h = DOOR_TOP - BASE_HEIGHT - 0.01
    w = DOOR_WIDTH - 0.01

    ctrl = bpy.data.objects.new(PREFIX + "DoorControl", None)
    ctrl.empty_display_type = 'SPHERE'
    ctrl.empty_display_size = 0.05
    ctrl.location = (DOOR_X0 + DOOR_WIDTH / 2, -hw - 0.25, DOOR_TOP + 0.15)
    coll.objects.link(ctrl)
    ctrl["door_open"] = 0.0
    try:
        ui = ctrl.id_properties_ui("door_open")
        ui.update(min=0.0, max=1.0, soft_min=0.0, soft_max=1.0,
                  description="0 = closed, 1 = fully open")
    except Exception:
        pass

    hinge = bpy.data.objects.new(PREFIX + "DoorHinge", None)
    hinge.empty_display_type = 'SINGLE_ARROW'
    hinge.empty_display_size = 0.2
    hinge.location = (DOOR_X0 + 0.005, -hw, BASE_HEIGHT + 0.005)
    coll.objects.link(hinge)

    parts = [
        box("Door_Panel", (w, PANEL_THICKNESS, h), (w / 2, 0, h / 2), poly, coll, shadow=False),
        box("Door_Frame_L", (fs, fs, h), (fs / 2, 0.012, h / 2), brown, coll),
        box("Door_Frame_R", (fs, fs, h), (w - fs / 2, 0.012, h / 2), brown, coll),
        box("Door_Frame_T", (w, fs, fs), (w / 2, 0.012, h - fs / 2), brown, coll),
        box("Door_Frame_B", (w, fs, fs), (w / 2, 0.012, fs / 2), brown, coll),
        box("Door_Frame_M", (w, fs, fs), (w / 2, 0.012, h * 0.5), brown, coll),
        box("Door_Trim_Edge", (0.04, 0.012, h), (w - 0.02, -0.012, h / 2), alu, coll),
        # hasp + padlock on the outside, at the free edge
        box("Door_Hasp", (0.09, 0.006, 0.03), (w - 0.02, -0.016, h * 0.50), M("steel"), coll),
        box("Door_Padlock", (0.04, 0.018, 0.045), (w + 0.01, -0.024, h * 0.50 - 0.04), M("steel"), coll),
        box("Door_Pull", (0.02, 0.03, 0.10), (w - 0.07, -0.024, h * 0.50), M("steel"), coll),
    ]
    for p in parts:
        p.parent = hinge

    # driver: hinge Z rotation = -angle * door_open   (opens outwards)
    fc = hinge.driver_add("rotation_euler", 2)
    for m in list(fc.modifiers):
        fc.modifiers.remove(m)
    drv = fc.driver
    drv.type = 'SCRIPTED'
    var = drv.variables.new()
    var.name = "door"
    var.type = 'SINGLE_PROP'
    var.targets[0].id_type = 'OBJECT'
    var.targets[0].id = ctrl
    var.targets[0].data_path = '["door_open"]'
    drv.expression = f"-{math.radians(DOOR_MAX_ANGLE_DEG):.4f} * door"
    return ctrl


# =====================================================================
# 6. FLOOR, GRASS, BASIN
# =====================================================================

def build_ground(coll, rng):
    L, W = GH_LENGTH, GH_WIDTH
    box("Lawn", (40, 40, 0.02), (0, 0, -0.011), _MATS["Lawn"], coll)
    box("Floor_Dirt", (L - 0.02, W - 0.02, 0.02), (0, 0, -0.006), _MATS["Dirt"], coll)


def build_grass(coll, rng):
    """All blades in ONE mesh: interior strips along the walls (as in the
    video) + a tufty ring around the outside of the plinth + lawn scatter."""
    L, W = GH_LENGTH, GH_WIDTH
    hl, hw = L / 2, W / 2
    verts, faces = [], []

    def blade(x, y, hmin=0.04, hmax=0.12):
        h = rng.uniform(hmin, hmax)
        a = rng.uniform(0, 2 * math.pi)
        lean = rng.uniform(0.0, 0.35) * h
        wdt = rng.uniform(0.004, 0.008)
        dx, dy = math.cos(a) * wdt, math.sin(a) * wdt
        la = rng.uniform(0, 2 * math.pi)
        i = len(verts)
        verts.extend([(x - dx, y - dy, 0.0), (x + dx, y + dy, 0.0),
                      (x + math.cos(la) * lean, y + math.sin(la) * lean, h)])
        faces.append((i, i + 1, i + 2))

    def tuft(cx, cy, n, spread, **kw):
        for _ in range(n):
            blade(cx + rng.gauss(0, spread), cy + rng.gauss(0, spread), **kw)

    door_x0, door_x1 = DOOR_X0, DOOR_X0 + DOOR_WIDTH
    # inside: strips along every wall (no grass in front of the door)
    for _ in range(140):
        side = rng.randrange(4)
        d = abs(rng.gauss(0, 0.07)) + 0.02
        if side == 0:
            x, y = rng.uniform(-hl + 0.03, hl - 0.03), hw - d
        elif side == 1:
            x, y = rng.uniform(-hl + 0.03, hl - 0.03), -hw + d
            if door_x0 - 0.05 < x < door_x1 + 0.05:
                continue
        elif side == 2:
            x, y = -hl + d, rng.uniform(-hw + 0.03, hw - 0.03)
        else:
            x, y = hl - d, rng.uniform(-hw + 0.03, hw - 0.03)
        tuft(x, y, rng.randint(5, 12), 0.015)
    # outside ring around the plinth
    for _ in range(260):
        ang = rng.uniform(0, 2 * math.pi)
        rx, ry = hl + 0.12 + abs(rng.gauss(0, 0.25)), hw + 0.12 + abs(rng.gauss(0, 0.25))
        x = max(-rx, min(rx, math.cos(ang) * rx * 1.3))
        y = max(-ry, min(ry, math.sin(ang) * ry * 1.3))
        if abs(x) < hl + 0.12 and abs(y) < hw + 0.12:
            continue
        tuft(x, y, rng.randint(6, 14), 0.02, hmin=0.05, hmax=0.16)
    # sparse lawn
    for _ in range(500):
        x, y = rng.uniform(-6, 6), rng.uniform(-6, hw + 0.6)
        if abs(x) < hl + 0.15 and abs(y) < hw + 0.15:
            continue
        tuft(x, y, rng.randint(3, 8), 0.03, hmin=0.03, hmax=0.09)

    me = _mesh("GrassBlades", verts, faces, fix_normals=False)
    me.materials.append(_MATS["GrassBlades"])
    obj = bpy.data.objects.new(PREFIX + "GrassBlades", me)
    if hasattr(obj, "visible_shadow"):
        obj.visible_shadow = False
    coll.objects.link(obj)
    return obj


def build_basin(coll, rng, soil_mat=None):
    bx, by = BASIN_CENTER
    R = BASIN_OUTER_RADIUS
    H = BASIN_HEIGHT
    profile = [
        (0.001, 0.0), (R * 0.78, 0.0), (R * 0.82, 0.02), (R * 0.98, H - 0.03),
        (R + 0.012, H - 0.01), (R + 0.006, H + 0.005), (R - 0.03, H + 0.008),
        (R - 0.05, H - 0.02), (R * 0.72, 0.05), (0.001, 0.05),
    ]
    basin = lathe("Basin", profile, 56, _MATS["Basin"], coll, (bx, by, 0.0))
    # soil disc: radius = inner wall radius at the soil level
    z0, z1 = 0.05, H - 0.02
    r0, r1 = R * 0.72, R - 0.05
    r_soil = r0 + (r1 - r0) * (SOIL_LEVEL - z0) / (z1 - z0) + 0.003
    soil = disc("BasinSoil", r_soil, 10, 48, 0.008, soil_mat or _MATS["PotSoil"], coll,
                (bx, by, SOIL_LEVEL), rng)
    return basin, soil


# =====================================================================
# 7. INTERIOR: FANS, POWER, ELECTRONICS, FURNITURE, SENSORS
# =====================================================================
# Every device is modelled in its own local frame (X = width, Z = up, the
# FRONT faces -Y) inside a "with group(...)" block, then placed in the room.

def layout():
    """Where things stand (world metres), matched to the walkthrough video:
    door front-left; back wall = 2 fans + charge controller + battery;
    table in the back-left corner, stool in front of it; can back-right."""
    hl, hw = GH_LENGTH / 2, GH_WIDTH / 2
    return dict(
        table=(-hl + 0.44, hw - 0.25),          # centre of the 0.80 x 0.42 table
        stool=(-hl + 0.22, 0.17),
        fan_a=(0.235, hw - 0.033, 1.60),        # right of the middle post
        fan_b=(hl - 0.235, hw - 0.033, 1.60),   # next to the back-right corner post
        controller=(0.40, hw - 0.040, 1.20),
        battery=(0.40, hw - 0.135),
        socket=(0.10, hw - 0.032, 1.02),
        can=(hl - 0.17, hw - 0.19),
        trunk_z=1.34,
        wall_y=hw - 0.030,
    )


def fplate(name, w, h, d, loc, mat, coll, r=0.003, bev=0.001, tilt=0.0):
    """Rounded plate standing up: w wide (X), h tall (Z), d deep (Y)."""
    return rbox(name, (w, h, d), loc, mat, coll, r=r, bev=bev, rot=(math.pi / 2 + tilt, 0, 0))


def l2w(origin, rot_z, p):
    """Local point of a group (rotated about Z only) -> world point."""
    c, s = math.cos(rot_z), math.sin(rot_z)
    return (origin[0] + c * p[0] - s * p[1], origin[1] + s * p[0] + c * p[1], origin[2] + p[2])


def spin_driver(obj, axis, speed):
    fc = obj.driver_add("rotation_euler", axis)
    for m in list(fc.modifiers):
        fc.modifiers.remove(m)
    fc.driver.type = 'SCRIPTED'
    fc.driver.expression = f"frame * {speed}"


def wire_mat(i):
    keys = ("wire_red", "wire_orange", "wire_black", "wire_white", "wire_blue", "terminal_green",
            "label_yellow", "stool_wood")
    return M(keys[i % len(keys)])


# --- exhaust fans -------------------------------------------------------

def build_fan(coll, name, loc):
    """Square black exhaust fan: frame plate with round opening, shroud,
    5 pitched translucent blades on a rotor, motor held by an X brace."""
    blk = M("fan_black")
    s, t, hole = 0.36, 0.030, 0.150
    with group(name, coll, loc):
        part(name + "_Frame", plate_with_hole_mesh(s, hole, t), (0, 0, 0), blk, coll)
        lathe(name + "_Shroud", [(hole - 0.003, 0.0), (hole + 0.005, 0.0), (hole + 0.005, 0.040),
                                 (hole - 0.003, 0.040)], 48, blk, coll, (0, t / 2 - 0.004, 0), rot=(math.pi / 2, 0, 0))
        a = s / 2 - 0.022
        part(name + "_Screws", cyls_mesh("FanScrews", [((sx * a, sz * a, t / 2 + 0.002), 0.006, 0.004)
                                                       for sx in (-1, 1) for sz in (-1, 1)], seg=10),
             (0, 0, 0), M("steel"), coll, rot=(math.pi / 2, 0, 0))
        # motor on an X brace (room side)
        cyl(name + "_Motor", 0.050, 0.060, (0, -0.062, 0), blk, coll, (math.pi / 2, 0, 0), seg=28)
        cyl(name + "_MotorCap", 0.032, 0.010, (0, -0.096, 0), M("router_black"), coll, (math.pi / 2, 0, 0), seg=24)
        for sx in (-1, 1):
            for sz in (-1, 1):
                beam(f"{name}_Brace{sx}{sz}", (sx * (s / 2 - 0.030), -0.030, sz * (s / 2 - 0.030)),
                     (sx * 0.040, -0.068, sz * 0.040), 0.013, blk, coll)
        with group(name + "_Rotor", coll, (0, -0.012, 0)) as rotor:
            cyl(name + "_Hub", 0.038, 0.030, (0, 0, 0), M("fan_blade"), coll, (math.pi / 2, 0, 0), seg=24)
            for i in range(5):
                part(f"{name}_Blade{i}", fan_blade_mesh(r1=0.140), (0, 0, 0), M("fan_blade"), coll,
                     rot=(0, 2 * math.pi * i / 5, 0))
        if FAN_SPIN:
            spin_driver(rotor, 1, 0.35)
    return loc


# --- power: PWM solar charge controller and battery ---------------------

def build_charge_controller(coll, loc):
    """White PWM 'Smart Battery Charger': finned wings, LCD with three
    7-segment rows, knob, LEDs, 2 buttons, 4 USB ports, blue 6-way terminal
    strip. Returns the 6 terminal points (world)."""
    W, D, H = 0.19, 0.036, 0.122
    wh = M("pi_white")
    blue = M("ctrl_blue")
    groove = make_mat("CC_Groove", (0.36, 0.37, 0.39), rough=0.6)
    yf = -D / 2
    with group("ChargeController", coll, loc):
        fplate("CC_Body", W, H, D, (0, 0, 0), wh, coll, r=0.014, bev=0.007)
        fplate("CC_Face", W * 0.60, H * 0.78, 0.004, (0, yf - 0.001, 0.006), wh, coll, r=0.006, bev=0.0012)
        part("CC_Grooves", cubes_mesh("CCGrooves", [((sx * (W / 2 - 0.022), yf - 0.0002, -0.038 + k * 0.0135),
                                                     (0.028, 0.0025, 0.0035))
                                                    for sx in (-1, 1) for k in range(6)]),
             (0, 0, 0), groove, coll)
        fplate("CC_LCD", 0.074, 0.042, 0.003, (0.004, yf - 0.0035, 0.018), M("lcd_bg"), coll, r=0.002, bev=0.0006)
        origins = [(0.010 + c * 0.0072, 0.0125 - r * 0.0125) for r in range(3) for c in range(3)]
        part("CC_Digits", seven_seg_digits("CCDigits", origins, w=0.0048, h=0.0085, t=0.0009),
             (0.004, yf - 0.0052, 0.018), M("lcd_digit"), coll)
        for r, lab in enumerate(("INPUT", "BATTERY", "OUTPUT")):
            text(f"CC_Lab{r}", lab, 0.0042, (-0.012, yf - 0.0051, 0.018 + 0.0125 - r * 0.0125), M("lcd_digit"), coll)
            text(f"CC_Unit{r}", "V A", 0.0045, (0.033, yf - 0.0051, 0.018 + 0.0125 - r * 0.0125), M("lcd_digit"), coll)
        text("CC_Title", "Smart Battery Charger", 0.0062, (0.002, yf - 0.0032, 0.048), blue, coll)
        text("CC_PWM", "PWM", 0.0085, (-0.033, yf - 0.0032, -0.010), blue, coll)
        cyl("CC_Knob", 0.0055, 0.004, (-0.033, yf - 0.005, -0.023), blue, coll, (math.pi / 2, 0, 0))
        cyl("CC_LedR", 0.0016, 0.002, (-0.013, yf - 0.0035, -0.012), M("led_red"), coll, (math.pi / 2, 0, 0), seg=8)
        cyl("CC_LedG", 0.0016, 0.002, (-0.004, yf - 0.0035, -0.012), M("led_green"), coll, (math.pi / 2, 0, 0), seg=8)
        for i, x in enumerate((0.013, 0.029)):
            fplate(f"CC_Btn{i}", 0.0095, 0.0095, 0.004, (x, yf - 0.0045, -0.016), blue, coll, r=0.0012, bev=0.0006)
        for sx in (-1, 1):
            for k in range(2):
                box(f"CC_USB{sx}{k}", (0.013, 0.003, 0.0058), (sx * (W / 2 - 0.022), yf - 0.0012, -0.047 + k * 0.011),
                    M("header_black"), coll)
                box(f"CC_USBTongue{sx}{k}", (0.010, 0.0032, 0.0015), (sx * (W / 2 - 0.022), yf - 0.0013, -0.047 + k * 0.011),
                    M("steel"), coll)
        zt = -H / 2 + 0.013
        fplate("CC_TermStrip", 0.125, 0.024, 0.012, (0, yf - 0.004, zt), blue, coll, r=0.002, bev=0.001)
        xs = [-0.0525 + i * 0.021 for i in range(6)]
        part("CC_TermScrews", cyls_mesh("CCScrews", [((x, zt + 0.003, -(yf - 0.0105)), 0.0036, 0.002) for x in xs], seg=12),
             (0, 0, 0), M("steel"), coll, rot=(math.pi / 2, 0, 0))
        part("CC_TermHoles", cubes_mesh("CCHoles", [((x, yf - 0.006, -H / 2 + 0.0005), (0.006, 0.006, 0.002)) for x in xs]),
             (0, 0, 0), M("header_black"), coll)
    return [(loc[0] + x, loc[1] + yf - 0.006, loc[2] - H / 2) for x in xs]


def build_battery(coll, loc):
    """Black lead-acid battery with blue/white front label, vent caps,
    terminal posts with red/blue covers, yellow sticker, and red/black
    alligator clamps; standing on two concrete blocks.
    Returns the cable ends of the + and - clamps (world)."""
    W, D, H = 0.24, 0.172, 0.170
    z0 = 0.075
    blk = M("battery_top")
    with group("Battery", coll, loc):
        for i, dx in enumerate((-0.064, 0.064)):
            rbox(f"Block{i}", (0.124, 0.20, 0.075), (dx, 0.0, 0.0375), M("concrete"), coll, r=0.004, bev=0.004)
        rbox("Batt_Case", (W, D, H), (0, 0, z0 + H / 2), blk, coll, r=0.008, bev=0.003)
        fplate("Batt_LabelBlue", W * 0.92, 0.078, 0.002, (0, -D / 2 - 0.0008, z0 + 0.058), M("battery_label"), coll, r=0.004)
        fplate("Batt_LabelWhite", W * 0.92, 0.018, 0.002, (0, -D / 2 - 0.0012, z0 + 0.108), M("pi_white"), coll, r=0.002)
        fplate("Batt_LabelBadge", 0.07, 0.040, 0.002, (-0.04, -D / 2 - 0.0016, z0 + 0.060), M("pi_white"), coll, r=0.015)
        rbox("Batt_Lid", (W + 0.004, D + 0.004, 0.022), (0, 0, z0 + H + 0.011), blk, coll, r=0.008, bev=0.004)
        z1 = z0 + H + 0.022
        part("Batt_Caps", cyls_mesh("BattCaps", [((-0.085 + i * 0.034, 0.025, z1 + 0.002), 0.011, 0.005) for i in range(6)],
                                    seg=16), (0, 0, 0), M("battery"), coll)
        box("Batt_Strap", (0.11, 0.014, 0.004), (0, 0.062, z1 + 0.002), M("rubber"), coll)
        for sx in (-1, 1):
            cyl(f"Batt_Post{sx}", 0.009, 0.022, (sx * 0.088, -0.052, z1 + 0.011), M("steel"), coll, seg=16)
        cyl("Batt_CapRed", 0.013, 0.016, (-0.088, -0.052, z1 + 0.016), M("terminal_red"), coll, seg=20)
        cyl("Batt_CapBlue", 0.011, 0.012, (0.088, 0.030, z1 + 0.006), M("cap_blue"), coll, seg=20)
        box("Batt_Sticker", (0.058, 0.040, 0.0012), (-0.035, -0.035, z1 + 0.0006), M("label_yellow"), coll)
        for i, (sx, col) in enumerate(((-1, "clamp_red"), (1, "router_black"))):
            with group(f"Clamp{i}", coll, (sx * 0.088, -0.052, z1 + 0.026), (0, 0, math.radians(80 if sx < 0 else 100))):
                box(f"Clamp{i}_JawTop", (0.060, 0.015, 0.006), (0.026, 0, 0.007), M(col), coll, rot=(0, -0.22, 0))
                box(f"Clamp{i}_JawBot", (0.060, 0.015, 0.006), (0.026, 0, -0.007), M(col), coll, rot=(0, 0.22, 0))
                cyl(f"Clamp{i}_Spring", 0.005, 0.017, (0.030, 0, 0), M("steel"), coll, (math.pi / 2, 0, 0), seg=10)
                box(f"Clamp{i}_Teeth", (0.012, 0.012, 0.010), (0.002, 0, 0), M("steel"), coll)
    ends = []
    for sx, ang in ((-1, 80), (1, 100)):
        a = math.radians(ang)
        cx, cy, cz = sx * 0.088 + math.cos(a) * 0.058, -0.052 + math.sin(a) * 0.058, z1 + 0.026
        ends.append((loc[0] + cx, loc[1] + cy, cz))
    return ends


def build_socket_box(coll, loc):
    """Surface socket box with a red and a black rocker switch."""
    with group("SocketBox", coll, loc):
        fplate("Socket_Body", 0.085, 0.140, 0.040, (0, 0, 0), M("pvc_white"), coll, r=0.006, bev=0.003)
        fplate("Socket_SwR", 0.017, 0.024, 0.007, (-0.018, -0.022, 0.035), M("terminal_red"), coll, r=0.002, tilt=0.15)
        fplate("Socket_SwB", 0.017, 0.024, 0.007, (0.018, -0.022, 0.035), M("router_black"), coll, r=0.002, tilt=-0.15)
        fplate("Socket_Face", 0.052, 0.052, 0.004, (0, -0.021, -0.028), M("pi_white"), coll, r=0.004)
        part("Socket_Holes", cyls_mesh("SocketHoles", [((-0.011, -0.036, 0.024), 0.0035, 0.002),
                                                       ((0.011, -0.036, 0.024), 0.0035, 0.002),
                                                       ((0.0, -0.016, 0.024), 0.0045, 0.002)], seg=10),
             (0, 0, 0), M("header_black"), coll, rot=(math.pi / 2, 0, 0))


def build_watering_can(coll, loc, rot_z):
    g = M("can_green")
    with group("WateringCan", coll, loc, (0, 0, rot_z)):
        body = lathe("Can_Body", [(0.001, 0.0), (0.096, 0.0), (0.104, 0.006), (0.110, 0.030), (0.112, 0.140),
                                  (0.106, 0.205), (0.088, 0.243), (0.055, 0.262), (0.001, 0.266)], 36, g, coll, (0, 0, 0))
        body.scale = (1.0, 0.64, 1.0)
        cyl("Can_Neck", 0.040, 0.034, (-0.045, 0, 0.270), g, coll, seg=24)
        cyl("Can_NeckHole", 0.032, 0.002, (-0.045, 0, 0.287), M("router_black"), coll, seg=24)
        sp0, sp1 = Vector((0.080, 0, 0.050)), Vector((0.300, 0, 0.360))
        beam("Can_Spout", sp0, sp1, 0.024, g, coll, round_=True)
        d = (sp1 - sp0).normalized()
        beam("Can_Rose", sp1 - d * 0.005, sp1 + d * 0.032, 0.062, g, coll, round_=True)
        beam("Can_RoseFace", sp1 + d * 0.032, sp1 + d * 0.034, 0.056, M("pvc_white"), coll, round_=True)
        wire("Can_Handle", [(-0.090, 0, 0.180), (-0.110, 0, 0.330), (-0.020, 0, 0.360), (0.050, 0, 0.250)],
             0.012, g, coll)


# --- table electronics --------------------------------------------------

def build_terminal_block(coll, name, n, loc, rot_z=0.0):
    """Green PCB screw terminal, n ways, 5 mm pitch; wire holes face -Y."""
    p = 0.005
    with group(name, coll, loc, (0, 0, rot_z)):
        box(name + "_Body", (n * p, 0.0078, 0.010), (0, 0, 0.005), M("terminal_green"), coll)
        part(name + "_Screws", cyls_mesh(f"TBScrews{n}", [(((i - (n - 1) / 2) * p, 0.0006, 0.0104), 0.0017, 0.0010)
                                                         for i in range(n)], seg=10), (0, 0, 0), M("steel"), coll)
        part(name + "_Holes", cubes_mesh(f"TBHoles{n}", [(((i - (n - 1) / 2) * p, -0.0039, 0.0042), (0.0032, 0.0010, 0.0032))
                                                        for i in range(n)]), (0, 0, 0), M("header_black"), coll)


def build_pi_case(coll, loc, rot_z):
    """Raspberry Pi 4/5 in the official red/white case. Returns local port points."""
    L, W = 0.094, 0.068
    with group("RaspberryPi", coll, loc, (0, 0, rot_z)):
        rbox("Pi_Base", (L, W, 0.020), (0, 0, 0.010), M("pi_red"), coll, r=0.008, bev=0.002)
        rbox("Pi_Lid", (L, W, 0.011), (0, 0, 0.0255), M("pi_white"), coll, r=0.008, bev=0.003)
        box("Pi_GPIOSlot", (0.054, 0.007, 0.0012), (0.0, W / 2 - 0.012, 0.0312), M("header_black"), coll)
        box("Pi_EndOpening", (0.0025, W - 0.010, 0.016), (-L / 2 - 0.0004, 0, 0.0125), M("header_black"), coll)
        box("Pi_Eth", (0.004, 0.016, 0.0135), (-L / 2 - 0.0012, -0.021, 0.0125), M("steel"), coll)
        box("Pi_EthHole", (0.0043, 0.012, 0.009), (-L / 2 - 0.0013, -0.021, 0.0115), M("header_black"), coll)
        for i, y in enumerate((-0.0015, 0.0175)):
            box(f"Pi_USB{i}", (0.004, 0.0145, 0.0145), (-L / 2 - 0.0012, y, 0.0125), M("steel"), coll)
            for dz in (-0.0035, 0.0035):
                box(f"Pi_USBTongue{i}{dz > 0}", (0.0042, 0.011, 0.0016), (-L / 2 - 0.0013, y, 0.0125 + dz),
                    M("cap_blue"), coll)
        for i, (x, w) in enumerate(((0.031, 0.011), (0.014, 0.008), (0.0, 0.008), (-0.016, 0.007))):
            box(f"Pi_SidePort{i}", (w, 0.002, 0.005), (x, -W / 2 - 0.0005, 0.0085), M("header_black"), coll)
        box("Pi_SD", (0.002, 0.014, 0.003), (L / 2 + 0.0005, 0, 0.005), M("header_black"), coll)
        rbox("Pi_USBC_Plug", (0.012, 0.022, 0.008), (0.031, -W / 2 - 0.012, 0.0085), M("pi_white"), coll,
             r=0.003, bev=0.002)
        part("Pi_Feet", cyls_mesh("PiFeet", [((sx * 0.038, sy * 0.026, -0.0008), 0.004, 0.0016)
                                             for sx in (-1, 1) for sy in (-1, 1)]), (0, 0, 0), M("rubber"), coll)
    return dict(usbc=(0.031, -W / 2 - 0.023, 0.0085), eth=(-L / 2 - 0.004, -0.021, 0.0115),
                usb=(-L / 2 - 0.004, 0.0175, 0.0125), gpio=(0.0, W / 2 - 0.012, 0.032))


def build_steel_sensor(coll, loc):
    """SenTec SEM228P PAR sensor (as in the product photo): anodised
    aluminium can on a round base plate, white cosine diffuser on top, green
    bubble level, three levelling screws and a side cable gland."""
    st = _MATS["BrushedSteel"]
    with group("PAR_Sensor", coll, loc):
        lathe("PAR_Body", [(0.0005, 0.010), (0.060, 0.010), (0.0605, 0.0108), (0.0605, 0.0152), (0.060, 0.016),
                           (0.044, 0.016), (0.0425, 0.0175), (0.0425, 0.074), (0.0415, 0.078), (0.036, 0.0795),
                           (0.024, 0.0795), (0.024, 0.0800), (0.0005, 0.0800)], 48, st, coll, (0, 0, 0))
        lathe("PAR_Diffuser", [(0.0005, 0.0815), (0.0235, 0.0800), (0.0235, 0.0806), (0.018, 0.0818),
                               (0.0005, 0.0822)], 36, M("dome_white"), coll, (0, 0, 0))
        for i, z in enumerate((0.058, 0.064)):
            lathe(f"PAR_Groove{i}", [(0.0428, z), (0.0431, z), (0.0431, z + 0.0012), (0.0428, z + 0.0012)], 48,
                  M("battery"), coll, (0, 0, 0))
        for i, a in enumerate((30, 150, 270)):          # levelling screws through the base plate
            x, y = 0.051 * math.cos(math.radians(a)), 0.051 * math.sin(math.radians(a))
            cyl(f"PAR_Screw{i}", 0.0028, 0.026, (x, y, 0.010), M("steel"), coll, seg=10)
            cyl(f"PAR_ScrewHead{i}", 0.0050, 0.005, (x, y, 0.0185), M("steel"), coll, seg=6)
            cyl(f"PAR_Foot{i}", 0.0045, 0.002, (x, y, 0.001), M("rubber"), coll, seg=10)
        cyl("PAR_Level", 0.0062, 0.004, (0.0, -0.051, 0.0175), make_mat("BubbleLevel", (0.25, 0.85, 0.30), rough=0.1,
                                                                        alpha=0.75), coll, seg=20)
        cyl("PAR_LevelBubble", 0.0018, 0.001, (0.001, -0.0505, 0.0198), M("pi_white"), coll, seg=10)
        cyl("PAR_Gland", 0.0075, 0.016, (0.050, 0, 0.034), M("steel"), coll, (0, math.pi / 2, 0), seg=16)
        cyl("PAR_Nut", 0.0105, 0.006, (0.046, 0, 0.034), M("steel"), coll, (0, math.pi / 2, 0), seg=6)
        cyl("PAR_Boot", 0.0055, 0.020, (0.066, 0, 0.034), M("rubber"), coll, (0, math.pi / 2, 0), seg=12)
        text("PAR_Label", "PAR", 0.006, (0, -0.0429, 0.045), M("header_black"), coll)
    return (0.076, 0.0, 0.034)


def build_relay_module(coll, loc, rot_z):
    """2-channel 5 V relay board: blue relays, screw terminals, header, LEDs."""
    T = 0.0016
    with group("RelayModule", coll, loc, (0, 0, rot_z)):
        box("Relay_PCB", (0.051, 0.039, T), (0, 0, T / 2), M("pcb_black"), coll)
        for i, y in enumerate((-0.0095, 0.0095)):
            rbox(f"Relay_{i}", (0.0195, 0.0155, 0.0155), (0.003, y, T + 0.00775), M("relay_blue"), coll, r=0.0008, bev=0.0006)
            text(f"Relay_Txt{i}", "SRD-05VDC", 0.0024, (0.003, y, T + 0.0156), M("pi_white"), coll, rot=(0, 0, 0))
            build_terminal_block(coll, f"Relay_Term{i}", 3, (0.0205, y, T), rot_z=math.pi / 2)
            box(f"Relay_Opto{i}", (0.0045, 0.0065, 0.0025), (-0.013, y, T + 0.00125), M("header_black"), coll)
            box(f"Relay_Led{i}", (0.0016, 0.0009, 0.0007), (-0.019, y + 0.004, T + 0.00035), M("led_red"), coll)
        box("Relay_HeaderBase", (0.0025, 0.0102, 0.0025), (-0.023, 0, T + 0.00125), M("header_black"), coll)
        part("Relay_Pins", pin_row(4, h=0.010, z0=T), (-0.023, 0, 0), M("gold"), coll, rot=(0, 0, math.pi / 2))
    return (-0.023, 0.0, T + 0.011)


def build_gas_sensor(coll, loc, rot_z):
    """Winsen MH-Z19C CO2 sensor (as in the product photo): gold-plated
    optical chamber on a green PCB, white 7-pin JST lead with rainbow wires."""
    with group("CO2_MHZ19C", coll, loc, (0, 0, rot_z)):
        box("CO2_PCB", (0.040, 0.021, 0.0016), (0, 0, 0.0008), M("pcb_green"), coll)
        rbox("CO2_Can", (0.0335, 0.0198, 0.0090), (0.002, 0, 0.0016 + 0.0045), M("gas_gold"), coll, r=0.0012, bev=0.0007)
        box("CO2_Window", (0.010, 0.006, 0.0004), (0.010, 0.004, 0.0108), M("pi_white"), coll)
        text("CO2_Txt", "MH-Z19C", 0.0032, (-0.004, -0.003, 0.0109), M("header_black"), coll, rot=(0, 0, 0))
        box("CO2_JST", (0.0045, 0.012, 0.005), (-0.0185, 0, 0.0041), M("pi_white"), coll)
        cols = ("wire_red", "wire_black", "label_yellow", "terminal_green", "wire_blue", "wire_white", "wire_orange")
        for i, c in enumerate(cols):
            y = -0.0045 + i * 0.0015
            wire(f"CO2_Lead{i}", [(-0.021, y, 0.004), (-0.035, y, 0.003), (-0.055, y * 1.6 + 0.004, 0.0012),
                                  (-0.080, y * 2.5 + 0.010, 0.0012), (-0.11, 0.03 + y, 0.0012)], 0.0006, M(c), coll)
        part("CO2_Pins", cubes_mesh("CO2Pins", [((0.017, (k - 2) * 0.00254, 0.0019), (0.0012, 0.0012, 0.0006))
                                                for k in range(5)]), (0, 0, 0), M("gold"), coll)


def build_breakout(coll, loc, rot_z):
    """Small black sensor breakout board with chip, header and pads."""
    with group("Breakout", coll, loc, (0, 0, rot_z)):
        box("Brk_PCB", (0.021, 0.016, 0.0016), (0, 0, 0.0008), M("pcb_black"), coll)
        box("Brk_Chip", (0.004, 0.004, 0.0012), (0.002, 0, 0.0022), M("shield"), coll)
        part("Brk_Pads", cubes_mesh("BrkPads", [((-0.0085, (i - 1.5) * 0.00254, 0.0017), (0.0017, 0.0017, 0.0002))
                                                for i in range(4)]), (0, 0, 0), M("gold"), coll)
        box("Brk_Led", (0.0016, 0.0008, 0.0007), (0.007, 0.005, 0.0019), M("led_green"), coll)


def build_esp32_devkit(coll, name, loc, rot_z=0.0):
    """ESP32 DevKit V1: black PCB, WROOM-32 module with metal shield and
    PCB antenna, micro-USB, EN/BOOT buttons, regulator, 2 x 15 pins."""
    L, W, T = 0.0515, 0.0282, 0.0016
    with group(name, coll, loc, (0, 0, rot_z)):
        box(name + "_PCB", (L, W, T), (0, 0, T / 2), M("pcb_black"), coll)
        mx0 = L / 2 - 0.0255
        box(name + "_ModPCB", (0.0255, 0.018, 0.0008), (mx0 + 0.01275, 0, T + 0.0004), M("pcb_black"), coll)
        rbox(name + "_Shield", (0.0176, 0.0166, 0.0024), (mx0 + 0.0093, 0, T + 0.002), M("shield"), coll, r=0.0005, bev=0.0003)
        text(name + "_ShieldTxt", "ESP32-WROOM-32", 0.0016, (mx0 + 0.0093, 0, T + 0.0033), M("header_black"), coll,
             rot=(0, 0, 0))
        part(name + "_Antenna", cubes_mesh("EspAntenna", [((mx0 + 0.0195 + k * 0.0012, 0.0, T + 0.00085), (0.0004, 0.014, 0.0001))
                                                          for k in range(5)]), (0, 0, 0), M("gold"), coll)
        box(name + "_USB", (0.0058, 0.0075, 0.0028), (-L / 2 + 0.0024, 0, T + 0.0014), M("shield"), coll)
        for i, y in enumerate((-0.0088, 0.0088)):
            box(f"{name}_Btn{i}", (0.0042, 0.0032, 0.0016), (-L / 2 + 0.0045, y, T + 0.0008), M("shield"), coll)
            box(f"{name}_BtnCap{i}", (0.0018, 0.0014, 0.0008), (-L / 2 + 0.0045, y, T + 0.0019), M("header_black"), coll)
        box(name + "_Reg", (0.0065, 0.0035, 0.0016), (-0.009, 0.0065, T + 0.0008), M("header_black"), coll)
        box(name + "_UART", (0.005, 0.005, 0.0009), (-0.012, -0.004, T + 0.00045), M("header_black"), coll)
        box(name + "_Led", (0.0016, 0.0008, 0.0006), (-0.003, -0.0105, T + 0.0003), M("led_red"), coll)
        for i, y in enumerate((-(W / 2 - 0.0013), W / 2 - 0.0013)):
            part(f"{name}_Pins{i}", pin_row(15, h=0.0115, z0=-0.0085), (0, y, 0), M("gold"), coll)


def build_control_stack(coll, loc, rot_z):
    """The ESP32 control stack on the upper shelf: lower board with a
    finned heatsink and buck converter, brass standoffs, upper carrier PCB
    with female headers, the ESP32 DevKit, screw terminals, capacitors.
    Returns local points where its jumper wires leave."""
    BW, BD = 0.12, 0.09
    z1, z2 = 0.012, 0.030
    with group("ESP32_ControlStack", coll, loc, (0, 0, rot_z)):
        corners = [(sx * (BW / 2 - 0.005), sy * (BD / 2 - 0.005)) for sx in (-1, 1) for sy in (-1, 1)]
        part("Stack_Standoffs", cyls_mesh("StackStandoffs", [((x, y, z1 / 2), 0.0026, z1) for x, y in corners] +
                                          [((x, y, (z1 + z2) / 2 + 0.0008), 0.0026, z2 - z1) for x, y in corners], seg=6),
             (0, 0, 0), M("brass"), coll)
        box("Stack_LowerPCB", (BW, BD, 0.0016), (0, 0, z1 + 0.0008), M("pcb_green"), coll)
        fins = [((0.0, 0.0, 0.001), (0.040, 0.030, 0.002))] + \
               [((-0.018 + k * 0.0045, 0.0, 0.002 + 0.006), (0.0012, 0.030, 0.012)) for k in range(9)]
        part("Stack_Heatsink", cubes_mesh("Heatsink", fins), (-0.020, 0.0, z1 + 0.0016), M("aluminium"), coll)
        cyl("Stack_Coil", 0.0065, 0.0065, (0.030, -0.020, z1 + 0.0049), M("header_black"), coll, seg=16)
        part("Stack_LowCaps", cyls_mesh("StackLowCaps", [((0.030, 0.012, z1 + 0.0071), 0.004, 0.011),
                                                         ((0.042, 0.012, z1 + 0.0071), 0.004, 0.011)], seg=14),
             (0, 0, 0), M("cap_blue"), coll)
        box("Stack_LowIC", (0.008, 0.006, 0.0016), (0.040, -0.020, z1 + 0.0024), M("header_black"), coll)
        box("Stack_UpperPCB", (BW, BD, 0.0016), (0, 0, z2 + 0.0008), M("pcb_green"), coll)
        zt = z2 + 0.0016
        for i, y in enumerate((-(0.0282 / 2 - 0.0013), 0.0282 / 2 - 0.0013)):
            box(f"Stack_FemaleHdr{i}", (15 * 0.00254, 0.0025, 0.0085), (0, y, zt + 0.00425), M("header_black"), coll)
        build_esp32_devkit(coll, "ESP32_DevKit", (0, 0, zt + 0.0085 + 0.0005))
        build_terminal_block(coll, "Stack_TB_F1", 3, (-0.034, -BD / 2 + 0.0055, zt))
        build_terminal_block(coll, "Stack_TB_F2", 3, (0.034, -BD / 2 + 0.0055, zt))
        build_terminal_block(coll, "Stack_TB_B1", 2, (-0.030, BD / 2 - 0.0055, zt), rot_z=math.pi)
        build_terminal_block(coll, "Stack_TB_B2", 2, (0.030, BD / 2 - 0.0055, zt), rot_z=math.pi)
        build_terminal_block(coll, "Stack_TB_L", 3, (-BW / 2 + 0.0055, 0.0, zt), rot_z=-math.pi / 2)
        part("Stack_Caps", cyls_mesh("StackCaps", [((0.050, 0.020, zt + 0.0055), 0.004, 0.011),
                                                   ((0.050, 0.031, zt + 0.0055), 0.004, 0.011)], seg=14),
             (0, 0, 0), M("router_black"), coll)
        part("Stack_CapTops", cyls_mesh("StackCapTops", [((0.050, 0.020, zt + 0.0111), 0.0036, 0.0003),
                                                         ((0.050, 0.031, zt + 0.0111), 0.0036, 0.0003)], seg=14),
             (0, 0, 0), M("steel"), coll)
        part("Stack_Resistors", cubes_mesh("StackRes", [((0.040 + (k % 2) * 0.006, -0.010 - (k // 2) * 0.004, zt + 0.0006),
                                                         (0.0032, 0.0016, 0.0012)) for k in range(6)]),
             (0, 0, 0), M("relay_blue"), coll)
        box("Stack_Led", (0.002, 0.0012, 0.0009), (0.052, 0.040, zt + 0.00045), M("led_green"), coll)
    outs = [(-0.034 + (i % 3 - 1) * 0.005, -BD / 2 + 0.002, zt + 0.004) for i in range(3)] + \
           [(0.034 + (i % 3 - 1) * 0.005, -BD / 2 + 0.002, zt + 0.004) for i in range(3)]
    return [l2w(loc, rot_z, p) for p in outs]


def build_pi_camera(coll, loc, rot):
    """Raspberry Pi camera module on a clear acrylic plate; lens looks
    along local -Y."""
    with group("PiCamera", coll, loc, rot):
        box("PiCam_PCB", (0.025, 0.001, 0.024), (0, 0, 0), M("pcb_green"), coll)
        part("PiCam_Holes", cyls_mesh("PiCamHoles", [((sx * 0.0105, sz, 0.0006), 0.0012, 0.0004)
                                                     for sx in (-1, 1) for sz in (0.0095, -0.003)], seg=10),
             (0, 0, 0), M("gold"), coll, rot=(math.pi / 2, 0, 0))
        box("PiCam_LensBox", (0.0085, 0.004, 0.0085), (0, -0.0025, 0.0025), M("header_black"), coll)
        cyl("PiCam_Barrel", 0.0036, 0.003, (0, -0.0055, 0.0025), M("header_black"), coll, (math.pi / 2, 0, 0), seg=16)
        cyl("PiCam_Glass", 0.0025, 0.0004, (0, -0.0072, 0.0025), M("lcd_bg"), coll, (math.pi / 2, 0, 0), seg=16)
        box("PiCam_Conn", (0.022, 0.0035, 0.005), (0, 0.0022, -0.0095), M("header_black"), coll)
        box("PiCam_Latch", (0.022, 0.001, 0.0015), (0, 0.0042, -0.0072), M("pi_white"), coll)
        box("PiCam_Plate", (0.034, 0.003, 0.034), (0, 0.0055, 0.0), make_mat("Acrylic", (0.8, 0.85, 0.9), rough=0.05,
                                                                                 alpha=0.35), coll)


def build_table(coll):
    """Two-tier white table: painted board with a ribbed sheet on top, square
    white legs, slotted-angle uprights carrying the upper shelf, and all the
    electronics as seen in the video. Returns useful world points."""
    lay = layout()
    cx, cy = lay["table"]
    tw, td, top = 0.80, 0.42, 0.804
    sd, shelf = 0.26, 1.209
    board = _MATS["TableBoard"]
    pipe = M("pipe_white")
    slotted = mat_slotted()
    pts = {}
    with group("Table", coll, (cx, cy, 0.0)):
        box("Table_Board", (tw, td, 0.022), (0, 0, top - 0.015), board, coll)
        box("Table_Sheet", (tw - 0.02, td - 0.02, 0.004), (0, 0, top - 0.002), mat_polycarbonate(), coll, shadow=False)
        for i, (dims, off) in enumerate((((tw - 0.06, 0.018, 0.06), (0, -td / 2 + 0.03)), ((tw - 0.06, 0.018, 0.06), (0, td / 2 - 0.03)),
                                         ((0.018, td - 0.06, 0.06), (-tw / 2 + 0.03, 0)), ((0.018, td - 0.06, 0.06), (tw / 2 - 0.03, 0)))):
            box(f"Table_Apron{i}", dims, (off[0], off[1], top - 0.056), board, coll)
        legs = [(sx * (tw / 2 - 0.03), sy * (td / 2 - 0.03)) for sx in (-1, 1) for sy in (-1, 1)]
        for i, (x, y) in enumerate(legs):
            box(f"Table_Leg{i}", (0.032, 0.032, top - 0.026), (x, y, (top - 0.026) / 2), pipe, coll)
        box("Table_StretchF", (tw - 0.06, 0.02, 0.02), (0, -td / 2 + 0.03, 0.13), pipe, coll)
        box("Table_StretchB", (tw - 0.06, 0.02, 0.02), (0, td / 2 - 0.03, 0.13), pipe, coll)
        for sx in (-1, 1):
            box(f"Table_StretchS{sx}", (0.02, td - 0.06, 0.02), (sx * (tw / 2 - 0.03), 0, 0.13), pipe, coll)
        # upper shelf on four slotted angles
        y0 = td / 2 - sd / 2
        box("Shelf_Board", (tw, sd, 0.018), (0, y0, shelf - 0.009), board, coll)
        box("Shelf_Sheet", (tw - 0.02, sd - 0.02, 0.003), (0, y0, shelf + 0.0015), mat_polycarbonate(), coll, shadow=False)
        h = shelf - 0.018 - top
        for sx in (-1, 1):
            for sy in (-1, 1):
                x, y = sx * (tw / 2 - 0.022), y0 + sy * (sd / 2 - 0.022)
                box(f"Angle{sx}{sy}_A", (0.035, 0.0025, h), (x, y + sy * 0.016, top + h / 2), slotted, coll)
                box(f"Angle{sx}{sy}_B", (0.0025, 0.035, h), (x + sx * 0.016, y, top + h / 2), slotted, coll)

        # --- lower top --------------------------------------------------
        pi_loc, pi_rot = (-0.24, -0.09, top), 0.25
        ports = build_pi_case(coll, pi_loc, pi_rot)
        steel_out = build_steel_sensor(coll, (-0.07, -0.015, top))
        lathe("DomeSensor", [(0.0005, 0.0), (0.030, 0.0), (0.0305, 0.001), (0.0305, 0.030), (0.029, 0.038), (0.024, 0.045),
                             (0.015, 0.050), (0.0005, 0.052)], 36, M("dome_white"), coll, (0.035, 0.055, top))
        relay_in = build_relay_module(coll, (-0.15, 0.085, top), -0.30)
        build_gas_sensor(coll, (0.05, -0.125, top), 0.40)
        build_breakout(coll, (0.17, -0.035, top), 0.20)
        # cables on the table (local coordinates)
        usbc = l2w(pi_loc, pi_rot, ports["usbc"])
        wire("Cable_PiPower", [usbc, (usbc[0] + 0.01, usbc[1] - 0.04, top + 0.004), (-0.20, -td / 2 + 0.01, top + 0.004),
                               (-0.22, -td / 2 - 0.012, top - 0.02), (-0.23, -td / 2 - 0.015, top - 0.25)],
             0.0022, M("wire_white"), coll)
        gp = l2w(pi_loc, pi_rot, ports["usb"])
        so = (-0.07 + steel_out[0], -0.015 + steel_out[1], top + steel_out[2])
        wire("Cable_PiSensor", [gp, (gp[0] - 0.03, gp[1] + 0.03, top + 0.004), (-0.12, 0.06, top + 0.004),
                                (0.04, 0.03, top + 0.004), (0.03, -0.05, top + 0.004), so], 0.0035, M("rubber"), coll)
        rl = l2w((-0.15, 0.085, top), -0.30, relay_in)
        pts["relay_in"] = (cx + rl[0], cy + rl[1], rl[2])
        pts["pi_eth"] = tuple(a + b for a, b in zip((cx, cy, 0), l2w(pi_loc, pi_rot, ports["eth"])))
        pts["pi_power_end"] = (cx - 0.23, cy - td / 2 - 0.015, top - 0.25)

        # --- upper shelf ------------------------------------------------
        outs = build_control_stack(coll, (0.20, 0.08, shelf + 0.003), 0.0)
        rbox("PowerBank", (0.150, 0.070, 0.016), (-0.24, 0.09, shelf + 0.011), M("router_black"), coll, r=0.008, bev=0.003)
        part("PowerBank_Leds", cubes_mesh("PBLeds", [((-0.24 + 0.05 + k * 0.004, 0.09 - 0.0352, shelf + 0.012),
                                                      (0.002, 0.0006, 0.0012)) for k in range(4)]),
             (0, 0, 0), M("led_green"), coll)
        wire("Cable_PowerBank", [(-0.165, 0.09, shelf + 0.011), (-0.10, 0.06, shelf + 0.006), (0.0, 0.05, shelf + 0.005),
                                 (0.12, 0.06, shelf + 0.006), (0.14, 0.08, shelf + 0.035)], 0.002, M("wire_white"), coll)
        # jumper wires: stack -> over the shelf edge -> relay module on the lower top
        edge_y = td / 2 - sd - 0.004
        for i, p in enumerate(outs):
            j = (i - 2.5) * 0.004
            wire(f"Jumper{i}", [p, (p[0], p[1] - 0.03, p[2] + 0.004), (p[0] - 0.02, edge_y + 0.01, shelf + 0.004),
                                (p[0] - 0.03 + j, edge_y - 0.004, shelf - 0.02), (0.02 + j, edge_y - 0.02, shelf - 0.20),
                                (-0.10 + j, 0.02, top + 0.06), (rl[0] - 0.006, rl[1] + j * 0.5, rl[2] + 0.004)],
                 0.0011, wire_mat(i), coll)
        for i in range(4):   # loose dupont bundle hanging behind the shelf
            x = 0.12 + i * 0.012
            wire(f"JumperBack{i}", [(x, 0.08 + 0.045, shelf + 0.035), (x + 0.01, 0.20, shelf + 0.02),
                                    (x + 0.02, td / 2 + 0.01, shelf - 0.03), (x + 0.03, td / 2 + 0.012, shelf - 0.16)],
                 0.0011, wire_mat(i + 3), coll)
        # Pi camera hanging under the shelf front edge, aimed at the bed
        cam_local = (0.30, edge_y - 0.012, shelf - 0.06)
        box("CamBracket", (0.022, 0.003, 0.07), (0.30, edge_y - 0.004, shelf - 0.03), slotted, coll)
        cam_world = Vector((cx + cam_local[0], cy + cam_local[1], cam_local[2]))
        bx, by = BASIN_CENTER
        q = (Vector((bx, by, SOIL_LEVEL + 0.10)) - cam_world).to_track_quat('-Y', 'Z')
        build_pi_camera(coll, cam_local, q.to_euler())
        gpio = l2w(pi_loc, pi_rot, ports["gpio"])
        ux = tw / 2 - 0.045           # down the front-right slotted angle, then along the top
        wire("Cable_CamRibbon", [(0.30, edge_y - 0.010, shelf - 0.075), (0.33, edge_y - 0.004, shelf - 0.10),
                                 (ux, edge_y + 0.006, shelf - 0.16), (ux, edge_y + 0.008, top + 0.12),
                                 (ux - 0.01, edge_y + 0.01, top + 0.004), (0.10, -0.10, top + 0.003),
                                 (-0.10, -0.03, top + 0.003), (gpio[0] + 0.03, gpio[1], top + 0.006), gpio],
             0.0, M("ribbon"), coll, flat=0.0075)
    pts["leg_fr"] = (cx + tw / 2 - 0.03, cy - td / 2 + 0.03)
    pts["cam"] = tuple(cam_world)
    return pts


# --- stool, router, extension board ------------------------------------

def build_router(coll, loc, rot_z):
    with group("Router", coll, loc, (0, 0, rot_z)):
        rbox("Router_Body", (0.205, 0.135, 0.030), (0, 0, 0.017), M("router_black"), coll, r=0.016, bev=0.008)
        part("Router_Feet", cyls_mesh("RouterFeet", [((sx * 0.08, sy * 0.05, 0.001), 0.006, 0.002)
                                                     for sx in (-1, 1) for sy in (-1, 1)]), (0, 0, 0), M("rubber"), coll)
        part("Router_Leds", cubes_mesh("RouterLeds", [((-0.03 + k * 0.012, -0.0655, 0.020), (0.004, 0.0015, 0.0018))
                                                      for k in range(6)]), (0, 0, 0), M("led_green"), coll)
        part("Router_Ports", cubes_mesh("RouterPorts", [((-0.05 + k * 0.022, 0.0676, 0.016), (0.014, 0.002, 0.011))
                                                        for k in range(5)]), (0, 0, 0), M("header_black"), coll)
    return l2w(loc, rot_z, (0.05, 0.068, 0.016)), l2w(loc, rot_z, (-0.05, 0.068, 0.016))


def build_extension_board(coll, loc, rot_z):
    L = 0.30
    with group("ExtensionBoard", coll, loc, (0, 0, rot_z)):
        rbox("Ext_Body", (L, 0.075, 0.040), (0, 0, 0.020), M("pi_white"), coll, r=0.012, bev=0.006)
        xs = (-0.095, -0.020, 0.055)
        part("Ext_Sockets", cyls_mesh("ExtSockets", [((x, 0, 0.0405), 0.019, 0.002) for x in xs], seg=24),
             (0, 0, 0), M("pvc_white"), coll)
        part("Ext_Holes", cyls_mesh("ExtHoles", [((x + dx, dy, 0.0412), 0.0028, 0.0008) for x in xs
                                                 for dx, dy in ((-0.007, -0.006), (0.007, -0.006), (0.0, 0.009))], seg=8),
             (0, 0, 0), M("header_black"), coll)
        rbox("Ext_Switch", (0.022, 0.030, 0.008), (0.115, 0, 0.044), M("terminal_red"), coll, r=0.003, bev=0.002)
        box("Ext_SwitchLight", (0.012, 0.004, 0.001), (0.115, 0.008, 0.0485), M("led_red"), coll)
        rbox("Ext_Charger", (0.040, 0.040, 0.048), (xs[0], 0, 0.065), M("pi_white"), coll, r=0.006, bev=0.004)
        rbox("Ext_Adapter", (0.048, 0.046, 0.060), (xs[2], 0, 0.071), M("router_black"), coll, r=0.005, bev=0.003)
    return dict(cord=l2w(loc, rot_z, (L / 2, 0, 0.02)), charger=l2w(loc, rot_z, (xs[0], 0, 0.09)),
                adapter=l2w(loc, rot_z, (xs[2], 0.02, 0.10)))


def build_stool(coll):
    lay = layout()
    x, y = lay["stool"]
    wood = M("stool_wood")
    h, s = 0.48, 0.36
    with group("Stool", coll, (x, y, 0.0)):
        rbox("Stool_Top", (s, s, 0.030), (0, 0, h), wood, coll, r=0.010, bev=0.004)
        for i, (dx, dy) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
            box(f"Stool_Leg{i}", (0.038, 0.038, h - 0.015), (dx * (s / 2 - 0.035), dy * (s / 2 - 0.035), (h - 0.015) / 2), wood, coll)
        for zr in (0.12, h - 0.06):
            for i, (dims, off) in enumerate((((s - 0.07, 0.022, 0.035), (0, -s / 2 + 0.035)), ((s - 0.07, 0.022, 0.035), (0, s / 2 - 0.035)),
                                             ((0.022, s - 0.07, 0.035), (-s / 2 + 0.035, 0)), ((0.022, s - 0.07, 0.035), (s / 2 - 0.035, 0)))):
                box(f"Stool_Rail{i}_{zr:.2f}", dims, (off[0], off[1], zr), wood, coll)
    router_pts = build_router(coll, (x + 0.01, y - 0.06, h + 0.015), 0.10)
    ext = build_extension_board(coll, (x + 0.0, y + 0.115, h + 0.015), -0.05)
    return router_pts, ext


# --- basin sensors ------------------------------------------------------

def prism_mesh(key, outline, t):
    """Flat outline in the X-Z plane extruded t along Y (probe blades)."""
    if key in _MESHES:
        return _MESHES[key]
    n = len(outline)
    v = [(x, -t / 2, z) for x, z in outline] + [(x, t / 2, z) for x, z in outline]
    f = [tuple(range(n)), tuple(n + i for i in reversed(range(n)))]
    for i in range(n):
        j = (i + 1) % n
        f.append((i, j, n + j, n + i))
    me = _mesh(key, v, f)
    _MESHES[key] = me
    return me


def _mw(loc, rot_z, tilt=0.0):
    return Matrix.Translation(Vector(loc)) @ Matrix.Rotation(rot_z, 4, 'Z') @ Matrix.Rotation(tilt, 4, 'X')


def build_sht45(coll, name, rim_pt, rot_z):
    """Adafruit SHT45 breakout (black PCB, two white STEMMA QT sockets, gold
    rings, centre sensor) on a white rod clipped to the basin rim at canopy
    height. Local +Y points into the basin. Returns cable start (world)."""
    with group(name, coll, rim_pt, (0, 0, rot_z)):
        box(name + "_ClipTop", (0.022, 0.030, 0.004), (0, 0.002, 0.002), M("router_black"), coll)
        box(name + "_ClipOut", (0.022, 0.004, 0.034), (0, -0.0135, -0.015), M("router_black"), coll)
        box(name + "_ClipIn", (0.022, 0.004, 0.020), (0, 0.016, -0.008), M("router_black"), coll)
        cyl(name + "_Rod", 0.0035, 0.20, (0, 0.004, 0.102), M("pvc_white"), coll, seg=10)
        zb = 0.205
        box(name + "_PCB", (0.0254, 0.0016, 0.0178), (0, -0.0004, zb), M("pcb_black"), coll)
        part(name + "_Rings", cyls_mesh("SHT45Rings", [((sx * 0.0102, sz * 0.0064, 0.0013), 0.0016, 0.0004)
                                                       for sx in (-1, 1) for sz in (-1, 1)], seg=12),
             (0, 0, zb), M("gold"), coll, rot=(math.pi / 2, 0, 0))
        for sx in (-1, 1):
            box(f"{name}_Stemma{sx}", (0.0040, 0.0030, 0.0062), (sx * 0.0098, -0.0028, zb + 0.0005), M("pi_white"), coll)
        box(name + "_Chip", (0.0015, 0.0007, 0.0015), (0, -0.0015, zb + 0.0012), M("shield"), coll)
        part(name + "_Frame", cubes_mesh("SHT45Frame", [((0, 0, 0.0024), (0.0050, 0.0002, 0.0005)),
                                                        ((0, 0, -0.0006), (0.0050, 0.0002, 0.0005)),
                                                        ((-0.0023, 0, 0.0009), (0.0005, 0.0002, 0.0034)),
                                                        ((0.0023, 0, 0.0009), (0.0005, 0.0002, 0.0034))]),
             (0, -0.0013, zb), M("pi_white"), coll)
        part(name + "_Pads", cubes_mesh("SHT45Pads", [(((k - 2) * 0.00254, 0, 0), (0.0015, 0.0003, 0.0015)) for k in range(5)]),
             (0, -0.0013, zb - 0.0064), M("gold"), coll)
        part(name + "_Parts", cubes_mesh("SHT45Parts", [((-0.0042, 0, 0.0040), (0.0016, 0.0005, 0.0008)),
                                                        ((0.0042, 0, 0.0040), (0.0016, 0.0005, 0.0008)),
                                                        ((-0.0045, 0, -0.0025), (0.0020, 0.0006, 0.0020))]),
             (0, -0.0014, zb), M("header_black"), coll)
        text(name + "_Txt", "SHT45", 0.0030, (-0.002, -0.0013, zb + 0.0068), M("pi_white"), coll)
        text(name + "_Txt2", "Humidity & Temp", 0.0013, (-0.001, -0.0013, zb + 0.0047), M("pi_white"), coll)
        for i, c in enumerate(("wire_black", "wire_red", "wire_blue", "label_yellow")):
            dx = 0.0098 + (i - 1.5) * 0.0007
            wire(f"{name}_Qt{i}", [(dx, -0.0040, zb - 0.0030), (0.012, -0.005, zb - 0.02), (0.006, -0.0045, zb - 0.07),
                                   (0.005, -0.004, 0.03), (0.004, -0.010, 0.004)], 0.0005, M(c), coll)
    return tuple(_mw(rim_pt, rot_z) @ Vector((0.004, -0.012, 0.004)))


def build_soil_temp_probe(coll, name, soil_pt, rot_z, tilt=0.35):
    """DS18B20 waterproof probe: 6 mm stainless tube pushed into the soil at a
    slight angle; only the crimped end and the black cable show."""
    with group(name, coll, soil_pt, (0, 0, rot_z)):
        with group(name + "_Tilt", coll, (0, 0, 0), (tilt, 0, 0)):
            lathe(name + "_Tube", [(0.0005, -0.050), (0.0022, -0.0495), (0.0030, -0.048), (0.0030, 0.007),
                                   (0.0005, 0.007)], 16, _MATS["BrushedSteel"], coll, (0, 0, 0))
            cyl(name + "_Crimp", 0.0034, 0.008, (0, 0, 0.010), M("router_black"), coll, seg=14)
    return tuple(_mw(soil_pt, rot_z, tilt) @ Vector((0, 0, 0.014)))


def build_soil_moisture_probe(coll, name, soil_pt, rot_z):
    """DFRobot SEN0308 waterproof capacitive probe: black blade with white
    depth scale, pushed into the soil up to the scale; sealed black head."""
    L, w = 0.125, 0.022
    above = 0.030
    with group(name, coll, soil_pt, (0, 0, rot_z)):
        outline = [(-w / 2, above), (w / 2, above), (w / 2, -L + above + 0.018), (0.0, -L + above), (-w / 2, -L + above + 0.018)]
        part(name + "_Blade", prism_mesh("SEN0308Blade", outline, 0.0018), (0, 0, 0), M("pcb_black"), coll)
        ticks = [((-w / 2 + 0.003, 0, z), (0.006 if k % 2 == 0 else 0.0035, 0.0003, 0.0007)) for k, z in
                 enumerate([above - 0.004 - 0.005 * k for k in range(12)])]
        part(name + "_Scale", cubes_mesh("SEN0308Scale", ticks), (0, -0.001, 0), M("pi_white"), coll)
        rbox(name + "_Head", (0.028, 0.032, 0.012), (0, 0, above + 0.016), M("router_black"), coll, r=0.004, bev=0.002,
             rot=(math.pi / 2, 0, 0))
        text(name + "_Txt", "SEN0308", 0.0035, (0, -0.0065, above + 0.018), M("pi_white"), coll)
        cyl(name + "_Gland", 0.0042, 0.008, (0, 0, above + 0.036), M("rubber"), coll, seg=12)
    return tuple(_mw(soil_pt, rot_z) @ Vector((0, 0, above + 0.040)))


def build_npk_probe(coll, name, soil_pt, rot_z):
    """7-in-1 soil probe (N, P, K, pH, EC + temp/moisture): black epoxy head
    with the blue label and four stainless pins buried in the soil."""
    with group(name, coll, soil_pt, (0, 0, rot_z)):
        rbox(name + "_Head", (0.042, 0.072, 0.022), (0, 0, 0.046), M("router_black"), coll, r=0.006, bev=0.003,
             rot=(math.pi / 2, 0, 0))
        fplate(name + "_Label", 0.034, 0.042, 0.0008, (0, -0.0114, 0.050), M("cap_blue"), coll, r=0.003)
        text(name + "_Txt1", "Soil Sensor", 0.0042, (0, -0.0120, 0.063), M("pi_white"), coll)
        text(name + "_Txt2", "N P K  pH  EC", 0.0034, (0, -0.0120, 0.054), M("pi_white"), coll)
        text(name + "_Txt3", "RS485  12-24V", 0.0028, (0, -0.0120, 0.045), M("pi_white"), coll)
        for k in range(4):
            x = (k - 1.5) * 0.009
            lathe(f"{name}_Pin{k}", [(0.0005, -0.068), (0.0016, -0.066), (0.0016, 0.011), (0.0005, 0.011)], 10,
                  _MATS["BrushedSteel"], coll, (x, 0, 0))
        cyl(name + "_Gland", 0.0050, 0.010, (0, 0, 0.087), M("rubber"), coll, seg=12)
    return tuple(_mw(soil_pt, rot_z) @ Vector((0, 0, 0.092)))


def build_sensors(coll, leg):
    """The basin sensors from the product photos, placed like the real rig:
    SHT45 (air temperature + humidity) on a rod clipped to the rim, two
    DS18B20 soil-temperature probes, two SEN0308 soil-moisture probes and the
    7-in-1 NPK/pH/EC probe, all pushed into the soil. Every cable runs over
    the rim, along the floor and up the table's front-right leg."""
    bx, by = BASIN_CENTER
    R = BASIN_OUTER_RADIUS
    top = BASIN_HEIGHT + 0.008
    lx, ly = leg

    def soil_at(ang, rr):
        a = math.radians(ang)
        return (bx + math.cos(a) * rr, by + math.sin(a) * rr, SOIL_LEVEL - 0.002)

    starts = []
    a = math.radians(112)
    starts.append(build_sht45(coll, "SHT45", (bx + math.cos(a) * (R - 0.008), by + math.sin(a) * (R - 0.008), top),
                              a + math.pi / 2))
    for name, ang, rr in (("SoilTemp1", 100, 0.24), ("SoilTemp2", 150, 0.40)):
        p = soil_at(ang, rr)
        starts.append(build_soil_temp_probe(coll, name, p, math.radians(ang) + math.pi / 2))
    for name, ang, rr in (("SoilMoisture1", 92, 0.41), ("SoilMoisture2", 160, 0.27)):
        p = soil_at(ang, rr)
        starts.append(build_soil_moisture_probe(coll, name, p, math.radians(ang) + math.pi / 2))
    p = soil_at(128, 0.38)
    starts.append(build_npk_probe(coll, "NPK_pH_EC", p, math.radians(128) + math.pi / 2))

    for i, s in enumerate(starts):
        a = math.atan2(s[1] - by, s[0] - bx)
        ox, oy = math.cos(a), math.sin(a)
        rimp = (bx + ox * (R + 0.004), by + oy * (R + 0.004))
        j = (i - 3) * 0.005
        inner = [] if i == 0 else [(s[0], s[1], s[2] + 0.025), (s[0] + ox * 0.05, s[1] + oy * 0.05, s[2] + 0.03)]
        pts = [s] + inner + [(rimp[0] - ox * 0.03, rimp[1] - oy * 0.03, top + 0.020), (rimp[0], rimp[1], top + 0.024),
                             (rimp[0] + ox * 0.05, rimp[1] + oy * 0.05, 0.10), (rimp[0] + ox * 0.08, rimp[1] + oy * 0.08, 0.008),
                             (lx + 0.03 + j, ly - 0.05, 0.008), (lx + 0.022 + j * 0.3, ly - 0.022, 0.06),
                             (lx + 0.022 + j * 0.3, ly - 0.022, 0.45), (lx + 0.020 + j * 0.3, ly - 0.024, 0.74),
                             (lx + 0.004, ly + 0.02 + j, 0.81), (lx - 0.06, ly + 0.08 + j, 0.807)]
        wire(f"SensorCable{i}", pts, 0.0024, M("wire_black"), coll)
    for i, z in enumerate((0.22, 0.50)):
        cyl(f"CableTie{i}", 0.030, 0.005, (lx + 0.012, ly - 0.012, z), M("pvc_white"), coll, seg=16)


def build_interior(coll):
    hl, hw = GH_LENGTH / 2, GH_WIDTH / 2
    lay = layout()
    wy = lay["wall_y"]
    tz = lay["trunk_z"]

    fa = build_fan(coll, "FanA", lay["fan_a"])
    fb = build_fan(coll, "FanB", lay["fan_b"])
    terms = build_charge_controller(coll, lay["controller"])
    bx, by = lay["battery"]
    clamp_pos, clamp_neg = build_battery(coll, (bx, by, 0.0))
    build_socket_box(coll, lay["socket"])
    build_watering_can(coll, (lay["can"][0], lay["can"][1], 0.0), -math.pi / 2 - 0.35)
    tpts = build_table(coll)
    router_pts, ext = build_stool(coll)
    build_sensors(coll, tpts["leg_fr"])

    # white PVC cable trunking: along the back wall and down beside the table
    x0, x1 = -hl + 0.05, 0.30
    rbox("Trunking_H", (x1 - x0, 0.025, 0.035), ((x0 + x1) / 2, wy, tz), M("pvc_white"), coll, r=0.003, bev=0.002)
    box("Trunking_H_Seam", (x1 - x0, 0.0008, 0.002), ((x0 + x1) / 2, wy - 0.0126, tz + 0.006), M("battery"), coll)
    vx = -0.045
    rbox("Trunking_V", (0.025, 0.025, tz - 0.30), (vx, wy, (tz + 0.30) / 2), M("pvc_white"), coll, r=0.003, bev=0.0)

    # controller wiring: solar in (orange, up and out between the fans),
    # battery (orange + / black -) down to the clamps, load to fan B
    cx, cy, cz = lay["controller"]
    gap_x = (fa[0] + 0.18 + fb[0] - 0.18) / 2
    for i in (0, 1):
        t = terms[i]
        wire(f"Wire_SolarIn{i}", [t, (t[0] - 0.02, t[1] - 0.02, t[2] - 0.05), (cx - 0.13 - i * 0.02, wy - 0.035, cz - 0.02),
                                  (gap_x - 0.01 + i * 0.012, wy - 0.02, cz + 0.20), (gap_x - 0.01 + i * 0.012, wy - 0.01, 1.70),
                                  (gap_x - 0.01 + i * 0.012, hw + 0.02, 1.76)], 0.0035, M("wire_orange"), coll)
    for i, (t, end, mat) in enumerate(((terms[2], clamp_pos, "wire_orange"), (terms[3], clamp_neg, "wire_black"))):
        wire(f"Wire_Batt{i}", [t, (t[0] + 0.01 * i, t[1] - 0.03, t[2] - 0.12), (t[0] + 0.03 * i, wy - 0.07, 0.75),
                               (end[0], end[1] + 0.06, end[2] + 0.18), (end[0], end[1] + 0.01, end[2] + 0.02), end],
             0.0040, M(mat), coll)
    for i, mat in enumerate(("wire_red", "wire_black")):
        t = terms[4 + i]
        wire(f"Wire_Load{i}", [t, (t[0] + 0.03, t[1] - 0.02, t[2] - 0.04), (fb[0] - 0.10, wy - 0.03, cz + 0.05),
                               (fb[0] - 0.12 + i * 0.01, wy - 0.025, fb[2] - 0.17)], 0.0018, M(mat), coll)
    # fan A cable into the trunking, socket cable up into the trunking
    wire("Wire_FanA", [(fa[0] + 0.05, wy - 0.02, fa[2] - 0.17), (fa[0] + 0.06, wy - 0.025, tz + 0.06),
                       (fa[0] + 0.04, wy - 0.02, tz + 0.02)], 0.0020, M("wire_red"), coll)
    sx, sy, sz = lay["socket"]
    wire("Wire_Socket", [(sx, sy, sz + 0.07), (sx + 0.005, wy - 0.015, sz + 0.20), (sx, wy - 0.012, tz - 0.015)],
         0.0030, M("wire_white"), coll)
    wire("Wire_TableFeed", [(vx, wy - 0.012, 0.30), (vx - 0.01, wy - 0.03, 0.22), (vx - 0.05, wy - 0.10, 0.012),
                            (-0.30, 0.45, 0.012), (ext["cord"][0] + 0.10, ext["cord"][1], 0.012),
                            (ext["cord"][0] + 0.03, ext["cord"][1], 0.35), ext["cord"]], 0.0040, M("wire_white"), coll)
    # router: ethernet up to the Pi, power from the black adapter
    pe = tpts["pi_eth"]
    r_eth, r_pwr = router_pts
    wire("Cable_Ethernet", [r_eth, (r_eth[0] + 0.02, r_eth[1] + 0.06, r_eth[2] + 0.05), (pe[0] - 0.12, pe[1] - 0.02, 0.62),
                            (pe[0] - 0.08, pe[1] - 0.02, 0.82), (pe[0] - 0.02, pe[1], pe[2] + 0.004), pe], 0.0028,
         M("wire_blue"), coll)
    ad = ext["adapter"]
    wire("Cable_RouterPower", [ad, (ad[0], ad[1] + 0.02, ad[2] + 0.06), (r_pwr[0] + 0.04, r_pwr[1] + 0.05, r_pwr[2] + 0.04),
                               r_pwr], 0.0020, M("rubber"), coll)
    ch = ext["charger"]
    pp = tpts["pi_power_end"]
    wire("Cable_PiCharger", [ch, (ch[0] + 0.02, ch[1] + 0.03, ch[2] + 0.08), (pp[0] - 0.02, pp[1] - 0.03, pp[2] - 0.05), pp],
         0.0022, M("wire_white"), coll)
    # sensor bundle from the table leg up to the relay module input
    ri = tpts["relay_in"]
    leg = tpts["leg_fr"]
    wire("Cable_BundleToRelay", [(leg[0] - 0.06, leg[1] + 0.08, 0.807), (leg[0] - 0.12, leg[1] + 0.12, 0.807),
                                 (ri[0] + 0.02, ri[1] - 0.03, ri[2]), ri], 0.0028, M("wire_black"), coll)
    return tpts


# =====================================================================
# 8. SURROUNDINGS
# =====================================================================

def build_solar_panel(coll, x, y):
    """6 ft x 2 ft panel (cells, busbars, aluminium frame, white backsheet,
    junction box) on a red angle-iron stand, tilted to face -Y (south).
    Returns the junction-box cable point (world)."""
    PW, PH = SOLAR_PANEL_SIZE
    t = math.radians(SOLAR_TILT_DEG)
    zc = 0.32 + PH / 2 * math.sin(t)
    alu = M("aluminium")
    red = M("terminal_red")
    with group("SolarPanel", coll, (x, y, 0.0)):
        with group("SolarPanel_Tilted", coll, (0, 0, zc), (t, 0, 0)):
            box("Solar_Cells", (PW - 0.04, PH - 0.04, 0.004), (0, 0, 0.002), mat_solar(12, 4), coll)
            box("Solar_Glass", (PW - 0.036, PH - 0.036, 0.002), (0, 0, 0.005),
                make_mat("SolarGlass", (0.6, 0.65, 0.7), rough=0.03, spec=1.0, alpha=0.18), coll, shadow=False)
            box("Solar_Backsheet", (PW - 0.04, PH - 0.04, 0.002), (0, 0, -0.001), M("backsheet"), coll)
            for sy in (-1, 1):
                box(f"Solar_FrameLong{sy}", (PW, 0.020, 0.035), (0, sy * (PH / 2 - 0.010), -0.010), alu, coll)
                box(f"Solar_LipLong{sy}", (PW, 0.008, 0.004), (0, sy * (PH / 2 - 0.024), 0.0065), alu, coll)
            for sx in (-1, 1):
                box(f"Solar_FrameShort{sx}", (0.020, PH, 0.035), (sx * (PW / 2 - 0.010), 0, -0.010), alu, coll)
                box(f"Solar_LipShort{sx}", (0.008, PH - 0.04, 0.004), (sx * (PW / 2 - 0.024), 0, 0.0065), alu, coll)
            rbox("Solar_JBox", (0.11, 0.08, 0.022), (0, 0.10, -0.014), M("router_black"), coll, r=0.006, bev=0.003)
            box("Solar_Label", (0.18, 0.12, 0.0006), (-0.45, 0.0, -0.0024), M("pi_white"), coll)
        # stand: front/back legs per side, rails under the panel, cross brace
        ct, st = math.cos(t), math.sin(t)

        def under(ly):          # point under the panel frame at local y
            return ly * ct + 0.028 * st, zc + ly * st - 0.028 * ct

        yf, zf = under(-PH / 2 + 0.06)
        yb, zb = under(PH / 2 - 0.06)
        for sx in (-1, 1):
            xx = sx * (PW / 2 - 0.20)
            beam(f"Stand_Front{sx}", (xx, yf, 0.0), (xx, yf, zf), 0.025, red, coll)
            beam(f"Stand_Back{sx}", (xx, yb, 0.0), (xx, yb, zb), 0.025, red, coll)
            beam(f"Stand_Rail{sx}", (xx, yf - 0.03 * ct, zf - 0.03 * st), (xx, yb + 0.03 * ct, zb + 0.03 * st), 0.025, red, coll)
            beam(f"Stand_Brace{sx}", (xx, yf, 0.05), (xx, yb, zb - 0.06), 0.018, red, coll)
            beam(f"Stand_Foot{sx}", (xx, yf - 0.04, 0.008), (xx, yb + 0.04, 0.008), 0.03, red, coll)
        beam("Stand_Cross", (-(PW / 2 - 0.20), yb, 0.10), ((PW / 2 - 0.20), yb, zb - 0.08), 0.018, red, coll)
    jy, jz = 0.10 * ct + 0.025 * st, zc + 0.10 * st - 0.025 * ct
    return (x, y + jy, jz)


def build_surroundings(coll, rng):
    L, W = GH_LENGTH, GH_WIDTH
    hl, hw = L / 2, W / 2
    wall_y = hw + 0.75
    wm = _MATS["BuildingWall"]
    box("Building_Wall", (9.0, 0.3, 6.0), (1.0, wall_y + 0.15, 3.0), wm, coll)
    box("Building_Pier", (0.9, 0.9, 6.0), (-2.6, wall_y - 0.3, 3.0), wm, coll)
    for i, x in enumerate((-1.4, 0.6, 2.6)):
        box(f"Building_Window{i}", (0.55, 0.05, 1.1), (x, wall_y, 4.4), M("window"), coll)
        box(f"Building_WindowFrame{i}", (0.65, 0.04, 1.2), (x, wall_y + 0.01, 4.4), M("ac_white"), coll)
    # outdoor AC unit with grille
    box("AC_Unit", (0.78, 0.28, 0.55), (0.9, wall_y - 0.16, 2.6), M("ac_white"), coll)
    cyl("AC_Grille", 0.18, 0.01, (0.75, wall_y - 0.305, 2.6), M("fan_black"), coll, (math.radians(90), 0, 0))
    beam("DrainPipe", (3.4, wall_y - 0.06, 0.0), (3.4, wall_y - 0.06, 6.0), 0.07, M("ac_white"), coll, round_=True)
    # bushes / small trees on the left, as in the video
    bush_me = None
    for i in range(7):
        x = -hl - 1.2 - rng.uniform(0, 2.5)
        y = rng.uniform(-2.5, hw + 0.4)
        r = rng.uniform(0.45, 0.9)
        trunk_h = rng.uniform(0.2, 0.8)
        cyl(f"Tree_Trunk{i}", 0.05, trunk_h, (x, y, trunk_h / 2), M("bark"), coll)
        if bush_me is None:
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0, location=(0, 0, 0))
            tmp = bpy.context.active_object
            bush_me = tmp.data
            bush_me.name = PREFIX + "BushMesh"
            for v in bush_me.vertices:
                v.co *= 1.0 + random.Random(SEED + v.index).uniform(-0.12, 0.12)
            bush_me.polygons.foreach_set("use_smooth", [True] * len(bush_me.polygons))
            bpy.data.objects.remove(tmp, do_unlink=True)
            bush_me.materials.append(_MATS["Bush"])
        b = bpy.data.objects.new(PREFIX + f"Bush{i}", bush_me)
        b.location = (x, y, trunk_h + r * 0.7)
        b.scale = (r, r * rng.uniform(0.8, 1.1), r * 0.85)
        coll.objects.link(b)
    # solar panel to the right of the greenhouse, in front of the building,
    # with its cable along the ground and up the back wall
    px, py = hl + 0.35 + SOLAR_PANEL_SIZE[0] / 2, hw - 0.10
    jb = build_solar_panel(coll, px, py)
    lay = layout()
    gx = (lay["fan_a"][0] + lay["fan_b"][0]) / 2
    wire("Solar_Cable", [jb, (jb[0], jb[1] + 0.05, jb[2] - 0.10), (jb[0] - 0.05, jb[1] + 0.10, 0.012),
                         (hl + 0.25, hw + 0.12, 0.012), (gx + 0.1, hw + 0.08, 0.012), (gx, hw + 0.035, 0.10),
                         (gx, hw + 0.03, 1.00), (gx, hw + 0.025, 1.76)], 0.0045, M("wire_orange"), coll)


# =====================================================================
# 9. LIGHTS, WORLD, CAMERAS, WALK-THROUGH
# =====================================================================

def setup_world():
    scene = bpy.context.scene
    world = bpy.data.worlds.get(PREFIX + "Sky") or bpy.data.worlds.new(PREFIX + "Sky")
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = rgba(COLORS["sky_horizon"])
    ramp.color_ramp.elements[1].color = rgba(COLORS["sky_top"])
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[1].position = 0.35
    bg.inputs["Strength"].default_value = 1.0
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    scene.world = world


def setup_lights(coll):
    sun_d = bpy.data.lights.new(PREFIX + "Sun", 'SUN')
    sun_d.energy = 3.5
    sun_d.angle = math.radians(3.0)
    sun = bpy.data.objects.new(PREFIX + "Sun", sun_d)
    sun.rotation_euler = (math.radians(40), math.radians(10), math.radians(-35))
    coll.objects.link(sun)
    # soft light that the milky panels spread inside the greenhouse
    fill_d = bpy.data.lights.new(PREFIX + "InteriorDiffuse", 'AREA')
    fill_d.energy = 30.0
    fill_d.shape = 'RECTANGLE'
    fill_d.size = GH_LENGTH * 0.9
    fill_d.size_y = GH_WIDTH * 0.9
    fill_d.color = (1.0, 0.98, 0.95)
    fill = bpy.data.objects.new(PREFIX + "InteriorDiffuse", fill_d)
    fill.location = (0, 0, EAVE_HEIGHT - 0.05)
    coll.objects.link(fill)


GROWTH_END_FRAME = [250]     # updated from your plant script's FRAME_MATURE


def _iter_fcurves(obj):
    """F-curves of an object's action (classic API and Blender 4.4+/5.x
    layered actions)."""
    ad = obj.animation_data
    act = ad.action if ad else None
    if act is None:
        return
    try:
        fcs = list(act.fcurves)
    except AttributeError:
        fcs = []
        for layer in getattr(act, "layers", []):
            for strip in layer.strips:
                for bag in getattr(strip, "channelbags", []):
                    fcs.extend(bag.fcurves)
    yield from fcs


def _linear_keys(obj):
    for fc in _iter_fcurves(obj):
        for kp in fc.keyframe_points:
            kp.interpolation = 'LINEAR'


def make_camera(coll, name, loc, target, lens=24.0):
    cd = bpy.data.cameras.new(PREFIX + name)
    cd.lens = lens
    cd.clip_start = 0.01
    cd.clip_end = 200.0
    cam = bpy.data.objects.new(PREFIX + name, cd)
    cam.location = loc
    cam.rotation_euler = look_at_euler(loc, target)
    coll.objects.link(cam)
    return cam


def setup_cameras(coll, door_ctrl):
    hl, hw = GH_LENGTH / 2, GH_WIDTH / 2
    bx, by = BASIN_CENTER
    bed = (bx, by, SOIL_LEVEL + 0.10)
    door_cx = DOOR_X0 + DOOR_WIDTH / 2
    lay = layout()
    tx, ty = lay["table"]
    cxc, cyc, czc = lay["controller"]
    cams = {
        "Outside": make_camera(coll, "Cam_Outside", (3.3, -3.6, 1.9), (0.3, 0, 0.95), 28),
        "Door": make_camera(coll, "Cam_Door", (door_cx + 0.05, -hw - 1.1, 1.55), (door_cx + 0.3, 0.3, 0.8), 22),
        "Inside": make_camera(coll, "Cam_Inside", (door_cx - 0.05, -hw + 0.12, 1.55), (0.35, hw, 0.85), 14),
        "Electronics": make_camera(coll, "Cam_Electronics", (tx + 0.38, ty - 0.62, 1.30), (tx - 0.02, ty, 0.95), 20),
        "Power": make_camera(coll, "Cam_Power", (cxc - 0.05, cyc - 0.85, 1.05), (cxc + 0.02, hw, 0.95), 18),
        "BedTop": make_camera(coll, "Cam_BedTop", (bx, by - 0.25, 1.45), bed, 24),
    }
    scene = bpy.context.scene
    scene.camera = cams["Outside"]

    # growth camera: slow orbit around the basin (child of a spinning pivot)
    pivot = bpy.data.objects.new(PREFIX + "GrowthCamPivot", None)
    pivot.empty_display_size = 0.1
    pivot.location = (bx, by, SOIL_LEVEL)
    coll.objects.link(pivot)
    gloc = (0.0, -0.62, 0.78)
    gcam = make_camera(coll, "Cam_Growth", gloc, (0.0, 0.0, 0.10), 16)
    gcam.parent = pivot
    pivot.rotation_euler = (0, 0, math.radians(-35))
    pivot.keyframe_insert("rotation_euler", index=2, frame=1)
    pivot.rotation_euler = (0, 0, math.radians(35))
    pivot.keyframe_insert("rotation_euler", index=2, frame=GROWTH_END_FRAME[0])
    _linear_keys(pivot)
    cams["Growth"] = gcam
    if not TOUR_ENABLED:
        return cams

    tour = make_camera(coll, "Cam_Tour", (4.5, -4.8, 1.8), (0, 0, 1.0), 18)
    cams["Tour"] = tour
    T = TOUR_FRAMES
    # (fraction of tour, camera position, look-at target)
    keys = [
        (0.00, (4.6, -4.6, 1.9), (0.3, 0, 0.9)),
        (0.15, (1.5, -4.0, 1.75), (0, 0, 0.9)),
        (0.28, (door_cx, -hw - 1.5, 1.60), (door_cx, 0, 1.0)),
        (0.40, (door_cx, -hw - 0.70, 1.55), (door_cx, 0, 0.9)),       # door opens here
        (0.50, (door_cx + 0.02, -hw + 0.08, 1.55), (0.45, hw, 1.10)),  # step in, look at fans + charger
        (0.62, (door_cx + 0.05, -hw + 0.30, 1.45), (cxc, hw, 1.05)),
        (0.74, (-0.10, -0.25, 1.40), (tx, ty + 0.05, 0.95)),             # electronics table
        (0.87, (-0.30, -0.55, 1.30), bed),
        (1.00, (bx + 0.05, by - 0.55, 1.05), bed),
    ]
    prev = None
    for frac, loc, tgt in keys:
        f = 1 + round(frac * (T - 1))
        tour.location = loc
        e = look_at_euler(loc, tgt, prev)
        tour.rotation_euler = e
        prev = e
        tour.keyframe_insert("location", frame=f)
        tour.keyframe_insert("rotation_euler", frame=f)
    # door: closed until ~30 %, fully open by ~44 %
    for frac, val in ((0.0, 0.0), (0.30, 0.0), (0.44, 1.0), (1.0, 1.0)):
        door_ctrl["door_open"] = val
        door_ctrl.keyframe_insert('["door_open"]', frame=1 + round(frac * (T - 1)))
    door_ctrl["door_open"] = 0.0
    scene.camera = tour
    scene.frame_start = 1
    scene.frame_end = max(scene.frame_end, T)
    scene.frame_set(1)
    return cams


def setup_render():
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    engines = ["CYCLES"] if RENDER_ENGINE.upper() == "CYCLES" else ["BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"]
    for e in engines:
        try:
            scene.render.engine = e
            break
        except Exception:
            continue
    if scene.render.engine == "CYCLES":
        scene.cycles.samples = 128
        try:
            scene.cycles.use_denoising = True
        except Exception:
            pass
    else:
        ee = scene.eevee
        for attr, val in (("taa_render_samples", 64), ("use_soft_shadows", True), ("use_gtao", True),
                          ("use_shadows", True), ("use_raytracing", False)):
            if hasattr(ee, attr):
                try:
                    setattr(ee, attr, val)
                except Exception:
                    pass
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    # viewport: let the camera get close to small things without clipping
    wm = getattr(bpy.context, "window_manager", None)
    for win in (wm.windows if wm else []):
        for area in win.screen.areas:
            if area.type == 'VIEW_3D':
                for sp in area.spaces:
                    if sp.type == 'VIEW_3D':
                        sp.clip_start = 0.01
                        sp.clip_end = 500.0


# =====================================================================
# 10. PLANT BED IN THE BASIN (runs PART 2)
# =====================================================================

def _round_layout(count, radius):
    """Sunflower (golden-angle) layout: even spacing that fills a circle."""
    ga = math.radians(137.508)
    pts = []
    for i in range(count):
        r = radius * math.sqrt((i + 0.5) / count)
        pts.append((r * math.cos(i * ga), r * math.sin(i * ga)))
    return pts


def build_plants(ns, anchor):
    """Run the plant generator of PART 2 (ns = this file's globals; only
    scene/camera/layout options are overridden), then put its bed into the
    basin."""
    ns["SETUP_SCENE"] = False
    ns["MODE"] = PLANT_MODE
    if PLANT_SIMULATION_DAY is not None:
        ns["SIMULATION_DAY"] = PLANT_SIMULATION_DAY
    if PLANT_SCENARIO is not None:
        ns["SCENARIO"] = PLANT_SCENARIO
    if FIT_PLANTS_TO_ROUND_BASIN:
        n = len(ns.get("PLANT_POSITIONS") or []) or int(ns.get("PLANT_COUNT", 30))
        ns["PLANT_POSITIONS"] = _round_layout(n, PLANT_LAYOUT_RADIUS)
    GROWTH_END_FRAME[0] = int(ns.get("FRAME_MATURE", 250))
    ns["plant_main"]()

    coll = bpy.data.collections.get(ns.get("COLLECTION_NAME", "GeneratedPlant"))
    if coll is None:
        return None

    def walk(c):
        yield from c.objects
        for ch in c.children:
            yield from walk(ch)

    for obj in walk(coll):
        if obj.name.startswith(ns.get("GEN_PREFIX", "BW_") + "Soil"):
            obj.hide_viewport = True     # square bed soil -> replaced by the round basin soil
            obj.hide_render = True
            continue
        if obj.parent is None:
            obj.parent = anchor
    if not USE_PLANT_SCRIPT_SOIL:
        return None
    try:
        return ns["get_soil_material"]()
    except Exception:
        return None


# =====================================================================
# 11. CLEANUP AND MAIN
# =====================================================================

def cleanup():
    root = bpy.data.collections.get(ROOT_NAME)

    def rm(c):
        for ch in list(c.children):
            rm(ch)
        for o in list(c.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(c)

    if root is not None:
        rm(root)
    for store in (bpy.data.meshes, bpy.data.curves, bpy.data.materials, bpy.data.lights,
                  bpy.data.cameras, bpy.data.worlds):
        for block in list(store):
            if block.name.startswith(PREFIX) and block.users == 0:
                store.remove(block)
    _MATS.clear()
    _MESHES.clear()


def main():
    t0 = time.time()
    rng = random.Random(SEED)

    cleanup_previous()                   # PART 2: removes the previous plant bed and its frame handler
    ns = globals() if PLANT_MODE != "NONE" else None
    cleanup()

    root = bpy.data.collections.new(ROOT_NAME)
    bpy.context.scene.collection.children.link(root)
    c_struct = new_collection("Structure", root)
    c_roof = new_collection("Roof", root)
    c_door = new_collection("Door", root)
    c_ground = new_collection("Ground", root)
    c_interior = new_collection("Interior", root)
    c_out = new_collection("Surroundings", root)
    c_cam = new_collection("CamerasLights", root)

    build_materials()
    build_structure(c_struct, c_roof)
    door_ctrl = build_door(c_door)
    build_ground(c_ground, rng)
    if BUILD_GRASS_BLADES:
        build_grass(c_ground, rng)
    build_interior(c_interior)

    anchor = bpy.data.objects.new(PREFIX + "PlantAnchor", None)
    anchor.empty_display_type = 'PLAIN_AXES'
    anchor.empty_display_size = 0.1
    anchor.location = (BASIN_CENTER[0], BASIN_CENTER[1], SOIL_LEVEL)
    c_interior.objects.link(anchor)

    soil_mat = None
    t_plants = time.time()
    if ns is not None:
        soil_mat = build_plants(ns, anchor)
        print(f"[GREENHOUSE] Plant bed built in {time.time() - t_plants:.1f}s "
              f"(MODE={PLANT_MODE}, SCENARIO={SCENARIO}).")
    build_basin(c_interior, rng, soil_mat)

    if BUILD_SURROUNDINGS:
        build_surroundings(c_out, rng)
    setup_world()
    setup_lights(c_cam)
    cams = setup_cameras(c_cam, door_ctrl)
    setup_render()
    scene = bpy.context.scene
    growth_view = PLANT_MODE == "ANIMATION" and ns is not None and GROWTH_CAMERA
    if growth_view:
        scene.camera = cams["Growth"]
        scene.frame_start = 1
        scene.frame_end = GROWTH_END_FRAME[0] + 24
    scene.frame_set(1)

    if EXPORT_GLB_PATH:
        try:
            bpy.ops.export_scene.gltf(filepath=bpy.path.abspath(EXPORT_GLB_PATH), export_format='GLB',
                                      export_apply=True)
            print(f"[GREENHOUSE] Exported {EXPORT_GLB_PATH}")
        except Exception as exc:
            print(f"[GREENHOUSE] GLB export failed: {exc}")

    n_obj = sum(1 for o in bpy.data.objects if o.name.startswith(PREFIX))
    n_mesh = sum(1 for m in bpy.data.meshes if m.name.startswith(PREFIX))
    print(f"[GREENHOUSE] Built {n_obj} objects sharing {n_mesh} meshes and {len(_MATS)} materials "
          f"in {time.time() - t0:.1f}s. Cameras: GH_Cam_Outside / Door / Inside / BedTop"
          f"{' / Tour' if TOUR_ENABLED else ''} / Electronics / Power / Growth. "
          f"Active: {scene.camera.name if scene.camera else '-'} (Numpad 0, then Space to play). "
          f"Door: GH_DoorControl['door_open']. Walk: Shift+` in the 3D view.")


if __name__ == "__main__":
    main()
