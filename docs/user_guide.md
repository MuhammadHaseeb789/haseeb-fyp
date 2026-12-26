# Buckwheat Digital Twin: User Guide

This guide is for anyone running the application: the project team, the
supervisor and the evaluators. It covers starting the application, what each
page shows, the first-time setup, a short demonstration, switching to a new
dataset, and what to do when something does not work.

## 1. What the application is

A Windows desktop application that builds a digital twin of a greenhouse
buckwheat bed from what the greenhouse rig recorded: sensor readings every
five minutes and a photograph with each reading. It shows the recorded data,
forecasts the sensors, simulates the bed under the recorded conditions or
under changed ones, and draws the simulated bed in 3D inside its own window.

It never changes the greenhouse or the recorded files. Problems in the data
are reported, not corrected.

### The four kinds of values

Every page carries a coloured label saying which kind of value it shows.

| Label | Meaning | Where |
|---|---|---|
| Observed | Recorded by the rig | Growing Conditions, Data Integrity, the dataset card on Live Monitoring |
| Live | Read from the greenhouse Pi while the application is open; never stored | Live Monitoring, Greenhouse now on 3D Digital Twin |
| Manual | Entered by a person | Sowing date, camera position labels |
| Predicted | Output of a trained model, shown with its measured error | Climate Outlook; the conditions after the recording ends |
| Simulated | Output of the rule-based plant model, whose parameters are assumptions | Scenario Lab, 3D Digital Twin |

No plant height, leaf count or biomass was measured, so none is shown as a
measurement. The plant's growth and health come only from the simulation.

## 2. Starting the application

**Packaged folder (no Python needed).** Open `BuckwheatTwin.exe` in the
`BuckwheatTwin` folder. The first start takes 5 to 15 seconds. If Windows
SmartScreen warns about an unknown app, choose More info, then Run anyway.

**From the project (for development).** In the Anaconda Prompt:

```powershell
conda activate buckwheat-twin
cd D:\haseeb-fyp
python -m buckwheat_twin app
```

Neither way needs Blender or an NVIDIA graphics card. Blender is used only by
the optional "Build exact 3D frames" button.

## 3. The pages

The sidebar groups the pages by task: **Monitor** (what is happening now),
**Analyse** (what was recorded and how reliable it is) and **Predict &
simulate** (forecasts, predictive scenario analysis, scenario simulation and the 3D bed). The header shows
where you are, the live connection, and the light/dark switch.

**Light and dark mode.** The Light | Dark switch at the top right changes the whole
application, including charts and the 3D view, without restarting. The choice
is remembered. Until a choice is made, the application follows Windows.

**Animations** (page fades, the pulsing live dot, eased camera moves) follow
Windows' "Animation effects" setting. Set `animations = false` under `[ui]`
in `config.toml` to turn them off.

### Live Monitoring (Live, Manual)

The home page. It shows what the greenhouse Raspberry Pi reads right now, read
from `https://greenhouse-pi.tail395a1c.ts.net` every 5 seconds. This computer
must be on the same Tailscale network as the Pi.

- The application signs in by itself with the username and password stored
  in the `.env` file (see section 4). No sign-in screen appears. If the Pi's
  session expires, it signs in again once and carries on.
- The status card says **Live**, **Connecting**, **Reconnecting** (with the
  reason and when it will try again) or **Sign-in refused**. The pill in the
  header shows the same thing on every page; click it to come back here.
- Readings are grouped: air, CO₂ and light, soil, and soil nutrients. Units
  are those of the rig's sensors. Soil moisture is in raw counts from an
  uncalibrated probe (lower is wetter), not a percentage. Hover over a value
  to see the exact number the Pi sent.
- The small trend line on each card shows the readings received since the
  application opened. The line below it gives the range recorded in the
  dataset, for comparison.
- **Warnings** list anything to look at: a sensor that sent no value, a value
  the instrument cannot produce, a field missing from the Pi's answer (that
  card is then hidden), or a reading outside a watch range. Watch ranges are
  optional and set under `[thresholds]` in `config.toml`; none are set by
  default.
- When the Pi cannot be reached, the last readings stay on screen, greyed and
  labelled with the time they were received. They are never shown as live.
  The page keeps trying, waiting longer between tries up to a minute, and
  carries on by itself when the Pi is back. **Retry now** tries at once.
- **Refresh every** changes how often the Pi is asked (2 to 600 seconds).
- **Buckwheat crop (Manual).** Enter the sowing date and choose Save. The
  current run was sown on 4 September 2026. The card shows today's day after
  sowing. The sowing date turns clock time into days after sowing, and
  Scenario Lab, Growing Conditions and the 3D Digital Twin depend on it.
- Live readings are not added to the recorded dataset or the database.

### Growing Conditions (Observed)

How the greenhouse environment changed over the recording.

- **Period** chooses the whole recording, the last 24 hours or 3 days, or one
  day; **from** and **to** choose any range of days.
- **Measurements** chooses which charts are shown: temperatures, humidity,
  soil moisture, CO₂, light (PAR) and the nutrient probe. Each has its own
  chart and scale, on a shared time axis.
- Hover over a chart: a tooltip shows the time and the exact recorded values,
  the red cursor moves on every chart, and the photo and every reading at
  that moment appear on the right with the day after sowing.
- Grey bands are times when the logger recorded nothing; lines are never
  drawn across them. "Hide impossible values" hides readings outside the
  sensor's physical range; untick it to see them.
- The **Summary** gives the minimum, average and maximum of each shown
  measurement over the period, the number of readings, and availability (the
  share of five-minute slots with a recorded value).
- Previous, Next and Play step through the readings. "Daylight photos only"
  skips night frames. The arrow keys also step.
- **View this day in the 3D twin** opens the bed as the rules simulate it on
  that day, grown from the conditions recorded up to then. It is Simulated,
  not measured from the photo.

### Data Integrity (Observed and Manual)

How complete and reliable the recorded data is, for readers without a
technical background.

- **Summary** explains each check in plain words, why it matters, and the
  rule used. Each has one of four statuses: **Consistent** (checked, nothing
  wrong), **Missing information** (data is absent; this is not evidence of a
  faulty sensor), **Confirmed problem** (breaks a stated rule, such as a value
  the instrument cannot produce or a damaged file), and **Not evaluated** (the
  records cannot answer it, such as sensor accuracy). No overall score is
  given. A table at the end shows each sensor's usable, empty and impossible
  values.
- **Issue log**, **Gaps** and **Files** list every issue found when reading
  the sensor files.
- **Camera positions**: Measure photos measures every photo (brightness,
  green share, day or night) and groups them into camera positions. It takes
  a few minutes the first time. Select a position to give it a label (Manual).
  A contact sheet of the positions is written to `reports\camera_positions.jpg`.

### Climate Outlook (Predicted)

Machine-learning forecasts of air temperature, humidity, soil temperature and
CO₂, one and three hours ahead. The forecasts start from the end of the
recorded data, not from today, and the page says so. Live readings are not
used by the models.

- **Train and evaluate** trains every model on 12 to 22 September and tests
  it on 23 to 25 September, days it never saw. It takes about a minute and the
  window stays usable.
- **Outlook**: one card per measurement with the forecast for 1 and 3 hours
  ahead, the model that made it, its usual error on the test days, and
  whether it beat a simple guess (repeating the last value, or the average
  for that time of day) by 5 % or more. Click a card to draw it. The chart
  shows the recorded values (blue), the dashed line where recording ends and
  the forecast begins (shaded), the model forecasts with error bars (orange),
  and a typical day with its error band (grey). Below the chart: what the
  forecast is, what to pay attention to, and how sure it is.
- **How accurate are the models**: every model's average error for the chosen
  measurement and forecast distance, best in bold, and a chart of its
  forecasts against the recorded values. Click a model to draw it.
- **All results**: the most accurate model against the best simple guess for
  every measurement and forecast distance, with a verdict.

The packaged application includes PyTorch, so its Train and evaluate trains
every model, the LSTM and GRU networks included.

### AI Decisions (Predicted)

Each card says what to do in the greenhouse, why (with the numbers behind it),
what it should bring and how sure the advice is. Cards that ask for an action
have three buttons:

- **Done**: it has been done. The card is set aside until midnight, or for
  two hours if it was an *Act now* card (if the greenhouse is still too hot
  after that, the advice comes back).
- **Snooze**: remind me in 1 hour, in 3 hours, or tomorrow at 07:00.
- **Not needed**: set the card aside for 24 hours.

Set-aside cards are listed under **Handled today** with the time and when they
come back; **Undo** puts a card back at once. A set-aside card also comes back
early if it becomes more urgent (for example *Today* turning into *Act now*).
Live Monitoring shows the most urgent card that is still to do. The actions
are kept in the application database, so they survive a restart.

### Scenario Lab (Simulated)

Scenario Lab has three parts, chosen at the top right.

**Predictive analysis** (Predictive Scenario Analysis) projects the crop
forward from today with the machine-learning growth model. The sliders adjust
the climate from today (air temperature, humidity, daylight, grow-light hours,
soil moisture) over a projection horizon of 7 to 30 days, or a preset scenario
can be chosen. The page compares the scenario with the baseline projection
(no adjustment): plant height, leaves, branches, harvest date and seed yield.
**Show in the 3D twin** puts the projected crop on the bed of the walk-in
greenhouse, labelled PROJECTION.

**Scenario simulation** asks: what do the rules say happens to the bed under
these conditions?

- **Base conditions.**
  - Recorded greenhouse: each simulated day uses that day's recorded
    averages. Green band: days recorded by the rig (days 9 to 21 for the
    current run). Blue band: after the recording, a typical recorded day is
    used, which is a prediction. Before the recording, the first recorded
    days' average is assumed.
  - Generator optimum: the ideal values the plant generator was written with.
- **Intervention** applies a change from a chosen day, optionally until a later
  day: No change, Drought, Waterlogging, Heat stress, Cold stress, Low light,
  pH stress, EC stress or Combined stress. Editing any value in the "From
  that day" column makes it Custom.
- Charts show growth (with optimal conditions in grey for comparison), bed
  health (average and weakest plant) and the three largest causes of stress.
- The Day slider shows that day's stage, health, main stress and, with the
  recorded base, where that day's conditions came from.
- **Show this day in 3D** opens the closest 3D state.
- **Play in 3D** animates a range of days. **Build exact 3D frames** runs
  Blender in the background (about 20 to 40 seconds) to generate the bed for
  exactly these conditions; Blender's window does not open and the original
  model is not changed.
- The **Assumptions** tab lists every parameter the rules use. All of them are
  assumptions that have not yet been sourced or calibrated.

Soil moisture, pH and EC are marked with a star: the rig records soil
moisture as uncalibrated counts and has no pH or EC sensor, so the scenario
values for these are not measurements.

### 3D Digital Twin (Simulated)

The simulated bed of 30 plants, drawn inside the application.

- Scenario chooses a set of pre-built growth states: Optimal, the stress
  scenarios, Recorded greenhouse (after it has been built, see section 4),
  and the latest custom build.
- Growth state moves through the simulated days. Play growth animates them.
- **View**: Reset, Front, Side and Top move the camera smoothly to a preset.
  **Auto-rotate** turns the bed slowly. Drag to turn, scroll to zoom,
  right-drag to move.
- The right panel lists the simulated stage, height of the tallest plant, bed
  health, main stress, and the conditions the rules used for that state.
  **Greenhouse now** shows the latest live readings for comparison only; the
  simulated bed does not use them.
- A note at the top appears when a view was sent from another page. It says
  whether the view was generated for exactly those conditions or is the
  closest pre-built one, and by how much it differs.

## 4. First-time setup with a dataset

**Live readings, once per computer.** The Live Monitoring page signs in to
the greenhouse dashboard by itself with a username and password kept outside
the source code. Put them in a file named `.env` in the project folder (next
to `BuckwheatTwin.exe` for the packaged application), as in `.env.example`:

```
GREENHOUSE_USERNAME=...
GREENHOUSE_PASSWORD=...
```

The environment variables of the same names take precedence over the file.
`.env` is listed in `.gitignore`; never commit it or send it with the
project. The application never shows, saves elsewhere or logs these values.
If no sign-in is stored, Live Monitoring says so and offers to sign in for
the current session only.

**Cloud copy (optional), once per computer.** If the Raspberry Pi uploads its
folder to a Cloudflare R2 bucket, the application can bring the newest data
down by itself: when it starts, and every 30 minutes while it is open. In the
Cloudflare dashboard create an R2 API token with **Object Read** permission for
the bucket, and add its keys to `.env`:

```
R2_ACCOUNT_ID=...
R2_ACCESS_KEY_ID=...
R2_SECRET_ACCESS_KEY=...
R2_BUCKET=...
```

The downloaded files go to `app_data\cloud` (the dataset folder is never
written to) and are read together with the local dataset, so readings logged
while this computer was off appear when it next starts. By default only the
photos that flower counting reads (one per 15 minutes from 09:00 to 16:00)
and every photo of the last two days are downloaded; the `[cloud]` section of
`config.example.toml` explains the other choices. The cloud button in the
navigation capsule shows when the copy was last checked; a blue dot means
newer readings were downloaded, and clicking it restarts the application to
load them. To check from the command line: `python -m buckwheat_twin cloud`.

Do these once per dataset, in this order:

1. **Live Monitoring → Buckwheat crop:** enter and save the sowing date.
2. **Data Integrity → Camera positions:** choose Measure photos and wait.
3. **Climate Outlook:** choose Train and evaluate (or run
   `python -m buckwheat_twin train` in the project).
4. **Scenario Lab:** keep Recorded greenhouse with No change, set Animate from
   day 0 to day 50, and choose Build exact 3D frames (needs Blender, about
   20 to 40 seconds). This gives Growing Conditions exact 3D views.

## 5. A five-minute demonstration

1. **Live Monitoring:** the greenhouse now, read live from the Pi, the
   crop's age, and the light/dark switch.
2. **Data Integrity:** the Summary: the power cut on 21 September, the 11
   logging gaps and the six impossible light readings, all reported, none
   altered, and what the records cannot tell.
3. **Growing Conditions:** hover across a day; the tooltip, photo and readings
   follow. Pick 18 September and choose View this day in the 3D twin.
4. **3D Digital Twin:** the camera presets and auto-rotate; play growth.
5. **Scenario Lab:** Recorded greenhouse, then What if Drought from day 19.
   Show how health falls, then Play in 3D.
6. **Climate Outlook:** the outlook cards and how sure each forecast is, then
   How accurate are the models, and explain that the errors were measured on
   days the models never saw.
7. **Close with the limits** (section 8).

## 6. Using a new dataset

The application reads the dataset folders named in `config.toml`; it never
writes to them.

1. Put the new run anywhere, keeping the same layout:
   `data\<year>\<month>\<day>\sensor_data.csv` and the photos folder that the
   CSV "image" column is relative to.
2. In the project, copy `config.example.toml` to `config.toml` (in the
   packaged folder, `config.toml` already exists) and set `sensor_root` and
   `image_root`. Absolute paths work, for example
   `sensor_root = "E:/greenhouse_run2/data"`.
3. Start the application and repeat the first-time setup in section 4,
   including the new sowing date.

The test split in Climate Outlook is fixed at 23 September for the current run; a
new run needs a new split date in `buckwheat_twin\ml\dataset.py`
(`DEFAULT_TEST_START`).

## 7. Building the Windows folder

In the project, with the environment active:

```powershell
python -m pip install -r requirements-build.txt
python scripts\build_app.py                 # reads the dataset where it is
python scripts\build_app.py --copy-dataset  # for another computer
```

The folder is `build\BuckwheatTwin\`. Building again replaces it. The
build copies the 3D libraries and the database, so build again after
building new 3D frames or training if the packaged folder should include them.

## 8. Limits to state when presenting

- The plant model is rule-based with assumed parameters. Its growth and
  health are what the rules produce, not measurements or learned responses.
- The dataset has one bed, one run of 16 days, no height or leaf counts and
  no watering record, so no model can learn plant responses from it.
- Machine learning is used where measured targets exist: forecasting the
  sensors. The test period is three days, so differences of a few per cent
  between models are not meaningful.
- Soil moisture is uncalibrated; pH and EC are not measured.
- 694 readings have no photo (the logger kept at most about 250 per day), and
  the camera was moved several times during the run.

## 9. When something does not work

| Problem | What to do |
|---|---|
| SmartScreen blocks `BuckwheatTwin.exe` | More info, then Run anyway |
| The 3D view stays empty or shows "3D view problem" | Run the 3D check below. It tries the graphics card, then Windows' software renderer, then Chromium's software renderer, and saves the first that works |
| "Dataset not found" at start | Check the paths in `config.toml` |
| Build exact 3D frames is greyed out | Blender was not found. Install Blender, or set its path under `[tools]` in `config.toml` |
| Build exact 3D frames fails | Blender's messages are in `reports\custom_build.log` |
| View this day in the 3D twin is greyed out | Enter the sowing date on Live Monitoring |
| Live Monitoring: "Cannot reach greenhouse-pi…" | Check that Tailscale is connected on this computer and the Pi is on; the page keeps trying by itself |
| Live Monitoring: "Sign-in refused" | Correct `GREENHOUSE_USERNAME` / `GREENHOUSE_PASSWORD` in `.env`, then choose Retry now |
| Live Monitoring: "Not set up" | Create `.env` from `.env.example` (section 4) |
| Checking the packaged folder | Run `Start-Process .\BuckwheatTwin.exe -ArgumentList "--self-check" -Wait` in that folder, then read `app_data\app.log`; it should end with "self-check passed" |

**The 3D check.** Some computers cannot draw the 3D view with their graphics
card: an old or missing driver, a graphics card Chromium blocks, Remote
Desktop or a virtual machine. The application then draws it in software,
which is slower but works. To find and save the right setting:

- From the project: `python -m buckwheat_twin check3d --apply`
- In the packaged folder:
  `Start-Process .\BuckwheatTwin.exe -ArgumentList "--check-3d","--apply" -Wait`,
  then read `app_data\app.log`

A small window opens for a few seconds for each setting tried. The result is
saved in `config.toml` as, for example:

```toml
[viewer]
rendering = "warp"
```

Delete those two lines to go back to the graphics card.
