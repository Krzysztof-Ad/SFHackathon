"""Estimate a full settlement day from six four-hour gate forecast blocks."""

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def day_design(hourly):
    """Build one row per UTC gate with daily forecast profiles and already released hours."""
    daylight = pd.DataFrame(index=hourly.index)
    for tech in ("load", "solar", "wind"):
        cols = [f"{tech}_forecaster_{i}" for i in range(1, 5)]
        outlook = hourly[cols]
        center = outlook.mean(axis=1)
        daylight[tech] = center
        for i, col in enumerate(cols[:3]):
            daylight[f"{tech}_bias_{i}"] = outlook[col] - center
        daylight[f"{tech}_revision"] = hourly[f"rev_{tech}_1_9"]
    daylight["thermal"] = hourly["thermal_announced_mw"]
    for field in ("gas", "coal", "co2"):
        daylight[field] = hourly[field]
    day = hourly.index.normalize()
    blocks = daylight.groupby([day, hourly.index.hour // 4]).mean().unstack()
    blocks.columns = [f"{name}_{slot}" for name,slot in blocks.columns]
    blocks["weekend"] = blocks.index.dayofweek >= 5
    angle = 2*np.pi*blocks.index.dayofyear/365.25
    blocks["sin_year"], blocks["cos_year"] = np.sin(angle), np.cos(angle)
    for name, hourly_values in (("settlement", hourly.settlement), ("spread", hourly.settlement-hourly.clearing)):
        for block in range(6):
            values = hourly_values[hourly.index.hour // 4 == block]
            # D-1 through 11 UTC and D-2 afternoon make up the last full 24 hours.
            previous = values.groupby(values.index.normalize()).mean()
            delay = 1 if block < 3 else 2
            blocks[f"{name}_b{block}"] = previous.shift(freq=f"{delay}D").reindex(blocks.index)
    return blocks


def fit_predict(features, settlements, dates):
    """Predict 24 EUR/MWh settlements per day from up to 540 previously finished days."""
    cutoff = dates[0] - pd.Timedelta(days=2)
    train = settlements.loc[cutoff-pd.Timedelta(days=539):cutoff].dropna()
    dates_train = features.index.intersection(train.index)
    pipe = make_pipeline(SimpleImputer(strategy="median",keep_empty_features=True),
                         StandardScaler(), Ridge(alpha=200))
    pipe.fit(features.loc[dates_train], train.loc[dates_train].clip(-300,600))
    return pipe.predict(features.loc[dates])


def blended_limits(predicted_settlement, original_bids, original_asks, floor, cap):
    """Move both one-row V3 limits halfway toward predicted settlement, in EUR/MWh."""
    center = (original_bids + original_asks) / 2
    adjustment = (predicted_settlement - center) / 2
    return (np.round(np.clip(original_bids + adjustment, floor, cap), 4),
            np.round(np.clip(original_asks + adjustment, floor, cap), 4))
