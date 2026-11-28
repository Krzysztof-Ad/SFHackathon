# Order operations

Competition kit 0.4.9. Check `#announcements` on Discord for organiser updates to deadlines, settings, rules and outages. [Competition instructions](sf-hackathon-competition-0.4.9/03_competition-start.md)

## Round clock and limits

Use the [phase timetable and caps](README.md#competition-clock-and-caps) to plan submissions. Read the current round for its actual deadline and limits.

Submit while `current_round.state` is `open`. Subtract `server_time` from `current_round.submission_deadline` in the same status response and allow for time spent fetching the brief, computing and retrying. Brief preparation uses round time and the server must accept the book before the deadline. API timestamps and delivery dates use UTC. `pause_requested` preserves the current deadline and pauses after the round. `paused` waits for an organiser to resume. [Competition timing](sf-hackathon-competition-0.4.9/03_competition-start.md#competition-timing) · [Game status](sf-hackathon-competition-0.4.9/04_client-guide.md#read-game-status)

## Replace or withdraw a book

1. Use `GET /api/game/status` to select the open round UUID. Fetch `GET /api/game/brief?round_id=…` and use its `products` and `order_constraints`. Status also exposes `current_round.order_limits`.
2. Each order has `delivery_utc`, `side`, `price_eur_mwh` and `volume_mw`. Copy the hourly delivery timestamp from `products`. Use `buy` or `sell` and a finite limit price within the inclusive `price_floor_eur_mwh` and `price_cap_eur_mwh`. A buy specifies the maximum price and a sell the minimum price. The Python client accepts timezone-aware datetimes and converts them to UTC. It requires finite real prices and finite nonnegative volumes and rejects booleans.
3. Sum submitted MW for each product and side separately against `max_buy_mw_per_product` and `max_sell_mw_per_product`. Count every row against `max_orders_per_side_per_product`. Buy and sell volumes use independent caps.
4. Use `GET /api/game/orders?round_id=…` to fetch the accepted book and `revision`. `PUT` the same URL with a fresh UUID `submission_id`, the current revision as `expected_revision`, and the complete `orders` list. The Python `SubmissionRequest` generates a UUID by default and requires a nonnegative integer revision.
5. An empty list withdraws the book. Accepted replacements and withdrawals each consume an accepted-book slot. The last accepted book at the deadline goes to auction. Submit a fresh book in each round you want to trade. Orders can fill fully, partly or not at all. The fills settle against the realised price and rankings use total EUR PnL. [Order rules](sf-hackathon-competition-0.4.9/03_competition-start.md#orders-and-limits) · [Python client](sf-hackathon-competition-0.4.9/sf_hackathon_client/client.py) · [Game description](sf-hackathon-competition-0.4.9/02_game-description.md)

## Access and endpoints

Use `https://hackathon.ana.secfo.dev` with the shared team key in one `X-API-Key` header. Confirm identity and write access with `GET /api/team`. Use one order writer per team. The Python client declines redirects. Download the archive from its signed storage URL with a separate client. Keep the key and signed URLs private. [Credentials](sf-hackathon-competition-0.4.9/03_competition-start.md#links-and-credentials) · [Historical download](sf-hackathon-competition-0.4.9/04_client-guide.md#download-historical-data) · [Python client](sf-hackathon-competition-0.4.9/sf_hackathon_client/client.py)

| Method and path | Purpose |
| --- | --- |
| `GET /healthz` | Public connectivity check |
| `GET /api/team` | Team name and `read_only` |
| `GET /api/game/status` | Game ID, state, history revision, round and clock |
| `GET /api/game/brief?round_id=…` | Round products and order constraints |
| `GET` or `PUT /api/game/orders?round_id=…` | Read or replace the team's book for a specific round |
| `GET /api/game/team-results?round_id=…` | Team fills and PnL for the round, with null fields while unreleased |
| `GET /api/game/results?round_id=…` | Released market results for the round |
| `GET /api/game/score`, `/api/game/leaderboard` | Team PnL and public standings. Pass `reference_round_id` to select an earlier game |
| `GET /api/game/recoveries` | Voided round ranges, optionally pinned by `reference_round_id` |
| `GET /api/datasets` | Historical archive metadata and signed URL |
| `GET /api/game/data` | Released hourly data, up to three UTC dates |
| `GET /api/game/day-ahead-curves` | Released auction curves for one UTC date |
| `GET /api/game/forecasts`, `/api/game/outage-notices`, `/api/game/commodity-quotes` | Published inputs, up to three UTC dates |
| `GET /api/game/commodity-curves?commodity=…` | Latest curve for `gas`, `coal` or `co2`, up to 365 UTC maturity dates |

Per key, the team shares 10 requests/s combined (burst 20), up to 5 market-data reads/s (burst 10), 1 write/s (burst 2), and four concurrent requests. Briefs, forecasts and results count as market data. Status and own-order reads count toward the combined allowance. [Client request limits](sf-hackathon-competition-0.4.9/04_client-guide.md#response-types-and-request-limits) · [Endpoint implementation](sf-hackathon-competition-0.4.9/sf_hackathon_client/client.py)

Supply both date bounds when overriding a feed window. `delivery_from` is inclusive and `delivery_to` exclusive. Check release flags before consuming prices or PnL. Teams enter the standings after their first accepted book. Near the end, `frozen_at` marks the frozen public standings and your score keeps updating with a null rank. Final standings appear when `results_published_at` is set. [Live feeds and scores](sf-hackathon-competition-0.4.9/04_client-guide.md#read-live-inputs)

## Retry and reconcile

After an uncertain write, keep the original round UUID, `submission_id`, `expected_revision` and complete payload, including across a restart. Retry that exact write. An accepted retry returns the original receipt and uses the same submission slot. `GET /api/game/orders` for the original round shows whether a later book superseded it. [Competition retry rules](sf-hackathon-competition-0.4.9/03_competition-start.md#submit-or-replace-orders)

The Python client defaults to a 10 s timeout per network operation, two retries after the initial attempt, 0.25 s jittered exponential backoff and a 3 s cap on retry delays. It retries transport errors and HTTP `429`, `502`, `503` and `504`, except `submission_limit_reached`. Brief, round-data and feed reads also retry `409 round_not_ready` and `feed_not_ready`. `Retry-After` overrides the backoff up to the delay cap. Budget attempts and timeouts against the server deadline. For maintenance, use the organiser's full `Retry-After` guidance. A client with retries disabled lets the caller control that wait. `APIError` exposes `status_code`, `code`, `retry_after` and `details`. [Client error guidance](sf-hackathon-competition-0.4.9/04_client-guide.md#handle-retries-and-errors) · [Retry implementation](sf-hackathon-competition-0.4.9/sf_hackathon_client/client.py)

| Response | Action |
| --- | --- |
| `401` or `403` | Check API URL, key and team write permissions. |
| `404` on brief or results | Refresh status. The round or results may still be pending. |
| `409 round_not_ready` or `feed_not_ready` | Respect `Retry-After` and check the remaining time. |
| `409 revision_conflict` | Read the current book before deciding whether to replace it with a fresh submission UUID and revision. |
| `409 submission_id_conflict` | Reconcile the original request associated with that UUID. |
| `409 game_not_active` or `round_closed` | Reconcile the original write against its original round. |
| `409 round_voided` | Read recoveries and follow the announced round. If `game.history_revision` increases, reload cached results for the affected rounds. |
| `422` | Correct the order or narrow the data window. |
| `429 submission_limit_reached` | Stop submitting for that round. |
| Other `429` | Respect `Retry-After` and reduce team-wide request rate. |
| `503 maintenance` | Wait the full `Retry-After`, then refresh status. |

Use `#ask-for-help` for technical support or replacement keys. Include the API path, error code, approximate UTC time and round UUID. Remove keys and signed URLs. [Competition support](sf-hackathon-competition-0.4.9/03_competition-start.md#connection-problems-and-retries)

## First-session commands

- `python first_session.py check` calls public `/healthz` without a key and checks for HTTP 200 with `{"status":"ok"}`.
- `python first_session.py run` reads the key from `SF_HACKATHON_API_KEY` or a hidden prompt, checks for read-only access and downloads the verified archive to `history/` by default. **It replaces the entire book for one eligible round with two live sample orders**, a buy on the first product and a sell on the second, each up to 1 MW. The script prices them from released day-ahead data, clamps prices to the round bounds and exits before submitting if either reference is missing. Run it before starting your strategy. Use the history downloader for data-only setup.
- The exercise selects the round after downloading history, requires more than 5 s at selection and more than 2 s on the final status check, and aborts before submission if the game or round changes. It prints the accepted receipt, reads the book back to confirm the revision, then polls for round results. Keep the receipt's round UUID even if a later step fails.
- `python first_session.py results --round-id ROUND_UUID` reads team results without writing a book. Its default wait is 0 s. `run` defaults to 180 s to find an eligible round and allows a separate 180 s after its expected deadline for results. Both accept `--wait-seconds` from 0 to 900. [First-session source](sf-hackathon-competition-0.4.9/first_session.py) · [Client guide](sf-hackathon-competition-0.4.9/04_client-guide.md#first-session)
