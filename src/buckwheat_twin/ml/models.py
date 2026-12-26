"""The forecasting models, from simplest to most complex.

Baselines (no learning):
  last value     the value now, repeated
  hour average   the training days' average for that time of day
Machine learning (scikit-learn):
  linear         ridge regression on the inputs
  random forest  an average of many decision trees
  boosted trees  gradient-boosted decision trees
Deep learning (PyTorch, used only if it is installed):
  LSTM, GRU      small recurrent networks reading the last six hours

Every model is fitted on the training days only. The deep models also keep
the last 15% of the training days aside to decide when to stop training.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .dataset import STEPS_PER_HOUR, Split, Windows

SEED = 0


@dataclass(frozen=True)
class ModelInfo:
    key: str
    name: str
    kind: str          # "Baseline", "Machine learning" or "Deep learning"
    phrase: str        # how the model is named inside a sentence


MODELS = (
    ModelInfo("last_value", "Last value repeated", "Baseline", "repeating the last value"),
    ModelInfo("hour_average", "Hour-of-day average", "Baseline", "the hour-of-day average"),
    ModelInfo("linear", "Linear (ridge)", "Machine learning", "the linear model"),
    ModelInfo("forest", "Random forest", "Machine learning", "the random forest"),
    ModelInfo("boosted", "Boosted trees", "Machine learning", "the boosted trees"),
    ModelInfo("lstm", "LSTM network", "Deep learning", "the LSTM network"),
    ModelInfo("gru", "GRU network", "Deep learning", "the GRU network"),
)
MODEL_BY_KEY = {model.key: model for model in MODELS}


def deep_learning_available() -> bool:
    try:
        import torch  # noqa: F401
    except ImportError:
        return False
    return True


def deep_learning_installed() -> bool:
    """Whether PyTorch is installed, found without loading it (loading PyTorch
    takes seconds, so the window asks this instead)."""
    from importlib.util import find_spec
    try:
        return find_spec("torch") is not None
    except (ImportError, ValueError):
        return False


# ---- baselines and scikit-learn models: one row per moment t ------------------

def _slot(times: pd.Series) -> pd.Series:
    times = pd.to_datetime(times)
    return times.dt.hour * STEPS_PER_HOUR + times.dt.minute // 15


def predict_tabular(key: str, split: Split, target: str) -> pd.Series:
    """Predictions for the test examples, indexed by moment t."""
    test = split.test
    if key == "last_value":
        return test[f"{target}_now"].rename(key)
    if key == "hour_average":
        table = split.train.groupby(_slot(split.train["target_time"]).to_numpy())["target"].mean()
        values = _slot(test["target_time"]).map(table)
        return pd.Series(values.to_numpy(), index=test.index, name=key)

    from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    models = {
        "linear": lambda: make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
        "forest": lambda: RandomForestRegressor(n_estimators=300, min_samples_leaf=3,
                                                random_state=SEED, n_jobs=-1),
        "boosted": lambda: HistGradientBoostingRegressor(random_state=SEED),
    }
    model = models[key]()
    columns = split.feature_columns
    model.fit(split.train[columns], split.train["target"])
    return pd.Series(model.predict(test[columns]), index=test.index, name=key)


# ---- deep models -------------------------------------------------------------

def predict_deep(key: str, windows: Windows, test_start: pd.Timestamp,
                 epochs: int = 300, patience: int = 25) -> pd.Series:
    """Train an LSTM or GRU and predict the test windows, indexed by moment t.

    The network predicts the CHANGE from the current value, scaled with
    training statistics only, which suits small datasets better than
    predicting the value itself."""
    train = np.flatnonzero(windows.target_times < test_start)
    test = np.flatnonzero(windows.moments >= test_start)
    if len(train) < 20 or len(test) == 0:
        return pd.Series(dtype="float64", name=key)
    predict = fit_deep(key, windows, train, epochs, patience)
    predicted = predict(windows.inputs[test], windows.current[test])
    return pd.Series(predicted, index=windows.moments[test], name=key)


def fit_deep(key: str, windows: Windows, train: np.ndarray, epochs: int = 300,
             patience: int = 25):
    """Train on the windows numbered in `train`. Returns a function that turns
    (input windows, current values) into predicted values."""
    import torch

    torch.manual_seed(SEED)
    generator = np.random.default_rng(SEED)
    torch.set_num_threads(max(1, min(4, torch.get_num_threads())))

    held_out = max(1, int(len(train) * 0.15))
    fit, check = train[:-held_out], train[-held_out:]

    flat = windows.inputs[train].reshape(-1, windows.inputs.shape[2])
    mean, scale = flat.mean(axis=0), flat.std(axis=0) + 1e-6
    change = windows.targets - windows.current
    change_mean, change_scale = change[train].mean(), change[train].std() + 1e-6
    inputs = torch.tensor((windows.inputs - mean) / scale, dtype=torch.float32)
    wanted = torch.tensor((change - change_mean) / change_scale, dtype=torch.float32)

    class Network(torch.nn.Module):
        def __init__(self, features: int):
            super().__init__()
            layer = torch.nn.LSTM if key == "lstm" else torch.nn.GRU
            self.recurrent = layer(features, 32, batch_first=True)
            self.output = torch.nn.Linear(32, 1)

        def forward(self, x):
            sequence, _ = self.recurrent(x)
            return self.output(sequence[:, -1]).squeeze(-1)

    network = Network(inputs.shape[2])
    optimiser = torch.optim.Adam(network.parameters(), lr=1e-3)
    loss_function = torch.nn.MSELoss()
    best_loss, best_state, waited = float("inf"), None, 0
    for _ in range(epochs):
        network.train()
        order = generator.permutation(fit)
        for start in range(0, len(order), 64):
            batch = order[start:start + 64]
            optimiser.zero_grad()
            loss = loss_function(network(inputs[batch]), wanted[batch])
            loss.backward()
            optimiser.step()
        network.eval()
        with torch.no_grad():
            check_loss = loss_function(network(inputs[check]), wanted[check]).item()
        if check_loss < best_loss - 1e-4:
            best_loss, waited = check_loss, 0
            best_state = {name: value.clone() for name, value in network.state_dict().items()}
        else:
            waited += 1
            if waited >= patience:
                break
    network.load_state_dict(best_state)
    network.eval()

    def predict(new_inputs: np.ndarray, current: np.ndarray) -> np.ndarray:
        scaled = torch.tensor((np.asarray(new_inputs) - mean) / scale, dtype=torch.float32)
        with torch.no_grad():
            change_out = network(scaled).numpy()
        return (change_out * change_scale + change_mean + np.asarray(current)).astype("float64")

    return predict
