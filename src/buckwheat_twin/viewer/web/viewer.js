// The 3D view of the plant bed. The desktop application drives it by calling
// the functions on window.twin, and listens for lines logged as "TWIN:{json}".

import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const report = (payload) => console.log('TWIN:' + JSON.stringify(payload));
const HOME_POSITION = new THREE.Vector3(1.15, 0.80, 1.25);
const HOME_TARGET = new THREE.Vector3(0, 0.10, 0);
const KEEP_STATES = 6;            // growth states kept in memory for quick scrubbing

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
document.body.appendChild(renderer.domElement);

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
  requestAnimationFrame(() => { needsRender = false; renderer.render(scene, camera); });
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

function resetView() {
  camera.position.copy(HOME_POSITION);
  controls.target.copy(HOME_TARGET);
  controls.update();
  render();
}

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

window.twin = { show, resetView };
window.addEventListener('error', (event) => report({ type: 'error', message: event.message }));

resize();
resetView();
const gl = renderer.getContext();
const gpuInfo = gl.getExtension('WEBGL_debug_renderer_info');
report({ type: 'ready', renderer: gl.getParameter(gl.VERSION),
         gpu: gpuInfo ? gl.getParameter(gpuInfo.UNMASKED_RENDERER_WEBGL) : '' });
