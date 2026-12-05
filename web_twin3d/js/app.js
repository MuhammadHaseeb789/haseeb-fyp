// Buckwheat Twin 3D - walk-in greenhouse digital twin (three.js)
// Geometry comes from the Blender all-in-one script (tools/export_web_assets.py);
// live values come from the local twin server (serve_twin3d.py), which signs in
// to the Raspberry Pi dashboard exactly like the desktop application.

import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { CSS2DRenderer, CSS2DObject } from 'three/addons/renderers/CSS2DRenderer.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { READINGS, CARDS, GROUP_NAMES, readValue, formatValue } from './sensors.js';
import { PhoneVR, Panel, paintCard, roundRect, COLORS, PVR_DEFAULTS, saveSettings, GearVRController } from './phonevr.js';

// ---------------------------------------------------------------- settings
const SCENARIOS = ['OPTIMAL', 'COMBINED_STRESS'];
const EYE_STAND = 1.55, EYE_CROUCH = 0.95;      // metres above the floor
const WALK = 1.35, RUN = 2.8;                   // m/s
const PLAYER_R = 0.10;                          // body radius used against walls/furniture
const DOOR_REACH = 1.1, BASIN_REACH = 0.75;     // how close you must be to use them
const LIVE_POLL_MS = 2000;
const PARAMS = new URLSearchParams(location.search);
const MOBILE = window.matchMedia('(pointer: coarse)').matches;
// ?quality=low for slow laptops; phones use it automatically (?quality=high overrides)
const LITE = PARAMS.get('quality') === 'low' || (MOBILE && PARAMS.get('quality') !== 'high');
const EMBED = PARAMS.has('embed');
let model = null;                          // growth given by the desktop application (embedded mode)       // inside the desktop application: no start screen, model-driven growth
if (LITE) document.body.classList.add('lite');

// Blender (x right, y back, z up) -> three.js (x, y up, z towards you)
const B = (x, y, z = 0) => new THREE.Vector3(x, z, -y);
const $ = (id) => document.getElementById(id);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

// ---------------------------------------------------------------- renderer
const app = $('app');
const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(LITE ? 1 : Math.min(window.devicePixelRatio, 2));
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.shadowMap.enabled = !LITE;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;
app.appendChild(renderer.domElement);

const labelRenderer = new CSS2DRenderer();
labelRenderer.setSize(window.innerWidth, window.innerHeight);
labelRenderer.domElement.style.position = 'fixed';
labelRenderer.domElement.style.inset = '0';
labelRenderer.domElement.style.pointerEvents = 'none';
labelRenderer.domElement.style.zIndex = '5';
app.appendChild(labelRenderer.domElement);

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(60, window.innerWidth / window.innerHeight, 0.02, 400);
camera.rotation.order = 'YXZ';
scene.add(camera);
const pvr = new PhoneVR(renderer, scene, camera);     // Phone VR (Gear VR): side-by-side view + head tracking
const gvr = new GearVRController();                   // Gear VR hand controller over Bluetooth (optional)

const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.25;

// sky dome: colours, sun disc and glow are driven by the day cycle (updateSky)
const skyU = {
  top: { value: new THREE.Color() }, mid: { value: new THREE.Color() }, low: { value: new THREE.Color() },
  sunDir: { value: new THREE.Vector3(0, 1, 0) }, sunGlow: { value: new THREE.Color() },
};
{
  const sky = new THREE.Mesh(new THREE.SphereGeometry(300, 32, 16), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, uniforms: skyU,
    vertexShader: 'varying vec3 vP; void main(){ vP = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
    fragmentShader: `uniform vec3 top; uniform vec3 mid; uniform vec3 low; uniform vec3 sunDir; uniform vec3 sunGlow; varying vec3 vP;
      void main(){ vec3 d = normalize(vP); float h = d.y;
        vec3 c = h > 0.0 ? mix(mid, top, pow(clamp(h, 0.0, 1.0), 0.5)) : mix(mid, low, clamp(-h * 6.0, 0.0, 1.0));
        float s = max(dot(d, normalize(sunDir)), 0.0);
        c += sunGlow * (pow(s, 900.0) * 6.0 + pow(s, 14.0) * 0.45);
        gl_FragColor = vec4(c, 1.0); }`,
  }));
  sky.renderOrder = -10;
  scene.add(sky);
  const far = new THREE.Mesh(new THREE.CircleGeometry(180, 48), new THREE.MeshStandardMaterial({ color: 0x3b5020, roughness: 1 }));
  far.rotation.x = -Math.PI / 2;
  far.position.y = -0.03;
  far.receiveShadow = true;
  scene.add(far);
}
// stars (visible at night)
const stars = (() => {
  const n = 1400, pos = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    const u = Math.random() * Math.PI * 2, v = Math.acos(1 - Math.random() * 0.95);
    pos.set([280 * Math.sin(v) * Math.cos(u), 280 * Math.cos(v), 280 * Math.sin(v) * Math.sin(u)], i * 3);
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  const p = new THREE.Points(g, new THREE.PointsMaterial({ color: 0xdfe8ff, size: 1.4, sizeAttenuation: false,
    transparent: true, opacity: 0, depthWrite: false }));
  scene.add(p); return p;
})();

// lights: sun (moves through the day), sky fill, faint moonlight; the LED panel is added in buildGrowLight()
const hemi = new THREE.HemisphereLight(0xcfe0f5, 0x4a3f33, 0.45);
scene.add(hemi);
const sun = new THREE.DirectionalLight(0xfff1e0, 2.2);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
sun.shadow.camera.left = -6; sun.shadow.camera.right = 6;
sun.shadow.camera.top = 6; sun.shadow.camera.bottom = -6;
sun.shadow.camera.near = 1; sun.shadow.camera.far = 40;
sun.shadow.bias = -0.0004;
sun.shadow.normalBias = 0.02;
scene.add(sun, sun.target);
const moon = new THREE.DirectionalLight(0x8fa8d8, 0.10);
moon.position.set(-6, 10, 4);
scene.add(moon);

// ---------------------------------------------------------------- day / night cycle
// Real sun path for Lahore (31.5° N): sunrise/sunset follow today's date.
// North = the building side (Blender +Y), so the solar panel faces south.
const LAT = 31.52 * Math.PI / 180;
const SPEEDS = [[1, 'real time'], [60, '1 day = 24 min'], [360, '1 day = 4 min'], [1440, '1 day = 1 min'], [4320, '1 day = 20 s']];
const day = { date: new Date(), t: 0, speedIdx: 0, paused: false, lights: 'AUTO', lampOn: false, lamp: 0, elev: 0, rise: 6, set: 18 };
function nowClock() {
  const d = new Date(); day.date = d; day.t = d.getHours() * 3600 + d.getMinutes() * 60 + d.getSeconds(); day.speedIdx = 0; day.paused = false;
  day.moved = false;
}
nowClock();
function dayOfYear(d) { return Math.floor((d - new Date(d.getFullYear(), 0, 0)) / 86400000); }
function sunAt(hours) {
  const decl = 23.44 * Math.PI / 180 * Math.sin(2 * Math.PI * (284 + dayOfYear(day.date)) / 365);
  const H = (hours - 12) * 15 * Math.PI / 180;
  const sinH = Math.sin(LAT) * Math.sin(decl) + Math.cos(LAT) * Math.cos(decl) * Math.cos(H);
  const h = Math.asin(clamp(sinH, -1, 1));
  let A = Math.acos(clamp((Math.sin(decl) - sinH * Math.sin(LAT)) / (Math.cos(h) * Math.cos(LAT)), -1, 1));
  if (H > 0) A = 2 * Math.PI - A;
  const cos0 = (Math.sin(-0.833 * Math.PI / 180) - Math.sin(LAT) * Math.sin(decl)) / (Math.cos(LAT) * Math.cos(decl));
  const H0 = Math.acos(clamp(cos0, -1, 1)) * 180 / Math.PI / 15;
  return { h, A, rise: 12 - H0, set: 12 + H0 };
}
const SKY_KEYS = [   // elevation (deg) -> top, mid (horizon), low, sun glow
  [-18, 0x03060f, 0x070d1c, 0x05080f, 0x000000],
  [-8,  0x0b1430, 0x1d2747, 0x101522, 0x000000],
  [-2,  0x22305a, 0x8a4f45, 0x2a2026, 0x552211],
  [3,   0x41639a, 0xe39a62, 0x8c6c5a, 0xff9a4a],
  [12,  0x416fae, 0xb9c9d6, 0x9fa9ad, 0xffd9a8],
  [30,  0x3a6aa8, 0xa4bfd8, 0xb7c2c8, 0xfff2dc],
  [90,  0x3a6aa8, 0xa4bfd8, 0xb7c2c8, 0xfff2dc],
];
const _c1 = new THREE.Color(), _c2 = new THREE.Color();
function skyLerp(e, k) {
  let i = 0; while (i < SKY_KEYS.length - 2 && e > SKY_KEYS[i + 1][0]) i++;
  const a = SKY_KEYS[i], b = SKY_KEYS[i + 1], t = clamp((e - a[0]) / (b[0] - a[0]), 0, 1);
  return _c1.setHex(a[k]).lerp(_c2.setHex(b[k]), t).clone();
}
const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
function updateDay(dt) {
  // On real time the clock is read from the computer every frame. Adding up frame times
  // fell behind while the page was hidden or slow (each step is capped), so the twin's
  // day and time drifted into the past. Once the user speeds up, pauses or jumps the
  // time, it runs on its own until 'x' (back to real time).
  if (day.speedIdx > 0 || day.paused) day.moved = true;
  if (!day.moved) {
    const d = new Date(); day.date = d; day.t = d.getHours() * 3600 + d.getMinutes() * 60 + d.getSeconds() + d.getMilliseconds() / 1000;
  } else if (!day.paused) {
    day.t += dt * SPEEDS[day.speedIdx][0];
    if (day.t >= 86400) { day.t -= 86400; day.date = new Date(day.date.getTime() + 86400000); }
  }
  const s = sunAt(day.t / 3600);
  day.rise = s.rise; day.set = s.set;
  const e = s.h * 180 / Math.PI;
  day.elev = e;
  const dir = new THREE.Vector3(Math.sin(s.A) * Math.cos(s.h), Math.sin(s.h), -Math.cos(s.A) * Math.cos(s.h));
  sun.position.copy(dir).multiplyScalar(25);
  sun.target.position.set(0, 0, 0);
  const daylight = smooth(-1, 10, e);
  sun.intensity = 2.2 * daylight;
  sun.color.setHex(0xff9c5a).lerp(_c2.setHex(0xfff1e0), smooth(2, 25, e));
  const amb = smooth(-12, 18, e);
  hemi.intensity = 0.05 + 0.40 * amb;
  hemi.color.setHex(0x30406a).lerp(_c2.setHex(0xcfe0f5), amb);
  moon.intensity = 0.12 * (1 - amb);
  scene.environmentIntensity = 0.03 + 0.22 * amb;
  renderer.toneMappingExposure = 0.85 + 0.25 * (1 - amb);
  skyU.top.value.copy(skyLerp(e, 1)); skyU.mid.value.copy(skyLerp(e, 2)); skyU.low.value.copy(skyLerp(e, 3));
  skyU.sunGlow.value.copy(skyLerp(e, 4)); skyU.sunDir.value.copy(dir);
  stars.material.opacity = 0.9 * (1 - smooth(-12, -3, e));
  // grow light: on after sunset, off after sunrise (hysteresis so it does not flicker at the horizon)
  const liveLight = actuator('light');
  if (day.lights === 'AUTO' && liveLight) {          // the Pi says whether the real light is on
    day.lampOn = liveLight.on; day.lightSrc = liveLight.stale ? 'live from Pi, delayed' : 'live from Pi';
  } else if (day.lights === 'AUTO') {               // not reported: follow the sun
    if (!day.lampOn && e < -0.5) day.lampOn = true;
    if (day.lampOn && e > 0.5) day.lampOn = false;
    day.lightSrc = 'auto: on at sunset';
  } else { day.lampOn = day.lights === 'ON'; day.lightSrc = 'manual'; }
  day.lamp += ((day.lampOn ? 1 : 0) - day.lamp) * Math.min(1, dt * 3);
  setGrowLight(day.lamp);
  const hh = Math.floor(day.t / 3600), mm = Math.floor(day.t / 60) % 60;
  const part = e < -6 ? 'Night' : e < 0 ? (day.t / 3600 < 12 ? 'Dawn' : 'Dusk') : e < 8 ? (day.t / 3600 < 12 ? 'Sunrise' : 'Sunset')
    : day.t / 3600 < 11 ? 'Morning' : day.t / 3600 < 14 ? 'Noon' : 'Afternoon';
  const fmt = (x) => `${String(Math.floor(x)).padStart(2, '0')}:${String(Math.round((x % 1) * 60) % 60).padStart(2, '0')}`;
  $('c-time').textContent = `${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')}`;
  $('c-part').textContent = part;
  $('c-icon').textContent = e > 0 ? '☀' : '☾';
  $('c-speed').textContent = day.paused ? 'paused' : SPEEDS[day.speedIdx][1];
  $('c-sun').textContent = `sunrise ${fmt(day.rise)} · sunset ${fmt(day.set)} · sun ${e.toFixed(0)}°`;
  $('c-light').textContent = `Grow light ${day.lampOn ? 'ON' : 'OFF'} (${day.lightSrc})`;
  $('c-light').className = day.lampOn ? 'lamp on' : 'lamp';
  const fs = fanState('fanA');
  $('c-fans').textContent = fs.on === null ? `Exhaust fans: not reported by the Pi (${fs.src})` : `Exhaust fans ${fs.on ? 'ON' : 'OFF'} (${fs.src})`;
  $('c-fans').className = fs.on ? 'lamp fan on' : 'lamp fan';
}
function jumpTime() {
  const marks = [day.rise - 0.25, 12, day.set - 0.25, 21.5];
  const h = day.t / 3600;
  const next = marks.find((m) => m > h + 0.05) ?? marks[0];
  day.t = ((next + 24) % 24) * 3600; day.moved = true;
  toast(`Time ${String(Math.floor(next)).padStart(2, '0')}:${String(Math.round((next % 1) * 60) % 60).padStart(2, '0')}`);
}

// LED grow light under the ridge (square panel, 4 x 4 lens LEDs, like the photo)
let lampLight = null, lampFill = null, lampLeds = null;
function buildGrowLight() {
  const [bx, by] = meta.basin.center;
  const hw = meta.greenhouse.width / 2, ridge = meta.greenhouse.ridge, eave = meta.greenhouse.eave;
  const roofZ = ridge - (Math.abs(by) / hw) * (ridge - eave);
  const z = roofZ - 0.20;
  const g = new THREE.Group();
  g.position.copy(B(bx, by, z));
  const alu = new THREE.MeshStandardMaterial({ color: 0xb9bcc0, metalness: 0.85, roughness: 0.35 });
  const white = new THREE.MeshStandardMaterial({ color: 0xe9ecef, roughness: 0.45 });
  const S = 0.30;
  const frame = new THREE.Mesh(new THREE.BoxGeometry(S, 0.035, S), alu); g.add(frame);
  const fins = new THREE.Mesh(new THREE.BoxGeometry(S * 0.86, 0.025, S * 0.86), new THREE.MeshStandardMaterial({ color: 0x9a9da1, metalness: 0.8, roughness: 0.5 }));
  fins.position.y = 0.028; g.add(fins);
  const face = new THREE.Mesh(new THREE.BoxGeometry(S - 0.03, 0.004, S - 0.03), white);
  face.position.y = -0.0185; g.add(face);
  const glass = new THREE.Mesh(new THREE.BoxGeometry(S - 0.022, 0.003, S - 0.022),
    new THREE.MeshPhysicalMaterial({ color: 0xffffff, roughness: 0.08, transmission: 0, transparent: true, opacity: 0.18 }));
  glass.position.y = -0.026; g.add(glass);
  const lensMat = new THREE.MeshPhysicalMaterial({ color: 0xf4f6f8, roughness: 0.05, transparent: true, opacity: 0.55, clearcoat: 1 });
  const baseMat = new THREE.MeshStandardMaterial({ color: 0xd8dbde, roughness: 0.4 });
  lampLeds = new THREE.MeshStandardMaterial({ color: 0xfff6c8, emissive: 0xfff3d0, emissiveIntensity: 0 });
  const lensGeo = new THREE.SphereGeometry(0.019, 18, 10, 0, Math.PI * 2, Math.PI / 2, Math.PI / 2);
  for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) {
    const x = (i - 1.5) * 0.062, zz = (j - 1.5) * 0.062;
    const base = new THREE.Mesh(new THREE.BoxGeometry(0.046, 0.004, 0.046), baseMat); base.position.set(x, -0.021, zz); g.add(base);
    const chip = new THREE.Mesh(new THREE.CylinderGeometry(0.008, 0.008, 0.002, 16), lampLeds); chip.position.set(x, -0.0235, zz); g.add(chip);
    const lens = new THREE.Mesh(lensGeo, lensMat); lens.position.set(x, -0.022, zz); g.add(lens);
  }
  // hangers to the ridge + cable along the ridge to the back wall
  const rod = new THREE.MeshStandardMaterial({ color: 0x8b8e92, metalness: 0.7, roughness: 0.4 });
  const hang = roofZ - z;
  for (const sx of [-1, 1]) {
    const h = new THREE.Mesh(new THREE.CylinderGeometry(0.0025, 0.0025, hang, 6), rod);
    h.position.set(sx * 0.12, hang / 2, 0); g.add(h);
  }
  const jb = new THREE.Mesh(new THREE.BoxGeometry(0.07, 0.03, 0.05), white); jb.position.set(0, 0.06, 0.12); g.add(jb);
  g.traverse((o) => { if (o.isMesh) { o.castShadow = false; o.receiveShadow = false; } });
  scene.add(g);
  const cablePts = [B(bx, by + 0.12, z + 0.06), B(bx, by + 0.12, roofZ - 0.02), B(bx, hw - 0.05, ridge - 0.03 - 0.02), B(bx, hw - 0.04, 1.40)]
    .map((v) => v);
  const cable = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(cablePts), 40, 0.0035, 6),
    new THREE.MeshStandardMaterial({ color: 0x111111, roughness: 0.6 }));
  scene.add(cable);
  // the light itself: a wide spot onto the bed plus a soft fill for the room
  lampLight = new THREE.SpotLight(0xfff4e2, 0, 5, 1.05, 0.65, 1.4);
  lampLight.position.copy(B(bx, by, z - 0.03));
  lampLight.target.position.copy(B(bx, by, 0));
  lampLight.castShadow = !LITE;
  lampLight.shadow.mapSize.set(1024, 1024);
  lampLight.shadow.bias = -0.0006;
  lampLight.shadow.camera.near = 0.1;
  scene.add(lampLight, lampLight.target);
  lampFill = new THREE.PointLight(0xfff1dc, 0, 3.5, 1.6);
  lampFill.position.copy(B(bx, by, z - 0.15));
  scene.add(lampFill);
}
function setGrowLight(v) {
  if (!lampLight) return;
  lampLight.intensity = 8 * v;
  lampFill.intensity = 0.6 * v;
  lampLeds.emissiveIntensity = 3.5 * v;
  // (lights stay in the scene at 0 intensity: switching them off would recompile every material)
}

// ---------------------------------------------------------------- materials
const NOISE_GLSL = `
float h3(vec3 p){ p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float vnoise(vec3 x){ vec3 i = floor(x); vec3 f = fract(x); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(h3(i), h3(i + vec3(1,0,0)), f.x), mix(h3(i + vec3(0,1,0)), h3(i + vec3(1,1,0)), f.x), f.y),
             mix(mix(h3(i + vec3(0,0,1)), h3(i + vec3(1,0,1)), f.x), mix(h3(i + vec3(0,1,1)), h3(i + vec3(1,1,1)), f.x), f.y), f.z); }
float fbm(vec3 p){ float a = 0.5, s = 0.0; for (int i = 0; i < 4; i++){ s += a * vnoise(p); p *= 2.03; a *= 0.5; } return s; }
`;
const PATTERNS = {
  noise: `{ float n = fbm(vWP * uS); diffuseColor.rgb = mix(uA, uB, smoothstep(0.22, 0.78, n)); }`,
  ribs: `{ float r = abs(fract((vWP.x + vWP.z) * uS) - 0.5); float rib = 1.0 - smoothstep(0.035, 0.08, r);
           diffuseColor.rgb *= (1.0 - 0.10 * rib); diffuseColor.a = clamp(diffuseColor.a + 0.22 * rib, 0.0, 1.0); }`,
  slots: `{ float s = fract(vWP.y * uS); if (s < 0.24) diffuseColor.rgb *= 0.18; }`,
  solar: `{ vec2 q = vec2((vLP.x + 0.5) * 12.0, (vLP.z + 0.5) * 4.0);
            vec2 f = abs(fract(q) - 0.5);
            float gap = step(0.476, max(f.x, f.y));
            float bb = step(0.486, abs(fract(q.x * 3.0) - 0.5)) * (1.0 - gap);
            float grain = fbm(vec3(q * 7.0, 3.0));
            vec3 cell = mix(uA * 0.7, uA * 1.35, grain);
            vec3 c = mix(cell, uB, gap);
            c = mix(c, vec3(0.50, 0.53, 0.58), bb * 0.75);
            diffuseColor.rgb = c; }`,
};
function patternMaterial(mat, kind, a, b, scale) {
  const u = { uA: { value: a || new THREE.Color() }, uB: { value: b || new THREE.Color() }, uS: { value: scale } };
  mat.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, u);
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vWP; varying vec3 vLP;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvLP = position; vWP = (modelMatrix * vec4(position, 1.0)).xyz;');
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vWP; varying vec3 vLP;\nuniform vec3 uA; uniform vec3 uB; uniform float uS;\n' + NOISE_GLSL)
      .replace('#include <color_fragment>', '#include <color_fragment>\n' + PATTERNS[kind]);
  };
  mat.customProgramCacheKey = () => 'pattern-' + kind;
  mat.needsUpdate = true;
}
const lin = (r, g, b) => new THREE.Color().setRGB(r, g, b);   // linear values like Blender's COLORS
const tuned = new Set();

function tuneMaterial(mat, mesh) {
  if (!mat || tuned.has(mat)) return;
  tuned.add(mat);
  const n = (mat.name || '').replace(/^GH_/, '');
  const c = mat.color ? mat.color.clone() : new THREE.Color(1, 1, 1);
  const glass = (opacity, color) => {
    mat.transparent = true; mat.opacity = opacity; mat.depthWrite = false; mat.side = THREE.DoubleSide;
    if (color) mat.color.copy(color);
  };
  switch (n) {
    case 'Dirt': patternMaterial(mat, 'noise', c.clone().multiplyScalar(0.72), c.clone().multiplyScalar(1.18), 3.2); mat.roughness = 1; break;
    case 'Lawn': patternMaterial(mat, 'noise', lin(0.022, 0.045, 0.009), lin(0.055, 0.085, 0.022), 0.9); mat.roughness = 1; break;
    case 'PotSoil': patternMaterial(mat, 'noise', c.clone().multiplyScalar(0.55), c.clone().multiplyScalar(1.7), 26); mat.roughness = 1; break;
    case 'Basin': case 'Plinth': case 'BuildingWall': case 'TableBoard': case 'concrete':
      patternMaterial(mat, 'noise', c.clone().multiplyScalar(0.9), c.clone().multiplyScalar(1.05), n === 'BuildingWall' ? 2.5 : 9); break;
    case 'Bush': patternMaterial(mat, 'noise', c.clone().multiplyScalar(0.6), c.clone().multiplyScalar(1.4), 3.0); break;
    case 'Polycarbonate':
      glass(0.55, lin(0.40, 0.39, 0.37)); mat.roughness = 0.45; mat.metalness = 0; mat.envMapIntensity = 0.3;
      patternMaterial(mat, 'ribs', null, null, 26); mesh.castShadow = false; mesh.renderOrder = 2; break;
    case 'SolarCells':
      patternMaterial(mat, 'solar', lin(0.010, 0.040, 0.190), lin(0.075, 0.100, 0.200), 1); mat.roughness = 0.22; mat.metalness = 0.15; break;
    case 'SolarGlass': glass(0.12, lin(0.7, 0.75, 0.8)); mat.roughness = 0.03; mesh.castShadow = false; break;
    case 'SlottedAngle': patternMaterial(mat, 'slots', null, null, 16); mat.metalness = 0.8; mat.roughness = 0.45; break;
    case 'window': mat.color.copy(lin(0.05, 0.09, 0.14)); mat.roughness = 0.05; mat.metalness = 0.3; break;
    case 'fan_blade': glass(0.85); break;
    case 'Acrylic': case 'BubbleLevel': glass(n === 'Acrylic' ? 0.3 : 0.7); break;
    case 'GrassBlades': mat.side = THREE.DoubleSide; break;
    default:
      if (mat.opacity < 1 || mat.transparent) { mat.transparent = true; mat.depthWrite = false; }
  }
}

// ---------------------------------------------------------------- loading
const loader = new GLTFLoader();
loader.setMeshoptDecoder(MeshoptDecoder);
const loadBar = $('load-bar'), loadText = $('load-text');
function loadGLB(url, label, share) {
  return new Promise((resolve, reject) => {
    loader.load(url, resolve, (e) => {
      if (e.total) loadBar.style.width = `${Math.round((share[0] + share[1] * e.loaded / e.total) * 100)}%`;
      loadText.textContent = `Loading ${label}…`;
    }, reject);
  });
}
const getJSON = (url) => fetch(url, { cache: 'no-store' }).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });

let meta, greenhouse, hinge, hingeBase, rotors = [], ready = false;
const plantSets = {};        // scenario -> { root, states: [Object3D], info: [...] }

// In the desktop application the leaves' colour follows the model's plant health:
// the exported plant states carry the generator's own stress colours (browning
// late in the season), so leaf texels are re-tinted between a healthy green and a
// stressed brown. Stems (red), flowers (white) and soil keep their colours.
const plantTint = { health: { value: 1 }, on: { value: 0 } };
const tinted = new Set();
function plantColour(m) {
  if (tinted.has(m)) return;
  tinted.add(m);
  m.onBeforeCompile = (shader) => {
    shader.uniforms.uPlantHealth = plantTint.health;
    shader.uniforms.uPlantTint = plantTint.on;
    shader.fragmentShader = 'uniform float uPlantHealth;\nuniform float uPlantTint;\n' +
      shader.fragmentShader.replace('#include <map_fragment>', `#include <map_fragment>
      {
        vec3 c = diffuseColor.rgb;
        float mx = max(c.r, max(c.g, c.b)), mn = min(c.r, min(c.g, c.b));
        float sat = (mx - mn) / max(mx, 1e-3);
        float lum = dot(c, vec3(0.2126, 0.7152, 0.0722));
        float leaf = smoothstep(0.10, 0.22, sat) * step(0.45 * c.r, c.g) * step(c.b, c.g + 0.03)
                     * (1.0 - smoothstep(0.55, 0.75, lum));
        float k = clamp(lum / 0.09, 0.55, 1.6);
        vec3 green = vec3(0.045, 0.16, 0.030) * k;
        vec3 brown = vec3(0.17, 0.10, 0.030) * k;
        diffuseColor.rgb = mix(c, mix(brown, green, uPlantHealth), leaf * uPlantTint);
      }`);
  };
  m.needsUpdate = true;
}

async function loadPlants(scn, share) {
  if (plantSets[scn]) return plantSets[scn];
  const [gltf, info] = await Promise.all([loadGLB(`assets/plants_${scn}.glb`, `the ${scn.toLowerCase()} plant bed`, share),
                                          getJSON(`assets/growth_${scn}.json`)]);
  const root = gltf.scene;
  const states = [];
  root.traverse((o) => {
    if (/^PlantState_\d+$/.test(o.name)) states[parseInt(o.name.split('_')[1], 10)] = o;
    if (o.name === 'BW_Soil') o.visible = false;      // the generator's own soil square
    if (o.isMesh) {
      o.castShadow = true; o.receiveShadow = true;
      for (const m of [].concat(o.material)) {
        m.side = THREE.DoubleSide; m.roughness = Math.max(0.45, m.roughness ?? 0.5);
        if (EMBED) plantColour(m);
      }
    }
  });
  states.forEach((s) => { s.visible = false; });
  root.visible = false;
  scene.add(root);
  plantSets[scn] = { root, states, info: info.states, days: info.days_to_maturity || 50 };
  return plantSets[scn];
}

async function boot() {
  meta = await getJSON('assets/scene_meta.json');
  const gltf = await loadGLB('assets/greenhouse.glb', 'the greenhouse', [0, 0.25]);
  greenhouse = gltf.scene;
  greenhouse.traverse((o) => {
    if (o.isMesh) {
      o.castShadow = true; o.receiveShadow = true;
      for (const m of [].concat(o.material)) tuneMaterial(m, o);
    }
    if (o.name === 'GH_DoorHinge') { hinge = o; hingeBase = o.quaternion.clone(); }
    if (/^GH_Fan[AB]_Rotor$/.test(o.name)) rotors.push(o);
  });
  scene.add(greenhouse);
  await loadPlants(SCENARIOS[0], [0.25, 0.75]);
  buildColliders();
  buildSensors();
  buildGrowLight();
  setGrowthScenario(SCENARIOS[0]);
  resetPlayer(false);
  loadBar.style.width = '100%';
  loadText.textContent = 'Ready. Click the button, then use the mouse to look around.';
  $('enter').disabled = false;
  $('enter-vr').disabled = false;
  ready = true;
  startLive();
  if (EMBED) startEmbed();
}

// ---------------------------------------------------------------- actuators from the Pi
// The twin follows the real exhaust fans and grow light when /api/sensors
// reports them (ESP32 JSON -> Pi -> FastAPI). Accepted key names below.
const ACTUATORS = {
  fan:   ['fanStatus', 'fan', 'fanOn', 'fan_status', 'fansStatus', 'fans', 'exhaustFan', 'fanState'],
  fanA:  ['fan1Status', 'fan1', 'fanAStatus', 'fanA'],
  fanB:  ['fan2Status', 'fan2', 'fanBStatus', 'fanB'],
  light: ['lightStatus', 'light', 'lightOn', 'light_status', 'growLight', 'growLightStatus', 'lamp', 'lampStatus', 'lightState'],
};
function parseOnOff(v) {
  if (v === null || v === undefined) return null;
  if (typeof v === 'boolean') return v;
  if (typeof v === 'number') return isFinite(v) ? v !== 0 : null;
  const t = String(v).trim().toLowerCase();
  if (['on', 'true', '1', 'yes', 'high'].includes(t)) return true;
  if (['off', 'false', '0', 'no', 'low'].includes(t)) return false;
  return null;
}
function actuator(name) {
  if (typeof live === 'undefined' || !live || !live.data || freshness() === 'nodata') return null;
  const keys = Object.keys(live.data);
  for (const want of ACTUATORS[name]) {
    const key = keys.find((k) => k.toLowerCase() === want.toLowerCase());
    if (key !== undefined) {
      const v = parseOnOff(live.data[key]);
      if (v !== null) return { on: v, key, stale: freshness() === 'delayed' };
    }
  }
  return null;
}
let fanMode = 'LIVE';                  // M: LIVE -> ON -> OFF
function fanState(which) {
  if (fanMode !== 'LIVE') return { on: fanMode === 'ON', src: 'manual' };
  const a = actuator(which) || actuator('fan');
  if (!a) return { on: null, src: 'shown stopped' };
  return { on: a.on, src: a.stale ? 'live from Pi, delayed' : 'live from Pi', key: a.key };
}

// ---------------------------------------------------------------- door + fans
let doorOpen = 0, doorTarget = 0;
const doorCenter = () => ({ x: meta.door.x0 + meta.door.width / 2, y: -meta.greenhouse.width / 2 });
function updateDoor(dt) {
  if (!hinge) return;
  const speed = dt / 1.1;
  doorOpen = doorTarget > doorOpen ? Math.min(doorTarget, doorOpen + speed) : Math.max(doorTarget, doorOpen - speed);
  const e = doorOpen * doorOpen * (3 - 2 * doorOpen);
  const ang = -THREE.MathUtils.degToRad(meta.door.max_angle_deg) * e;
  hinge.quaternion.copy(hingeBase).multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), ang));
}

// ---------------------------------------------------------------- player + collisions
// Collision works on the floor plan in three.js x/z. Fixed eye height: you can
// never climb onto the roof or the furniture.
const player = { x: 0, z: 0, yaw: 0, pitch: 0, eye: EYE_STAND, crouch: false, bob: 0 };
const segments = [];   // [x1, z1, x2, z2, halfThickness, isDoor]
const circles = [];    // {x, z, r}
const rects = [];      // {x0, x1, z0, z1}

function buildColliders() {
  const hl = meta.greenhouse.length / 2, hw = meta.greenhouse.width / 2;
  const P = (x, y) => [x, -y];
  const seg = (a, b, door = false, t = 0.035) => segments.push([...P(...a), ...P(...b), t, door]);
  const x0 = meta.door.x0, x1 = meta.door.x0 + meta.door.width;
  seg([-hl, hw], [hl, hw]); seg([-hl, -hw], [-hl, hw]); seg([hl, -hw], [hl, hw]);
  seg([-hl, -hw], [x0, -hw]); seg([x1, -hw], [hl, -hw]); seg([x0, -hw], [x1, -hw], true);
  const box = (cx, cy, sx, sy) => rects.push({ x0: cx - sx / 2, x1: cx + sx / 2, z0: -cy - sy / 2, z1: -cy + sy / 2 });
  const [bx, by] = meta.basin.center;
  circles.push({ x: bx, z: -by, r: meta.basin.radius + 0.01 });
  box(...meta.table.center, ...meta.table.size);
  box(...meta.stool.center, meta.stool.size[0] - 0.06, meta.stool.size[1] - 0.06);   // feet fit under the edge
  box(...meta.battery.center, 0.27, 0.22);
  circles.push({ x: meta.can.center[0], z: -meta.can.center[1], r: 0.12 });
  // outside: building wall + pier, solar panel
  const wallY = hw + 0.75;
  seg([-3.5, wallY], [5.5, wallY], false, 0.15);
  box(-2.6, wallY - 0.3, 0.9, 0.9);
  const [pw, ph] = meta.solar.size;
  box(hl + 0.35 + pw / 2, hw - 0.10, pw + 0.06, ph * 0.95);
}

function collide() {
  for (let it = 0; it < 4; it++) {
    for (const [ax, az, bx2, bz, t, isDoor] of segments) {
      if (isDoor && doorOpen > 0.55) continue;
      const dx = bx2 - ax, dz = bz - az;
      const L2 = dx * dx + dz * dz;
      const k = clamp(((player.x - ax) * dx + (player.z - az) * dz) / L2, 0, 1);
      const cx = ax + k * dx, cz = az + k * dz;
      let ex = player.x - cx, ez = player.z - cz;
      const d = Math.hypot(ex, ez), min = PLAYER_R + t;
      if (d < min) {
        if (d < 1e-6) { ex = -dz; ez = dx; }
        const s = (min - d) / Math.max(d, 1e-6);
        player.x += ex * s; player.z += ez * s;
      }
    }
    for (const c of circles) {
      const ex = player.x - c.x, ez = player.z - c.z, d = Math.hypot(ex, ez), min = PLAYER_R + c.r;
      if (d < min && d > 1e-6) { player.x += ex / d * (min - d); player.z += ez / d * (min - d); }
    }
    for (const r of rects) {
      const cx = clamp(player.x, r.x0, r.x1), cz = clamp(player.z, r.z0, r.z1);
      const ex = player.x - cx, ez = player.z - cz, d = Math.hypot(ex, ez);
      if (d < PLAYER_R) {
        if (d > 1e-6) { player.x += ex / d * (PLAYER_R - d); player.z += ez / d * (PLAYER_R - d); }
        else {   // centre inside the box: leave by the nearest side
          const opts = [[r.x0 - PLAYER_R - player.x, 0], [r.x1 + PLAYER_R - player.x, 0], [0, r.z0 - PLAYER_R - player.z], [0, r.z1 + PLAYER_R - player.z]];
          opts.sort((a, b) => Math.hypot(...a) - Math.hypot(...b));
          player.x += opts[0][0]; player.z += opts[0][1];
        }
      }
    }
  }
  player.x = clamp(player.x, -14, 14); player.z = clamp(player.z, -14, 14);
}

function isInside() {
  const hl = meta.greenhouse.length / 2, hw = meta.greenhouse.width / 2;
  return Math.abs(player.x) < hl && Math.abs(player.z) < hw;
}
function resetPlayer(insideStart) {
  const d = doorCenter(), hw = meta.greenhouse.width / 2;
  if (insideStart) {
    doorTarget = 1; doorOpen = 1;
    player.x = d.x + 0.02; player.z = hw - 0.24; player.yaw = -0.55; player.pitch = -0.18;
  } else {
    player.x = d.x + 0.25; player.z = hw + 2.6; player.yaw = 0.08; player.pitch = -0.06;
  }
}

const keys = new Set();
function updatePlayer(dt) {
  let f = 0, s = 0;
  if (keys.has('KeyW') || keys.has('ArrowUp')) f += 1;
  if (keys.has('KeyS') || keys.has('ArrowDown')) f -= 1;
  if (keys.has('KeyD') || keys.has('ArrowRight')) s += 1;
  if (keys.has('KeyA') || keys.has('ArrowLeft')) s -= 1;
  if (pvr.active) { f += pvr.pad.f; s += pvr.pad.s; }
  const speed = (keys.has('ShiftLeft') || keys.has('ShiftRight')) && !player.crouch ? RUN : (player.crouch ? WALK * 0.6 : WALK);
  if ((f || s) && walkTo) walkTo = null;                 // any manual input cancels a gaze walk
  if (walkTo) {                                          // Phone VR: walking to the floor spot you looked at
    const dx = walkTo.x - player.x, dz = walkTo.z - player.z, dist = Math.hypot(dx, dz);
    const step = Math.min(dist, WALK * dt);
    if (dist < 0.06) walkTo = null;
    else {
      const bx0 = player.x, bz0 = player.z;
      player.x += dx / dist * step; player.z += dz / dist * step;
      collide();
      const moved = Math.hypot(player.x - bx0, player.z - bz0);
      walkTo.stuck = moved < step * 0.25 ? (walkTo.stuck || 0) + dt : 0;
      if (walkTo.stuck > 0.35) walkTo = null;            // blocked by a wall or the basin
      player.bob += dt * WALK * 5.5;
    }
  }
  if (f || s) {
    const len = Math.hypot(f, s); f /= len; s /= len;
    const sin = Math.sin(player.yaw), cos = Math.cos(player.yaw);
    player.x += (-sin * f + cos * s) * speed * dt;
    player.z += (-cos * f - sin * s) * speed * dt;
    player.bob += dt * speed * 5.5;
  }
  collide();
  const target = player.crouch ? EYE_CROUCH : EYE_STAND;
  player.eye += (target - player.eye) * Math.min(1, dt * 8);
  camera.position.set(player.x, player.eye + (pvr.active ? 0 : Math.sin(player.bob) * 0.012 * (f || s ? 1 : 0)), player.z);
  if (pvr.active && pvr.applyHead(camera, player.yaw)) {   // the phone's motion sensor turns the view
    _eul.setFromQuaternion(camera.quaternion, 'YXZ');
    player.yaw = _eul.y; player.pitch = _eul.x;
  } else camera.rotation.set(player.pitch, player.yaw, 0);
  camera.updateMatrixWorld();
}
const _eul = new THREE.Euler();
let walkTo = null;

// mouse look: pointer lock, or drag with the mouse when the pointer is free
const canvas = renderer.domElement;
let dragging = false;
canvas.addEventListener('mousedown', (e) => {
  if (!$('overlay').classList.contains('hidden')) return;
  if (pvr.active && MOBILE) return;
  if (document.pointerLockElement === canvas) { if (e.button === 0) inspectAtCrosshair(); return; }
  dragging = true;
  if (!EMBED) canvas.requestPointerLock?.();
});
window.addEventListener('mouseup', () => { dragging = false; });
window.addEventListener('mousemove', (e) => {
  if (document.pointerLockElement === canvas || dragging) {
    player.yaw -= e.movementX * 0.0022;
    player.pitch = clamp(player.pitch - e.movementY * 0.0022, -1.45, 1.45);
  }
});

// ---------------------------------------------------------------- growth
const growth = { scn: SCENARIOS[0], day: 0, playing: false, cycleSeconds: 14, auto: true, armed: true, mode: 'SIM', idx: -1 };
function growthSet() { return plantSets[growth.scn]; }
function setGrowthScenario(scn) {
  for (const [k, set] of Object.entries(plantSets)) set.root.visible = k === scn;
  growth.scn = scn; growth.idx = -1;
  const ticks = $('g-ticks'); ticks.innerHTML = '';
  growthSet().info.forEach(() => ticks.appendChild(document.createElement('i')));
  showGrowth();
}
function stateForDay(day) {
  const info = growthSet().info;
  let k = 0;
  for (let i = 0; i < info.length; i++) if (info[i].day <= day + 1e-6) k = i;
  return k;
}
function showGrowth() {
  const set = growthSet();
  const k = stateForDay(growth.day);
  if (k !== growth.idx) {
    set.states.forEach((s, i) => { if (s) s.visible = i === k; });
    growth.idx = k;
  }
  const st = set.info[k];
  if (EMBED && model) {               // the desktop application's growth model drives the bed
    $('g-day').textContent = `Day ${model.das}`;
    $('g-of').textContent = model.season_days ? `/ ${model.season_days}` : '';
    $('g-stage').textContent = `${model.stage}  ·  ${model.date_text}`;
    $('g-bar').style.width = `${clamp(model.das / (model.season_days || 80), 0, 1) * 100}%`;
    $('g-health').textContent = `Height ${model.height.toFixed(1)} in  ·  ${model.leaves.toFixed(1)} leaves`;
    $('g-scn').textContent = `${model.branches.toFixed(1)} branches`;
    $('g-env').textContent = model.note || '';
    $('g-mode').textContent = model.when || 'TODAY';
    return;
  }
  $('g-day').textContent = `Day ${Math.floor(growth.day)}`;
  $('g-of').textContent = `/ ${set.days}`;
  $('g-stage').textContent = `${st.stage}  ·  state ${k + 1}/${set.info.length}`;
  $('g-bar').style.width = `${clamp(growth.day / set.days, 0, 1) * 100}%`;
  $('g-health').textContent = st.health == null ? 'Health –' : `Health ${st.health_state} (${st.health.toFixed(2)})`;
  $('g-scn').textContent = growth.scn.replace('_', ' ');
  $('g-env').textContent = st.environment ? `Environment: ${st.environment}` : '';
  $('g-mode').textContent = growth.mode === 'LIVE' ? 'TODAY (LIVE DAY)' : (growth.playing ? 'GROWING ▶' : 'SIMULATION');
}
function startCycle(fromZero = true) {
  growth.mode = 'SIM';
  if (fromZero || growth.day >= growthSet().days) growth.day = 0;
  growth.playing = true;
  toast(`Growing one full cycle (${growth.cycleSeconds}s)  ·  G pause · R reset`);
}
function updateGrowth(dt) {
  const days = growthSet().days;
  if (growth.playing) {
    growth.day += days * dt / growth.cycleSeconds;
    if (growth.day >= days) { growth.day = days; growth.playing = false; toast('Cycle complete: mature bed (R to reset, G to play again)'); }
  }
  // walk up to the basin -> the cycle starts by itself
  const [bx, by] = meta.basin.center;
  const d = Math.hypot(player.x - bx, player.z + by) - meta.basin.radius;
  if (growth.auto && growth.armed && d < BASIN_REACH && isInside()) { growth.armed = false; startCycle(true); }
  if (d > BASIN_REACH + 0.9) growth.armed = true;
  showGrowth();
}
function growToggle() {
  if (growth.playing) { growth.playing = false; toast('Growth paused (G to resume)'); }
  else if (growth.day > 0 && growth.day < growthSet().days && growth.mode === 'SIM') { growth.playing = true; toast('Growth resumed'); }
  else startCycle(true);
}
function stepState(delta) {
  const info = growthSet().info;
  const k = clamp(stateForDay(growth.day) + delta, 0, info.length - 1);
  growth.day = info[k].day; growth.playing = false; growth.mode = 'SIM';
}
function liveDay() {
  const sown = config?.sowing_date;
  if (!sown) { toast('No sowing date yet: enter it on the Live Monitoring page of the desktop app.'); return; }
  const days = Math.floor((Date.now() - new Date(sown + 'T00:00:00').getTime()) / 86400000);
  growth.day = clamp(days, 0, growthSet().days); growth.playing = false; growth.mode = 'LIVE';
  toast(`Today is day ${days} since sowing (${sown})${days > growthSet().days ? ' – past maturity' : ''}`);
}
async function switchScenario() {
  const next = SCENARIOS[(SCENARIOS.indexOf(growth.scn) + 1) % SCENARIOS.length];
  if (!plantSets[next]) {
    toast(`Loading the ${next} plant bed…`);
    try { await loadPlants(next, [0, 1]); } catch (e) { toast(`Could not load assets/plants_${next}.glb`); return; }
  }
  setGrowthScenario(next);
  toast(`Scenario: ${next.replace('_', ' ')}`);
}

// ---------------------------------------------------------------- live sensors
let config = null, live = null, cardsOn = true, boardOn = false;
const groupOn = { 1: true, 2: true, 3: true, 4: true, 5: true, 6: true, 7: true, 8: true };
const cardObjs = [];   // { def, obj, el, inner, line, dot, pos, sensorPos, hit }
let board = null;
const hitProxies = [];

function anchorOf(name) {
  const a = meta.anchors[name];
  return a ? new THREE.Vector3(a[0], a[1], a[2]) : null;   // Blender coords
}
function buildSensors() {
  const [bx, by] = meta.basin.center;
  const room = new THREE.Vector3(bx, by, 0);
  const dotMat = new THREE.MeshBasicMaterial({ color: 0x59e3ff, depthTest: false, transparent: true, opacity: 0.9 });
  const dotGeo = new THREE.SphereGeometry(0.008, 12, 8);
  const proxyMat = new THREE.MeshBasicMaterial({ visible: false });
  for (const def of CARDS) {
    const a = anchorOf(def.anchor);
    if (!a) continue;
    let dir = def.dir === 'room' ? room.clone().sub(a) : a.clone().sub(room);
    dir.z = 0; if (dir.lengthSq() < 1e-6) dir.set(0, -1, 0); dir.normalize();
    const side = new THREE.Vector3(-dir.y, dir.x, 0);
    const sensor = a.clone().add(new THREE.Vector3(0, 0, def.up0));
    const card = sensor.clone().add(dir.clone().multiplyScalar(def.out || 0)).add(side.multiplyScalar(def.side || 0))
      .add(new THREE.Vector3(0, 0, def.lift));
    const sensorPos = B(sensor.x, sensor.y, sensor.z), pos = B(card.x, card.y, card.z);

    const el = document.createElement('div');
    const inner = document.createElement('div');
    inner.className = 'vcard nodata';
    el.appendChild(inner);
    const obj = new CSS2DObject(el);
    obj.position.copy(pos);
    obj.center.set(0.5, 1.0);
    scene.add(obj);

    const geo = new THREE.BufferGeometry().setFromPoints([sensorPos, pos]);
    const line = new THREE.Line(geo, new THREE.LineBasicMaterial({ color: 0xb67cff, transparent: true, opacity: 0.95, depthTest: false }));
    line.renderOrder = 20;
    scene.add(line);
    const dot = new THREE.Mesh(dotGeo, dotMat);
    dot.position.copy(sensorPos); dot.renderOrder = 21;
    scene.add(dot);

    if (!hitProxies.some((h) => h.userData.anchor === def.anchor && h.position.distanceTo(sensorPos) < 0.01)) {
      const hit = new THREE.Mesh(new THREE.SphereGeometry(0.075, 10, 8), proxyMat);
      hit.position.copy(sensorPos); hit.userData = { anchor: def.anchor, cards: [] };
      scene.add(hit); hitProxies.push(hit);
    }
    hitProxies.find((h) => h.userData.anchor === def.anchor).userData.cards.push(def);
    cardObjs.push({ def, obj, el, inner, line, dot, pos });
  }
  // actuator cards (key 8): exhaust fans and the grow light
  const fa = anchorOf('FanA'), fb = anchorOf('FanB');
  const acts = [];
  if (fa && fb) acts.push({ id: 'fans', key: '8', title: 'Exhaust fans', actuator: 'fans',
    device: 'Two exhaust fans on one ESP32 relay', at: fa.clone().add(fb).multiplyScalar(0.5), up: -0.20, lift: -0.02, toward: 0.25 });
  acts.push({ id: 'lamp', key: '8', title: 'Grow light', actuator: 'light', device: 'LED grow light under the ridge',
    at: new THREE.Vector3(bx, by, meta.greenhouse.ridge - 0.25), up: -0.05, lift: 0.0, toward: 0.0, side: 0.35 });
  for (const def of acts) {
    const sensor = def.at.clone().add(new THREE.Vector3(0, 0, def.up));
    const card = sensor.clone().add(new THREE.Vector3(0, -def.toward, def.lift)).add(new THREE.Vector3(def.side || 0, 0, 0));
    const sensorPos = B(sensor.x, sensor.y, sensor.z), pos = B(card.x, card.y, card.z);
    const el = document.createElement('div'); const inner = document.createElement('div');
    inner.className = 'vcard nodata'; el.appendChild(inner);
    const obj = new CSS2DObject(el); obj.position.copy(pos); obj.center.set(0.5, 1.0); scene.add(obj);
    const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints([sensorPos, pos]),
      new THREE.LineBasicMaterial({ color: 0xb67cff, transparent: true, opacity: 0.95, depthTest: false }));
    line.renderOrder = 20; scene.add(line);
    const dot = new THREE.Mesh(dotGeo, dotMat); dot.position.copy(sensorPos); dot.renderOrder = 21; scene.add(dot);
    def.readings = [];
    cardObjs.push({ def, obj, el, inner, line, dot, pos });
  }

  // sensor board (B): above the basin
  const bel = document.createElement('div');
  bel.innerHTML = '<div class="board"><div class="t">GREENHOUSE SENSOR BOARD · LIVE</div><div class="hexes" id="hexes"></div></div>';
  board = new CSS2DObject(bel);
  board.position.copy(B(bx, by, 1.30));
  board.center.set(0.5, 0.5);
  board.visible = false;
  scene.add(board);
  renderCards();
}

function freshness() {
  if (!live || !live.data) return 'nodata';
  const limit = Math.max(15, (live.interval || 5) * 3);
  return live.age != null && live.age > limit ? 'delayed' : 'live';
}
function outOfLimits(key, v) {
  if (typeof v !== 'number') return false;
  const t = config?.thresholds?.[key] || config?.thresholds?.[READINGS[key].aliases.find((a) => config?.thresholds?.[a])];
  if (!t) return false;
  return (t[0] != null && v < t[0]) || (t[1] != null && v > t[1]);
}
function impossible(key, v) {
  const s = config?.sensors?.find((x) => READINGS[key].aliases.includes(x.key));
  if (!s || typeof v !== 'number') return false;
  return (s.min != null && v < s.min) || (s.max != null && v > s.max);
}
function readingState(key) {
  const r = readValue(live?.data, key);
  const fresh = freshness();
  if (!r.present || r.value === null || fresh === 'nodata') return { ...r, cls: 'nodata', label: 'NO DATA' };
  if (impossible(key, r.value)) return { ...r, cls: 'alert', label: 'INVALID' };
  if (outOfLimits(key, r.value)) return { ...r, cls: 'alert', label: 'ALERT' };
  if (fresh === 'delayed') return { ...r, cls: 'delayed', label: 'DELAYED' };
  return { ...r, cls: 'live', label: 'LIVE' };
}
const rank = { alert: 3, delayed: 2, live: 1, nodata: 0 };
function renderCards() {
  for (const c of cardObjs) {
    if (c.def.actuator) {
      const st = c.def.actuator === 'fans' ? fanState('fanA')
        : (() => { const a = day.lights === 'AUTO' ? actuator('light') : null;
            return a ? { on: a.on, src: a.stale ? 'live from Pi, delayed' : 'live from Pi' }
              : { on: day.lampOn, src: day.lights === 'AUTO' ? 'not reported · sun rule' : 'manual' }; })();
      const cls = st.on === null ? 'nodata' : (st.src.startsWith('live') ? (st.src.includes('delayed') ? 'delayed' : 'live') : 'nodata');
      c.inner.className = `vcard ${st.on ? cls : (cls === 'live' ? 'live off' : cls)}`;
      c.inner.innerHTML = `<span class="k">8</span><div class="t"><span>${c.def.title}</span>` +
        `<span class="st st-${cls}">${cls === 'live' ? 'LIVE' : cls === 'delayed' ? 'DELAYED' : st.src === 'manual' ? 'MANUAL' : 'NOT SENT'}</span></div>` +
        `<div class="v">${st.on === null ? '—' : st.on ? 'ON' : 'OFF'}</div><div class="l">${st.src}</div>`;
      continue;
    }
    const states = c.def.readings.map((k) => [k, readingState(k)]);
    let cls = 'nodata';
    for (const [, s] of states) if (rank[s.cls] > rank[cls]) cls = s.cls;
    if (states.every(([, s]) => s.cls === 'nodata')) cls = 'nodata';
    const rows = states.map(([k, s]) => {
      const d = READINGS[k];
      return `<div class="v">${formatValue(k, s.value)}<span class="u">${d.unit}</span></div>` +
             (states.length > 1 ? `<div class="l">${d.label}</div>` : '');
    }).join('');
    c.inner.className = `vcard ${cls}`;
    c.inner.innerHTML = `<span class="k">${c.def.key}</span><div class="t"><span>${c.def.title}</span>` +
      `<span class="st st-${cls}">${({ live: 'LIVE', delayed: 'DELAYED', alert: 'ALERT', nodata: 'NO DATA' })[cls]}</span></div>` +
      rows + (states.length === 1 ? `<div class="l">${READINGS[states[0][0]].label}</div>` : '');
  }
  if (pvr.active) paintVRCards();
  const hexes = document.getElementById('hexes');
  if (hexes) {
    hexes.innerHTML = Object.keys(READINGS).map((k) => {
      const s = readingState(k);
      return `<div class="hex ${s.cls === 'alert' ? 'alert' : (s.cls === 'nodata' ? 'nodata' : '')}">` +
        `<b>${formatValue(k, s.value)}</b><span>${READINGS[k].short}${READINGS[k].unit ? ' · ' + READINGS[k].unit : ''}</span></div>`;
    }).join('');
  }
}
function applyCardVisibility() {
  for (const c of cardObjs) {
    const on = cardsOn && groupOn[c.def.key] && !boardOn;   // the board replaces the cards while it is open
    c.obj.visible = on; c.line.visible = on; c.dot.visible = on;
  }
  board.visible = boardOn;
}
function scaleCards() {
  for (const c of cardObjs) {
    if (!c.obj.visible) continue;
    const d = camera.position.distanceTo(c.pos);
    // cards belong to the sensor you are near: they fade out beyond ~3.5 m (B shows all values from anywhere)
    const far = clamp((d - 3.0) / 0.8, 0, 1);
    c.inner.style.opacity = (1 - far).toFixed(2);
    c.el.style.visibility = far >= 1 ? 'hidden' : 'visible';
    c.line.material.opacity = 0.95 * (1 - far);
    c.scale = clamp(1.0 / d, 0.45, 0.85);
    c.inner.style.transform = `scale(${c.scale.toFixed(3)})`;
  }
  declutter();
  if (board.visible) {
    const d = camera.position.distanceTo(board.position);
    board.element.firstChild.style.transform = `scale(${clamp(1.3 / d, 0.4, 0.8).toFixed(3)})`;
  }
}

// Cards never cover each other: in screen space, a card that would overlap a
// nearer one is lifted above it; its leader line follows to the new place.
const _v = new THREE.Vector3();
function declutter() {
  const W = window.innerWidth, H = window.innerHeight, placed = [];
  const items = [];
  for (const c of cardObjs) {
    if (!c.obj.visible || c.el.style.visibility === 'hidden') continue;
    _v.copy(c.pos).project(camera);
    if (_v.z > 1 || _v.z < -1) continue;
    items.push({ c, ndc: _v.clone(), sx: (_v.x + 1) / 2 * W, sy: (1 - _v.y) / 2 * H,
                 w: c.inner.offsetWidth * c.scale, h: c.inner.offsetHeight * c.scale });
  }
  items.sort((a, b) => a.ndc.z - b.ndc.z);
  for (const it of items) {
    let y = it.sy;
    for (let k = 0; k < 24; k++) {
      const r = { x0: it.sx - it.w / 2, x1: it.sx + it.w / 2, y0: y - it.h, y1: y };
      const hit = placed.find((q) => r.x0 < q.x1 + 6 && r.x1 > q.x0 - 6 && r.y0 < q.y1 + 5 && r.y1 > q.y0 - 5);
      if (!hit) break;
      y = hit.y0 - 5;
    }
    placed.push({ x0: it.sx - it.w / 2, x1: it.sx + it.w / 2, y0: y - it.h, y1: y });
    const target = new THREE.Vector3(it.ndc.x, 1 - 2 * y / H, it.ndc.z).unproject(camera);
    const c = it.c;
    c.cur = c.cur && c.cur.distanceTo(target) < 1.5 ? c.cur.lerp(target, 0.3) : target;
    c.obj.position.copy(c.cur);
    const a = c.line.geometry.attributes.position;
    a.setXYZ(1, c.cur.x, c.cur.y, c.cur.z); a.needsUpdate = true;
    c.line.geometry.computeBoundingSphere();
  }
}

let liveTimer = null, signInAsked = false, lastRender = 0;
async function pollLive() {
  try {
    live = await getJSON('/api/live');
  } catch (e) {
    live = { state: 'offline', message: 'The local twin server is not running. Start START_3D_TWIN.bat to see live values.' };
  }
  const chip = $('conn'), text = $('conn-text');
  const fresh = freshness();
  chip.className = 'chip ' + ({ live: 'chip-live', delayed: 'chip-delayed' }[fresh] ||
    (['error', 'rejected', 'offline', 'unavailable'].includes(live.state) ? 'chip-error' : 'chip-idle'));
  text.textContent = live.state === 'live' && fresh === 'live' ? `Live · ${live.host} · ${live.received?.slice(11) || ''}`
    : live.state === 'live' && fresh === 'delayed' ? `Delayed · last ${live.received?.slice(11)}`
    : ({ no_credentials: 'Sign in needed (N)', connecting: 'Connecting to the Pi…', rejected: 'Sign-in refused (N)',
         error: 'Pi not reachable (N)', offline: 'Offline – server not running', unavailable: 'Live data unavailable (N)',
         starting: 'Starting…' })[live.state] || live.state;
  $('n-host').textContent = live.host || '–';
  $('n-state').textContent = live.state || '–';
  $('n-time').textContent = live.received ? `${live.received.replace('T', ' ')}  (${live.age}s ago)` : '–';
  $('n-int').textContent = live.interval ? `${live.interval} s` : '–';
  $('n-src').textContent = live.sign_in_source || (live.state === 'no_credentials' ? 'none stored' : '–');
  $('n-msg').textContent = live.message || '';
  $('n-signin').disabled = !live.can_sign_in;
  $('n-signout').disabled = !(live.state === 'live' || live.state === 'error' || live.state === 'connecting');
  if (live.state === 'no_credentials' && live.can_sign_in && !signInAsked && $('overlay').classList.contains('hidden')) {
    signInAsked = true; openSignIn();
  }
  renderCards();
  if (!$('inspect').classList.contains('hidden')) refreshInspect(false);
  if (vrInspect) drawVRInspect(false);
  lastRender = performance.now();
}
async function startLive() {
  try { config = await getJSON('/api/config'); } catch (e) { config = null; }
  pollLive();
  liveTimer = setInterval(pollLive, LIVE_POLL_MS);
}
const post = (url, body) => fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) })
  .then((r) => r.json());
function openSignIn() {
  document.exitPointerLock?.();
  $('si-msg').textContent = '';
  $('signin').classList.remove('hidden');
  $('si-user').focus();
}
$('signin-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const username = $('si-user').value.trim(), pass = $('si-pass');
  $('si-msg').textContent = 'Signing in…';
  try {
    const r = await post('/api/sign-in', { username, password: pass.value });
    pass.value = '';
    if (r.ok) { $('signin').classList.add('hidden'); toast('Signed in: live values are coming in'); pollLive(); }
    else $('si-msg').textContent = r.message || 'Sign-in failed.';
  } catch (err) { $('si-msg').textContent = 'The local twin server is not running.'; }
});
$('n-signin').onclick = openSignIn;
$('n-signout').onclick = async () => { try { await post('/api/sign-out'); } catch (e) { /* offline */ } pollLive(); };
$('n-refresh').onclick = async () => { try { await post('/api/refresh'); } catch (e) { /* offline */ } setTimeout(pollLive, 800); };

// inspect (F / click): sensor in the crosshair -> details + 60 min chart
const raycaster = new THREE.Raycaster();
let hovered = null, inspected = null;
function sensorAtCrosshair() {
  if (!pvr.active) {
    camera.position.set(player.x, player.eye, player.z);
    camera.rotation.set(player.pitch, player.yaw, 0);
  }
  camera.updateMatrixWorld();
  raycaster.setFromCamera(new THREE.Vector2(0, 0), camera);
  raycaster.far = 3.2;
  const hits = raycaster.intersectObjects(hitProxies, false);
  return hits.length ? hits[0].object : null;
}
function inspectAtCrosshair() {
  const h = sensorAtCrosshair();
  if (!h) { toast('Aim the crosshair at a sensor, then press F'); return; }
  inspected = h.userData.cards;
  $('inspect').classList.remove('hidden');
  refreshInspect(true);
}
async function refreshInspect(fetchHistory) {
  if (!inspected) return;
  const keysOf = inspected.flatMap((d) => d.readings);
  $('i-dev').textContent = inspected[0].device;
  $('i-title').textContent = inspected.map((d) => d.title).join('  ·  ');
  $('i-values').innerHTML = keysOf.map((k) => {
    const s = readingState(k);
    return `<div class="iv"><span>${READINGS[k].label} · <i class="st st-${s.cls}">${s.label}</i></span><br>` +
           `<b>${formatValue(k, s.value)}</b> <span>${READINGS[k].unit}${s.source && s.source !== k ? ` (key “${s.source}”)` : ''}</span></div>`;
  }).join('');
  const notes = keysOf.map((k) => READINGS[k].note).filter(Boolean);
  $('i-note').textContent = [...new Set(notes)].join(' ');
  if (!fetchHistory && Date.now() - (refreshInspect.last || 0) < 10000) return;
  refreshInspect.last = Date.now();
  let points = [];
  try { points = (await getJSON('/api/history?minutes=60')).points; } catch (e) { points = []; }
  drawChart($('i-chart'), keysOf, points);
}
const SERIES = ['#59e3ff', '#ffb547', '#3ee08f', '#ff7aa8', '#b67cff'];
// one small chart row per value (pH and EC have very different scales)
function drawChart(cv, keysOf, points) {
  const rowH = 74, Bm = 22, L = 50, R = 12;
  cv.height = keysOf.length * rowH + Bm;
  const g = cv.getContext('2d'), W = cv.width, H = cv.height;
  g.clearRect(0, 0, W, H);
  g.font = '11px Inter, Segoe UI, sans-serif';
  const now = Date.now() / 1000, t0 = now - 3600;
  const X = (t) => L + (W - L - R) * ((t - t0) / 3600);
  g.strokeStyle = 'rgba(92,200,255,.13)'; g.fillStyle = '#8fa6c2';
  for (let m = 0; m <= 60; m += 10) {
    const x = L + (W - L - R) * (m / 60);
    g.beginPath(); g.moveTo(x, 4); g.lineTo(x, H - Bm); g.stroke();
    g.fillText(m === 60 ? 'now' : `-${60 - m} min`, x - 16, H - 6);
  }
  keysOf.forEach((k, i) => {
    const top = i * rowH + 6, bot = (i + 1) * rowH - 10;
    const pts = points.map((p) => [p.t, readValue(p.data, k).value]).filter(([, v]) => typeof v === 'number');
    const col = SERIES[i % SERIES.length];
    g.fillStyle = col; g.fillText(`${READINGS[k].label}${READINGS[k].unit ? ' (' + READINGS[k].unit + ')' : ''}`, L + 6, top + 10);
    g.strokeStyle = 'rgba(92,200,255,.10)'; g.beginPath(); g.moveTo(L, bot); g.lineTo(W - R, bot); g.stroke();
    if (!pts.length) { g.fillStyle = '#8fa6c2'; g.fillText('no readings collected yet', L + 6, (top + bot) / 2 + 8); return; }
    let lo = Math.min(...pts.map((p) => p[1])), hi = Math.max(...pts.map((p) => p[1]));
    if (hi - lo < 1e-6) { lo -= Math.max(0.5, Math.abs(lo) * 0.02); hi += Math.max(0.5, Math.abs(hi) * 0.02); }
    const Y = (v) => bot - (bot - top - 14) * ((v - lo) / (hi - lo));
    g.fillStyle = '#8fa6c2';
    const dg = READINGS[k].digits;
    g.fillText(hi.toFixed(dg), 4, top + 18); g.fillText(lo.toFixed(dg), 4, bot);
    g.strokeStyle = col; g.lineWidth = 2; g.beginPath();
    pts.forEach(([t, v], j) => { const x = X(t), y = Y(v); j ? g.lineTo(x, y) : g.moveTo(x, y); });
    g.stroke(); g.lineWidth = 1;
  });
  if (!points.length) {
    g.fillStyle = '#8fa6c2';
    g.fillText('The twin server keeps the last 60 minutes of live readings while it runs.', L + 6, H - Bm - 6);
  }
}

// ---------------------------------------------------------------- HUD helpers
let toastTimer = null;
function toast(msg) {
  const t = $('toast');
  t.textContent = msg; t.classList.remove('hidden');
  vrToast(msg);
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.add('hidden'), 3200);
}
function updatePrompt() {
  const p = $('prompt'), d = doorCenter();
  const msgs = [];
  if (Math.hypot(player.x - d.x, player.z + d.y) < DOOR_REACH) msgs.push(`<kbd>E</kbd> ${doorTarget ? 'close' : 'open'} the door`);
  const [bx, by] = meta.basin.center;
  if (Math.hypot(player.x - bx, player.z + by) - meta.basin.radius < BASIN_REACH + 0.2)
    msgs.push(`<kbd>G</kbd> ${growth.playing ? 'pause' : 'grow one cycle'} · <kbd>R</kbd> reset · <kbd>C</kbd> crouch`);
  hovered = sensorAtCrosshair();
  $('crosshair').classList.toggle('hot', !!hovered);
  if (hovered) msgs.push(`<kbd>F</kbd> inspect ${hovered.userData.cards.map((c) => c.title).join(' / ')}`);
  p.innerHTML = msgs.join('&nbsp;&nbsp;·&nbsp;&nbsp;');
  p.classList.toggle('hidden', msgs.length === 0 || !$('inspect').classList.contains('hidden'));
}

// ---------------------------------------------------------------- keys
function togglePanel(id) { $(id).classList.toggle('hidden'); }
document.querySelectorAll('[data-close]').forEach((b) => b.addEventListener('click', () => $(b.dataset.close).classList.add('hidden')));
window.addEventListener('keydown', (e) => {
  if (e.target.tagName === 'INPUT' || e.target.tagName === 'SELECT') return;
  keys.add(e.code);
  if (e.repeat) return;
  const k = e.key.toLowerCase();
  if (!ready) return;
  switch (k) {
    case 'e': {
      const d = doorCenter();
      if (Math.hypot(player.x - d.x, player.z + d.y) < DOOR_REACH) doorTarget = doorTarget ? 0 : 1;
      else toast('Walk up to the door to open it');
      break;
    }
    case 'g': growToggle(); break;
    case 'r': growth.day = 0; growth.playing = false; growth.mode = 'SIM'; toast('Reset to day 0'); break;
    case '[': stepState(-1); break;
    case ']': stepState(+1); break;
    case '-': growth.cycleSeconds = clamp(growth.cycleSeconds + 4, 4, 120); toast(`One cycle = ${growth.cycleSeconds} s`); break;
    case '=': case '+': growth.cycleSeconds = clamp(growth.cycleSeconds - 4, 4, 120); toast(`One cycle = ${growth.cycleSeconds} s`); break;
    case 't': growth.auto = !growth.auto; toast(`Auto-grow at the basin: ${growth.auto ? 'ON' : 'OFF'}`); break;
    case 'l': liveDay(); break;
    case 'k': switchScenario(); break;
    case 'c': player.crouch = !player.crouch; break;
    case 'v': cardsOn = !cardsOn; applyCardVisibility(); toast(`Value cards ${cardsOn ? 'ON' : 'OFF'}`); break;
    case '1': case '2': case '3': case '4': case '5': case '6': case '7': case '8':
      groupOn[k] = !groupOn[k]; if (groupOn[k]) cardsOn = true; applyCardVisibility();
      toast(`${GROUP_NAMES[k]} card ${groupOn[k] ? 'ON' : 'OFF'}`); break;
    case 'b': boardOn = !boardOn; applyCardVisibility(); break;
    case 'n': togglePanel('node'); break;
    case 'f': inspectAtCrosshair(); break;
    case 'h': togglePanel('help'); break;
    case ',': day.speedIdx = Math.max(0, day.speedIdx - 1); day.paused = false; toast(`Day speed: ${SPEEDS[day.speedIdx][1]}`); break;
    case '.': day.speedIdx = Math.min(SPEEDS.length - 1, day.speedIdx + 1); day.paused = false; toast(`Day speed: ${SPEEDS[day.speedIdx][1]}`); break;
    case 'y': day.paused = !day.paused; toast(day.paused ? 'Time paused' : `Time running (${SPEEDS[day.speedIdx][1]})`); break;
    case 'u': jumpTime(); break;
    case 'x': nowClock(); toast('Back to the real time of day'); break;
    case 'j': day.lights = { AUTO: 'ON', ON: 'OFF', OFF: 'AUTO' }[day.lights];
      toast(`Grow light: ${day.lights === 'AUTO' ? (actuator('light') ? 'AUTO (follows the Pi)' : 'AUTO (on at sunset, off at sunrise)') : 'always ' + day.lights}`); break;
    case 'p':
      renderer.shadowMap.enabled = !renderer.shadowMap.enabled;
      scene.traverse((o) => { if (o.material) [].concat(o.material).forEach((m) => { m.needsUpdate = true; }); });
      toast(`Shadows ${renderer.shadowMap.enabled ? 'ON (nicer)' : 'OFF (faster)'}`); break;
    case 'm': fanMode = { LIVE: 'ON', ON: 'OFF', OFF: 'LIVE' }[fanMode];
      toast(`Fans: ${fanMode === 'LIVE' ? 'follow the Pi (live)' : 'always ' + fanMode}`); break;
    case 'i': resetPlayer(true); toast('Inside the greenhouse'); break;
    case 'o': resetPlayer(false); toast('Outside, in front of the door'); break;
    case 'escape': if (pvr.active) { exitPhoneVR(); break; } ['help', 'inspect'].forEach((id) => $(id).classList.add('hidden')); break;
    case '0': if (pvr.active) { pvr.recenter(); toast('View re-centred'); } break;
    case 'enter': case ' ': if (pvr.active) gazeAction(); break;
  }
});
window.addEventListener('keyup', (e) => keys.delete(e.code));
window.addEventListener('blur', () => keys.clear());
$('enter').addEventListener('click', () => {
  $('overlay').classList.add('hidden');
  canvas.requestPointerLock?.();
  toast('Click the view to look around · H for all keys');
});
window.addEventListener('resize', () => {
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
  labelRenderer.setSize(window.innerWidth, window.innerHeight);
});

// ---------------------------------------------------------------- loop
const clock = new THREE.Clock();
function frame() {
  requestAnimationFrame(frame);
  const dt = Math.min(clock.getDelta(), 0.05);
  if (ready) {
    if (pvr.active) vrInput(dt);
    updateDay(dt);
    updatePlayer(dt);
    updateDoor(dt);
    updateGrowth(dt);
    for (const r of rotors) {
      const on = fanState(r.name.includes('FanB') ? 'fanB' : 'fanA').on === true;
      r.userData.speed = (r.userData.speed || 0) + ((on ? 1 : 0) - (r.userData.speed || 0)) * Math.min(1, dt * 0.8);
      r.rotateZ(dt * 14 * r.userData.speed);
    }
    if (performance.now() - lastRender > 1000) { renderCards(); lastRender = performance.now(); }
    if (pvr.active) { updateGaze(dt); updateVRPanels(dt); }
    else { scaleCards(); updatePrompt(); }
  }
  if (pvr.active) pvr.render();
  else {
    renderer.render(scene, camera);
    labelRenderer.render(scene, camera);
    if (EMBED) hideCoveredCards();
  }
}
requestAnimationFrame(frame);

// In the application the glass panels float over the scene: sensor cards that would
// sit under a panel, or on another card, are hidden until the view moves.
function hideCoveredCards() {
  const panels = [...document.querySelectorAll('.panel')]
    .filter((p) => p.getClientRects().length && getComputedStyle(p).visibility !== 'hidden')
    .map((p) => p.getBoundingClientRect());
  const placed = [];
  for (const c of cardObjs) {
    const el = c.inner;
    if (!c.el.isConnected || c.el.style.display === 'none') continue;
    el.style.visibility = 'visible';
    const r = el.getBoundingClientRect();
    if (!r.width) continue;
    const hit = (b) => r.left < b.right + 6 && r.right > b.left - 6 && r.top < b.bottom + 6 && r.bottom > b.top - 6;
    if (panels.some(hit) || placed.some(hit)) el.style.visibility = 'hidden';
    else placed.push(r);
  }
}


// ---------------------------------------------------------------- Phone VR (Gear VR)
// Web-page overlays (cards, HUD, inspect panel) cannot be seen through the
// lenses, so in Phone VR they are drawn as flat panels inside the 3D scene.
let vrBuilt = false, vrHud = null, vrToastPanel = null, vrBoard = null, vrInspect = null;
let vrToastUntil = 0, vrToastShown = '', vrHudNext = 0, savedPixelRatio = 1;
const doorMeshes = [];
const _o = new THREE.Vector3(), _dir = new THREE.Vector3(), _ray = new THREE.Raycaster();

function buildVR() {
  if (vrBuilt) return;
  vrBuilt = true;
  for (const c of cardObjs) {
    const n = c.def.actuator ? 1 : c.def.readings.length;
    c.vr = new Panel(0.17, 0.06 + 0.035 * n, 512);
    c.vr.mesh.position.copy(c.pos);
    c.vr.mesh.visible = false;
    scene.add(c.vr.mesh);
  }
  vrHud = new Panel(0.62, 0.25, 1024);
  vrHud.mesh.position.set(0, -0.42, -0.95); vrHud.mesh.rotation.x = -0.40;      // look down to read it
  camera.add(vrHud.mesh);
  vrToastPanel = new Panel(0.56, 0.07, 1024);
  vrToastPanel.mesh.position.set(0, 0.14, -0.9); vrToastPanel.mesh.rotation.x = 0.15;
  camera.add(vrToastPanel.mesh);
  vrMenu = new Panel(0.66, 0.48, 1024);
  vrMenu.mesh.visible = false;
  scene.add(vrMenu.mesh);
  vrBoard = new Panel(0.80, 0.50, 1024);
  const [bx, by] = meta.basin.center;
  vrBoard.mesh.position.copy(B(bx, by, 1.25));
  scene.add(vrBoard.mesh);
  if (hinge) hinge.traverse((o) => { if (o.isMesh) doorMeshes.push(o); });
  [vrHud, vrToastPanel, vrBoard].forEach((p) => { p.mesh.visible = false; });
}

function cardModel(c) {
  if (c.def.actuator) {
    const st = c.def.actuator === 'fans' ? fanState('fanA')
      : (() => { const a = day.lights === 'AUTO' ? actuator('light') : null;
          return a ? { on: a.on, src: a.stale ? 'live from Pi, delayed' : 'live from Pi' }
            : { on: day.lampOn, src: day.lights === 'AUTO' ? 'not reported · sun rule' : 'manual' }; })();
    const cls = st.on === null ? 'nodata' : (st.src.startsWith('live') ? (st.src.includes('delayed') ? 'delayed' : 'live') : 'nodata');
    return { key: '8', title: c.def.title, cls,
      status: cls === 'live' ? 'LIVE' : cls === 'delayed' ? 'DELAYED' : st.src === 'manual' ? 'MANUAL' : 'NOT SENT',
      rows: [{ v: st.on === null ? '—' : st.on ? 'ON' : 'OFF', u: '', l: '' }], foot: st.src };
  }
  const states = c.def.readings.map((k) => [k, readingState(k)]);
  let cls = 'nodata';
  for (const [, s] of states) if (rank[s.cls] > rank[cls]) cls = s.cls;
  if (states.every(([, s]) => s.cls === 'nodata')) cls = 'nodata';
  return { key: c.def.key, title: c.def.title, cls,
    status: ({ live: 'LIVE', delayed: 'DELAYED', alert: 'ALERT', nodata: 'NO DATA' })[cls],
    rows: states.map(([k, s]) => ({ v: formatValue(k, s.value), u: READINGS[k].unit, l: states.length > 1 ? READINGS[k].short : '' })),
    foot: states.length === 1 ? READINGS[states[0][0]].label : '' };
}
function paintVRCards() {
  if (!vrBuilt) return;
  for (const c of cardObjs) c.vr.draw((g, W, H) => paintCard(g, W, H, cardModel(c)));
  paintVRBoard();
}
function paintVRBoard() {
  if (!vrBoard || !boardOn) return;
  vrBoard.draw((g, W, H) => {
    g.clearRect(0, 0, W, H);
    roundRect(g, 4, 4, W - 8, H - 8, 26); g.fillStyle = 'rgba(6,20,38,0.84)'; g.fill();
    g.lineWidth = 4; g.strokeStyle = 'rgba(89,227,255,0.85)'; g.stroke();
    g.textBaseline = 'top'; g.fillStyle = COLORS.cyan; g.font = '800 30px Inter, Segoe UI, sans-serif';
    const t = 'GREENHOUSE SENSOR BOARD · LIVE'; g.fillText(t, (W - g.measureText(t).width) / 2, 22);
    const keysAll = Object.keys(READINGS), cols = 5, tw = (W - 60) / cols, th = (H - 90) / Math.ceil(keysAll.length / cols);
    keysAll.forEach((k, i) => {
      const s = readingState(k), x = 30 + (i % cols) * tw, y = 70 + Math.floor(i / cols) * th;
      roundRect(g, x + 5, y + 5, tw - 10, th - 10, 16);
      g.fillStyle = 'rgba(20,60,90,0.55)'; g.fill(); g.lineWidth = 3; g.strokeStyle = COLORS[s.cls] || COLORS.cyan; g.stroke();
      g.fillStyle = s.cls === 'nodata' ? COLORS.nodata : '#dffbff'; g.font = '700 44px Consolas, ui-monospace, monospace';
      const v = formatValue(k, s.value); g.fillText(v, x + (tw - g.measureText(v).width) / 2, y + 26, tw - 20);
      g.fillStyle = COLORS.dim; g.font = '600 22px Inter, Segoe UI, sans-serif';
      const l = READINGS[k].short + (READINGS[k].unit ? ' · ' + READINGS[k].unit : '');
      g.fillText(l, x + (tw - g.measureText(l).width) / 2, y + th - 50, tw - 20);
    });
  });
}
function paintHUD() {
  const chip = $('conn').className;
  vrHud.draw((g, W, H) => {
    g.clearRect(0, 0, W, H);
    roundRect(g, 4, 4, W - 8, H - 8, 26); g.fillStyle = 'rgba(6,20,38,0.82)'; g.fill();
    g.lineWidth = 3; g.strokeStyle = 'rgba(89,227,255,0.7)'; g.stroke();
    g.textBaseline = 'top';
    const txt = (t, x, y, font, color, maxW = 460) => { g.font = font; g.fillStyle = color; g.fillText(t, x, y, maxW); };
    txt(`${$('c-icon').textContent}  TIME OF DAY`, 30, 24, '800 26px Inter, Segoe UI, sans-serif', COLORS.cyan);
    txt($('c-time').textContent, 30, 58, '700 80px Consolas, ui-monospace, monospace', '#dffbff');
    txt(`${$('c-part').textContent} · ${$('c-speed').textContent}`, 30, 150, '600 30px Inter, Segoe UI, sans-serif', COLORS.text);
    txt($('c-sun').textContent, 30, 192, '500 24px Inter, Segoe UI, sans-serif', COLORS.dim);
    txt($('c-light').textContent, 30, 232, '600 26px Inter, Segoe UI, sans-serif', day.lampOn ? '#ffd66b' : COLORS.dim);
    txt($('c-fans').textContent, 30, 270, '600 26px Inter, Segoe UI, sans-serif', COLORS.dim);
    txt('PLANT GROWTH', 540, 24, '800 26px Inter, Segoe UI, sans-serif', COLORS.cyan);
    txt(`${$('g-day').textContent} ${$('g-of').textContent}`, 540, 58, '700 64px Consolas, ui-monospace, monospace', '#dffbff');
    txt($('g-stage').textContent, 540, 140, '600 28px Inter, Segoe UI, sans-serif', COLORS.text);
    txt(`${$('g-health').textContent} · ${$('g-scn').textContent}`, 540, 180, '500 24px Inter, Segoe UI, sans-serif', COLORS.dim);
    const cc = chip.includes('live') ? COLORS.live : chip.includes('delayed') ? COLORS.delayed : chip.includes('error') ? COLORS.alert : COLORS.dim;
    txt(`● ${$('conn-text').textContent}`, 540, 232, '600 24px Inter, Segoe UI, sans-serif', cc);
    txt(growth.playing ? 'Growing ▶' : $('g-mode').textContent, 540, 270, '600 24px Inter, Segoe UI, sans-serif', COLORS.dim);
    txt(`${pvr.fps ? pvr.fps + ' fps' : ''} · picture ${Math.round(pvr.scale() * 100)}%${pvr.s.res === 'auto' ? ' (auto)' : ''} · ` +
      (gvr.connected ? 'controller connected' : 'no controller') + ' · look up for VR settings',
      30, H - 86, '500 22px Inter, Segoe UI, sans-serif', COLORS.dim, W - 60);
    txt('Look down at the floor to walk (steer with your head) · dot on a sensor = details · plants = grow · door = open',
      30, H - 52, '500 22px Inter, Segoe UI, sans-serif', COLORS.dim, W - 60);
  });
}
function paintToast(msg, soft) {
  vrToastPanel.draw((g, W, H) => {
    g.clearRect(0, 0, W, H);
    g.font = `${soft ? 600 : 700} 34px Inter, Segoe UI, sans-serif`;
    const w = Math.min(W - 10, g.measureText(msg).width + 60);
    roundRect(g, (W - w) / 2, 6, w, H - 12, 22);
    g.fillStyle = soft ? 'rgba(6,20,38,0.55)' : 'rgba(6,20,38,0.88)'; g.fill();
    g.lineWidth = 3; g.strokeStyle = soft ? 'rgba(89,227,255,0.35)' : 'rgba(89,227,255,0.9)'; g.stroke();
    g.fillStyle = soft ? COLORS.dim : COLORS.text; g.textBaseline = 'middle';
    g.fillText(msg, (W - Math.min(w - 60, g.measureText(msg).width)) / 2, H / 2 + 2, W - 70);
  });
}
function vrToast(msg) {
  if (!vrToastPanel || !pvr.active) return;
  vrToastUntil = performance.now() + 3200; vrToastShown = msg;
  paintToast(msg, false); vrToastPanel.mesh.visible = true;
}

// inspect a sensor in VR: details + last 60 minutes, on a panel in front of you
function showVRInspect(hit) {
  if (!vrInspect) {
    vrInspect = { panel: new Panel(0.46, 0.40, 900), active: false, points: [], last: 0 };
    scene.add(vrInspect.panel.mesh);
  }
  vrInspect.cards = hit.userData.cards;
  camera.getWorldPosition(_o); camera.getWorldDirection(_dir);
  vrInspect.dir = _dir.clone();
  const m = vrInspect.panel.mesh;
  m.position.copy(_o).addScaledVector(_dir, 0.75);
  m.lookAt(_o);
  m.visible = true; vrInspect.active = true; vrInspect.t0 = performance.now();
  drawVRInspect(true);
}
function closeVRInspect() { if (vrInspect) { vrInspect.active = false; vrInspect.panel.mesh.visible = false; } }
async function drawVRInspect(fetchHistory) {
  if (!vrInspect || !vrInspect.active) return;
  const cards = vrInspect.cards, keysOf = cards.flatMap((d) => d.readings);
  if (fetchHistory || Date.now() - vrInspect.last > 10000) {
    vrInspect.last = Date.now();
    try { vrInspect.points = (await getJSON('/api/history?minutes=60')).points; } catch (e) { vrInspect.points = []; }
    if (!vrInspect.active) return;
  }
  const chart = document.createElement('canvas'); chart.width = 560;
  drawChart(chart, keysOf, vrInspect.points);
  vrInspect.panel.draw((g, W, H) => {
    g.clearRect(0, 0, W, H);
    roundRect(g, 4, 4, W - 8, H - 8, 26); g.fillStyle = 'rgba(6,20,38,0.90)'; g.fill();
    g.lineWidth = 4; g.strokeStyle = 'rgba(182,124,255,0.9)'; g.stroke();
    g.textBaseline = 'top';
    g.fillStyle = COLORS.cyan; g.font = '700 24px Inter, Segoe UI, sans-serif'; g.fillText(cards[0].device, 30, 24, W - 60);
    g.fillStyle = COLORS.text; g.font = '800 38px Inter, Segoe UI, sans-serif'; g.fillText(cards.map((d) => d.title).join('  ·  '), 30, 58, W - 60);
    const colW = (W - 60) / Math.min(3, keysOf.length);
    keysOf.forEach((k, i) => {
      const s = readingState(k), x = 30 + (i % 3) * colW, y = 112 + Math.floor(i / 3) * 96;
      g.fillStyle = COLORS.dim; g.font = '600 22px Inter, Segoe UI, sans-serif';
      g.fillText(`${READINGS[k].label} · `, x, y, colW - 10);
      const lw = Math.min(colW - 10, g.measureText(`${READINGS[k].label} · `).width);
      g.fillStyle = COLORS[s.cls] || COLORS.dim; g.font = '800 22px Inter, Segoe UI, sans-serif'; g.fillText(s.label, x + lw, y);
      g.fillStyle = '#dffbff'; g.font = '700 46px Consolas, ui-monospace, monospace';
      const v = formatValue(k, s.value); g.fillText(v, x, y + 30);
      const vw = g.measureText(v).width;
      g.fillStyle = COLORS.dim; g.font = '600 22px Inter, Segoe UI, sans-serif'; g.fillText(READINGS[k].unit, x + vw + 8, y + 52);
    });
    const top = 112 + Math.ceil(keysOf.length / 3) * 96 + 10;
    const ch = Math.min(H - top - 50, (W - 60) * chart.height / chart.width);
    g.drawImage(chart, 30, top, (W - 60), ch);
    g.fillStyle = COLORS.dim; g.font = '500 20px Inter, Segoe UI, sans-serif';
    g.fillText('Look away to close', 30, H - 40);
  });
}

// what you are looking at (the dot in the middle of the view)
const gz = { target: null, t: 0, fired: false, label: '' };
function gazeTarget() {
  camera.getWorldPosition(_o); camera.getWorldDirection(_dir);
  if (vrMenu && vrMenu.mesh.visible) {
    _ray.set(_o, _dir); _ray.far = 3;
    const hm = _ray.intersectObject(vrMenu.mesh, false);
    if (hm.length) {
      const b = menuButtonAt(hm[0].uv);
      return b && b.act ? { id: 'm:' + b.id, kind: 'menu', btn: b, dwell: 0.8, label: b.label } : null;
    }
  }
  _ray.set(_o, _dir); _ray.far = 3.2;
  const hs = _ray.intersectObjects(hitProxies, false);
  if (hs.length) return { id: 's:' + hs[0].object.userData.anchor, kind: 'sensor', obj: hs[0].object, dwell: 1.1,
    label: 'Inspect ' + hs[0].object.userData.cards.map((c) => c.title).join(' / ') };
  const d = doorCenter();
  if (doorMeshes.length && Math.hypot(player.x - d.x, player.z + d.y) < DOOR_REACH + 0.25) {
    _ray.far = 2.2;
    if (_ray.intersectObjects(doorMeshes, false).length)
      return { id: 'door', kind: 'door', dwell: 1.1, label: doorTarget ? 'Close the door' : 'Open the door' };
  }
  const [bx, by] = meta.basin.center;
  if (_dir.y < -0.15) {
    const t = (meta.basin.soil - _o.y) / _dir.y, px = _o.x + _dir.x * t, pz = _o.z + _dir.z * t;
    if (t < 2.2 && Math.hypot(px - bx, pz + by) < meta.basin.radius * 0.95)
      return { id: 'basin', kind: 'basin', dwell: 1.5, label: growth.playing ? 'Pause the growth' : 'Grow one cycle' };
  }
  if (pvr.s.gazeWalk && _dir.y < -0.30) {
    const t = -_o.y / _dir.y, px = _o.x + _dir.x * t, pz = _o.z + _dir.z * t;
    const dist = Math.hypot(px - player.x, pz - player.z);
    if (dist > 0.3 && dist < 4.5) return { id: 'floor', kind: 'floor', p: { x: px, z: pz }, dwell: 0.7, label: 'Walking · look up to stop' };
  }
  return null;
}
function doGaze(tg) {
  if (tg.kind === 'sensor') showVRInspect(tg.obj);
  else if (tg.kind === 'door') { doorTarget = doorTarget ? 0 : 1; toast(doorTarget ? 'Door opening' : 'Door closing'); }
  else if (tg.kind === 'basin') growToggle();
  else if (tg.kind === 'floor') walkTo = { x: tg.p.x, z: tg.p.z, gaze: true };
  else if (tg.kind === 'menu') { tg.btn.act(); paintMenu(); saveSettings(pvr.s); }
}
function gazeAction() {        // tap the screen, gamepad A, Enter or Space
  if (gz.target) { doGaze(gz.target); gz.fired = true; }
  else toast('Look at a sensor, the door, the plants or the floor');
}
function updateGaze(dt) {
  updateMenu();
  const tg = gazeTarget();
  // gaze walking: keep walking while you look at the floor, steered by your head; look up to stop
  if (walkTo && walkTo.gaze) {
    if (tg && tg.kind === 'floor') { walkTo.x = tg.p.x; walkTo.z = tg.p.z; }
    else walkTo = null;
  }
  const same = tg && gz.target && tg.id === gz.target.id &&
    (tg.kind !== 'floor' || Math.hypot(tg.p.x - gz.target.p.x, tg.p.z - gz.target.p.z) < 0.35);
  if (!same) { gz.target = tg; gz.t = 0; gz.fired = false; }
  else gz.target = tg;
  if (tg && walkTo) gz.t = 0;                                  // nothing fires while you are walking
  else if (tg && !gz.fired) { gz.t += dt; if (gz.t >= tg.dwell) { gz.fired = true; doGaze(tg); } }
  pvr.gaze.progress = tg && !gz.fired ? clamp(gz.t / tg.dwell, 0, 1) : 0;
  pvr.gaze.hot = !!tg;
}

// settings you can change inside the headset: look up
let vrMenu = null;
const MENU_COLS = 3;
function menuButtons() {
  const s = pvr.s, r1 = (v) => Math.round(v * 100) / 100;
  const setK = (k1) => { s.k1 = clamp(r1(k1), 0, 0.6); s.k2 = r1(s.k1 * 1.09); };
  const pics = ['auto', 0.6, 0.85, 1.1, 1.4];
  return [
    { id: 'sw-', label: 'Screen width −1 mm', text: '−', act: () => { s.screenW = Math.max(100, (s.screenW || 150) - 1); } },
    { id: 'sw', text: `Screen ${s.screenW || '?'} mm` },
    { id: 'sw+', label: 'Screen width +1 mm', text: '+', act: () => { s.screenW = Math.min(200, (s.screenW || 150) + 1); } },
    { id: 'ls-', label: 'Lens distance −1 mm', text: '−', act: () => { s.lensSep = Math.max(50, s.lensSep - 1); } },
    { id: 'ls', text: `Lenses ${s.lensSep} mm` },
    { id: 'ls+', label: 'Lens distance +1 mm', text: '+', act: () => { s.lensSep = Math.min(75, s.lensSep + 1); } },
    { id: 'k-', label: 'Less lens correction', text: '−', act: () => setK(s.k1 - 0.03) },
    { id: 'k', text: `Correction ${s.k1.toFixed(2)}` },
    { id: 'k+', label: 'More lens correction', text: '+', act: () => setK(s.k1 + 0.03) },
    { id: 'pic', label: 'Change picture quality', text: `Picture: ${s.res === 'auto' ? 'Auto' : Math.round(s.res * 100) + '%'}`,
      act: () => { s.res = pics[(pics.indexOf(s.res) + 1) % pics.length]; } },
    { id: 'walk', label: 'Walk by looking down on / off', text: `Look-walk: ${s.gazeWalk ? 'ON' : 'OFF'}`, act: () => { s.gazeWalk = !s.gazeWalk; } },
    { id: 'rc', label: 'Re-centre the view', text: 'Re-centre', act: () => { pvr.recenter(); } },
    { id: 'aa', label: 'Smooth edges on / off', text: `Smooth edges: ${s.msaa !== false ? 'ON' : 'OFF'}`, act: () => { s.msaa = s.msaa === false; } },
  ];
}
function menuButtonAt(uv) {
  const btns = menuButtons(), rows = Math.ceil(btns.length / MENU_COLS);
  const top = 0.20;                       // title strip
  const v = 1 - uv.y; if (v < top) return null;
  const row = Math.floor((v - top) / ((1 - top) / rows)), col = Math.floor(uv.x * MENU_COLS);
  return btns[row * MENU_COLS + col] || null;
}
function paintMenu() {
  if (!vrMenu) return;
  const btns = menuButtons(), rows = Math.ceil(btns.length / MENU_COLS), hotId = gz.target && gz.target.kind === 'menu' ? gz.target.btn.id : '';
  vrMenu.draw((g, W, H) => {
    g.clearRect(0, 0, W, H);
    roundRect(g, 4, 4, W - 8, H - 8, 26); g.fillStyle = 'rgba(6,20,38,0.92)'; g.fill();
    g.lineWidth = 4; g.strokeStyle = 'rgba(89,227,255,0.85)'; g.stroke();
    g.textBaseline = 'middle'; g.fillStyle = COLORS.cyan; g.font = '800 30px Inter, Segoe UI, sans-serif';
    const t = 'VR SETTINGS · keep the dot on a button'; g.fillText(t, (W - g.measureText(t).width) / 2, H * 0.10);
    const top = H * 0.20, bh = (H - top - 14) / rows, bw = (W - 28) / MENU_COLS;
    btns.forEach((b, i) => {
      const x = 14 + (i % MENU_COLS) * bw, y = top + Math.floor(i / MENU_COLS) * bh;
      roundRect(g, x + 6, y + 6, bw - 12, bh - 12, 16);
      g.fillStyle = b.act ? (b.id === hotId ? 'rgba(89,227,255,0.35)' : 'rgba(20,70,110,0.65)') : 'rgba(0,0,0,0)'; g.fill();
      if (b.act) { g.lineWidth = 2; g.strokeStyle = 'rgba(89,227,255,0.6)'; g.stroke(); }
      g.fillStyle = b.act ? '#dffbff' : COLORS.text;
      g.font = b.text.length <= 2 ? '800 54px Inter, Segoe UI, sans-serif' : '700 30px Inter, Segoe UI, sans-serif';
      g.fillText(b.text, x + (bw - Math.min(bw - 24, g.measureText(b.text).width)) / 2, y + bh / 2, bw - 24);
    });
  });
}
function updateMenu() {
  if (!vrMenu) return;
  camera.getWorldPosition(_o); camera.getWorldDirection(_dir);
  const up = Math.asin(clamp(_dir.y, -1, 1));
  if (!vrMenu.mesh.visible && up > 0.95) {           // looked up ~55°: show the menu where you look
    vrMenu.mesh.position.copy(_o).addScaledVector(_dir, 0.85);
    vrMenu.mesh.lookAt(_o);
    vrMenu.mesh.visible = true; paintMenu(); vrMenu.hot = '';
  } else if (vrMenu.mesh.visible && up < 0.55) vrMenu.mesh.visible = false;
  const hot = gz.target && gz.target.kind === 'menu' ? gz.target.btn.id : '';
  if (vrMenu.mesh.visible && hot !== vrMenu.hot) { vrMenu.hot = hot; paintMenu(); }
}

function updateVRPanels() {
  const now = performance.now();
  camera.getWorldPosition(_o);
  for (const c of cardObjs) {
    const on = cardsOn && groupOn[c.def.key] && !boardOn;
    const d = _o.distanceTo(c.pos), far = clamp((d - 3.0) / 0.8, 0, 1);
    c.vr.mesh.visible = on && far < 1;
    c.vr.mesh.material.opacity = 1 - far;
    c.vr.mesh.quaternion.copy(camera.quaternion);
    c.vr.mesh.scale.setScalar(clamp(d / 1.1, 0.75, 1.6));
  }
  vrBoard.mesh.visible = boardOn;
  if (boardOn) { vrBoard.mesh.lookAt(_o.x, vrBoard.mesh.position.y, _o.z); }
  vrHud.mesh.visible = true;
  if (now > vrHudNext) { paintHUD(); vrHudNext = now + 500; }
  // toast, otherwise a soft label for what the dot is on
  if (now < vrToastUntil) vrToastPanel.mesh.visible = true;
  else if (gz.target && !gz.fired) {
    if (vrToastShown !== gz.target.label) { paintToast(gz.target.label, true); vrToastShown = gz.target.label; }
    vrToastPanel.mesh.visible = true;
  } else { vrToastPanel.mesh.visible = false; vrToastShown = ''; }
  if (vrInspect && vrInspect.active) {
    camera.getWorldDirection(_dir);
    if (_dir.angleTo(vrInspect.dir) > 1.0 || now - vrInspect.t0 > 30000) closeVRInspect();
  }
}

function turnBy(a) { if (pvr.sensorOK()) pvr.yawOffset += a; else player.yaw += a; }
let turnLatch = false;
let ctlTurnLatch = false, ctlPrev = {}, backDown = 0;
function controllerInput(p) {
  if (!gvr.connected) return;
  const b = gvr.buttons;
  if (gvr.touch) {                                   // thumb on the round touchpad
    const fy = pvr.s.padInvertY ? gvr.y : -gvr.y;   // top of the pad = forward
    if (Math.abs(gvr.x) > 0.7 && Math.abs(fy) < 0.45) {        // left / right edge = turn 30°
      if (!ctlTurnLatch) { ctlTurnLatch = true; turnBy(-Math.sign(gvr.x) * Math.PI / 6); }
    } else {
      if (Math.abs(gvr.x) < 0.5) ctlTurnLatch = false;
      if (Math.hypot(gvr.x, fy) > 0.25 && !b.touch) { p.f += fy; p.s += gvr.x * 0.7; }
    }
  } else ctlTurnLatch = false;
  const edge = (k) => b[k] && !ctlPrev[k];
  if (edge('trigger') || edge('touch')) gazeAction();                     // trigger or pad click: act on the dot
  if (edge('home')) { pvr.recenter(); toast('View re-centred'); }
  if (edge('volUp')) { day.speedIdx = Math.min(SPEEDS.length - 1, day.speedIdx + 1); day.paused = false; toast(`Day speed: ${SPEEDS[day.speedIdx][1]}`); }
  if (edge('volDown')) { day.speedIdx = Math.max(0, day.speedIdx - 1); day.paused = false; toast(`Day speed: ${SPEEDS[day.speedIdx][1]}`); }
  if (edge('back')) backDown = performance.now();
  if (b.back && backDown && performance.now() - backDown > 1200) { backDown = 0; exitPhoneVR(); }
  if (!b.back && ctlPrev.back && backDown) { backDown = 0; cardsOn = !cardsOn; applyCardVisibility(); toast(`Value cards ${cardsOn ? 'ON' : 'OFF'}`); }
  ctlPrev = { ...b };
}
function vrInput() {
  const p = pvr.pollPad();
  controllerInput(p);
  if (Math.abs(p.turn) > 0.6) { if (!turnLatch) { turnLatch = true; turnBy(-Math.sign(p.turn) * Math.PI / 6); } }
  else turnLatch = false;
  for (const b of p.pressed) {
    switch (b) {
      case 0: gazeAction(); break;                                                     // A
      case 1: cardsOn = !cardsOn; applyCardVisibility(); toast(`Value cards ${cardsOn ? 'ON' : 'OFF'}`); break;   // B
      case 2: boardOn = !boardOn; applyCardVisibility(); paintVRBoard(); break;          // X
      case 3: jumpTime(); break;                                                       // Y
      case 4: stepState(-1); break;                                                    // LB
      case 5: stepState(+1); break;                                                    // RB
      case 6: player.crouch = !player.crouch; break;                                   // LT
      case 7: growToggle(); break;                                                     // RT
      case 8: switchScenario(); break;                                                 // Back / Select
      case 9: pvr.recenter(); toast('View re-centred'); break;                         // Start
      case 12: day.speedIdx = Math.min(SPEEDS.length - 1, day.speedIdx + 1); day.paused = false; toast(`Day speed: ${SPEEDS[day.speedIdx][1]}`); break;
      case 13: day.speedIdx = Math.max(0, day.speedIdx - 1); day.paused = false; toast(`Day speed: ${SPEEDS[day.speedIdx][1]}`); break;
      case 14: day.lights = { AUTO: 'ON', ON: 'OFF', OFF: 'AUTO' }[day.lights]; toast(`Grow light: ${day.lights}`); break;
      case 15: fanMode = { LIVE: 'ON', ON: 'OFF', OFF: 'LIVE' }[fanMode]; toast(`Fans: ${fanMode}`); break;
    }
  }
}

// tap = act on what you look at; hold one second = leave Phone VR
let touchT0 = 0;
window.addEventListener('touchstart', (e) => { if (pvr.active) { touchT0 = performance.now(); e.preventDefault(); } }, { passive: false });
window.addEventListener('touchend', (e) => {
  if (!pvr.active) return;
  e.preventDefault();
  const held = performance.now() - touchT0;
  if (held > 1000) exitPhoneVR(); else gazeAction();
}, { passive: false });
document.addEventListener('fullscreenchange', () => { if (!document.fullscreenElement && pvr.active && MOBILE) exitPhoneVR(); });

async function enterPhoneVR() {
  buildVR();
  if (vrFormFilled) { readVRForm(); saveSettings(pvr.s); }
  for (const c of cardObjs) {        // undo the desktop card de-cluttering: cards sit at their sensors
    c.cur = null; c.obj.position.copy(c.pos);
    const a = c.line.geometry.attributes.position; a.setXYZ(1, c.pos.x, c.pos.y, c.pos.z); a.needsUpdate = true;
    c.line.geometry.computeBoundingSphere();
  }
  ['overlay', 'vrsetup', 'help', 'inspect', 'node'].forEach((id) => $(id).classList.add('hidden'));
  labelRenderer.domElement.style.display = 'none';
  document.exitPointerLock?.();
  savedPixelRatio = renderer.getPixelRatio();
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 3));     // full screen sharpness
  renderer.setSize(window.innerWidth, window.innerHeight);
  await pvr.enter();
  applyCardVisibility(); paintVRCards(); paintHUD();
  toast('Phone VR · turn your head to look around');
  setTimeout(() => {
    if (pvr.active && !pvr.sensorOK())
      toast(window.isSecureContext ? 'No motion-sensor data from this phone' : 'Head tracking blocked: open the twin over https or localhost (README)');
  }, 2500);
}
function exitPhoneVR() {
  pvr.exit();
  walkTo = null; closeVRInspect();
  if (vrBuilt) { cardObjs.forEach((c) => { c.vr.mesh.visible = false; }); [vrHud, vrToastPanel, vrBoard].forEach((p) => { p.mesh.visible = false; }); }
  labelRenderer.domElement.style.display = '';
  renderer.setPixelRatio(savedPixelRatio);
  renderer.setSize(window.innerWidth, window.innerHeight);
  camera.rotation.set(player.pitch, player.yaw, 0);
  $('enter').textContent = 'Continue';
  $('overlay').classList.remove('hidden');
}

// settings form (Phone VR setup screen)
const DIST = { gear: [0.22, 0.24], light: [0.12, 0.10], strong: [0.34, 0.40], off: [0, 0] };
// phone presets: screen width = long side of the display (from the diagonal and aspect ratio)
const PHONES = {
  a50:     { name: 'Samsung Galaxy A50', screenW: 148, models: /SM-A505/i },       // 6.4", 1080x2340 (19.5:9), AMOLED
  a15:     { name: 'Samsung Galaxy A15', screenW: 150, models: /SM-A15[56]/i },     // 6.5", 1080x2340 (19.5:9), 90 Hz
  redmi14: { name: 'Redmi Note 14', screenW: 154, models: /redmi note 14/i },   // 6.67", 1080x2400 (20:9)
  // 6.52", 720x1600 (20:9) IPS, Helio A22 / PowerVR GE8320: a slow phone, so edge smoothing starts off
  redmiA1: { name: 'Redmi A1+ / A1', screenW: 151, models: /220733S|redmi a1/i, msaa: false },
};
function phoneFor(w) { return Object.keys(PHONES).find((k) => PHONES[k].screenW === w) || 'custom'; }
$('vr-phone').addEventListener('change', () => {
  const ph = PHONES[$('vr-phone').value];
  if (ph) { $('vr-screenW').value = ph.screenW; $('vr-msaa').checked = ph.msaa !== false; }
});
$('vr-screenW').addEventListener('input', () => { $('vr-phone').value = phoneFor(parseFloat($('vr-screenW').value)); });
async function detectPhone() {        // Chrome can tell the model on https pages; used only to suggest the preset
  try {
    let model = '';
    try { const d = await navigator.userAgentData?.getHighEntropyValues?.(['model']); model = (d && d.model) || ''; } catch (e) { /* ignore */ }
    if (!model) {                       // older browsers / Samsung Internet still put the model in the user agent
      const m = navigator.userAgent.match(/Android [^;)]*;\s*([^;)]+?)(?:\s+Build|\))/);
      if (m && m[1] && m[1] !== 'K') model = m[1];
    }
    if (!model) return;
    const k = Object.keys(PHONES).find((key) => PHONES[key].models.test(model));
    $('vr-phone-detected').textContent = k ? `this phone: ${PHONES[k].name}` : `this phone: ${model}`;
    if (k && !pvr.s.phoneChosen) {
      pvr.s.screenW = PHONES[k].screenW; pvr.s.msaa = PHONES[k].msaa !== false;
      $('vr-screenW').value = PHONES[k].screenW; $('vr-phone').value = k; $('vr-msaa').checked = pvr.s.msaa;
    }
  } catch (e) { /* not available */ }
}
gvr.onchange = (t) => { $('vr-ctl-status').textContent = t; if (pvr.active) toast(t); };
$('vr-ctl').addEventListener('click', async () => {
  if (!GearVRController.supported()) {
    $('vr-ctl-status').textContent = window.isSecureContext ? 'This browser has no Web Bluetooth – use Chrome on Android.'
      : 'Bluetooth needs a secure page: open the twin through the Tailscale https address.';
    return;
  }
  try { await gvr.connect(); } catch (e) { $('vr-ctl-status').textContent = `Not connected: ${e.message || e}`; }
});
let vrFormFilled = false;
function fillVRForm() {
  vrFormFilled = true;
  const s = pvr.s;
  $('vr-screenW').value = s.screenW || Math.round(pvr.screenWidthMM());
  $('vr-phone').value = phoneFor(Number($('vr-screenW').value));
  detectPhone();
  $('vr-ipd').value = s.ipd; $('vr-lensSep').value = s.lensSep;
  $('vr-fov').value = s.fov; $('vr-fov-v').textContent = `${s.fov}°`;
  $('vr-dist').value = Object.keys(DIST).find((k) => DIST[k][0] === s.k1 && DIST[k][1] === s.k2) || 'custom';
  $('vr-dist-custom').textContent = `Custom (${s.k1.toFixed(2)})`;
  $('vr-res').value = String(s.res);
  if (![...$('vr-res').options].some((o) => o.value === String(s.res))) $('vr-res').value = 'auto';
  $('vr-invert').checked = !!s.padInvertY;
  $('vr-ctl-status').textContent = gvr.connected ? `Connected: ${gvr.name}` : (gvr.status || 'Not connected');
  $('vr-gaze').checked = !!s.gazeWalk;
  $('vr-msaa').checked = s.msaa !== false;
  const secure = window.isSecureContext;
  $('vr-secure').innerHTML = secure
    ? '✓ Secure page: head tracking can work.'
    : '⚠ This page is opened over plain http from another device, so the phone\'s browser will block head tracking. ' +
      'Use the Tailscale https address, or add this address in chrome://flags → “Insecure origins treated as secure” (see README_3D_TWIN.md).';
  $('vr-secure').className = 'small ' + (secure ? 'ok' : 'warn');
}
function readVRForm() {
  const num = (id, d) => { const v = parseFloat($(id).value); return isFinite(v) && v > 0 ? v : d; };
  const s = pvr.s;
  s.screenW = num('vr-screenW', 0); s.phoneChosen = true; s.ipd = num('vr-ipd', PVR_DEFAULTS.ipd); s.lensSep = num('vr-lensSep', PVR_DEFAULTS.lensSep);
  s.fov = num('vr-fov', PVR_DEFAULTS.fov);
  if (DIST[$('vr-dist').value]) [s.k1, s.k2] = DIST[$('vr-dist').value];
  s.res = $('vr-res').value === 'auto' ? 'auto' : num('vr-res', 1);
  s.gazeWalk = $('vr-gaze').checked; s.padInvertY = $('vr-invert').checked; s.msaa = $('vr-msaa').checked;
}
$('enter-vr').addEventListener('click', () => { fillVRForm(); $('vrsetup').classList.remove('hidden'); });
$('vr-fov').addEventListener('input', () => { $('vr-fov-v').textContent = `${$('vr-fov').value}°`; });
$('vr-reset').addEventListener('click', () => { Object.assign(pvr.s, PVR_DEFAULTS); fillVRForm(); });
$('vr-start').addEventListener('click', () => { if (ready) enterPhoneVR(); });
if (PARAMS.get('vr') === 'phone') {                       // ?vr=phone opens the Phone VR setup screen
  const t = setInterval(() => { if (ready) { clearInterval(t); fillVRForm(); $('vrsetup').classList.remove('hidden'); } }, 200);
}

// test hooks (used by the automated checks; harmless otherwise)
window.__twin = { player, growth, get doorOpen() { return doorOpen; }, setDoor: (v) => { doorTarget = v; doorOpen = v; },
  look: (yaw, pitch) => { player.yaw = yaw; player.pitch = pitch; }, keys, pollLive, applyCardVisibility,
  setBoard: (v) => { boardOn = v; applyCardVisibility(); }, inspectAtCrosshair, startCycle, stepState,
  simulateWalk: (seconds, codes) => {      // deterministic walk for tests (fixed 60 Hz steps)
    codes.forEach((c) => keys.add(c));
    for (let t = 0; t < seconds; t += 1 / 60) { updatePlayer(1 / 60); updateDoor(1 / 60); }
    codes.forEach((c) => keys.delete(c));
    return { x: player.x, z: player.z, inside: isInside() };
  },
  aimAt: (name) => {
    const h = hitProxies.find((p) => p.userData.anchor === name); if (!h) return null;
    const dx = h.position.x - player.x, dz = h.position.z - player.z, dy = h.position.y - player.eye;
    player.yaw = Math.atan2(-dx, -dz); player.pitch = Math.atan2(dy, Math.hypot(dx, dz)); return true;
  },
  setTime: (h, speedIdx = 0) => { day.t = h * 3600; day.speedIdx = speedIdx; day.moved = true; },
  pvr, enterPhoneVR, exitPhoneVR, gaze: () => gz.target && gz.target.kind,
  vrInspectOn: () => !!(vrInspect && vrInspect.active),
  gazeLabel: () => gz.target && gz.target.label, gvr, menuOpen: () => !!(vrMenu && vrMenu.mesh.visible),
  stepVR: (seconds) => { for (let t = 0; t < seconds; t += 1 / 60) { vrInput(); updatePlayer(1 / 60); updateDoor(1 / 60); updateGaze(1 / 60); }
    return { x: player.x, z: player.z, gaze: gz.target && gz.target.kind, walking: !!walkTo, door: doorTarget }; },
  pressDoor: () => { const d = doorCenter(); if (Math.hypot(player.x - d.x, player.z + d.y) < DOOR_REACH) doorTarget = doorTarget ? 0 : 1; return doorTarget; } };

boot().catch((err) => {
  console.error(err);
  loadText.textContent = `Could not load the 3D files (${err.message || err}). Open this page through START_3D_TWIN.bat ` +
    '(browsers block loading files directly from disk).';
});


// ---------------------------------------------------------------- inside the desktop application
// The page is opened with ?embed: the start screen is skipped, the view starts
// inside the greenhouse, the mouse looks around by dragging (no pointer lock),
// and the bed shows the plants the desktop application's growth model gives
// for the chosen day (/api/growth, or window.twinSetGrowth from the app).
const HEALTHY_FORM_CAP = 9;     // later exported states droop; a healthy crop keeps this form
function applyModelGrowth() {
  if (!model || !growthSet()) return;
  const set = growthSet(), info = set.info;
  const health = clamp(model.health ?? 1, 0, 1);
  plantTint.on.value = 1; plantTint.health.value = health;
  // the plant form (leaves, branches) follows the crop's development ...
  const f = clamp(model.form ?? model.fraction ?? 0, 0, 1);
  const cap = health > 0.7 ? HEALTHY_FORM_CAP : info.length - 1;
  let k = 0, best = 9;
  info.forEach((st, i) => { const d = Math.abs(st.day / set.days - f); if (d < best && i <= cap) { best = d; k = i; } });
  growth.day = info[k].day; growth.playing = false; growth.mode = 'MODEL';
  showGrowth();
  const st = set.states[k];
  if (!st) return;
  // ... its height is the growth model's plant height: every plant is stretched about its own base
  // (taller, a little wider), so the bed stands as tall as the plants it mirrors
  if (!st.userData.base) {
    const was = st.visible; st.visible = true;
    st.updateMatrixWorld(true);
    const b = new THREE.Box3().setFromObject(st);
    st.visible = was;
    st.userData.base = { h: Math.max(0.01, b.max.y - b.min.y) };
    st.children.forEach((p) => { p.userData.scale0 = p.scale.clone(); });
  }
  if (model.height > 0) {
    const s = clamp(model.height * 0.0254 / st.userData.base.h, 0.3, 5);
    const w = Math.sqrt(s);
    st.children.forEach((p) => { const s0 = p.userData.scale0; if (s0) p.scale.set(s0.x * w, s0.y * s, s0.z * w); });
    st.updateMatrixWorld(true);
  }
  placeFlowers(st, Math.round(model.flowers || 0));
  showYield();
}

// ---- flowers: white clusters at the stem tips, as many as the model counts --------
let flowerMesh = null;
function placeFlowers(st, clusters) {
  if (flowerMesh) { scene.remove(flowerMesh); flowerMesh.geometry.dispose(); flowerMesh = null; }
  clusters = Math.min(clusters, 420);
  if (clusters <= 0) return;
  const was = st.visible; st.visible = true; st.updateMatrixWorld(true);
  const tips = [];                       // per plant: points near its top
  const v = new THREE.Vector3();
  st.children.forEach((plant) => {
    const box = new THREE.Box3().setFromObject(plant);
    const top = box.max.y - 0.28 * (box.max.y - box.min.y);
    const pts = [];
    plant.traverse((o) => {
      if (!o.isMesh) return;
      const pos = o.geometry.attributes.position;
      const step = Math.max(1, Math.floor(pos.count / 400));
      for (let i = 0; i < pos.count; i += step) {
        v.fromBufferAttribute(pos, i).applyMatrix4(o.matrixWorld);
        if (v.y > top) pts.push(v.clone());
      }
    });
    if (pts.length) tips.push(pts);
  });
  st.visible = was;
  if (!tips.length) return;
  let seed = 7;
  const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const florets = 7;
  const geo = new THREE.IcosahedronGeometry(0.0055, 0);
  const mat = new THREE.MeshStandardMaterial({ color: 0xf6f1f2, emissive: 0x2a2224, roughness: 0.6 });
  const mesh = new THREE.InstancedMesh(geo, mat, clusters * florets);
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), sc = new THREE.Vector3(1, 1, 1);
  const pink = new THREE.Color(0xf3d6de), white = new THREE.Color(0xfbf8f8);
  let n = 0;
  for (let c = 0; c < clusters; c++) {
    const pts = tips[c % tips.length];
    const centre = pts[Math.floor(rnd() * pts.length)];
    for (let k = 0; k < florets; k++) {
      const p = centre.clone().add(new THREE.Vector3((rnd() - .5) * .028, (rnd() - .2) * .02, (rnd() - .5) * .028));
      m4.compose(p, q, sc.setScalar(0.7 + rnd() * 0.6));
      mesh.setMatrixAt(n, m4);
      mesh.setColorAt(n, rnd() < 0.25 ? pink : white);
      n++;
    }
  }
  mesh.castShadow = false;
  flowerMesh = mesh;
  scene.add(mesh);
}

// ---- yield: a panel with the prediction and why, and a jar of seed by the basin --------
let jar = null;
function makeJar() {
  const [bx, by] = meta.basin.center, r = meta.basin.radius;
  const g = new THREE.Group();
  const glass = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.07, 0.24, 40, 1, true),
    new THREE.MeshPhysicalMaterial({ color: 0xdfeff2, transparent: true, opacity: 0.28, roughness: 0.05,
                                     side: THREE.DoubleSide, depthWrite: false }));
  glass.position.y = 0.12;
  const base = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.006, 40),
    new THREE.MeshStandardMaterial({ color: 0xcfe0e3, transparent: true, opacity: 0.5 }));
  const lid = new THREE.Mesh(new THREE.CylinderGeometry(0.078, 0.078, 0.02, 40),
    new THREE.MeshStandardMaterial({ color: 0x3a7d8c, roughness: 0.5 }));
  lid.position.y = 0.25;
  const fill = new THREE.Mesh(new THREE.CylinderGeometry(0.066, 0.064, 1, 40),
    new THREE.MeshStandardMaterial({ color: 0x5b3a22, roughness: 0.95 }));
  const label = new THREE.Sprite(new THREE.SpriteMaterial({ transparent: true, depthTest: false }));
  label.scale.set(0.24, 0.12, 1);
  label.position.y = 0.34;
  g.add(glass, base, lid, fill, label);
  g.userData = { fill, label };
  // standing on the soil at the front-right of the bed, as seen from the bed view
  const vx = doorCenter().x + 0.12, vz = meta.greenhouse.width / 2 - 0.18;
  let fx = bx - vx, fz = -by - vz;
  const fl = Math.hypot(fx, fz); fx /= fl; fz /= fl;
  let ux = -fz + fx * 0.9, uz = fx + fz * 0.9;       // to the viewer's right, on the far side of the bed
  const ul = Math.hypot(ux, uz); ux /= ul; uz /= ul;
  g.position.set(bx + ux * r * 0.78, meta.basin.soil, -by + uz * r * 0.78);
  g.scale.setScalar(1.15);
  scene.add(g);
  return g;
}
function jarLabel(text, sub) {
  const c = document.createElement('canvas'); c.width = 512; c.height = 256;
  const x = c.getContext('2d');
  x.fillStyle = 'rgba(12,22,28,0.82)'; x.beginPath(); x.roundRect(8, 30, 496, 180, 28); x.fill();
  x.fillStyle = '#8cc7d1'; x.font = '700 34px Inter, Segoe UI, sans-serif'; x.textAlign = 'center';
  x.fillText('SEED YIELD', 256, 82);
  x.fillStyle = '#ffffff'; x.font = '800 72px Inter, Segoe UI, sans-serif'; x.fillText(text, 256, 156);
  x.fillStyle = '#b8c4cc'; x.font = '500 28px Inter, Segoe UI, sans-serif'; x.fillText(sub, 256, 196);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  return t;
}
function showYield() {
  const y = model && model.yield;
  const panel = $('hud-yield');
  if (!y) { panel.classList.add('hidden'); if (jar) jar.visible = false; return; }
  panel.classList.remove('hidden');
  $('y-tag').textContent = model.when || 'TODAY';
  $('y-title').textContent = y.title || 'Seed yield';
  $('y-big').textContent = `${Math.round(y.grams)} g`;
  $('y-sub').textContent = y.sub || '';
  $('y-why').textContent = y.explain || '';
  // bars with a range whisker each
  const bars = y.bars || [];
  const top = Math.max(1, ...bars.map((b) => Math.max(b.high ?? b.value, b.value))) * 1.1;
  const W = 340, row = 32;
  const css = getComputedStyle(document.body);
  const ink = css.getPropertyValue('--text').trim() || '#ffffff';
  const dim = css.getPropertyValue('--dim').trim() || '#c9d3da';
  const accent = css.getPropertyValue('--cyan').trim() || '#6fd3c1';
  const grey = css.getPropertyValue('--grey').trim() || '#7d8b96';
  let svg = `<svg width="${W}" height="${bars.length * row + 6}" viewBox="0 0 ${W} ${bars.length * row + 6}">`;
  bars.forEach((b, i) => {
    const yy = i * row + 4, x0 = 120, span = W - x0 - 50;
    const w = Math.max(2, span * b.value / top);
    const col = b.highlight ? accent : grey;
    svg += `<text x="0" y="${yy + 14}" fill="${dim}" font-size="13" font-weight="600">${b.label}</text>`;
    svg += `<rect x="${x0}" y="${yy + 3}" width="${w}" height="14" rx="5" fill="${col}" opacity="${b.highlight ? 0.95 : 0.7}"/>`;
    if (b.low != null && b.high != null) {
      const a = x0 + span * b.low / top, z = x0 + span * b.high / top;
      svg += `<line x1="${a}" x2="${z}" y1="${yy + 10}" y2="${yy + 10}" stroke="${ink}" stroke-width="1.4"/>`;
      svg += `<line x1="${a}" x2="${a}" y1="${yy + 5}" y2="${yy + 15}" stroke="${ink}" stroke-width="1.4"/>`;
      svg += `<line x1="${z}" x2="${z}" y1="${yy + 5}" y2="${yy + 15}" stroke="${ink}" stroke-width="1.4"/>`;
    }
    svg += `<text x="${W - 2}" y="${yy + 14}" fill="${ink}" font-size="13" font-weight="700" text-anchor="end">${Math.round(b.value)} g</text>`;
  });
  $('y-bars').innerHTML = svg + '</svg>';
  // the jar fills to the prediction against the largest bar
  if (!jar) jar = makeJar();
  jar.visible = true;
  const share = clamp(y.grams / top, 0.02, 1);
  const { fill, label } = jar.userData;
  fill.scale.y = 0.22 * share; fill.position.y = 0.004 + 0.11 * share;
  if (label.material.map) label.material.map.dispose();
  label.material.map = jarLabel(`${Math.round(y.grams)} g`, y.jar || '');
  label.material.needsUpdate = true;
}
let modelText = '';
async function pollModelGrowth() {
  let next;
  try { next = await getJSON('/api/growth'); } catch (e) { return; }
  const text = JSON.stringify(next);
  if (text === modelText) return;          // nothing new: leave the bed exactly as it is
  modelText = text; model = next;
  applyModelGrowth();
}
function bedView() {             // inside, by the door, looking down at the plant bed in the basin
  const [bx, by] = meta.basin.center, hw = meta.greenhouse.width / 2, d = doorCenter();
  doorTarget = 1; doorOpen = 1;
  player.x = d.x + 0.12; player.z = hw - 0.18;
  player.yaw = Math.atan2(-(bx - player.x), -(-by - player.z));
  player.pitch = -0.78;
}
function setTheme(name) {
  document.body.classList.toggle('glass-dark', name === 'dark');
  document.body.classList.toggle('glass-light', name !== 'dark');
  if (model) showYield();
}
window.twinTheme = setTheme;

function startEmbed() {
  document.body.classList.add('embed');
  setTheme(PARAMS.get('theme') || 'light');
  $('overlay').classList.add('hidden');
  bedView();
  growth.auto = false;
  pollModelGrowth();
  setInterval(pollModelGrowth, 4000);
}
window.twinSetGrowth = (m) => { const t = JSON.stringify(m); if (t === modelText) return; modelText = t; model = m; applyModelGrowth(); };
window.twinView = (where) => { if (where === 'bed') bedView(); else resetPlayer(where !== 'outside'); };

