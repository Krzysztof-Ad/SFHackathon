"""Read the team's released cumulative P&L and fills for one auction round."""

import argparse
import sqlite3
from contextlib import closing
from datetime import timezone
from uuid import UUID

from sf_hackathon_client import APIError

from sfhackathon import connect
from sfhackathon.live import STATE


def last_accepted_round() -> str | None:
    """Return the most recent accepted round UUID in the local writer ledger."""
    ledger = STATE / "ledger.sqlite3"
    if not ledger.exists():
        return None
    with closing(sqlite3.connect(f"{ledger.as_uri()}?mode=ro", uri=True)) as db:
        row = db.execute("SELECT round_id FROM rounds WHERE state='accepted' ORDER BY rowid DESC LIMIT 1").fetchone()
    return row[0] if row else None


def amount(value: float | None) -> str:
    """Format a monetary value to two decimals and use a dash for missing values."""
    return "—" if value is None else f"{value:,.2f}"


def print_round(result):
    """Print the released round score and the orders that filled."""
    print(f"Round {result['round_id']} · book revision {result['revision']}")
    if result.get("voided_by"):
        print("Round voided.")
        return

    score = result["score"]
    if score is None:
        print("Round results pending.")
        return
    complete = "complete" if score["pnl_complete"] else "partial release"
    print(f"Round released P&L {amount(score['released_pnl_eur'])} EUR ({complete}) · "
          f"{score['traded_mwh']:g} MWh traded")
    fills = [order for order in result["orders"] if order["filled_mw"]]
    if not fills:
        print("No fills reported.")
        return

    print(f"{'Delivery UTC':16} {'Side':4} {'Fill MW':>9} {'Cleared EUR/MWh':>16} "
          f"{'Realised EUR/MWh':>17} {'P&L EUR':>11}")
    for order in fills:
        delivery = order["delivery_utc"].astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M")
        pnl = order["pnl_eur"] if order["pnl_available"] else None
        print(f"{delivery:16} {order['side']:4} {order['filled_mw']:9g} "
              f"{amount(order['day_ahead_price_eur_mwh']):>16} "
              f"{amount(order['realised_price_eur_mwh']):>17} {amount(pnl):>11}")


def main() -> None:
    """Select a round and read the matching game's score and round results."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--round-id", type=UUID, help="Round UUID (defaults to latest accepted in the local ledger)")
    args = parser.parse_args()
    try:
        round_id = args.round_id or last_accepted_round()
        with connect(timeout=3.0, max_retries=0) as client:
            score = client.get_score(reference_round_id=round_id)
            rank = score["rank"] if score["rank"] is not None else "unavailable"
            status = "provisional" if score["provisional"] else "final"
            print(f"Cumulative released P&L {amount(score['released_pnl_eur'])} EUR ({status}) · rank {rank}")
            if not round_id:
                print("No accepted round in the local ledger. Use --round-id to select a round.")
                return
            try:
                result = client.get_team_results(round_id)
            except APIError as error:
                if error.code != "results_not_ready":
                    raise
                print(f"Round {round_id} results pending.")
                return
            print_round(result)
    except (RuntimeError, sqlite3.Error) as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
