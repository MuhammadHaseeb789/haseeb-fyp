# Buckwheat Twin 3D — walk-in greenhouse (three.js)

A first-person, walk-in copy of the real greenhouse that runs in the browser,
with the growing buckwheat bed and the live sensor values floating next to
each sensor (the style of the VR–DT–IoT greenhouse in Slimani et al., 2026).

## Start it

1. Make sure Tailscale is connected (the same as for the desktop app's Live page).
2. Double-click **`START_3D_TWIN.bat`** in this folder.
   It starts a small local server and opens <http://127.0.0.1:8765> in your browser.
   Keep the black window open while you use the page; close it to stop.
3. Click **Click to walk in**, then click the 3D view once so the mouse turns you around.

Slow laptop? Open <http://127.0.0.1:8765/?quality=low> (no shadows, no blur),
or press **P** to switch shadows off and on.

### Live values without signing in again

The server uses the **desktop application's own code and settings**:

| What | Where it comes from (same as the desktop app) |
|---|---|
| Pi dashboard address | `config.toml` → `[live] url`, otherwise the built-in default |
| Sign-in | `GREENHOUSE_USERNAME` / `GREENHOUSE_PASSWORD` from the environment or the project's `.env` file (`buckwheat_twin.live.credentials`) |
| Reading | `buckwheat_twin.live.GreenhouseClient` (`POST /login`, then `GET /api/sensors`) |
| How often | `config.toml` → `[live] interval_seconds` |
| Alert ranges | `config.toml` → `[thresholds]` (add `ph = [5.5, 7.0]`, `ec = ["", 2000]` … as you need) |
| Sowing date (for key **L**) | read-only from `app_data/twin.sqlite3`, set on the desktop Live Monitoring page |

So if the desktop app connects by itself, the 3D page does too. The password stays
inside the local Python process: it is never sent to the browser, saved, or printed.
If no sign-in is stored in `.env`, the page shows a sign-in box once; what you type is
kept in memory only until you close the server (the same rule as the desktop app).

pH and EC: the page looks for the keys `ph`/`pH`/`soilPH`… and `ec`/`EC`/`soilEC`/`conductivity`…
in the Pi's answer. If your Pi uses other names, add them to the `aliases` lists in
`js/sensors.js`. EC is labelled µS/cm (what most 7-in-1 probes report) — check it
against your Pi code.

## Keys

### Moving
| Key | What it does |
|---|---|
| W A S D / arrow keys | walk — walls, the closed door, the table, stool, battery and basin block you, and you always stay on the floor (no more flying onto the roof) |
| Mouse | look around (click the view first; **Esc** frees the pointer) |
| Shift | run |
| C | crouch to plant height / stand up |
| E | open / close the door (stand within ~1.5 m of it) |
| I / O | jump inside / outside the greenhouse |

### Plant growth
| Key | What it does |
|---|---|
| G | play one full growth cycle, day 0 → 50 (press again to pause / resume) |
| *walk up to the basin* | the cycle starts by itself when you reach the basin; **T** turns this on/off |
| R | reset to day 0 |
| [ and ] | one baked growth state back / forward (16 states) |
| - and = | slower / faster cycle (default 14 s) |
| L | today's stage: days since the sowing date saved in the desktop app |
| K | switch scenario: OPTIMAL ↔ COMBINED_STRESS |

The growth panel (top right) shows the day, stage, health and environment of the state on screen.

### Day and night
The sun follows the real path for Lahore on today's date (sunrise/sunset times shown in the
clock panel at the top). The LED grow light under the ridge switches **on by itself at sunset and
off at sunrise**, every day, in a continuous cycle.

| Key | What it does |
|---|---|
| , and . | slower / faster day: real time → 1 day = 24 min → 4 min → 1 min → 20 s |
| Y | pause / resume the clock |
| U | jump to the next sunrise, noon, sunset or night |
| X | back to the real time of day |
| J | grow light: AUTO (on at sunset, off at sunrise) → always ON → always OFF |

For a demo: press **.** three times (1 day = 1 min) and watch the sun set, the stars come out
and the grow light switch on, then the sunrise switch it off again.

### Exhaust fans and grow light from the Pi
If `/api/sensors` contains the fan / light state, the twin copies it: the fans spin when the real
fans run and the grow light turns on when the real light is on (key **8** shows their cards,
the clock panel shows "live from Pi"). Accepted names: `fanStatus` (also `fan`, `fan1Status`/`fan2Status`
for separate fans) and `lightStatus` (also `light`, `growLight`, `lamp`); values true/false, 1/0 or "ON"/"OFF".
If the Pi does not send them, the fans stay still and the light follows the sun (see above).
**M** fans: follow the Pi → always ON → always OFF. **J** light: AUTO → ON → OFF.

### Sensor values
| Key | What it does |
|---|---|
| V | all floating value cards on / off |
| 1 | air temperature + humidity (SHT45) |
| 2 | CO₂ (MH-Z19C) |
| 3 | light / PAR (SEM228P) |
| 4 | soil temperature 1 + 2 (DS18B20) |
| 5 | soil moisture 1 + 2 (SEN0308, raw counts — lower is wetter) |
| 6 | N, P, K (7-in-1 probe) |
| 7 | pH + EC (7-in-1 probe) |
| 8 | exhaust fans + grow light cards (ON / OFF from the Pi) |
| B | sensor board: every value as hexagon tiles above the basin |
| F or left-click | inspect the sensor under the crosshair: device, values, last-60-minute chart |
| N | node panel: Pi address, status, last reading, sign in / sign out / refresh |
| M | fans: follow the Pi (LIVE) → always ON → always OFF |
| P | shadows on / off |
| H | help with all keys |

Card colours: **LIVE** (green) fresh · **DELAYED** (amber) older than three readings ·
**ALERT** (red) outside your `config.toml` threshold or outside what the instrument can
measure · **NO DATA** (grey) the Pi did not send it, or the server is not running.

The 60-minute chart uses the readings this server has collected since it started
(it keeps the last hour in memory), so it fills up while the server runs.

## What is in the scene

* 6 ft × 6 ft greenhouse, 7 ft ridge, door with hasp and padlock, two exhaust fans.
* Back wall: PWM charge controller, battery with clamps, trunking, socket box.
* Two-tier table: Raspberry Pi (red/white case), PAR sensor, CO₂ sensor, relay module,
  ESP32 control stack, Pi camera; stool with router and extension board.
* Basin sensors modelled from the product photos and placed as in the rig:
  SHT45 board on a rim rod; two DS18B20 probes, two SEN0308 moisture probes and the
  7-in-1 NPK/pH/EC probe pushed into the soil, cables bundled up the table leg.
* 6 ft × 2 ft blue solar panel on its red stand, with its cable to the greenhouse.
* Square LED grow light (4 × 4 lens LEDs) hanging under the ridge above the basin.

## Phone VR (Samsung Gear VR or any phone headset)

The twin can show a side-by-side picture for a phone in a VR headset. The phone's
motion sensor turns your view when you turn your head, the picture is pre-bent for
the lenses, and the floating cards, the time / grow-light / fans / growth panel and
the sensor details are drawn inside the 3D scene. It does not need WebXR, so it works
with the Gear VR shell and phones it was never made for (presets: Samsung Galaxy A50, Galaxy A15, Redmi Note 14).

### 1. Get the page onto the phone (pick one)

Phone browsers only allow the motion sensor on secure pages (https, or `localhost`).

**A. Tailscale (recommended, you already use it for the Pi)**
1. On the laptop start the twin as usual (`START_3D_TWIN.bat`).
2. In a Command Prompt on the laptop run once: `tailscale serve --bg 8765`
   It prints an address like `https://your-laptop.tail1234.ts.net/`.
   (If it asks you to enable HTTPS certificates, open the link it shows and click Enable.)
3. On the phone install **Tailscale** from the Play Store and sign in with the same account.
4. In Chrome on the phone open `https://your-laptop.tail1234.ts.net/?vr=phone`.
   To stop sharing later: `tailscale serve reset`.

**B. Same Wi-Fi, no Tailscale**
1. Double-click **`START_PHONE_VR.bat`** (allow Python through the Windows firewall on
   *Private* networks when Windows asks). It prints an address like `http://192.168.1.23:8765/?vr=phone`.
2. In Chrome on the phone open `chrome://flags`, search **Insecure origins treated as secure**,
   set it to *Enabled*, type `http://192.168.1.23:8765` (your address, without `?vr=phone`) and press **Relaunch**.
3. Open the printed address in Chrome.

In both cases the live values come from the laptop. Sign-in, sign-out and refresh only work on the
laptop itself (from Wi-Fi devices they are refused), so a password never travels over the network.

### 2. Settings (first time)
The setup screen opens by itself (`?vr=phone`), or press **Phone VR (Gear VR)** on the start screen.
* **Phone**: pick *Samsung Galaxy A50* (screen width **148 mm**), *Galaxy A15* (**150 mm**), *Redmi Note 14* (**154 mm**)
  or *Redmi A1+ / A1* (**151 mm**, starts with *Smooth edges* off because it is a slow phone);
  on the https (Tailscale) address the phone is usually recognised by itself. The screen width sets where
  the lens centres are; for another phone type the long side of its screen in mm.
* **Eye distance** 60–66 mm for most adults, **Lens distance** 62 mm for Gear VR.
* **Lens correction** *Gear VR (normal)*; **Picture** *Auto* (the sharpest the phone can keep smooth).
* Settings are saved on the phone.

**Samsung Galaxy A50 notes**: use **Chrome** (not Samsung Internet) so the Gear VR controller can connect.
If a Samsung "Gear VR" or Oculus screen pops up when you plug the A50 into the headset, press Back to close
it and return to Chrome before putting the headset on. Turn off *Settings → Display → Blue light filter*
and set the brightness by hand (auto-brightness dims the screen inside the headset).

**Redmi A1+ notes**: it is 165 mm long, a little longer than the phones the Gear VR holder was made for
(up to about 162 mm), so check that the clamp closes and the screen is centred on the lenses. Its 720p screen and
entry-level graphics give a softer, slower picture than the other phones; *Picture: Auto* will settle around
50–60 %. Close other apps and keep the phone cool.

**Blurry or double picture?** Inside the headset **look up**: a settings panel appears. Keep the dot on
− / + to change screen width, lens distance, lens correction and picture quality, and you see the result at once
(re-centre is there too). In order: (1) turn the headset's focus wheel until the text on the panels is sharp,
(2) if you see two of everything, change *lens distance* 1 mm at a time, (3) if straight lines bend near the
edges, change *correction*. The panel at your feet shows the frame rate and picture %.

### 3. Using it
* Press **Start Phone VR**, put the phone in the headset, turn your head to look around.
* The **dot** in the middle is your pointer. Keep it on something for about one second (the ring fills):

| Look at | What happens |
|---|---|
| the floor (look down) | you start walking after a moment and keep walking where you look; look up to stop |
| a sensor | details + last-60-minute chart in front of you (look away to close) |
| the plants in the basin | grow one cycle / pause |
| the door (when near it) | open / close |

* Look down a little to read the panel: time of day, grow light, fans, growth day and stage, Pi connection.
* Leave: take the phone out and hold a finger on the screen for one second, or swipe back.

**Gear VR controller (the remote in the Gear VR box)**: it talks to the phone over Bluetooth through Chrome
(Web Bluetooth), so the page must be opened through the **Tailscale https address**.
1. Hold the controller's **Home** button until its light flashes red / green / blue (pairing mode).
2. On the Phone VR setup screen press **Connect controller** and choose *Gear VR Controller*.
   (Do not pair it in Android's Bluetooth settings first; if you did, "forget" it there.)
3. Start Phone VR.

| Controller | What it does |
|---|---|
| thumb on the touchpad | walk: top = forward, bottom = back, sides = sideways (tick *Swap forward / back* if reversed) |
| thumb on the far left / right edge | turn 30° |
| trigger, or press the touchpad | act on the dot (inspect, door, grow, menu buttons) |
| Home | re-centre the view |
| Back (short) / hold 1 s | value cards on/off / leave Phone VR |
| Volume + / − | day passes faster / slower |

**Bluetooth gamepad (optional)**: left stick walk · right stick turn (30° steps) · A act on the dot ·
B value cards · X sensor board · Y next sunrise/noon/sunset/night · LB / RB growth state ·
LT crouch · RT grow / pause · D-pad up/down day speed · D-pad left grow light mode · D-pad right fans mode ·
Start re-centre the view · Back switch scenario.
A Bluetooth keyboard works with the normal keys, plus **0** re-centre, **Enter** act on the dot, **Esc** leave.

Phones are slower than laptops: shadows are off on phones automatically. If it still stutters,
choose *Picture: Fast*.

## Rebuilding the 3D files (only after changing the Blender script)

```
cd web_twin3d
"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" -b -P tools\export_web_assets.py -- ^
    blender\buckwheat_greenhouse_digital_twin_ALL_IN_ONE.py assets OPTIMAL COMBINED_STRESS
```

This rewrites `assets/` (greenhouse, plant beds, growth tables, sensor positions).
Blender writes the plant beds uncompressed (~38 MB each); the page loads those too.
The shipped files were additionally compressed with
`npx @gltf-transform/cli optimize <in> <out> --compress meshopt --texture-compress false --join false --flatten false --instance false --simplify false --prune false`.

## Files

| File | Purpose |
|---|---|
| `START_3D_TWIN.bat` | start the server and open the page |
| `START_PHONE_VR.bat` | the same, reachable from a phone on the same Wi-Fi (Phone VR) |
| `serve_twin3d.py` | local server (page + live values through the desktop app's client) |
| `index.html`, `css/`, `js/` | the walk-through (`js/phonevr.js` = Phone VR) |
| `assets/` | 3D model, growth states and sensor positions |
| `vendor/three/` | three.js r170 (MIT licence), works offline |
| `tools/export_web_assets.py` | Blender → web export |
| `blender/buckwheat_greenhouse_digital_twin_ALL_IN_ONE.py` | the Blender scene + growing plants (updated sensors, blue panel) |
