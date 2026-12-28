import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from features import FEATURES, make_rows, to_series

HERE = Path(__file__).parent
VALID_START = pd.Timestamp("2026-09-01", tz="UTC")  # used to choose the version
TEST_START = pd.Timestamp("2026-10-01", tz="UTC")   # used only for the final report
PARAMS = {"objective": "mae", "learning_rate": 0.03, "num_leaves": 31,
          "min_data_in_leaf": 200, "verbosity": -1}


def fit(rows, mode):
    label = rows["target"] - rows["now"] if mode == "change" else rows["target"]
    data = lgb.Dataset(rows[FEATURES], label=label, categorical_feature=["station"])
    return lgb.train(PARAMS, data, num_boost_round=600)


def predict(model, rows, mode):
    out = model.predict(rows[FEATURES])
    if mode == "change":
        out = out + rows["now"].to_numpy()
    return np.clip(out, 0, None)


def mae(predicted, rows):
    return np.abs(np.asarray(predicted) - rows["target"].to_numpy()).mean()


paths = sorted((HERE / "data").glob("*.csv"))
df = pd.concat([make_rows(to_series(pd.read_csv(p)), i) for i, p in enumerate(paths)], ignore_index=True)
df = df.dropna(subset=["now", "target"])

# 1. choose the version on September
early = df[df["target_time"] < VALID_START]
valid = df[(df["target_time"] >= VALID_START) & (df["target_time"] < TEST_START)]
scores, errors = {}, {}
for mode in ("level", "change"):
    print(f"checking '{mode}' version...")
    predicted = predict(fit(early, mode), valid, mode)
    scores[mode] = mae(predicted, valid)
    errors[mode] = pd.Series(valid["target"].to_numpy() - predicted, index=valid["horizon"].to_numpy())
best = min(scores, key=scores.get)

# 2. retrain on everything before the test period, then test once
model = fit(df[df["target_time"] < TEST_START], best)
test = df[df["target_time"] >= TEST_START].dropna(subset=["yesterday", "mean24"])
predictions = {"Same as now": test["now"], "Same hour yesterday": test["yesterday"],
               "Last 24 h average": test["mean24"], "LightGBM": predict(model, test, best)}

lines = [f"September MAE: level {scores['level']:.2f}, change {scores['change']:.2f} -> using '{best}'",
         f"{'PM2.5 test (ug/m3)':22}{'MAE':>8}{'RMSE':>8}" + "".join(f"{f'MAE {h}h':>9}" for h in (1, 6, 12, 24))]
for name, predicted in predictions.items():
    error = np.asarray(predicted) - test["target"].to_numpy()
    by_h = "".join(f"{np.abs(error[test['horizon'] == h]).mean():>9.1f}" for h in (1, 6, 12, 24))
    lines.append(f"{name:22}{np.abs(error).mean():>8.1f}{np.sqrt((error ** 2).mean()):>8.1f}{by_h}")
report = "\n".join(lines)
print(report)
(HERE / "results.txt").write_text(report, encoding="utf-8")

# 3. save what predict.py needs (the range comes from September errors)
band = errors[best].groupby(level=0).quantile([0.1, 0.9]).unstack()
model.save_model(str(HERE / "model.txt"))
meta = {"mode": best, "stations": [p.stem for p in paths],
        "low": band[0.1].tolist(), "high": band[0.9].tolist()}
(HERE / "model_meta.json").write_text(json.dumps(meta), encoding="utf-8")