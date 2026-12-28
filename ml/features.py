"""Features shared by train.py and predict.py, so the two can never differ."""
import pandas as pd

FEATURES = ["now", "lag1", "lag2", "lag24", "mean6", "mean24",
            "station", "horizon", "yesterday", "hour", "weekday", "month"]


def to_series(frame):
    """time_utc + pm25 rows -> one value per hour. Gaps stay empty."""
    times = pd.to_datetime(frame["time_utc"], utc=True)
    return frame.groupby(times.dt.floor("h"))["pm25"].mean().asfreq("h")


def make_rows(series, station):
    """One row per (time, horizon 1..24). 'target' is empty when the future is unknown."""
    past = pd.DataFrame({"now": series, "lag1": series.shift(1), "lag2": series.shift(2),
                         "lag24": series.shift(24),
                         "mean6": series.rolling(6, min_periods=3).mean(),
                         "mean24": series.rolling(24, min_periods=12).mean()})
    frames = []
    for horizon in range(1, 25):
        rows = past.copy()
        target_time = rows.index + pd.Timedelta(hours=horizon)
        ist = target_time.tz_convert("Asia/Kolkata")
        rows["station"], rows["horizon"] = station, horizon
        rows["yesterday"] = series.shift(24 - horizon)  # same clock hour, a day before the target
        rows["hour"], rows["weekday"], rows["month"] = ist.hour, ist.day_of_week, ist.month
        rows["target_time"], rows["target"] = target_time, series.shift(-horizon)
        frames.append(rows)
    return pd.concat(frames)