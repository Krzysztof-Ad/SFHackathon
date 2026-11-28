"""Compare Czech spread forecasts and position rules. Pass both OTE market workbooks."""

import argparse

import numpy as np
import pandas as pd

from replay_spread_models import observations, price_panels


def signed_trades(estimate, hurdle):
    """Return signed MWh for 1 MWh orders whose predicted spread exceeds the hurdle."""
    return np.sign(estimate).where(estimate.abs() > hurdle, 0.0)


def similar_auction_days(auction, spread):
    """Average past spread curves whose preceding auction curves resemble D−1 in €/MWh."""
    known = auction.shift(1)
    weekend = known.index.day_of_week >= 5
    candidates_ok = known.notna().all(axis=1) & spread.notna().all(axis=1)
    result = pd.DataFrame(np.nan, index=spread.index, columns=spread.columns)
    for i, day in enumerate(spread.index):
        if known.iloc[i].isna().any():
            continue
        candidates = candidates_ok & (weekend == weekend[i])
        history = known[candidates].loc[day - pd.Timedelta(days=85):day - pd.Timedelta(days=2)]
        if len(history) >= 5:
            distance = history.sub(known.iloc[i]).abs().mean(axis=1)
            result.loc[day] = spread.loc[distance.nsmallest(5).index].mean()
    return result


def estimates(auction, intraday, eligible):
    """Build forecast panels and select the daily expert using scores released through D−2."""
    spread = intraday - auction
    past = spread.shift(2)
    slow = past.rolling(28, min_periods=20).mean()
    week = spread.shift(7)
    level = past.mean(axis=1).rolling(4, min_periods=2).mean()
    calendar = slow.copy()
    for weekend in (False, True):
        group = pd.Series((spread.index.day_of_week >= 5) == weekend, index=spread.index)
        same_type = spread.where(group, axis=0).shift(2).rolling(56, min_periods=5).mean()
        calendar.loc[group] = (same_type.loc[group] + slow.loc[group]) / 2

    def trailing_cash(signal):
        trades = signed_trades(signal, 2)
        daily = (trades * spread - 2 * trades.abs()).where(eligible).sum(axis=1, min_count=1)
        return daily.shift(2).rolling(14, min_periods=1).sum()

    choose_week = trailing_cash(week) > trailing_cash(slow)
    return {
        "slot": slow, "week": week,
        "level_shape": slow.sub(slow.mean(axis=1), axis=0).add(level, axis=0),
        "median": past.rolling(28, min_periods=20).median(),
        "recent": past.ewm(halflife=7, min_periods=20, adjust=True).mean(),
        "calendar": calendar, "analog": similar_auction_days(auction, spread),
        "blend": (slow + week) / 2, "adaptive": slow.where(~choose_week, week, axis=0),
    }


def neutral_pairs(signal, hurdle):
    """Buy and sell equal counts of up to 12 quarters each, breaking ties by delivery time."""
    buys = signal > hurdle
    sells = signal < -hurdle
    count = pd.concat([buys.sum(axis=1), sells.sum(axis=1)], axis=1).min(axis=1).clip(upper=12)
    high = signal.rank(axis=1, method="first", ascending=False).le(count, axis=0)
    low = signal.rank(axis=1, method="first", ascending=True).le(count, axis=0)
    return (buys & high).astype(int) - (sells & low).astype(int)


def positions(signals, hurdle):
    """Apply a common entry hurdle plus agreement and delivery-day neutral constraints."""
    result = {name: signed_trades(value, hurdle) for name, value in signals.items()}
    slot = result["slot"]
    result["agreement"] = slot.where(slot == result["week"], 0)
    result["pairs_level"] = neutral_pairs(signals["level_shape"], hurdle)
    result["pairs_slot"] = neutral_pairs(signals["slot"], hurdle)
    # Post-comparison control: same ex-ante daily MWh as the slot pairs, unrestricted sides.
    daily_count = result["pairs_slot"].abs().sum(axis=1)
    ranked = signals["slot"].abs().rank(axis=1, ascending=False, method="first")
    result["same_volume"] = slot.where(ranked.le(daily_count, axis=0), 0)
    for name, size in [("flat", 0), ("buy", 1), ("sell", -1)]:
        result[name] = pd.DataFrame(size, index=slot.index, columns=slot.columns)
    return result


def block_interval(daily):
    """Resample paired net differences in consecutive 7-day blocks, reporting €/day."""
    blocks = [daily.iloc[i:i + 7].to_numpy() for i in range(len(daily) - 6)
              if (daily.index[i + 6] - daily.index[i]).days == 6]
    rng = np.random.default_rng(17)
    choices = rng.integers(len(blocks), size=(10000, (len(daily) + 6) // 7))
    draws = np.array(blocks)[choices].reshape(len(choices), -1)[:, :len(daily)]
    return np.quantile(draws.mean(axis=1), [0.025, 0.975])


def report(spread, eligible, trades, higher_hurdle, start, end):
    """Score a fixed window on common quarters and print cash and daily risk diagnostics."""
    mask = eligible.loc[start:end]
    mask = mask[mask.any(axis=1)]
    mark = spread.loc[mask.index].where(mask)
    rows = []
    daily = {}
    for name, panel in trades.items():
        position = panel.loc[mask.index].where(mask, 0)
        high = higher_hurdle[name].loc[mask.index].where(mask, 0)
        gross = position * mark
        volume = position.abs().to_numpy().sum()
        pnl = (gross - 2 * position.abs()).sum(axis=1)
        daily[name] = pnl
        cumulative = pnl.cumsum()
        drawdown = (cumulative.cummax().clip(lower=0) - cumulative).max()
        rows.append(dict(policy=name, MWh=volume, net2=pnl.sum(), per_MWh=pnl.sum()/volume if volume else 0,
                         net10=pnl.sum()-8*volume, hurdle10=(high*mark-10*high.abs()).sum().sum(),
                         worst=pnl.min(), drawdown=drawdown, winning_days=(pnl > 0).sum()))
    print(start, end, "days", len(mask), "quarters", int(mask.sum().sum()))
    print(pd.DataFrame(rows).set_index("policy").round(2).to_string())
    paired = daily["level_shape"] - daily["slot"]
    print("Primary minus slot EUR/day and week-block percentiles:",
          round(paired.mean(), 2), block_interval(paired).round(2))
    monthly = pd.DataFrame(daily).groupby(mask.index.to_period("M")).sum()
    print("Monthly net at EUR 2:")
    print(monthly.round(2).to_string())


def save_figure(path, spread, eligible, trades):
    """Plot cumulative daily mark-based cash in thousands of euros under both costs."""
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt

    series = [("slot", "Four-week mean", "#366b9c"), ("median", "Four-week median", "#c25c24"),
              ("pairs_slot", "Energy-neutral pairs", "#116b52"), ("week", "Previous week", "#75678c")]
    selected = eligible.loc["2026-01-01":"2026-11-25"]
    selected = selected[selected.any(axis=1)]
    marks = spread.loc[selected.index]
    fig, axes = plt.subplots(2, 1, figsize=(9, 6), sharex=True)
    for ax, cost in zip(axes, (2, 10)):
        for key, label, color in series:
            p = trades[key].loc[selected.index]
            cash = (p * marks - cost * p.abs()).where(selected).sum(axis=1)
            ax.plot(cash.index, cash.cumsum() / 1000, label=label, color=color, linewidth=1.8)
        ax.axhline(0, color="gray", linewidth=.7)
        ax.set_title(f"€{cost}/MWh combined cost", loc="left", fontsize=11)
        ax.set_ylabel("Net cash (€k)")
        ax.grid(axis="y", alpha=.2)
        ax.spines[["top", "right"]].set_visible(False)
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    fig.suptitle("Czech auction-to-intraday strategies, January–November 2026", fontsize=14)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="lower center", ncol=4, frameon=False)
    fig.tight_layout(rect=(0, .06, 1, .96))
    fig.savefig(path, dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbooks", nargs=2)
    parser.add_argument("--figure", help="Optional output path for a cumulative net cash chart")
    args = parser.parse_args()
    auction, intraday = price_panels(args.workbooks)
    rows = observations(auction, intraday)
    eligible = rows.pivot(index="day", columns="period", values="spread").reindex_like(auction).notna()
    signals = estimates(auction, intraday, eligible)
    periods = [("2026-01-01", "2026-07-31"), ("2026-08-01", "2026-10-31"),
               ("2026-11-02", "2026-11-25")]
    common = eligible.copy()
    for signal in signals.values():
        common &= signal.notna()
    for start, end in periods:
        if not common.loc[start:end].equals(eligible.loc[start:end]):
            raise ValueError("At least one candidate lacks a prediction on the common sample.")
    trades = positions(signals, 2)
    high = positions(signals, 10)
    for start, end in periods:
        report(intraday - auction, common, trades, high, start, end)
    if args.figure:
        save_figure(args.figure, intraday - auction, common, trades)
