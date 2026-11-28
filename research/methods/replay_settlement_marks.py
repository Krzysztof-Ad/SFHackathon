"""Compare Czech auction-to-intraday marks. Pass the two OTE English workbooks."""

import sys
from datetime import datetime

import numpy as np
import pandas as pd
from openpyxl import load_workbook

from replay_spread_models import observations, price_panels


def auction_marks(paths, auction):
    """Read IDA1–3 marginal prices in EUR/MWh, omitting quarters with no cleared volume."""
    records = []
    for path in paths:
        workbook = load_workbook(path, read_only=True, data_only=True)
        for row in workbook["IDA CZ"].iter_rows(min_row=7, max_col=28, values_only=True):
            day, period = row[:2]
            if isinstance(day, datetime) and auction.index.min() <= day <= auction.index.max():
                values = [row[i] if isinstance(row[i-1], (int, float)) and row[i-1] > 0
                          else None for i in (9, 18, 27)]
                records.append((day, period, *values))
        workbook.close()
    rows = pd.DataFrame(records, columns=["day", "period", "IDA1", "IDA2", "IDA3"])
    return {mark: rows.pivot(index="day", columns="period", values=mark).reindex_like(auction)
            .apply(pd.to_numeric, errors="coerce").where(auction.notna()) for mark in rows.columns[2:]}


def report(rows, marks):
    """Print mark diagnostics and net scores for one matched set of quarter-hours."""
    for first, last in [(1, 7), (8, 10), (11, 11)]:
        test = rows[rows.index.get_level_values("day").month.isin(range(first, last + 1))]
        print(first, last, len(test), test.index.get_level_values("day").nunique())
        for mark in marks:
            target = test[mark]
            print(mark, "price/spread correlation, opposite/tied %",
                  round((target + test.DA).corr(test.IM + test.DA), 3), round(target.corr(test.IM), 3),
                  round(100 * (target * test.IM < 0).mean(), 1),
                  round(100 * (target * test.IM == 0).mean(), 1))
            for source in dict.fromkeys(["IM", mark]):
                for rule in ["mean", "week"]:
                    estimate = test[source + rule]
                    side = np.sign(estimate).where(estimate.abs() > 2, 0)
                    gross = target * side
                    mwh = side.abs().sum()
                    print(mark, source, rule, int(mwh), round(gross.sum() - 2*mwh),
                          round(gross.sum() - 10*mwh))


def run(paths):
    """Compare continuous-origin and target-specific signals on common delivery quarters."""
    da, continuous = price_panels(paths)
    original = observations(da, continuous).set_index(["day", "period"]).index
    marks = {"IM": continuous, **auction_marks(paths, da)}
    data = {"DA": da.stack()}
    for mark, prices in marks.items():
        spread = prices - da
        data[mark] = spread.stack()
        data[mark + "week"] = spread.shift(7).stack()
        data[mark + "mean"] = spread.shift(2).rolling(28, min_periods=20).mean().stack()
    rows = pd.concat(data, axis=1).reindex(original)
    for group in [["IM", "IDA1", "IDA2"], list(marks)]:
        fields = ["DA"] + [mark + suffix for mark in group for suffix in ["", "week", "mean"]]
        report(rows.loc["2026-01-01":"2026-11-25", fields].dropna(), group)


if __name__ == "__main__":
    run(sys.argv[1:])
