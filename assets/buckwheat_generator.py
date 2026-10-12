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
SEED              = 7        # change for a completely different bed/layout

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
    seed_i = override.get('seed', (SEED * 1_000_003) + index * 97 + 1)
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
    master_rng = random.Random(SEED)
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
    rng = random.Random(SEED)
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
          f"{plants} plant object(s) + soil (seed {SEED}) in {time.time() - t0:.1f}s. "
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


def main():
    if MODE == "ANIMATION":
        run_animation_mode()
    else:
        run_static_mode()


if __name__ == "__main__":
    main()