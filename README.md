# AI-Based Digital Twin for Sustainable Crop Growth

A Windows desktop application that builds a digital twin of a greenhouse
buckwheat bed from recorded sensor readings and photographs. Final year
project.

Status: the desktop application has six pages in three groups, in a light
and a dark theme:

- **Monitor.** Live Monitoring: the current readings from the greenhouse
  Raspberry Pi (read over Tailscale; it signs in by itself from `.env`), the
  connection state, warnings, and the crop's sowing date.
- **Analyse.** Growing Conditions: the recorded sensor history with
  tooltips, period selection, summary statistics and the photographs. Data
  Integrity: how complete and reliable the records are, in plain words.
- **Predict & simulate.** Climate Outlook: forecasts from trained models with
  how far to trust them. Scenario Lab: the bed following the recorded
  greenhouse (or ideal conditions) with what-if changes. 3D Digital Twin: the
  simulated bed drawn inside the application.

It can be packaged as a Windows application folder.

The interface uses the Inter typeface (SIL Open Font License, bundled in
`src/buckwheat_twin/ui/fonts` with its licence) and falls back to Segoe UI.

How to use it: `docs/user_guide.md`. See
`docs/requirements_and_architecture.md` for the plan and the reasons behind it.

## Rules the project follows

- The dataset under `dataset/` is never modified. Everything the application
  creates goes into `app_data/`, `reports/` or `assets/exported/`.
- Every value shown is one of four kinds, and is labelled as such: actual
  observation, manual measurement, machine-learning prediction, or
  hypothetical simulation.
- No growth figures are invented. Where the data cannot support a result, the
  application says so.

## Setup

```powershell
conda create -n buckwheat-twin python=3.12 -y
conda activate buckwheat-twin
python -m pip install -r requirements.txt
python -m pip install -e .
```

## Live readings

The Live Monitoring page signs in to the greenhouse dashboard by itself. Copy
`.env.example` to `.env` in the project root and fill in
`GREENHOUSE_USERNAME` and `GREENHOUSE_PASSWORD` (environment variables of the
same names also work). `.env` is git-ignored and never logged. The
application opens normally when the Pi is offline and reconnects by itself.

## Cloud copy (optional)

If the Raspberry Pi uploads its folder to Cloudflare R2, add the R2 keys to
`.env` (see `.env.example`: a read-only token is enough). The application then
downloads the newest sensor files (and the photos it needs) into
`app_data\cloud` when it starts and every 30 minutes, and reads them together
with the local dataset. The secret key is never written anywhere else.

## Everyday commands

Run these from the project root with the `buckwheat-twin` environment active.

| Command | What it does |
|---|---|
| `python -m buckwheat_twin app` | Opens the desktop application |
| `python -m pytest` | Runs the tests |
| `python -m buckwheat_twin summary` | Loads the dataset and prints a quality summary |
| `python -m buckwheat_twin train` | Trains the forecasting models, prints how each did on the test days, and forecasts past the end of the recording |
| `python -m buckwheat_twin check3d --apply` | Finds a way of drawing the 3D view on this computer and saves it in `config.toml` |
| `python -m buckwheat_twin photos` | Measures the photos, finds camera positions, saves them to `app_data\twin.sqlite3` |
| `python -m buckwheat_twin cloud` | Brings the newest data down from the cloud copy (Cloudflare R2) now |
| `python scripts\audit_dataset.py` | Checks every sensor row against the photos on disk |
| `python scripts\photo_overview.py` | Builds the photo contact sheet and per-photo statistics |

Blender tools (run through `blender.exe`, see each file's first lines):
`scripts\inspect_blend.py`, `scripts\inspect_blend_detail.py`,
`scripts\export_plant_states.py`.

The 3D view shows the plant libraries in `assets\exported`. To add one for
another scenario (OPTIMAL, DROUGHT, WATERLOGGING, HEAT_STRESS, COLD_STRESS,
LOW_LIGHT, PH_STRESS, EC_STRESS, COMBINED_STRESS):

```powershell
& 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe' --background --factory-startup --python scripts\export_plant_states.py -- --scenario DROUGHT
```

Blender is needed only for that export and for the optional "Build exact 3D
frames" button in Scenario Lab, which runs it in the background. The
application itself runs without Blender.

## Windows application folder

The application can be packaged as a folder with `BuckwheatTwin.exe`, which
runs without Python or conda:

```powershell
python -m pip install -r requirements-build.txt
python scripts\build_app.py
```

The result is `build\BuckwheatTwin\`. Open `BuckwheatTwin.exe` in it. The build also puts a
**Buckwheat Digital Twin** shortcut, with the app icon, on the Desktop and in
the Start Menu (add `--no-shortcuts` to skip that). Rebuild after changing the
code. The icon is drawn by `python scripts\make_icon.py`
(`src/buckwheat_twin/ui/app_icon.ico`). The
folder holds copies of the 3D plant libraries and of the application's
database, and a `config.toml` that points at the dataset where it is now. For
a folder that can be copied to another computer, build with
`python scripts\build_app.py --copy-dataset`. Running the build again
replaces the folder.

- The packaged application includes PyTorch (CPU), so its "Train and evaluate"
  trains every model, the LSTM and GRU networks included.
- To share it, build with `--copy-dataset` (about 3.3 GB): the folder then
  needs nothing from this project. It includes `.env`, so live readings connect
  by themselves; anyone with the folder can read that sign-in. The other
  computer also needs Tailscale access to the Pi for live readings.
- `BuckwheatTwin.exe --self-check` checks the packaged parts without opening
  a window and writes the result to `app_data\app.log` in that folder.
- "Build exact 3D frames" still needs Blender installed.

## Folders

| Folder | Contents |
|---|---|
| `dataset/` | Original sensor CSV files and photographs (read-only) |
| `assets/` | Blender model, its generator script, and exported GLB growth states |
| `src/buckwheat_twin/` | Application code |
| `tests/` | Automated tests (synthetic data is used only here) |
| `scripts/` | Command-line tools, including the Windows build (`build_app.py`) |
| `packaging/` | Entry point of the packaged Windows application |
| `build/` | Created by the Windows build; safe to delete |
| `docs/` | Proposal, SRS, and the requirements and architecture note |
| `reports/` | Generated audit outputs |
| `app_data/` | The application's own database: photo measurements and manual labels |

To use a different dataset, copy `config.example.toml` to `config.toml` and
edit the paths.
