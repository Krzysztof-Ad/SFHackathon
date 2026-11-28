"""Grade the predeclared upward-only €7.50 extension using the two existing signed hourly ladders."""

import argparse
import hashlib
import json

import numpy as np
import pandas as pd

from dose import OUT, V5, prices

FIRST = "2025-10-05"
REGISTERED = pd.Timestamp("2026-11-28T23:32:40.752044Z")


def run(prospective):
    """Choose the full ladder using gate-known inside-buy limits, then pair its released EUR with both symmetric doses."""
    if (
        prospective
        and hashlib.sha256(
            (OUT / "asymmetric-registration.json").read_bytes()
        ).hexdigest()
        != "54c3b4106318b5cec24515dff06dc1df834d0bcd25d56150c3a3adad5c94c7a5"
    ):
        raise ValueError("The prospective asymmetric registration has changed")
    mode = "prospective" if prospective else "reconstructed"
    fp = OUT / f"score-{mode}.parquet"
    if not fp.exists():
        return
    f = pd.read_parquet(fp)
    grid = f.t.dt.normalize().unique()
    picked = []
    for d in sorted(grid):
        day = str(d.date())
        if prospective:
            if day < FIRST:
                continue
            rx = json.loads((OUT / f"{day}.json").read_text())
            if rx["status"] != "captured":
                continue
            opened = pd.Timestamp(rx["server_after_book"])
            path = OUT / f"orders-{day}.parquet"
            if (
                not REGISTERED < opened < pd.Timestamp(rx["deadline"])
                or hashlib.sha256(path.read_bytes()).hexdigest() != rx["orders_sha256"]
            ):
                raise ValueError(
                    "The signed comparison must follow registration and precede the same round deadline"
                )
            q = pd.read_parquet(path)
        else:
            rx = json.loads((V5 / f"{day}.json").read_text())
            q = prices(day, rx, False)[0]
        best = q.xs(0, level="rung")
        for t, row in best.iterrows():
            picked.append((t, "cap75" if row.cap75_buy > row.cap5_buy else "cap5"))
    if not picked:
        print("No graded signed triple after the asymmetric registration")
        return
    choices = pd.DataFrame(picked, columns=["t", "policy"])
    selected = choices.merge(f, on=["t", "policy"], how="left", validate="one_to_one")
    selected["policy"] = "up75_down5"
    scored = pd.concat([f[f.t.isin(choices.t)], selected], ignore_index=True)
    daily = scored.pivot_table(
        index=scored.t.dt.normalize(), columns="policy", values="cash", aggfunc="sum"
    )
    daily.to_parquet(OUT / f"asymmetric-{mode}.parquet")
    for label, x in [("all", daily), ("Sept10+", daily.loc["2025-09-10":])]:
        if x.empty:
            continue
        h = (len(x) + 1) // 2
        for a in ["cap5", "cap75", "native"]:
            d = x.up75_down5 - x[a]
            print(
                label,
                len(x),
                x.index.min().date(),
                x.index.max().date(),
                "vs",
                a,
                "edge/early/late/less best/median/wins/worst relative/worst absolute",
                np.round(
                    [
                        d.sum(),
                        d.iloc[:h].sum(),
                        d.iloc[h:].sum(),
                        d.sum() - d.max(),
                        d.median(),
                        (d > 0).sum(),
                        d.min(),
                        x.up75_down5.min(),
                    ],
                    2,
                ),
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--prospective", action="store_true")
    run(p.parse_args().prospective)
