// Phone VR (Gear VR / cardboard-style headsets) for the Buckwheat Twin 3D.
//
// The phone shows two pictures side by side, one per eye, each pre-distorted
// (barrel) so the headset lenses straighten it again. The phone's motion
// sensors turn your view when you turn your head. Movement: look at the floor
// for a moment (gaze walk), a Bluetooth gamepad, or a Bluetooth keyboard.
// No WebXR is needed, so it also works on phones whose browser has no VR support.

import * as THREE from 'three';

// ---------------------------------------------------------------- settings (saved on the phone)
export const PVR_DEFAULTS = {
  ipd: 63,          // mm between your eyes
  lensSep: 62,      // mm between the two lens centres of the headset (Gear VR ≈ 62)
  screenW: 148,     // mm, long side of the screen (Galaxy A50 = 148, Galaxy A15 = 150, Redmi Note 14 = 154; 0 = estimate)
  fov: 90,          // vertical field of view of each eye, degrees
  k1: 0.22, k2: 0.24,   // lens distortion correction (0 = off)
  res: 'auto',      // picture: 'auto' (sharpest the phone can keep smooth) or a fixed scale 0.6 … 1.4
  gazeWalk: true,   // look down at the floor to walk there (steer with your head)
  padInvertY: false,    // Gear VR controller: swap forward / back on the touchpad
  msaa: true,       // smooth edges (4x multisampling); off on very slow phones
};
const STORE = 'twin3d.phonevr.v3';
export function loadSettings() {
  let s = {};
  try { s = JSON.parse(localStorage.getItem(STORE) || '{}') || {}; } catch (e) { s = {}; }
  return { ...PVR_DEFAULTS, ...s };
}
export function saveSettings(s) {
  try { localStorage.setItem(STORE, JSON.stringify(s)); } catch (e) { /* private mode: not saved */ }
}

// ---------------------------------------------------------------- head tracking
// device orientation (alpha, beta, gamma) -> camera quaternion
// (same maths as three.js' former DeviceOrientationControls)
const _zee = new THREE.Vector3(0, 0, 1), _e = new THREE.Euler(), _q0 = new THREE.Quaternion();
const _q1 = new THREE.Quaternion(-Math.sqrt(0.5), 0, 0, Math.sqrt(0.5));   // camera looks out of the back of the phone
function orientationQuat(q, a, b, g, orient) {
  _e.set(b, a, -g, 'YXZ');
  q.setFromEuler(_e);
  q.multiply(_q1);
  q.multiply(_q0.setFromAxisAngle(_zee, -orient));
  return q;
}

// ---------------------------------------------------------------- stereo + lens distortion
const VERT = 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }';
const FRAG = `
uniform sampler2D tEye; uniform vec2 center; uniform float aspect; uniform float k1; uniform float k2; uniform float fit;
uniform float ring; uniform float hot;
varying vec2 vUv;
void main(){
  // offset from the lens centre, in units of half the eye-view height
  vec2 d = (vUv - center) * vec2(aspect, 1.0) * 2.0;
  float r2 = dot(d, d);
  float f = (1.0 + k1 * r2 + k2 * r2 * r2) / fit;      // barrel: the lens' pincushion undoes it
  vec2 uv = 0.5 + d * f / (vec2(aspect, 1.0) * 2.0);
  vec3 col = (uv.x < 0.0 || uv.x > 1.0 || uv.y < 0.0 || uv.y > 1.0) ? vec3(0.0) : texture2D(tEye, uv).rgb;
  gl_FragColor = vec4(col, 1.0);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
  // gaze reticle (drawn after tone mapping so it stays crisp): dot + progress ring
  float rr = length(d);
  float dotA = 1.0 - smoothstep(0.006, 0.010, rr);
  float ringA = (1.0 - smoothstep(0.004, 0.008, abs(rr - 0.040)));
  float ang = atan(d.x, d.y) / 6.2831853 + 0.5;          // 0..1 clockwise from the top
  float prog = ring > 0.0 && ang <= ring ? 1.0 : 0.0;
  vec3 rc = mix(vec3(0.85, 0.95, 1.0), vec3(0.35, 0.89, 1.0), hot);
  gl_FragColor.rgb = mix(gl_FragColor.rgb, rc, dotA * 0.9);
  gl_FragColor.rgb = mix(gl_FragColor.rgb, vec3(0.35, 0.89, 1.0), ringA * prog);
  gl_FragColor.rgb = mix(gl_FragColor.rgb, vec3(1.0), ringA * (1.0 - prog) * 0.18 * hot);
}`;

export class PhoneVR {
  constructor(renderer, scene, camera) {
    this.renderer = renderer; this.scene = scene; this.camera = camera;
    this.active = false;
    this.s = loadSettings();
    this.eyes = [new THREE.PerspectiveCamera(), new THREE.PerspectiveCamera()];
    // 4x multisampling smooths the jagged edges that look like blur through the lenses
    this.rts = [0, 1].map(() => new THREE.WebGLRenderTarget(16, 16, { type: THREE.HalfFloatType, colorSpace: THREE.LinearSRGBColorSpace,
      samples: renderer.capabilities.isWebGL2 ? 4 : 0 }));
    this.autoScale = 0.8; this.fps = 0; this._ft = []; this._lastT = 0; this._nextAdjust = 0;
    this.mat = new THREE.ShaderMaterial({
      vertexShader: VERT, fragmentShader: FRAG, depthTest: false, depthWrite: false,
      uniforms: { tEye: { value: null }, center: { value: new THREE.Vector2(0.5, 0.5) }, aspect: { value: 1 },
                  k1: { value: 0 }, k2: { value: 0 }, fit: { value: 1 }, ring: { value: 0 }, hot: { value: 0 } },
    });
    this.quadScene = new THREE.Scene();
    const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), this.mat);
    quad.frustumCulled = false;
    this.quadScene.add(quad);
    this.quadCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
    // head tracking
    this.devQ = new THREE.Quaternion(); this.hasSensor = false; this.lastSensor = 0;
    this.yawOffset = 0; this.needRecenter = true;
    this._onOrient = (e) => {
      if (e.alpha == null && e.beta == null) return;
      const orient = THREE.MathUtils.degToRad((screen.orientation && screen.orientation.angle) || window.orientation || 0);
      orientationQuat(this.devQ, THREE.MathUtils.degToRad(e.alpha || 0), THREE.MathUtils.degToRad(e.beta || 0),
        THREE.MathUtils.degToRad(e.gamma || 0), orient);
      this.hasSensor = true; this.lastSensor = performance.now();
    };
    this.gaze = { progress: 0, hot: false };
    this.pad = { f: 0, s: 0, turn: 0, pressed: new Set(), prev: [] };
    this._wake = null;
  }

  // physical screen width in mm (landscape): from the CSS pixel size (CSS px ≈ 1/160 inch on Android)
  screenWidthMM() {
    if (this.s.screenW > 0) return this.s.screenW;
    const w = Math.max(window.screen.width, window.screen.height);
    return w / 160 * 25.4 * 1.0;
  }

  async enter() {
    const el = document.documentElement;
    try { if (!document.fullscreenElement && el.requestFullscreen) await el.requestFullscreen({ navigationUI: 'hide' }); } catch (e) { /* not allowed */ }
    try { await screen.orientation.lock('landscape'); } catch (e) { /* desktop or not supported */ }
    try { this._wake = await navigator.wakeLock?.request('screen'); } catch (e) { this._wake = null; }
    try {   // iPhone asks for permission; Android does not
      if (typeof DeviceOrientationEvent !== 'undefined' && typeof DeviceOrientationEvent.requestPermission === 'function')
        await DeviceOrientationEvent.requestPermission();
    } catch (e) { /* refused */ }
    window.addEventListener('deviceorientation', this._onOrient);
    this.active = true; this.needRecenter = true;
    document.body.classList.add('phonevr');
  }
  exit() {
    window.removeEventListener('deviceorientation', this._onOrient);
    this.active = false;
    document.body.classList.remove('phonevr');
    try { this._wake?.release(); } catch (e) { /* ignore */ }
    this._wake = null;
    try { screen.orientation.unlock(); } catch (e) { /* ignore */ }
    if (document.fullscreenElement) document.exitFullscreen?.().catch(() => {});
  }
  sensorOK() { return this.hasSensor && performance.now() - this.lastSensor < 1500; }
  recenter() { this.needRecenter = true; }

  // final head orientation. Turning with the gamepad changes yawOffset.
  // Returns false when the phone has no motion sensor (desktop test: mouse look stays).
  applyHead(camera, playerYaw) {
    if (!this.sensorOK()) return false;
    if (this.needRecenter) {
      const e = new THREE.Euler().setFromQuaternion(this.devQ, 'YXZ');
      this.yawOffset = playerYaw - e.y; this.needRecenter = false;
    }
    camera.quaternion.setFromAxisAngle(new THREE.Vector3(0, 1, 0), this.yawOffset).multiply(this.devQ);
    return true;
  }

  // Bluetooth gamepad (standard mapping). Returns buttons pressed this frame.
  pollPad() {
    const pads = navigator.getGamepads ? [...navigator.getGamepads()].filter(Boolean) : [];
    const p = pads[0];
    this.pad.pressed.clear();
    if (!p) { this.pad.f = this.pad.s = this.pad.turn = 0; return this.pad; }
    const dz = (v) => (Math.abs(v) < 0.18 ? 0 : v);
    this.pad.s = dz(p.axes[0] || 0); this.pad.f = -dz(p.axes[1] || 0); this.pad.turn = dz(p.axes[2] || 0);
    p.buttons.forEach((b, i) => { if (b.pressed && !this.pad.prev[i]) this.pad.pressed.add(i); this.pad.prev[i] = b.pressed; });
    return this.pad;
  }

  // current picture scale: fixed, or 'auto' = adjusted every 1.5 s to stay smooth (about 50+ frames/s)
  scale() { return this.s.res === 'auto' ? this.autoScale : Number(this.s.res) || 1; }
  _measure() {
    const now = performance.now();
    if (this._lastT) { this._ft.push(now - this._lastT); if (this._ft.length > 90) this._ft.shift(); }
    this._lastT = now;
    if (now < this._nextAdjust || this._ft.length < 30) return;
    this._nextAdjust = now + 1500;
    const sorted = [...this._ft].sort((a, b) => a - b), med = sorted[sorted.length >> 1];
    this.fps = Math.round(1000 / med);
    if (this.s.res !== 'auto') return;
    if (this.fps < 45) this.autoScale = Math.max(0.45, this.autoScale * 0.88);
    else if (this.fps > 56) this.autoScale = Math.min(1.4, this.autoScale * 1.08);
  }

  render() {
    const r = this.renderer, s = this.s;
    this._measure();
    const size = r.getDrawingBufferSize(new THREE.Vector2());
    const W = size.x, H = size.y, ew = Math.floor(W / 2);
    // the lens correction magnifies the centre by 'fit', so render that much larger to keep the centre sharp
    const k = this.scale() * Math.sqrt(1 + s.k1 + s.k2);
    const rw = Math.max(64, Math.round(ew * k)), rh = Math.max(64, Math.round(H * k));
    const aspect = ew / H;
    // eye cameras: same orientation as the head, shifted half the eye distance left / right
    this.camera.updateMatrixWorld();
    const ipd = s.ipd / 1000;
    for (let i = 0; i < 2; i++) {
      const eye = this.eyes[i];
      eye.fov = s.fov; eye.aspect = aspect; eye.near = this.camera.near; eye.far = this.camera.far;
      eye.updateProjectionMatrix();
      eye.matrixWorld.copy(this.camera.matrixWorld).multiply(new THREE.Matrix4().makeTranslation((i ? 1 : -1) * ipd / 2, 0, 0));
      eye.matrixWorldInverse.copy(eye.matrixWorld).invert();
      eye.matrixAutoUpdate = false; eye.matrixWorldAutoUpdate = false;
      eye.layers.mask = this.camera.layers.mask;
      const rt = this.rts[i];
      const samples = s.msaa && r.capabilities.isWebGL2 ? 4 : 0;
      if (rt.samples !== samples) { rt.dispose(); rt.samples = samples; }
      if (rt.width !== rw || rt.height !== rh) rt.setSize(rw, rh);
      r.setRenderTarget(rt);
      r.clear();
      r.render(this.scene, eye);
    }
    r.setRenderTarget(null);
    // lens centres: the lenses sit lensSep apart; each half of the screen is screenW/2 wide
    const sw = this.screenWidthMM();
    const half = sw / 2;
    const off = THREE.MathUtils.clamp((half / 2 - s.lensSep / 2) / half, -0.2, 0.25);   // fraction of a half-screen, towards the middle
    const u = this.mat.uniforms;
    u.aspect.value = aspect; u.k1.value = s.k1; u.k2.value = s.k2;
    u.fit.value = 1 + s.k1 + s.k2;                         // top/bottom edge of the view = edge of the picture
    u.ring.value = this.gaze.progress; u.hot.value = this.gaze.hot ? 1 : 0;
    const autoClear = r.autoClear; r.autoClear = false;
    r.setScissorTest(true);
    for (let i = 0; i < 2; i++) {
      const x = i ? ew : 0;
      r.setViewport(x / r.getPixelRatio(), 0, ew / r.getPixelRatio(), H / r.getPixelRatio());
      r.setScissor(x / r.getPixelRatio(), 0, ew / r.getPixelRatio(), H / r.getPixelRatio());
      r.setClearColor(0x000000, 1); r.clear();
      u.tEye.value = this.rts[i].texture;
      u.center.value.set(i ? 0.5 - off : 0.5 + off, 0.5);
      r.render(this.quadScene, this.quadCam);
    }
    r.setScissorTest(false);
    r.setViewport(0, 0, W / r.getPixelRatio(), H / r.getPixelRatio());
    r.autoClear = autoClear;
  }
}

// ---------------------------------------------------------------- 3D text panels (VR has no web page overlays)
// A flat panel with a canvas texture; redraw it with draw(fn).
export class Panel {
  constructor(wM, hM, px = 512) {
    this.canvas = document.createElement('canvas');
    this.canvas.width = px; this.canvas.height = Math.round(px * hM / wM);
    this.ctx = this.canvas.getContext('2d');
    this.tex = new THREE.CanvasTexture(this.canvas);
    this.tex.colorSpace = THREE.SRGBColorSpace;
    this.tex.anisotropy = 4;
    this.mesh = new THREE.Mesh(new THREE.PlaneGeometry(wM, hM),
      new THREE.MeshBasicMaterial({ map: this.tex, transparent: true, depthTest: false, depthWrite: false, toneMapped: false }));
    this.mesh.renderOrder = 30;
    this.mesh.frustumCulled = false;
  }
  draw(fn) { fn(this.ctx, this.canvas.width, this.canvas.height); this.tex.needsUpdate = true; }
}

export const COLORS = { live: '#3ee08f', delayed: '#ffb547', alert: '#ff5a6a', nodata: '#8fa6c2', cyan: '#59e3ff', text: '#e8f6ff', dim: '#8fa6c2' };
export function roundRect(g, x, y, w, h, r) {
  g.beginPath(); g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r);
  g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath();
}
// one sensor card: { key, title, cls, status, rows: [{ v, u, l }], foot }
export function paintCard(g, W, H, m) {
  g.clearRect(0, 0, W, H);
  const col = COLORS[m.cls] || COLORS.cyan;
  roundRect(g, 6, 6, W - 12, H - 12, 18);
  g.fillStyle = 'rgba(6,20,38,0.86)'; g.fill();
  g.lineWidth = 5; g.strokeStyle = col; g.stroke();
  g.fillStyle = COLORS.cyan; g.font = '800 30px Inter, Segoe UI, sans-serif'; g.textBaseline = 'top';
  g.fillText(m.title.toUpperCase(), 26, 22);
  g.font = '800 24px Inter, Segoe UI, sans-serif';
  const sw = g.measureText(m.status).width + 22;
  roundRect(g, W - sw - 24, 20, sw, 34, 10); g.fillStyle = col; g.fill();
  g.fillStyle = '#04121f'; g.fillText(m.status, W - sw - 13, 25);
  const n = m.rows.length, top = 70, rowH = (H - top - (m.foot ? 44 : 14)) / Math.max(1, n);
  m.rows.forEach((r, i) => {
    const y = top + i * rowH;
    const big = Math.min(64, rowH * 0.62);
    g.font = `700 ${big}px Consolas, ui-monospace, monospace`; g.fillStyle = m.cls === 'nodata' ? COLORS.nodata : '#dffbff';
    g.fillText(r.v, 26, y);
    const vw = g.measureText(r.v).width;
    g.font = '600 26px Inter, Segoe UI, sans-serif'; g.fillStyle = COLORS.dim;
    g.fillText(r.u || '', 36 + vw, y + big - 30);
    if (r.l) { g.font = '500 24px Inter, Segoe UI, sans-serif'; g.fillText(r.l, W - 26 - g.measureText(r.l).width, y + big - 28); }
  });
  if (m.foot) { g.font = '500 24px Inter, Segoe UI, sans-serif'; g.fillStyle = COLORS.dim; g.fillText(m.foot, 26, H - 44); }
}


// ---------------------------------------------------------------- Samsung Gear VR controller (Web Bluetooth)
// Protocol as reverse-engineered by jsyang/gearvr-controller-webbluetooth (MIT):
// custom service 4f63756c-…, notify …d281 (60-byte packets), write …d282 (commands).
const GVR_SERVICE = '4f63756c-7573-2054-6872-65656d6f7465';
const GVR_NOTIFY = 'c8c51726-81bc-483b-a052-f7a14ea3d281';
const GVR_WRITE = 'c8c51726-81bc-483b-a052-f7a14ea3d282';
const CMD = { sensor: [1, 0], keepAlive: [4, 0], vrMode: [8, 0], off: [0, 0] };

export class GearVRController {
  constructor() {
    this.connected = false; this.name = '';
    this.touch = false; this.x = 0; this.y = 0;          // touchpad -1 … 1 (y: -1 = top)
    this.buttons = { trigger: false, home: false, back: false, touch: false, volUp: false, volDown: false };
    this.onchange = null;          // called with a short status text
    this._dev = null; this._write = null; this._timer = null; this._busy = Promise.resolve(); this._last = 0;
  }
  static supported() { return !!(navigator.bluetooth && navigator.bluetooth.requestDevice); }
  _status(t) { this.status = t; if (this.onchange) this.onchange(t); }
  _cmd(bytes) {      // writes go one after another (the controller drops overlapping writes)
    this._busy = this._busy.then(() => this._write && this._write.writeValue(new Uint8Array(bytes))).catch(() => {});
    return this._busy;
  }
  async connect() {
    if (!GearVRController.supported()) throw new Error('This browser has no Web Bluetooth (use Chrome on Android, on an https page).');
    this._status('Choose “Gear VR Controller” in the list…');
    let dev;
    try {
      dev = await navigator.bluetooth.requestDevice({ filters: [{ namePrefix: 'Gear VR' }], optionalServices: [GVR_SERVICE] });
    } catch (e) {
      if (e && e.name === 'NotFoundError') {
        dev = await navigator.bluetooth.requestDevice({ acceptAllDevices: true, optionalServices: [GVR_SERVICE] });
      } else throw e;
    }
    this._dev = dev; this.name = dev.name || 'Gear VR Controller';
    dev.addEventListener('gattserverdisconnected', () => {
      this.connected = false; clearInterval(this._timer); this._status('Controller disconnected');
    });
    this._status('Connecting…');
    const gatt = await dev.gatt.connect();
    const svc = await gatt.getPrimaryService(GVR_SERVICE);
    this._write = await svc.getCharacteristic(GVR_WRITE);
    const notify = await svc.getCharacteristic(GVR_NOTIFY);
    await notify.startNotifications();
    notify.addEventListener('characteristicvaluechanged', (e) => this._packet(e.target.value));
    await this._cmd(CMD.sensor); await this._cmd(CMD.sensor);
    await this._cmd(CMD.vrMode); await this._cmd(CMD.vrMode);
    clearInterval(this._timer);
    this._timer = setInterval(() => { this._cmd(CMD.keepAlive); if (performance.now() - this._last > 2000) this._cmd(CMD.sensor); }, 10000);
    this.connected = true;
    this._status(`Connected: ${this.name}`);
  }
  disconnect() {
    clearInterval(this._timer);
    try { this._dev && this._dev.gatt.connected && this._dev.gatt.disconnect(); } catch (e) { /* ignore */ }
    this.connected = false;
  }
  _packet(view) {
    if (view.byteLength < 60) {           // short packets: ask for the full sensor stream again
      if (performance.now() - (this._reask || 0) > 1000) { this._reask = performance.now(); this._cmd(CMD.sensor); }
      return;
    }
    this._last = performance.now();
    const b = new Uint8Array(view.buffer, view.byteOffset, view.byteLength);
    const ax = (((b[54] & 0xF) << 6) + ((b[55] & 0xFC) >> 2)) & 0x3FF;      // 0 … 315
    const ay = (((b[55] & 0x3) << 8) + b[56]) & 0x3FF;
    this.touch = ax !== 0 || ay !== 0;                                        // (0, 0) = no thumb on the pad
    this.x = this.touch ? Math.max(-1, Math.min(1, (ax - 157.5) / 157.5)) : 0;
    this.y = this.touch ? Math.max(-1, Math.min(1, (ay - 157.5) / 157.5)) : 0;
    const k = b[58];
    this.buttons = { trigger: !!(k & 1), home: !!(k & 2), back: !!(k & 4), touch: !!(k & 8), volUp: !!(k & 16), volDown: !!(k & 32) };
  }
}
