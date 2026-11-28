"""One-row reconstruction of Karol's fixed April DA correction, V4+25% trail and hybrid. Read-only."""

import pickle, sqlite3, sys
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.base import clone
from threadpoolctl import threadpool_limits
from frozen import DATA, MODELS, load_model, pinned_strategy

v = pinned_strategy("v4")
from ledger import LiveMarketStore

ROOT = DATA
ARCHIVE = next(v.CACHE.glob("*/manifest.json")).parent
STATE = Path.home() / ".local/state/sfhackathon/live"
DAY = pd.Timedelta(days=1)
HOUR = pd.Timedelta(hours=1)
CUT = pd.Timestamp("2025-03-31T12:00Z")


def db():
    """Open the live ledger in SQLite read-only mode."""
    return sqlite3.connect((STATE / "ledger.sqlite3").as_uri() + "?mode=ro", uri=True)


def gates():
    """Build delivery-indexed gate features from archived releases, applying quote-time cutoffs."""
    hist = v.indexed(pd.read_parquet(ARCHIVE / "prices_hourly"))
    with db() as c:
        c.execute("BEGIN")
        st = LiveMarketStore.__new__(LiveMarketStore)
        st._db = c
        st._base_revisions = pd.read_parquet(ARCHIVE / "revisions_hourly_v3.parquet")
        lv = st._load_live_from_db()
        rev = st._load_revisions_from_db()
        ledger = pd.read_sql("select * from live_commodities", c)
    # Prefer the released live row on the archive boundary before sorting.
    h = pd.concat([hist, lv])
    h = h[~h.index.duplicated(keep="last")].sort_index()
    # The ledger's last stored vintage is useful when it predates the historical gate.
    quote_sources = [pd.read_parquet(ARCHIVE / "commodity_quotes"), ledger]
    quote_sources.extend(
        pd.read_parquet(p) for p in sorted(ROOT.glob("quotes-*.parquet"))
    )
    latest = prompt(pd.concat(quote_sources, ignore_index=True))
    for name in v.COMMODITIES:
        h[name] = latest[name].reindex(h.index.normalize()).to_numpy()
    return v.attach_revisions(h, rev), latest


def prompt(raw):
    """Choose the last exact-maturity quote published by each simulated gate."""
    q = raw[["commodity", "delivery_date", "trade_date", "price"]].copy()
    for k in ["delivery_date", "trade_date"]:
        q[k] = pd.to_datetime(q[k], utc=True, format="mixed")
    q = q[q.trade_date <= q.delivery_date - 12 * HOUR]
    q = q.sort_values("trade_date").drop_duplicates(
        ["commodity", "delivery_date"], keep="last"
    )
    return q.pivot(index="delivery_date", columns="commodity", values="price")


def add_merit(xd, quotes):
    """Extend the clearing-price inputs with fuel-cost hinges and dated weekly changes."""
    x = xd.copy()
    x["gas_mc"] = 1.69 * x.gas + 0.33 * x.co2
    x["fuel_switch"] = x.gas_mc - x.coal_mc
    for name, threshold in [("low", 0.21), ("mid", 0.40), ("high", 0.53)]:
        hinge = (x.util - threshold).clip(lower=0)
        x["u_" + name] = hinge
        for fuel in ["gas", "coal", "co2"]:
            x["u_" + name + "_" + fuel] = hinge * x[fuel]
    for name in v.COMMODITIES:
        x[name + "_d7"] = (
            x[name] - quotes[name].reindex(x.index.normalize() - 7 * DAY).to_numpy()
        )
    return x


def frozen_training(kind):
    """Read the gate-aligned training panel and prompt vintages used by the frozen April models."""
    h = pd.read_parquet(MODELS / f"training-{kind}-gates.parquet")
    q = pd.read_parquet(MODELS / "training-prompt.parquet")
    if h.index.max() >= CUT or not h.index.is_unique:
        raise ValueError("Training rows extend beyond the fixed March cutoff")
    return h, q


def fit_prices(train, q):
    """Fit uncorrected clearing prices and V4 spread on the supplied gate-aligned released labels."""
    with threadpool_limits(limits=1):
        v4 = v.fit_settlement(train)
        x = add_merit(v.build_feature_matrices(train, train)[0], q)
        ridge = clone(v4.da_ridge).fit(x, train[v.CLEAR])
        tree = clone(v4.da_hgb).fit(x, train[v.CLEAR] - ridge.predict(x))
    return v4, ridge, tree


def train():
    h, q = frozen_training("da")
    train = h.loc[h.index < CUT].dropna(subset=[v.CLEAR, v.SETTLE])
    (ROOT / "model-refit.pkl").write_bytes(pickle.dumps(fit_prices(train, q)))
    print("trained", len(train), train.index.max(), flush=True)


def predict(h, q, idx, model, caps=None):
    """Predict a day using a fixed fit and only the immediately preceding eligible outcomes."""
    day = idx[0].normalize()
    ctx = h[(h.index >= day - 45 * DAY) & (h.index < day)].copy()
    late = ctx.index >= day - 12 * HOUR
    ctx.loc[
        late, [v.SETTLE, "demand_mw", "wind_mw", "solar_mw", "thermal_available_mw"]
    ] = np.nan
    ev = h.reindex(idx)
    v4, ridge, tree = model
    ev_da, sp, util = v.predict_components(v4, ev, ctx)
    # Static residuals by UTC product, estimated from preceding D-1..D-7 DA prices.
    recent = ctx[ctx.index >= day - 7 * DAY]
    combined = pd.concat([recent, ev])
    xd = add_merit(v.build_feature_matrices(combined, pd.concat([ctx, ev]))[0], q)
    static = pd.Series(ridge.predict(xd) + tree.predict(xd), index=xd.index)
    residual = recent[v.CLEAR] - static.reindex(recent.index)
    corr = 0.65 * (
        0.5
        * residual[residual.index >= day - 3 * DAY]
        .groupby(residual[residual.index >= day - 3 * DAY].index.hour)
        .mean()
        + 0.5 * residual.groupby(residual.index.hour).mean()
    )
    da = static.reindex(idx).to_numpy() + corr.reindex(idx.hour).fillna(0).to_numpy()
    gate = day - 12 * HOUR
    released = ctx[(ctx.index >= gate - DAY) & (ctx.index < gate)]
    trailing = (released[v.SETTLE] - released[v.CLEAR]).mean()
    spmix = 0.75 * sp + 0.25 * trailing if np.isfinite(trailing) else sp
    center = da + np.clip(2 * spmix, -35, 35)
    half = 10 + 5 * np.array([v._regime_lambda(u) for u in util]) * 10
    floor, ceil = (
        (-500.0, 1200.0)
        if caps is None
        else (caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"])
    )
    return pd.DataFrame(
        dict(
            buy_limit=np.clip(center - half, floor, ceil).round(4),
            sell_limit=np.clip(center + half, floor, ceil).round(4),
            da=da,
            da_static=static.reindex(idx),
            da4=ev_da,
            spmix=spmix,
            sp4=sp,
            trail=trailing,
            trail_hours=released[v.SETTLE].count(),
        ),
        index=idx,
    )


def offline():
    h, q = gates()
    model = load_model("model.pkl")
    holdout = h[(h.index >= "2025-04-12") & (h.index < "2025-05-11")]
    days = holdout.groupby(holdout.index.normalize())[v.SETTLE].count()
    with threadpool_limits(limits=1):
        books = [
            predict(h, q, h.index[(h.index >= day) & (h.index < day + DAY)], model)
            for day in days[days == 24].index
        ]
    f = pd.concat(books)
    f.to_parquet(ROOT / "reconstructed.parquet")
    print("generated", len(f), f.index.min(), f.index.max(), flush=True)


if __name__ == "__main__":
    {"train": train, "offline": offline}[sys.argv[1]]()
