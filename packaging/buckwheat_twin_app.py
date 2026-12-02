"""Entry point of the packaged Windows application (see scripts/build_app.py).

The packaged application has no console. Anything it would print, such as a
message from the 3D view, goes to app_data/app.log instead.

    BuckwheatTwin.exe                 opens the application
    BuckwheatTwin.exe --self-check    checks the packaged parts without opening a
                                      window and writes the result to app_data/app.log
    BuckwheatTwin.exe --check-3d      finds a way of drawing the 3D view on this
                                      computer (add --apply to save it in config.toml)
"""

import multiprocessing
import sys


def self_check() -> int:
    """Load the dataset, find the 3D files and train one small model."""
    import pandas as pd

    from buckwheat_twin.config import load_settings
    from buckwheat_twin.data import load_sensor_data
    from buckwheat_twin.ml.evaluate import evaluate
    from buckwheat_twin.viewer.files import WEB_ROOT
    from buckwheat_twin.viewer.library import find_libraries

    settings = load_settings()
    print(f"self-check {pd.Timestamp.now():%Y-%m-%d %H:%M:%S}")
    print(f"folder      : {settings.project_root}")
    result = load_sensor_data(settings.sensor_root)
    print(f"readings    : {len(result.readings)}")
    print(f"3D viewer   : {'found' if (WEB_ROOT / 'viewer.html').is_file() else 'MISSING'}")
    libraries, problems = find_libraries(settings.plant_library)
    print(f"3D libraries: {', '.join(library.key for library in libraries) or 'none'}")
    for problem in problems:
        print(f"problem     : {problem}")
    from buckwheat_twin.ml.models import deep_learning_available

    deep = deep_learning_available()
    print(f"PyTorch     : {'available' if deep else 'MISSING (LSTM and GRU cannot be trained)'}")
    evaluation = evaluate(result.clean(), targets=("air_temp",), horizons=(1,), include_deep=deep)
    print(f"training    : {len(evaluation.metrics)} models trained and tested "
          f"(air temperature, 1 h ahead): {', '.join(sorted(evaluation.metrics['model']))}")
    if not deep or not {"lstm", "gru"} <= set(evaluation.metrics["model"]):
        raise RuntimeError("the LSTM and GRU networks were not trained")
    print("self-check passed")
    return 0


def main() -> int:
    multiprocessing.freeze_support()
    if sys.stdout is None or sys.stderr is None:
        from buckwheat_twin.config import load_settings

        log_folder = load_settings().app_data
        log_folder.mkdir(parents=True, exist_ok=True)
        log = open(log_folder / "app.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log
    if "--check-3d" in sys.argv:
        from buckwheat_twin.viewer.check import main as check_3d

        return check_3d(sys.argv[1:])
    if "--self-check" in sys.argv:
        try:
            return self_check()
        except Exception as error:
            print(f"self-check FAILED: {type(error).__name__}: {error}")
            raise
    from buckwheat_twin.ui.app import run

    return run()


if __name__ == "__main__":
    raise SystemExit(main())
