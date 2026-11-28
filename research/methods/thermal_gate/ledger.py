"""Read-only market and revision loaders copied from f0b3bba:src/live.py."""

import json
import pandas as pd

CLEAR, SETTLE = "day_ahead_price_eur_mwh", "realised_price_eur_mwh"


class LiveMarketStore:
    def _load_revisions_from_db(self) -> pd.DataFrame:
        merged = self._base_revisions.copy()
        rows = self._db.execute(
            "SELECT delivery_utc, rev_json FROM live_revisions"
        ).fetchall()
        if not rows:
            return merged
        recs = []
        for ts, js in rows:
            d = json.loads(js)
            d["delivery_utc"] = ts
            recs.append(d)
        ldf = pd.DataFrame(recs)
        ldf["delivery_utc"] = pd.to_datetime(ldf["delivery_utc"], utc=True)
        ldf = (
            ldf.drop_duplicates("delivery_utc", keep="last")
            .set_index("delivery_utc")
            .sort_index()
        )
        combined = pd.concat([merged, ldf], axis=0, sort=False)
        return combined[~combined.index.duplicated(keep="last")].sort_index()

    def _load_live_from_db(self) -> pd.DataFrame:
        rows = self._db.execute("""
            SELECT delivery_utc, day_ahead, settlement, realised_available, outlook_json,
                   demand_mw, wind_mw, solar_mw, thermal_available_mw
            FROM live_market
            WHERE voided_by IS NULL AND day_ahead IS NOT NULL
            ORDER BY delivery_utc
        """).fetchall()
        if not rows:
            return pd.DataFrame()
        records = []
        for ts, da, settle, rel, outlook_json, dem, wnd, sol, th in rows:
            rec = json.loads(outlook_json)
            rec["delivery_utc"] = ts
            rec[CLEAR] = float(da)
            rec[SETTLE] = (
                float(settle) if (rel and settle is not None) else float("nan")
            )
            rec["demand_mw"] = float(dem) if (rel and dem is not None) else float("nan")
            rec["wind_mw"] = float(wnd) if (rel and wnd is not None) else float("nan")
            rec["solar_mw"] = float(sol) if (rel and sol is not None) else float("nan")
            rec["thermal_available_mw"] = (
                float(th) if (rel and th is not None) else float("nan")
            )
            records.append(rec)
        df = pd.DataFrame(records)
        df["delivery_utc"] = pd.to_datetime(df["delivery_utc"], utc=True)
        return (
            df.drop_duplicates(subset=["delivery_utc"], keep="last")
            .set_index("delivery_utc")
            .sort_index()
        )
