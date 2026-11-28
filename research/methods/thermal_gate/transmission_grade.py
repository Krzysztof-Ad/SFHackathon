"""Pair the conditional curve replay against both native same-hour baselines for the two fixed windows."""

import json
import numpy as np
import pandas as pd
from sklearn.metrics import r2_score
from candidate import gates
from frozen import DATA, load_model
from physical import error
from transmission import features


def curves(path, name):
    """Return each hourly curve replay with its settlement, clearing, and signed filled MWh."""
    data = pd.read_parquet(path)
    return (
        data[(data.method == "curves") & (data.name == name)]
        .set_index("t")
        .sort_index()
    )


def report():
    """Print full-window and half-window P&L, worst day, delta concentration, correlation and loss stress."""
    alt = curves(DATA / "transmission/scores-history.parquet", "physical")
    quotes = pd.read_parquet(DATA / "transmission/reconstructed.parquet")
    conditional = alt.pnl.rename("conditional")
    cond_cost = alt.mwh
    market, _ = gates()
    original_law = load_model("physical.pkl")[0]
    response = json.loads((DATA / "transmission/response.json").read_text())
    for mode, section in [("history", "2025-04-12"), ("forward", "2025-06-02")]:
        native = curves(DATA / f"scores-{mode}.parquet", "physical")
        v3 = curves(DATA / f"scores-{mode}.parquet", "v3")
        idx = native.index.intersection(alt.index)
        if mode == "forward":
            idx = idx[idx >= section]
        h = (
            pd.concat(
                [conditional, native.pnl.rename("native"), v3.pnl.rename("v3")], axis=1
            )
            .loc[idx]
            .dropna()
        )
        if not (h.groupby(h.index.normalize()).size() == 24).all():
            raise ValueError("Partial delivery day")
        d = h.groupby(h.index.normalize()).sum()
        print(mode, len(d), str(d.index.min().date()), str(d.index.max().date()))
        for name in d:
            x = d[name]
            a, b = np.array_split(x.to_numpy(), 2)
            diff = x - d.native
            print(
                name,
                "total, early, late, worst, median, vs_native, vs_native_ex_best, wins, ties",
                np.round(
                    [
                        x.sum(),
                        a.sum(),
                        b.sum(),
                        x.min(),
                        x.median(),
                        diff.sum(),
                        diff.sum() - diff.max(),
                        (diff > 0.01).sum(),
                        (diff.abs() <= 0.01).sum(),
                    ],
                    2,
                ),
            )
        z = quotes.loc[h.index]
        spread = native.settlement.reindex(h.index) - native.da.reindex(h.index)
        print(
            "correlation native, conditional",
            round(spread.corr(z.native_sp2), 4),
            round(spread.corr(z.sp2), 4),
            "stress5 conditional minus native",
            round(
                (
                    h.conditional
                    - h.native
                    - 5 * (cond_cost.reindex(h.index) - native.mwh.reindex(h.index))
                ).sum(),
                2,
            ),
        )
        # Publication of the four actual errors follows the settlement. This block is diagnostic only.
        ev = market.loc[h.index]
        actual = error(ev).dropna()
        y = spread.reindex(actual.index)
        oracle = original_law.predict(actual)
        conditional_oracle = (
            features(ev.loc[actual.index], actual) @ pd.Series(response["coefficients"])
            + response["intercept"]
        )
        print(
            "oracle native/conditional R2; gate physical-only R2; oracle/gate physical-only RMSE",
            np.round(
                [
                    r2_score(y, oracle),
                    r2_score(y, conditional_oracle),
                    r2_score(y, z.loc[actual.index, "sp2physical"]),
                    np.sqrt(np.mean((y - oracle) ** 2)),
                    np.sqrt(np.mean((y - z.loc[actual.index, "sp2physical"]) ** 2)),
                ],
                4,
            ),
        )
        for label, mask in [
            ("floor", z.floor == 1),
            ("sunset", z.sunset == 1),
            ("other", (z.floor + z.sunset) == 0),
        ]:
            print(
                label,
                "hours, delta, spread-MAE delta",
                int(mask.sum()),
                round((h.conditional - h.native)[mask].sum(), 2),
                round(
                    ((z.sp2 - spread).abs() - (z.native_sp2 - spread).abs())[
                        mask
                    ].mean(),
                    3,
                ),
            )


if __name__ == "__main__":
    report()
