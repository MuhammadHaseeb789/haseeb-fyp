# AI-Based Digital Twin for Sustainable Crop Growth

A Windows desktop application that builds a digital twin of a greenhouse
buckwheat bed from recorded sensor readings and photographs. Final year
project.

Status: the desktop application has an overview, sensor history tied to the
photographs, an embedded 3D view of the bed, a scenario page where the bed
follows the recorded greenhouse (or ideal conditions) with what-if changes,
sensor forecasts from trained models including the next 24 hours, and a data
quality page. The Windows build and user guide come next. See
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

## Everyday commands

Run these from the project root with the `buckwheat-twin` environment active.

| Command | What it does |
|---|---|
| `python -m buckwheat_twin app` | Opens the desktop application |
| `python -m pytest` | Runs the tests |
| `python -m buckwheat_twin summary` | Loads the dataset and prints a quality summary |
| `python -m buckwheat_twin train` | Trains the forecasting models, prints how each did on the test days, and forecasts past the end of the recording |
| `python -m buckwheat_twin photos` | Measures the photos, finds camera positions, saves them to `app_data\twin.sqlite3` |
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
frames" button on the Scenarios page, which runs it in the background. The
application itself runs without Blender.

## Folders

| Folder | Contents |
|---|---|
| `dataset/` | Original sensor CSV files and photographs (read-only) |
| `assets/` | Blender model, its generator script, and exported GLB growth states |
| `src/buckwheat_twin/` | Application code |
| `tests/` | Automated tests (synthetic data is used only here) |
| `scripts/` | One-off command-line tools |
| `docs/` | Proposal, SRS, and the requirements and architecture note |
| `reports/` | Generated audit outputs |
| `app_data/` | The application's own database: photo measurements and manual labels |

To use a different dataset, copy `config.example.toml` to `config.toml` and
edit the paths.
