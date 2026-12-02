// The 3D view of the plant bed. The desktop application drives it by calling
// the functions on window.twin, and listens for lines logged as "TWIN:{json}".

import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const report = (payload) => console.log('TWIN:' + JSON.stringify(payload));
const HOME_POSITION = new THREE.Vector3(1.15, 0.80, 1.25);
const HOME_TARGET = new THREE.Vector3(0, 0.10, 0);
const KEEP_STATES = 6;            // growth states kept in memory for quick scrubbing
const VIEWS = {                   // camera position and target for each named view
  home:  [HOME_POSITION, HOME_TARGET],
  front: [new THREE.Vector3(0, 0.42, 1.75), new THREE.Vector3(0, 0.14, 0)],
  side:  [new THREE.Vector3(1.75, 0.38, 0), new THREE.Vector3(0, 0.14, 0)],
  top:   [new THREE.Vector3(0, 2.05, 0.02), new THREE.Vector3(0, 0, 0)],
};
let smooth = true;                // eased camera moves; off when the application asks

function showMessage(text) {
  const box = document.getElementById('message');
  box.textContent = text;
  box.style.display = text ? 'flex' : 'none';
}

let renderer;
try {
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
} catch (error) {
  showMessage('This computer could not start 3D graphics, so the bed cannot be drawn.');
  report({ type: 'error', message: 'WebGL could not start: ' + error.message });
  throw error;
}
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.setClearColor(0x000000, 0);
renderer.domElement.id = 'scene';
document.body.insertBefore(renderer.domElement, document.body.firstChild);

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(36, 1, 0.01, 30);
scene.add(new THREE.HemisphereLight(0xffffff, 0x9a8f7c, 1.7));
const sun = new THREE.DirectionalLight(0xfff4e0, 2.3);
sun.position.set(1.6, 3.0, 1.2);
scene.add(sun);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = false;                 // draw only when something changes
controls.minDistance = 0.15;
controls.maxDistance = 5;
controls.maxPolarAngle = Math.PI / 2 - 0.03;    // never look from below the soil
controls.addEventListener('change', render);

let needsRender = false;
function render() {
  if (needsRender) return;
  needsRender = true;
  requestAnimationFrame(() => { needsRender = false; renderer.render(scene, camera); drawGizmo(); });
}

// The small X/Y/Z axes in the corner, turned with the camera.
const gizmo = document.getElementById('gizmo');
const AXES = [['X', new THREE.Vector3(1, 0, 0), '#ef4444'], ['Y', new THREE.Vector3(0, 1, 0), '#22c55e'],
              ['Z', new THREE.Vector3(0, 0, 1), '#3b82f6']];
function drawGizmo() {
  const g = gizmo.getContext('2d'), size = gizmo.width, c = size / 2 - 6, len = size * 0.3;
  g.clearRect(0, 0, size, size);
  g.lineWidth = 3; g.lineCap = 'round';
  g.font = `600 ${Math.round(size * 0.12)}px Inter, sans-serif`;
  g.textAlign = 'center'; g.textBaseline = 'middle';
  const turned = AXES.map(([name, axis, colour]) => {
    const v = axis.clone().applyQuaternion(camera.quaternion.clone().invert());
    return [name, v, colour];
  }).sort((a, b) => a[1].z - b[1].z);
  for (const [name, v, colour] of turned) {
    const x = c + v.x * len, y = c + 18 - v.y * len;
    g.strokeStyle = colour; g.fillStyle = colour;
    g.beginPath(); g.moveTo(c, c + 18); g.lineTo(x, y); g.stroke();
    g.fillText(name, c + v.x * (len + 12), c + 18 - v.y * (len + 12));
  }
}

function resize() {
  const width = window.innerWidth, height = window.innerHeight;
  if (!width || !height) return;
  renderer.setSize(width, height, false);
  camera.aspect = width / height;
  camera.updateProjectionMatrix();
  render();
}
window.addEventListener('resize', resize);

function resetView() { setView('home'); }

// Move the camera to a named view, easing over half a second.
let flight = 0;
function setView(name) {
  const [position, target] = VIEWS[name] || VIEWS.home;
  const mine = ++flight;
  if (!smooth) {
    camera.position.copy(position);
    controls.target.copy(target);
    controls.update();
    render();
    return;
  }
  const fromPosition = camera.position.clone(), fromTarget = controls.target.clone();
  const started = performance.now(), duration = 520;
  const step = (now) => {
    if (mine !== flight) return;                 // a newer move took over
    const t = Math.min((now - started) / duration, 1);
    const eased = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
    camera.position.lerpVectors(fromPosition, position, eased);
    controls.target.lerpVectors(fromTarget, target, eased);
    controls.update();
    renderer.render(scene, camera);
    drawGizmo();
    if (t < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

// Turn the bed slowly; drawing continues only while this is on.
let spinning = false;
function setAutoRotate(on) {
  spinning = !!on;
  controls.autoRotate = spinning;
  controls.autoRotateSpeed = 1.2;
  if (spinning) {
    const loop = () => {
      if (!spinning) return;
      controls.update();
      renderer.render(scene, camera);
      drawGizmo();
      requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
  }
}

// Match the application's light or dark theme: colours of the background and the
// overlays, and whether camera moves are eased.
function setTheme(colours, motion) {
  for (const [name, value] of Object.entries(colours)) {
    document.documentElement.style.setProperty('--' + name, value);
  }
  smooth = motion !== false;
  render();
}

// Zoom by moving the camera toward or away from what it looks at.
function zoom(factor) {
  const offset = camera.position.clone().sub(controls.target);
  const length = Math.min(Math.max(offset.length() * factor, controls.minDistance), controls.maxDistance);
  camera.position.copy(controls.target.clone().add(offset.setLength(length)));
  controls.update();
  render();
}

// With panning on, dragging moves the view instead of turning it.
let panning = false;
function setPan(on) {
  panning = !!on;
  controls.mouseButtons.LEFT = panning ? THREE.MOUSE.PAN : THREE.MOUSE.ROTATE;
  document.getElementById('pan').classList.toggle('on', panning);
}
document.getElementById('zoomIn').addEventListener('click', () => zoom(0.8));
document.getElementById('zoomOut').addEventListener('click', () => zoom(1.25));
document.getElementById('pan').addEventListener('click', () => setPan(!panning));
document.getElementById('home').addEventListener('click', () => setView('home'));

const loader = new GLTFLoader();
const cache = new Map();          // url -> Promise of a loaded model
let soil = null, plants = null, soilUrl = null, request = 0;

function load(url) {
  if (!cache.has(url)) {
    const promise = new Promise((resolve, reject) => loader.load(url, (gltf) => {
      gltf.scene.traverse((node) => {
        if (node.isMesh) node.material.side = THREE.DoubleSide;   // leaves are single sheets
      });
      resolve(gltf.scene);
    }, undefined, reject));
    promise.catch(() => cache.delete(url));
    cache.set(url, promise);
  }
  return cache.get(url);
}

function release(model) {
  model.traverse((node) => { if (node.isMesh) node.geometry.dispose(); });
}

function trim(keepUrls) {
  for (const [url, promise] of cache) {
    if (cache.size <= KEEP_STATES) break;
    if (keepUrls.includes(url)) continue;
    cache.delete(url);
    promise.then((model) => { if (model !== plants && model !== soil) release(model); }, () => {});
  }
}

// Show one growth state. soilFile and stateFile are URLs; nextFile (optional)
// is fetched in the background so the following state appears at once.
async function show(soilFile, stateFile, nextFile) {
  const mine = ++request;
  const started = performance.now();
  try {
    if (soilFile !== soilUrl) {
      const model = await load(soilFile);
      if (mine !== request) return;
      if (soil) scene.remove(soil);
      soil = model; soilUrl = soilFile;
      scene.add(soil);
    }
    const model = await load(stateFile);
    if (mine !== request) return;                 // a newer request has replaced this one
    if (plants) scene.remove(plants);
    plants = model;
    scene.add(plants);
    showMessage('');
    renderer.render(scene, camera);
    report({ type: 'shown', file: stateFile, milliseconds: Math.round(performance.now() - started),
             triangles: renderer.info.render.triangles });
    trim([soilFile, stateFile, nextFile]);
    if (nextFile) load(nextFile).catch(() => {});
  } catch (error) {
    if (mine !== request) return;
    report({ type: 'error', message: 'Could not load ' + stateFile + ': ' + (error.message || error) });
    showMessage('This growth state could not be loaded.');
  }
}

window.twin = { show, resetView, setView, setAutoRotate, setTheme, zoom, setPan };
window.addEventListener('error', (event) => report({ type: 'error', message: event.message }));

resize();
camera.position.copy(HOME_POSITION);
controls.target.copy(HOME_TARGET);
controls.update();
const gl = renderer.getContext();
const gpuInfo = gl.getExtension('WEBGL_debug_renderer_info');
report({ type: 'ready', renderer: gl.getParameter(gl.VERSION),
         gpu: gpuInfo ? gl.getParameter(gpuInfo.UNMASKED_RENDERER_WEBGL) : '' });
