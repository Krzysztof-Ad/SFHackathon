# Current trading strategy

**Quote 1 MW on each side of each hourly product.** Predict its realised settlement price, bid €5/MWh below that forecast and offer €5/MWh above it. The uniform auction price determines which side fills. The game settles the position automatically. Apply the price, volume and row limits from the active round brief. [Competition rules](task/README.md)

The model is a histogram gradient-boosted regressor trained on released hourly settlement labels from the organizer’s zero-team history. It uses UTC hour, weekends, published load, wind and solar forecasts, differences between providers, residual load and announced thermal capacity. Replay, preview and live use the same pure `plan_orders(model, brief)` function. Its validator applies price bounds, cumulative MW and row caps separately to each side of each product. Replay scores those returned order volumes. The live writer reuses its fitted model across rounds. [Model and order construction](src/strategy.py)

At 1 MW the historical replay earned €13,471 in January–June 2024 and €38,199 in July–December. Inserting our actual limits into the January–February auction curves moved 25 of 1,440 clearing prices. A €5/MWh adverse entry shift made the first half loss-making. Keep the pilot at 1 MW as the phase caps rise. The directional spread model is the research challenger. Compare official fills and released P&L before changing size or policy. [Results and assumptions](research/application/simulator-strategy.md)

## Running the pilot

- Preview the current book with `uv run --locked python -m sfhackathon.strategy preview`.
- Start one live writer for the team with `uv run --locked python -u -m sfhackathon.live`. Each accepted submission replaces the whole book for that round. The writer journals requests and receipts locally so a restart can reconcile the original submission. [Live loop](src/live.py) · [Order operations](task/order-operations.md)
- Read official cumulative P&L and the latest accepted round with `uv run --locked python -m sfhackathon.results`. Add `--round-id UUID` for an earlier round. The writer also archives released results in its local ledger and refreshes them after a history revision.
- On the trading Mac, launchd manages the pilot as `dev.sfhackathon.live`. Read events with `tail -f ~/.local/state/sfhackathon/live/writer.log`. Stop future submissions with `launchctl bootout gui/$(id -u)/dev.sfhackathon.live`. An already accepted book remains in the auction. Restart the same service with `launchctl bootstrap gui/$(id -u) ~/.local/state/sfhackathon/live/dev.sfhackathon.live.plist`. Keep this Mac powered, online and logged in while it trades.
- To deploy a code change to the running service, use `launchctl kickstart -k gui/$(id -u)/dev.sfhackathon.live` after syncing dependencies. The new process resumes from the same journal. Previously accepted rounds keep their submitted book.
