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
| Observed | Recorded by the rig | Sensor history, Overview, Data quality |
| Manual | Entered by a person | Sowing date, camera position labels |
| Predicted | Output of a trained model, shown with its measured error | Forecasts; the conditions after the recording ends |
| Simulated | Output of the rule-based plant model, whose parameters are assumptions | Scenarios, 3D twin |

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

### Overview

Tiles summarise the dataset: number of readings, share of five-minute slots
covered, logging gaps, impossible values, readings with a photo, daylight
photos, camera positions and missing values.

**Sowing date (Manual).** Enter the date the crop was sown and choose Save
sowing date. The current run was sown on 4 September 2026. The sowing date
turns clock time into days after sowing, and Scenarios, Sensor history and
the 3D twin all depend on it.

### Sensor history (Observed)

One chart per kind of measurement, all on the same time axis: temperatures,
humidity, soil moisture (raw counts, lower is wetter), CO2, light (PAR) and
the nutrient probe.

- Move the mouse over any chart to move the red cursor. The photo and every
  reading at that moment appear on the right, with the day after sowing.
- Previous, Next and Play step through the readings. "Daylight photos only"
  skips night frames. The arrow keys also step.
- Period and the chart buttons choose what is shown. Grey bands are times
  when the logger recorded nothing. "Hide impossible values" hides readings
  outside the sensor's physical range; untick it to see them.
- **View this day in the 3D twin** opens the bed as the rules simulate it on
  that day, grown from the conditions recorded up to then. It is Simulated,
  not measured from the photo.

### 3D twin (Simulated)

The simulated bed of 30 plants, drawn inside the application.

- Scenario chooses a set of pre-built growth states: Optimal, the stress
  scenarios, Recorded greenhouse (after it has been built, see section 4),
  and the latest custom build.
- Growth state moves through the simulated days. Play growth animates them.
- Drag to turn the bed, scroll to zoom, right-drag to move. Reset view
  returns to the start.
- The right panel lists the stage, height of the tallest plant, bed health,
  main stress, and the conditions the rules used for that state.
- A note at the top appears when a view was sent from another page. It says
  whether the view was generated for exactly those conditions or is the
  closest pre-built one, and by how much it differs.

### Scenarios (Simulated)

Asks: what do the rules say happens to the bed under these conditions?

- **Base conditions.**
  - Recorded greenhouse: each simulated day uses that day's recorded
    averages. Green band: days recorded by the rig (days 9 to 21 for the
    current run). Blue band: after the recording, a typical recorded day is
    used, which is a prediction. Before the recording, the first recorded
    days' average is assumed.
  - Generator optimum: the ideal values the plant generator was written with.
- **What if** applies a change from a chosen day, optionally until a later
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

### Forecasts (Predicted)

Machine-learning models forecast air temperature, humidity, soil temperature
and CO2, one and three hours ahead.

- **Train and evaluate** trains every model on 12 to 22 September and scores
  it on 23 to 25 September, days it never saw. It takes about a minute and the
  window stays usable.
- **Next 24 hours**: the last 24 recorded hours (blue), the best model's
  forecasts one and three hours ahead (orange, with a bar showing its average
  error on the test days), and a typical day (grey, the average of all
  recorded days at each time of day, with its test error as a band). The
  forecasts start from the latest moment with six unbroken hours of readings.
- **Model test**: every model's average error for the chosen measurement and
  horizon, best in bold, and a chart of its forecasts against the recorded
  values. Click a model to draw it.
- **All results**: the best model against the best simple forecast for every
  measurement and horizon.

The packaged application does not include PyTorch, so its Train and evaluate
leaves out the LSTM and GRU networks. Results trained before packaging,
including the networks, are kept and shown.

### Data quality (Observed and Manual)

- Problems, Gaps and Files list every issue found when reading the sensor
  files: damaged lines, impossible and missing values, and logging gaps.
- **Camera positions**: Measure photos measures every photo (brightness,
  green share, day or night) and groups them into camera positions. It takes
  a few minutes the first time. Select a position to give it a label (Manual).
  A contact sheet of the positions is written to `reports\camera_positions.jpg`.

## 4. First-time setup with a dataset

Do these once per dataset, in this order:

1. **Overview:** enter and save the sowing date.
2. **Data quality → Camera positions:** choose Measure photos and wait.
3. **Forecasts:** choose Train and evaluate (or run
   `python -m buckwheat_twin train` in the project).
4. **Scenarios:** keep Recorded greenhouse with No change, set Animate from
   day 0 to day 50, and choose Build exact 3D frames (needs Blender, about
   20 to 40 seconds). This gives Sensor history exact 3D views.

## 5. A five-minute demonstration

1. **Overview:** the dataset in numbers and the sowing date.
2. **Data quality:** the power cut on 21 September, the 11 logging gaps and
   the six impossible light readings, all reported, none altered.
3. **Sensor history:** move the cursor across a day; the photo follows.
   Pick 18 September and choose View this day in the 3D twin.
4. **3D twin:** turn and zoom the bed; play growth.
5. **Scenarios:** Recorded greenhouse, then What if Drought from day 19.
   Show how health falls, then Play in 3D.
6. **Forecasts:** Next 24 hours, then Model test, and explain that the
   errors were measured on days the models never saw.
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

The test split in Forecasts is fixed at 23 September for the current run; a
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
| View this day in the 3D twin is greyed out | Enter the sowing date on Overview |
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
