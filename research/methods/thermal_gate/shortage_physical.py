"""Forecast daily physical imbalance magnitudes, then calibrate an event probability on chronological predictions."""

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge, LogisticRegression
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import brier_score_loss, roc_auc_score
from candidate import frozen_training, gates
from frozen import DATA, load_model
from physical import error
from shortage import daily_features, target, OUT


def estimation():
    """Return four daily-error estimators and the probability calibration fitted to past validation blocks only."""
    h, _ = frozen_training("physical")
    x = daily_features(h)
    g = error(h).groupby(h.index.normalize())
    errors = g.mean().where(g.count() == 24).dropna()
    spread = target(h).reindex(errors.index).dropna()
    x = x.loc[spread.index]
    errors = errors.loc[x.index]
    law = load_model("physical.pkl")[0]
    # The same regularization serves all four MW targets. Each fold holds back its immediate previous day.
    model = make_pipeline(
        SimpleImputer(strategy="median", keep_empty_features=True),
        StandardScaler(),
        Ridge(alpha=100),
    )
    scores = np.full(len(x), np.nan)
    for fit_rows, unseen in TimeSeriesSplit(n_splits=5, gap=1).split(x):
        model.fit(x.iloc[fit_rows], errors.iloc[fit_rows])
        estimated = pd.DataFrame(model.predict(x.iloc[unseen]), columns=errors.columns)
        scores[unseen] = law.predict(estimated)
    used = np.isfinite(scores)
    calibration = LogisticRegression().fit(scores[used, None], spread.iloc[used] > 0)
    model.fit(x, errors)
    return model, law, calibration


def compare():
    """Score the physically calibrated forecast against unchanged direct-logistic probabilities on identical days."""
    model, law, calibration = estimation()
    h, _ = gates()
    all_x = daily_features(h)
    direct = (
        pd.read_parquet(OUT / "retrospective.parquet")
        .loc["2025-04-01":"2025-06-30"]
        .copy()
    )
    blocks = []
    for day in direct.index:
        path = DATA / "gate-inputs" / f"hourly-{day.date()}.parquet"
        xx = (
            daily_features(pd.read_parquet(path)).loc[[day]]
            if path.exists()
            else all_x.loc[[day]]
        )
        blocks.append(xx)
    x = pd.concat(blocks)
    physical = pd.DataFrame(
        model.predict(x), columns=["load", "wind", "solar", "th"], index=x.index
    )
    direct["predicted_spread_from_physical"] = law.predict(physical)
    direct["physical_p"] = calibration.predict_proba(
        direct[["predicted_spread_from_physical"]].to_numpy()
    )[:, 1]
    direct.to_parquet(OUT / "physical-calibration.parquet")
    print(
        "OOF probability intercept and slope",
        float(calibration.intercept_[0]),
        float(calibration.coef_[0, 0]),
    )
    for name, block in [
        *direct.groupby(direct.index.strftime("%Y-%m")),
        ("all", direct),
    ]:
        obs = block.avg_spread > 0
        print(
            name,
            len(block),
            "AUC direct / physical; Brier direct / physical; correlation direct / physical",
            np.round(
                [
                    roc_auc_score(obs, block.p),
                    roc_auc_score(obs, block.physical_p),
                    brier_score_loss(obs, block.p),
                    brier_score_loss(obs, block.physical_p),
                    block.p.corr(block.avg_spread),
                    block.physical_p.corr(block.avg_spread),
                ],
                4,
            ),
        )
    print("component daily RMSE MW")
    realized = error(h).groupby(h.index.normalize()).mean().reindex(physical.index)
    print(np.sqrt(((realized - physical) ** 2).mean()).round())
    for threshold in [0.5, 0.65]:
        pick = direct[direct.physical_p > threshold]
        print(
            threshold,
            len(pick),
            "positive, severe, average spread",
            int((pick.avg_spread > 0).sum()),
            int((pick.avg_spread >= 20).sum()),
            round(pick.avg_spread.mean(), 2),
        )


if __name__ == "__main__":
    compare()
