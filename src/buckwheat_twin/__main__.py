"""Command line entry point.

    python -m buckwheat_twin summary   load the sensor data and print its quality
    python -m buckwheat_twin photos    measure the photos and find camera positions
    python -m buckwheat_twin train     train and evaluate the forecasting models
    python -m buckwheat_twin app       open the desktop application
    python -m buckwheat_twin check3d   find a way of drawing the 3D view on this computer
                                       (add --apply to save it in config.toml)
    python -m buckwheat_twin cloud     bring the newest data down from the cloud copy
                                       (Cloudflare R2); add --no-photos for sensor files only
"""

from __future__ import annotations

import argparse

from .config import load_settings
from .data import SENSORS, DatasetError, load_sensor_data


def print_summary() -> int:
    settings = load_settings()
    print(f"project root : {settings.project_root}")
    print(f"sensor data  : {settings.sensor_root}")
    result = load_sensor_data(settings.sensor_root, [settings.cloud_folder / "data"])
    readings, issues = result.readings, result.issues
    expected = (readings["timestamp"].max() - readings["timestamp"].min()).total_seconds() / 300 + 1
    print(f"files        : {len(result.files)}")
    print(f"readings     : {len(readings)}  "
          f"({readings['timestamp'].min()} to {readings['timestamp'].max()})")
    print(f"coverage     : {len(readings) / expected:.1%} of five-minute slots")
    print(f"skipped lines: {int(result.files['skipped_lines'].sum())}")
    print(f"gaps         : {len(result.gaps)}  "
          f"(longest {result.gaps['minutes'].max() / 60:.1f} h)" if len(result.gaps)
          else "gaps         : 0")
    print("issues by type and column:")
    if issues.empty:
        print("  none")
    else:
        counts = issues.groupby(["code", "column"]).size()
        for (code, column), count in counts.items():
            print(f"  {code:<20} {column:<16} {count}")
    print("sensor ranges after blanking impossible values:")
    clean = result.clean()
    for sensor in SENSORS:
        values = clean[sensor.name]
        print(f"  {sensor.label:<28} {values.min():>9.2f} to {values.max():>9.2f}  {sensor.unit}")
    return 0


def print_photos() -> int:
    from .analysis.photo_pipeline import analyse_photos, write_position_sheet
    from .data.store import DATABASE_NAME

    settings = load_settings()
    print(f"images       : {settings.image_root}")

    def progress(done: int, total: int) -> None:
        if done % 500 == 0 or done == total:
            print(f"  {done} of {total} photos")

    analysis = analyse_photos(settings, progress=progress)
    photos = analysis.photos
    status = photos["photo_status"].value_counts().to_dict()
    light = photos["light"].value_counts().to_dict()
    print(f"readings     : {len(photos)}")
    print(f"photo files  : {status}")
    print(f"measured now : {analysis.measured}   reused from database: {analysis.reused}")
    print(f"light        : {light}")
    unsettled = int((photos["position_id"] == 0).sum())
    print(f"camera positions: {len(analysis.positions)}   "
          f"(unsettled frames: {unsettled})")
    print("   id  first             last              frames  daylight  median green  label")
    for p in analysis.positions.itertuples(index=False):
        green = "     -" if p.median_green != p.median_green else f"{p.median_green:6.3f}"
        print(f"  {p.position_id:>3}  {p.first_timestamp:%d %b %H:%M}      "
              f"{p.last_timestamp:%d %b %H:%M}      {p.frames:>6}  {p.daylight_frames:>8}  "
              f"      {green}  {p.label}")
    sheet = write_position_sheet(analysis, settings.project_root / "reports" / "camera_positions.jpg")
    print(f"database     : {settings.app_data / DATABASE_NAME}")
    print(f"contact sheet: {sheet}")
    return 0


def print_training() -> int:
    from .data.store import Store
    from .ml.dataset import TARGETS
    from .ml.evaluate import evaluate, summary_sentence
    from .ml.forward import forward_forecast, forward_sentence
    from .ml.models import MODEL_BY_KEY

    settings = load_settings()
    clean = load_sensor_data(settings.sensor_root, [settings.cloud_folder / "data"]).clean()

    def progress(done: int, total: int, label: str) -> None:
        if done < total:
            print(f"  {done + 1} of {total}: {label}")

    evaluation = evaluate(clean, progress=progress)
    store = Store(settings.app_data)
    store.save_forecasts(evaluation)
    print("  forecasting past the end of the recording")
    forward = forward_forecast(clean, evaluation.metrics, include_deep=evaluation.deep_learning)
    store.save_forward(forward)
    print(f"test period starts {evaluation.test_start:%d %B %Y}; earlier days are used for training")
    for note in evaluation.notes:
        print(f"note: {note}")
    metrics = evaluation.metrics
    print(f"{'measurement':<18}{'ahead':>6}  " + "".join(f"{MODEL_BY_KEY[k].name[:14]:>16}"
                                                         for k in metrics["model"].unique()))
    for (target, hours), rows in metrics.groupby(["target", "horizon_hours"], sort=False):
        errors = rows.set_index("model")["mae"]
        print(f"{TARGETS[target][0]:<18}{hours:>4} h  " + "".join(f"{v:>16.2f}" for v in errors))
    print("(average error, in each measurement's own unit)")
    for (target, hours), _ in metrics.groupby(["target", "horizon_hours"], sort=False):
        print(f"- {TARGETS[target][0]}: {summary_sentence(metrics, target, hours)}")
    print("forecasts past the end of the recording (predicted, not measured):")
    for note in forward.notes:
        print(f"note: {note}")
    for target in TARGETS:
        print(f"- {TARGETS[target][0]}: {forward_sentence(forward, target)}")
    return 0


def print_cloud(extra: list[str]) -> int:
    """Check the cloud copy (Cloudflare R2) now and bring down what is new."""
    import time as _time

    from .data.cloud import CloudError, CloudSync, load_cloud_config

    settings = load_settings()
    config = load_cloud_config(settings.project_root, dict(settings.cloud))
    if config is None:
        print("No cloud copy is set up. Put R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY and "
              "R2_BUCKET in the .env file (see .env.example).")
        return 1
    print(f"bucket       : {config.bucket}")
    try:
        sync = CloudSync(config, settings.app_data, settings.image_root)
        print(f"Pi folder at : {sync.base() or '(top of the bucket)'}")
    except CloudError as error:
        print(f"ERROR: {error}")
        return 1
    data = sync.sync_data()
    if data.error:
        print(f"ERROR: {data.error}")
        return 1
    print(f"sensor files : {data.sensor_files} downloaded; newest day in the cloud {data.newest_day or '-'}")
    if "--no-photos" not in extra:
        photos = sync.sync_photos(deadline=_time.monotonic() + 600)
        if photos.error:
            print(f"ERROR: {photos.error}")
            return 1
        print(f"photos       : {photos.photos} downloaded ({config.photos} mode), "
              f"{photos.photos_waiting} left for the next check")
    print(f"saved in     : {settings.cloud_folder}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="buckwheat_twin")
    parser.add_argument("command", choices=["summary", "photos", "train", "app", "check3d", "cloud"])
    arguments, extra = parser.parse_known_args()
    try:
        if arguments.command == "summary":
            return print_summary()
        if arguments.command == "train":
            return print_training()
        if arguments.command == "cloud":
            return print_cloud(extra)
        if arguments.command == "check3d":
            from .viewer.check import main as check_3d
            return check_3d(extra)
        if arguments.command == "app":
            from .ui.app import run
            return run()
        return print_photos()
    except DatasetError as error:
        print(f"ERROR: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
