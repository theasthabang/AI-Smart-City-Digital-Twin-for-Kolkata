from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

HERE = Path(__file__).parent
TEST_START = pd.Timestamp("2026-10-01", tz="UTC")


def load(path):
    raw = pd.read_csv(path, parse_dates=["time_utc"])
    return raw.groupby(raw["time_utc"].dt.floor("h"))["pm25"].mean().asfreq("h")  # gaps stay empty


def make_rows(series, station):
    past = pd.DataFrame({"now": series, "lag1": series.shift(1), "lag2": series.shift(2),
                         "lag24": series.shift(24),
                         "mean6": series.rolling(6, min_periods=3).mean(),
                         "mean24": series.rolling(24, min_periods=12).mean()})
    for horizon in range(1, 25):
        rows = past.copy()
        target_time = rows.index + pd.Timedelta(hours=horizon)
        ist = target_time.tz_convert("Asia/Kolkata")
        rows["station"], rows["horizon"] = station, horizon
        rows["yesterday"] = series.shift(24 - horizon)  # same clock hour, a day before the target
        rows["hour"], rows["weekday"], rows["month"] = ist.hour, ist.day_of_week, ist.month
        rows["target_time"], rows["target"] = target_time, series.shift(-horizon)
        yield rows.dropna(subset=["now", "target"])


paths = sorted((HERE / "data").glob("*.csv"))
df = pd.concat([r for i, p in enumerate(paths) for r in make_rows(load(p), i)], ignore_index=True)
features = [c for c in df.columns if c not in ("target", "target_time")]
train = df[df["target_time"] < TEST_START]
test = df[df["target_time"] >= TEST_START].dropna(subset=["yesterday", "mean24"])

params = {"objective": "mae", "learning_rate": 0.03, "num_leaves": 31,
          "min_data_in_leaf": 200, "verbosity": -1}
data = lgb.Dataset(train[features], label=train["target"], categorical_feature=["station"])
print("training...")
model = lgb.train(params, data, num_boost_round=600)

predictions = {"Same as now": test["now"], "Same hour yesterday": test["yesterday"],
               "Last 24 h average": test["mean24"], "LightGBM": model.predict(test[features])}

lines = [f"train rows: {len(train):,}   test rows: {len(test):,}",
         f"{'PM2.5 (ug/m3)':22}{'MAE':>8}{'RMSE':>8}" + "".join(f"{f'MAE {h}h':>9}" for h in (1, 6, 12, 24))]
for name, predicted in predictions.items():
    error = np.asarray(predicted) - test["target"].to_numpy()
    by_horizon = "".join(f"{np.abs(error[test['horizon'] == h]).mean():>9.1f}" for h in (1, 6, 12, 24))
    lines.append(f"{name:22}{np.abs(error).mean():>8.1f}{np.sqrt((error ** 2).mean()):>8.1f}{by_horizon}")

report = "\n".join(lines)
print(report)
(HERE / "results.txt").write_text(report, encoding="utf-8")
model.save_model(str(HERE / "model.txt"))