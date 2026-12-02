"""What each column of sensor_data.csv is.

Limits here are physical or instrument limits, used only to mark readings
that cannot be real. They are not agronomic thresholds.
"""

from __future__ import annotations

from dataclasses import dataclass

EXPECTED_INTERVAL_SECONDS = 300          # the logger records every five minutes
TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"   # local time, no time zone in the file


@dataclass(frozen=True)
class Sensor:
    name: str                 # column name used inside the application
    source: str               # column name in sensor_data.csv
    label: str                # text for graphs and tables
    unit: str
    device: str
    minimum: float | None     # readings below this are impossible
    maximum: float | None     # readings above this are impossible
    note: str = ""
    optional: bool = False    # older files may not have this column


SENSORS: tuple[Sensor, ...] = (
    Sensor("soil_temp_1", "soilTemp1", "Soil temperature 1", "°C",
           "DS18B20 waterproof probe", -55.0, 125.0),
    Sensor("soil_temp_2", "soilTemp2", "Soil temperature 2", "°C",
           "DS18B20 waterproof probe", -55.0, 125.0),
    Sensor("air_temp", "airTemperature", "Air temperature", "°C",
           "Sensirion SHT45", -40.0, 125.0,
           "Sensor sits inside the polycarbonate greenhouse."),
    Sensor("humidity", "humidity", "Relative humidity", "% RH",
           "Sensirion SHT45", 0.0, 100.0),
    Sensor("soil_moisture_1", "soilMoisture1", "Soil moisture 1", "raw counts",
           "DFRobot SEN0308 capacitive probe", 0.0, None,
           "Uncalibrated ADC counts. Lower means wetter; 0 is saturated."),
    Sensor("soil_moisture_2", "soilMoisture2", "Soil moisture 2", "raw counts",
           "DFRobot SEN0308 capacitive probe", 0.0, None,
           "Uncalibrated ADC counts. Lower means wetter; 0 is saturated."),
    Sensor("co2", "co2", "Carbon dioxide", "ppm",
           "Winsen MH-Z19C", 0.0, 10000.0),
    Sensor("nitrogen", "nitrogen", "Nitrogen (probe estimate)", "mg/kg",
           "Soil NPK probe", 0.0, None,
           "N, P and K move in fixed ratio: the probe gives one signal."),
    Sensor("phosphorus", "phosphorus", "Phosphorus (probe estimate)", "mg/kg",
           "Soil NPK probe", 0.0, None,
           "N, P and K move in fixed ratio: the probe gives one signal."),
    Sensor("potassium", "potassium", "Potassium (probe estimate)", "mg/kg",
           "Soil NPK probe", 0.0, None,
           "N, P and K move in fixed ratio: the probe gives one signal."),
    Sensor("ph", "ph", "Soil pH", "pH",
           "Soil NPK/pH/EC probe", 0.0, 14.0, optional=True),
    Sensor("ec", "ec", "Soil EC", "µS/cm",
           "Soil NPK/pH/EC probe", 0.0, None, optional=True),
    Sensor("par", "par", "Light (PAR)", "µmol/m²/s",
           "SenTec SEM228P", 0.0, 2500.0,
           "Upper limit is above full direct sunlight (about 2,000)."),
)

# Columns that exist in the file but are not sensors.
TIMESTAMP_SOURCE = "timestamp"
IMAGE_SOURCE = "image"
STATUS_SOURCE = "status"

# Columns that are present but always empty in this rig, and are not used.
IGNORED_SOURCES = ("ambientTemperature", "objectTemperature")

REQUIRED_SOURCES = (TIMESTAMP_SOURCE, IMAGE_SOURCE, STATUS_SOURCE,
                    *(sensor.source for sensor in SENSORS if not sensor.optional))

SENSOR_NAMES = tuple(sensor.name for sensor in SENSORS)


def sensor_by_name(name: str) -> Sensor:
    for sensor in SENSORS:
        if sensor.name == name:
            return sensor
    raise KeyError(f"Unknown sensor column: {name}")
