"""Growth and health rules, in plain Python.

This is a faithful port of sections 4, 5, 5b and 5c of the plant generator,
so that scenarios can be computed without Blender. Given the same inputs it
returns the same numbers as the generator; a test checks this against the
exported plant libraries.

How the rules work, one simulated day at a time:
  1. Each condition is scored 0 to 1 against an assumed envelope
     (minimum, optimum, maximum). The scores are combined with weights.
  2. Growth: the plant gains between 0.30 and 1.00 "developmental days" per
     calendar day depending on that score. The running total decides the
     growth stage.
  3. Health: each condition also produces a stress level. Sustained stress
     lowers health; severe stress adds permanent damage; low stress lets
     health recover up to what the damage allows.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

Environment = dict[str, float]

VARIABLES = ("AIR_TEMPERATURE", "AIR_HUMIDITY", "SOIL_MOISTURE", "SOIL_TEMPERATURE",
             "LIGHT_INTENSITY", "SOIL_PH", "SOIL_EC")
STRESS_NAMES = ("DROUGHT", "WATERLOGGING", "HEAT_STRESS", "COLD_STRESS", "LIGHT_LOW",
                "LIGHT_HIGH", "PH_STRESS", "EC_STRESS", "HUMIDITY_STRESS")
STAGE_NAMES = ("Germination", "Seedling", "Vegetative Growth", "Branching Growth",
               "Flowering", "Full Flowering / Mature")
HEALTH_STATES = ((0.90, "HEALTHY"), (0.70, "MILD_STRESS"), (0.50, "MODERATE_STRESS"),
                 (0.30, "SEVERE_STRESS"), (0.05, "CRITICAL"), (0.00, "DEAD"))


@dataclass(frozen=True)
class Envelope:
    """Assumed tolerable range of one condition: score 1 at optimum, 0 outside."""
    optimum: float
    minimum: float
    maximum: float


@dataclass(frozen=True)
class Parameters:
    """Every number the rules use. SOURCE applies to all of them until replaced."""
    SOURCE = "assumption (plant generator defaults; not yet sourced or calibrated)"

    days_to_maturity: float = 50.0
    seed: int = 7
    baseline: Environment = field(default_factory=lambda: {
        "AIR_TEMPERATURE": 25.0, "AIR_HUMIDITY": 65.0, "SOIL_MOISTURE": 70.0,
        "SOIL_TEMPERATURE": 22.0, "LIGHT_INTENSITY": 700.0, "SOIL_PH": 6.5, "SOIL_EC": 1.2})
    envelopes: dict[str, Envelope] = field(default_factory=lambda: {
        "AIR_TEMPERATURE": Envelope(25.0, 8.0, 42.0),
        "SOIL_TEMPERATURE": Envelope(22.0, 8.0, 38.0),
        "SOIL_MOISTURE": Envelope(70.0, 15.0, 95.0),
        "LIGHT_INTENSITY": Envelope(750.0, 100.0, 1600.0),
        "SOIL_PH": Envelope(6.5, 4.5, 8.5),
        "AIR_HUMIDITY": Envelope(65.0, 25.0, 95.0),
        "SOIL_EC": Envelope(1.2, 0.2, 3.0)})
    growth_weights: dict[str, float] = field(default_factory=lambda: {
        "temperature": 0.28, "moisture": 0.24, "light": 0.20,
        "humidity": 0.12, "ph": 0.10, "ec": 0.06})
    slowest_growth_rate: float = 0.30          # developmental days per day in the worst conditions
    lowest_quality: float = 0.55
    stage_thresholds: tuple[float, ...] = (0.0, 0.2, 0.5, 0.7, 0.85, 1.0)
    day_fractions: tuple[float, ...] = (0.02, 0.14, 0.30, 0.50, 0.70, 1.00)
    stress_response_rate: float = 0.35         # how fast felt stress follows the day's stress
    stress_accumulation_rate: float = 0.05     # health lost per day at full stress
    recovery_rate: float = 0.06
    damage_accumulation_rate: float = 0.035
    recovery_stress_threshold: float = 0.15
    severe_damage_threshold: float = 0.55
    death_threshold: float = 0.05
    sensitivities: dict[str, float] = field(default_factory=lambda: {
        "drought": 1.0, "waterlogging": 1.0, "heat": 1.0, "cold": 1.0, "light_low": 1.0,
        "light_high": 1.0, "ph": 1.0, "ec": 1.0, "humidity": 0.55})
    plant_sensitivity_jitter: float = 0.15     # plants differ a little, repeatably


DEFAULT_PARAMETERS = Parameters()


# ---- small helpers (identical to the generator's) ---------------------------

def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def smoothstep(t: float) -> float:
    t = clamp(t)
    return t * t * (3.0 - 2.0 * t)


def piecewise(x: float, points: list[tuple[float, float]]) -> float:
    points = sorted(points)
    if x <= points[0][0]:
        return points[0][1]
    if x >= points[-1][0]:
        return points[-1][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x0 <= x <= x1:
            t = 0.0 if x1 <= x0 else (x - x0) / (x1 - x0)
            return y0 + (y1 - y0) * smoothstep(t)
    return points[-1][1]


def suitability(value: float, envelope: Envelope, power: float = 1.6) -> float:
    """0 at or outside the envelope's limits, 1 at its optimum."""
    if envelope.maximum <= envelope.minimum:
        return 1.0
    if value <= envelope.minimum or value >= envelope.maximum:
        return 0.0
    if value <= envelope.optimum:
        span = max(envelope.optimum - envelope.minimum, 1e-9)
        return clamp(((value - envelope.minimum) / span) ** power)
    span = max(envelope.maximum - envelope.optimum, 1e-9)
    return clamp(((envelope.maximum - value) / span) ** power)


# ---- growth -----------------------------------------------------------------

def environment_score(env: Environment, p: Parameters = DEFAULT_PARAMETERS) -> float:
    """How suitable one day's conditions are for growth, 0 to 1."""
    e = p.envelopes
    factors = {
        "temperature": clamp(0.6 * suitability(env["AIR_TEMPERATURE"], e["AIR_TEMPERATURE"])
                             + 0.4 * suitability(env["SOIL_TEMPERATURE"], e["SOIL_TEMPERATURE"])),
        "moisture": suitability(env["SOIL_MOISTURE"], e["SOIL_MOISTURE"]),
        "light": suitability(env["LIGHT_INTENSITY"], e["LIGHT_INTENSITY"]),
        "humidity": suitability(env["AIR_HUMIDITY"], e["AIR_HUMIDITY"]),
        "ph": suitability(env["SOIL_PH"], e["SOIL_PH"]),
        "ec": suitability(env["SOIL_EC"], e["SOIL_EC"]),
    }
    total = sum(p.growth_weights.values())
    return clamp(sum(factors[k] * w for k, w in p.growth_weights.items()) / total)


def growth_factor(accumulated_days: float, p: Parameters = DEFAULT_PARAMETERS) -> float:
    progress = clamp(accumulated_days / max(p.days_to_maturity, 1e-6), 0.0, 1.5)
    return clamp(piecewise(progress, list(zip(p.day_fractions, p.stage_thresholds))))


def stage_name(factor: float, p: Parameters = DEFAULT_PARAMETERS) -> str:
    index = 0
    for i, threshold in enumerate(p.stage_thresholds):
        if clamp(factor) >= threshold:
            index = i
    return STAGE_NAMES[index]


def health_state(health: float) -> str:
    for threshold, name in HEALTH_STATES:
        if health >= threshold:
            return name
    return "DEAD"


# ---- stress and health ------------------------------------------------------

def stress_components(env: Environment, sens: dict[str, float],
                      p: Parameters = DEFAULT_PARAMETERS) -> dict[str, float]:
    e = p.envelopes

    def below(value, envelope, power, sensitivity):
        if value >= envelope.optimum:
            return 0.0
        raw = clamp((envelope.optimum - value) / max(envelope.optimum - envelope.minimum, 1e-6))
        return clamp(raw ** power * sensitivity)

    def above(value, envelope, power, sensitivity):
        if value <= envelope.optimum:
            return 0.0
        raw = clamp((value - envelope.optimum) / max(envelope.maximum - envelope.optimum, 1e-6))
        return clamp(raw ** power * sensitivity)

    def raw_above(value, envelope):
        if value <= envelope.optimum:
            return 0.0
        return clamp((value - envelope.optimum) / max(envelope.maximum - envelope.optimum, 1e-6))

    def raw_below(value, envelope):
        if value >= envelope.optimum:
            return 0.0
        return clamp((envelope.optimum - value) / max(envelope.optimum - envelope.minimum, 1e-6))

    air, soil = env["AIR_TEMPERATURE"], env["SOIL_TEMPERATURE"]
    heat = clamp(0.7 * raw_above(air, e["AIR_TEMPERATURE"]) + 0.3 * raw_above(soil, e["SOIL_TEMPERATURE"]))
    cold = clamp(0.7 * raw_below(air, e["AIR_TEMPERATURE"]) + 0.3 * raw_below(soil, e["SOIL_TEMPERATURE"]))
    humidity = env["AIR_HUMIDITY"]
    humid_raw = (raw_below(humidity, e["AIR_HUMIDITY"]) if humidity <= e["AIR_HUMIDITY"].optimum
                 else raw_above(humidity, e["AIR_HUMIDITY"]))
    return {
        "DROUGHT": below(env["SOIL_MOISTURE"], e["SOIL_MOISTURE"], 1.3, sens["drought"]),
        "WATERLOGGING": above(env["SOIL_MOISTURE"], e["SOIL_MOISTURE"], 1.3, sens["waterlogging"]),
        "HEAT_STRESS": clamp(heat ** 1.4 * sens["heat"]),
        "COLD_STRESS": clamp(cold ** 1.4 * sens["cold"]),
        "LIGHT_LOW": below(env["LIGHT_INTENSITY"], e["LIGHT_INTENSITY"], 1.2, sens["light_low"]),
        "LIGHT_HIGH": above(env["LIGHT_INTENSITY"], e["LIGHT_INTENSITY"], 1.2, sens["light_high"]),
        "PH_STRESS": clamp((1.0 - suitability(env["SOIL_PH"], e["SOIL_PH"], 1.0)) * sens["ph"]),
        "EC_STRESS": clamp((1.0 - suitability(env["SOIL_EC"], e["SOIL_EC"], 1.0)) * sens["ec"]),
        "HUMIDITY_STRESS": clamp(humid_raw ** 1.3 * sens["humidity"]),
    }


def combined_stress(components: dict[str, float]) -> float:
    values = list(components.values())
    return clamp(0.75 * max(values) + 0.25 * sum(values) / len(values)) if values else 0.0


def plant_seed(index: int, p: Parameters = DEFAULT_PARAMETERS) -> int:
    return p.seed * 1_000_003 + index * 97 + 1


def plant_sensitivities(seed: int, p: Parameters = DEFAULT_PARAMETERS) -> dict[str, float]:
    """Each plant is a little more or less sensitive, the same way every run."""
    generator = random.Random((seed * 7919 + 13) & 0xFFFFFFFF)
    jitter = p.plant_sensitivity_jitter
    return {name: clamp(base * (1.0 + generator.uniform(-jitter, jitter)), 0.3, 2.0)
            for name, base in p.sensitivities.items()}


# ---- the simulation ---------------------------------------------------------

Timeline = list[tuple[float, Environment]]     # (first day it applies, full conditions)


def build_timeline(events: list[dict], baseline: Environment) -> Timeline:
    """Turn [{"day": 0, ...}, {"day": 19, "SOIL_MOISTURE": 15}] into full
    conditions per period. A key left out keeps its previous value."""
    current = dict(baseline)
    timeline: Timeline = []
    for event in sorted(events, key=lambda item: item.get("day", 0)):
        current = dict(current)
        current.update({key: value for key, value in event.items() if key != "day"})
        timeline.append((event.get("day", 0), current))
    if not timeline or timeline[0][0] > 0:
        timeline.insert(0, (0, dict(baseline)))
    return timeline


def environment_on(day: float, timeline: Timeline) -> Environment:
    result = timeline[0][1]
    for start, values in timeline:
        if start <= day:
            result = values
        else:
            break
    return result


@dataclass(frozen=True)
class PlantDay:
    health: float
    damage: float
    stress: float
    dominant: str
    dead: bool


@dataclass(frozen=True)
class BedDay:
    """The whole bed on one simulated day."""
    day: int
    environment: Environment
    environment_score: float
    growth_rate: float
    growth_factor: float
    quality: float
    stage: str
    health_mean: float
    health_min: float
    damage_mean: float
    dead_plants: int
    dominant_stress: str            # the most common dominant stress among plants
    stress_mean: dict[str, float]   # mean of each stress type over the plants

    @property
    def health_state(self) -> str:
        return health_state(self.health_mean)


def simulate_plant(seed: int, days: int, timeline: Timeline,
                   p: Parameters = DEFAULT_PARAMETERS) -> tuple[list[PlantDay], list[dict]]:
    sens = plant_sensitivities(seed, p)
    felt, health, damage, dead = 0.0, 1.0, 0.0, False
    result, components_by_day = [], []
    for day in range(days + 1):
        components = stress_components(environment_on(day, timeline), sens, p)
        felt += (clamp(combined_stress(components)) - felt) * p.stress_response_rate
        if not dead:
            if felt > p.recovery_stress_threshold:
                health -= p.stress_accumulation_rate * (felt - p.recovery_stress_threshold)
            else:
                health += p.recovery_rate * ((1.0 - damage) - health)
            health = clamp(health, 0.0, 1.0 - damage)
            if felt > p.severe_damage_threshold:
                damage = clamp(damage + p.damage_accumulation_rate * (felt - p.severe_damage_threshold))
            if health <= p.death_threshold:
                dead = True
        if dead:
            health, damage = 0.0, 1.0
        worst = max(components, key=components.get)
        dominant = worst if components[worst] > 0.05 else "NONE"
        result.append(PlantDay(health, damage, felt, dominant, dead))
        components_by_day.append(components)
    return result, components_by_day


def simulate_bed(timeline: Timeline, days: int | None = None, plants: int = 30,
                 p: Parameters = DEFAULT_PARAMETERS) -> list[BedDay]:
    """Simulate every plant in the bed from day 0 to `days` (maturity by default)."""
    days = int(math.ceil(p.days_to_maturity if days is None else days))
    per_plant = [simulate_plant(plant_seed(index, p), days, timeline, p)
                 for index in range(plants)]
    bed, accumulated = [], 0.0
    for day in range(days + 1):
        env = environment_on(day, timeline)
        score = environment_score(env, p)
        rate = p.slowest_growth_rate + (1.0 - p.slowest_growth_rate) * score
        accumulated += rate
        factor = growth_factor(accumulated, p)
        today = [history[day] for history, _ in per_plant]
        dominants = [plant.dominant for plant in today]
        bed.append(BedDay(
            day=day, environment=env, environment_score=score, growth_rate=rate,
            growth_factor=factor,
            quality=clamp(p.lowest_quality + (1.0 - p.lowest_quality) * score),
            stage=stage_name(factor, p),
            health_mean=sum(plant.health for plant in today) / len(today),
            health_min=min(plant.health for plant in today),
            damage_mean=sum(plant.damage for plant in today) / len(today),
            dead_plants=sum(1 for plant in today if plant.dead),
            dominant_stress=max(set(dominants), key=dominants.count),
            stress_mean={name: sum(components[day][name] for _, components in per_plant) / len(per_plant)
                         for name in STRESS_NAMES}))
    return bed


def sample_day(bed: list[BedDay], day: float) -> BedDay:
    """The generator reads a fractional day by rounding to the nearest whole day."""
    return bed[int(round(clamp(day, 0, len(bed) - 1)))]
