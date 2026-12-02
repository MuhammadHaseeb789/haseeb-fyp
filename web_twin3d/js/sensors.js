// What the Pi sends (/api/sensors keys) and how each value is shown.
// aliases: the first key found in the reading is used, so new firmware names
// (for example "soilPH" instead of "ph") work without code changes. Add a
// name here if your Pi uses another one.

export const READINGS = {
  airTemperature: { label: 'Air temperature', short: 'Air T', unit: '°C', digits: 1, aliases: ['airTemperature'] },
  humidity:       { label: 'Humidity', short: 'RH', unit: '% RH', digits: 1, aliases: ['humidity'] },
  co2:            { label: 'Carbon dioxide', short: 'CO₂', unit: 'ppm', digits: 0, aliases: ['co2', 'CO2'] },
  par:            { label: 'Light (PAR)', short: 'PAR', unit: 'µmol/m²/s', digits: 0, aliases: ['par', 'PAR'] },
  soilTemp1:      { label: 'Soil temperature 1', short: 'Soil T1', unit: '°C', digits: 1, aliases: ['soilTemp1'] },
  soilTemp2:      { label: 'Soil temperature 2', short: 'Soil T2', unit: '°C', digits: 1, aliases: ['soilTemp2'] },
  soilMoisture1:  { label: 'Soil moisture 1', short: 'Moist 1', unit: 'raw', digits: 0, aliases: ['soilMoisture1'],
                    note: 'Uncalibrated ADC counts: lower means wetter.' },
  soilMoisture2:  { label: 'Soil moisture 2', short: 'Moist 2', unit: 'raw', digits: 0, aliases: ['soilMoisture2'],
                    note: 'Uncalibrated ADC counts: lower means wetter.' },
  nitrogen:       { label: 'Nitrogen', short: 'N', unit: 'mg/kg', digits: 0, aliases: ['nitrogen', 'N'] },
  phosphorus:     { label: 'Phosphorus', short: 'P', unit: 'mg/kg', digits: 0, aliases: ['phosphorus', 'P'] },
  potassium:      { label: 'Potassium', short: 'K', unit: 'mg/kg', digits: 0, aliases: ['potassium', 'K'] },
  ph:             { label: 'Soil pH', short: 'pH', unit: '', digits: 2,
                    aliases: ['ph', 'pH', 'PH', 'soilPH', 'soilPh', 'soil_ph', 'soilpH', 'phValue'] },
  ec:             { label: 'Electrical conductivity', short: 'EC', unit: 'µS/cm', digits: 0,
                    aliases: ['ec', 'EC', 'soilEC', 'soilEc', 'soil_ec', 'conductivity', 'electricalConductivity'],
                    note: 'Unit as most 7-in-1 probes report it (µS/cm); check your Pi code.' },
};

// Floating value cards. anchor = Blender object of the sensor (scene_meta.json),
// up0 = height of the sensor head above that point, lift = card height above it,
// out = push away from the basin (or towards the room for table sensors),
// side = slide sideways so cards on the same probe do not overlap. key = toggle key.
export const CARDS = [
  { id: 'air',  key: '1', title: 'Air · SHT45', anchor: 'SHT45', up0: 0.21, lift: 0.78, out: 0.05, side: 0.0,
    device: 'Sensirion SHT45 (Adafruit breakout) on a rod clipped to the basin rim',
    readings: ['airTemperature', 'humidity'] },
  { id: 'co2',  key: '2', title: 'CO₂ · MH-Z19C', anchor: 'CO2_MHZ19C', up0: 0.01, lift: 0.26, out: 0.10, dir: 'room',
    device: 'Winsen MH-Z19C NDIR CO₂ sensor on the electronics table', readings: ['co2'] },
  { id: 'par',  key: '3', title: 'Light · PAR', anchor: 'PAR_Sensor', up0: 0.08, lift: 0.22, out: 0.16, dir: 'room', side: -0.10,
    device: 'SenTec SEM228P PAR sensor (aluminium, white diffuser, bubble level)', readings: ['par'] },
  { id: 'st1',  key: '4', title: 'Soil temp 1', anchor: 'SoilTemp1', up0: 0.01, lift: 0.36, out: 0.02,
    device: 'DS18B20 waterproof probe in the soil', readings: ['soilTemp1'] },
  { id: 'st2',  key: '4', title: 'Soil temp 2', anchor: 'SoilTemp2', up0: 0.01, lift: 0.36, out: 0.10,
    device: 'DS18B20 waterproof probe in the soil', readings: ['soilTemp2'] },
  { id: 'sm1',  key: '5', title: 'Soil moisture 1', anchor: 'SoilMoisture1', up0: 0.07, lift: 0.50, out: 0.10,
    device: 'DFRobot SEN0308 capacitive probe pushed into the soil', readings: ['soilMoisture1'] },
  { id: 'sm2',  key: '5', title: 'Soil moisture 2', anchor: 'SoilMoisture2', up0: 0.07, lift: 0.58, out: 0.02,
    device: 'DFRobot SEN0308 capacitive probe pushed into the soil', readings: ['soilMoisture2'] },
  { id: 'npk',  key: '6', title: 'N · P · K', anchor: 'NPK_pH_EC', up0: 0.09, lift: 0.46, out: 0.18, side: 0.12,
    device: '7-in-1 soil probe (N, P, K, pH, EC), RS485', readings: ['nitrogen', 'phosphorus', 'potassium'] },
  { id: 'phec', key: '7', title: 'pH · EC', anchor: 'NPK_pH_EC', up0: 0.09, lift: 0.82, out: 0.14, side: -0.10,
    device: '7-in-1 soil probe (N, P, K, pH, EC), RS485', readings: ['ph', 'ec'] },
];

export const GROUP_NAMES = {
  '1': 'Air temperature + humidity', '2': 'CO₂', '3': 'Light (PAR)', '4': 'Soil temperature',
  '5': 'Soil moisture', '6': 'N · P · K', '7': 'pH · EC', '8': 'Fans + grow light',
};

export function readValue(data, key) {
  if (!data) return { present: false, value: null };
  const def = READINGS[key];
  for (const a of def.aliases) {
    if (Object.prototype.hasOwnProperty.call(data, a)) return { present: true, value: data[a], source: a };
  }
  const lower = def.aliases.map((a) => a.toLowerCase());
  for (const k of Object.keys(data)) {
    if (lower.includes(k.toLowerCase())) return { present: true, value: data[k], source: k };
  }
  return { present: false, value: null };
}

export function formatValue(key, v) {
  if (v === null || v === undefined || (typeof v === 'number' && !isFinite(v))) return '—';
  if (typeof v !== 'number') return String(v);
  return v.toFixed(READINGS[key].digits);
}
