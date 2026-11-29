# Second Foundation hackathon research

**Prague, 28 November 2026.** The official kit describes hourly day-ahead auctions with automatic settlement at realised prices. The opening round runs **20:00–20:30 CET**. [Task guide](../task/README.md) · [Live simulation notes](hackathon/live-simulation.md)

## At the trading desk

- [How much upside does moving only the first morning ask protect?](methods/thermal_gate/failures.md#moving-only-the-first-morning-sell-rung)

- [What does reducing all morning sells cost?](methods/thermal_gate/failures.md#lower-morning-sell-exposure-at-60-mw)

- [Does refreshing V3’s previous-day inputs improve its submitted book?](methods/thermal_gate/failures.md#refreshing-the-previous-days-inputs)

- [Physical spread and corrected clearing price, independent April–May curve replay](methods/thermal_gate/README.md) · [V5 pure physical after June 3](methods/thermal_gate/v5.md) · [V5.2 zero-feed wind and thermal routes](methods/thermal_gate/v52.md) · [Thermal notices and renewable-shortfall paper gates](methods/thermal_gate/notices.md) · [Morning PV downside and the spread](methods/thermal_gate/solar_tail.md) · [Directional exposure from one native 6 MW rung](methods/thermal_gate/directional_rung.md) · [Withholding a potentially adverse native sell](methods/thermal_gate/sell_deferral.md) · [Gate probability of a positive daily spread](methods/thermal_gate/README.md#gate-probability-of-a-positive-daily-spread) · [Floor and sunset transmission](methods/thermal_gate/README.md#floor-and-sunset-price-response) · [V3 loss attribution and a gate-known switch](methods/thermal_gate/failures.md)

| Decision | Where to look |
|---|---|
| What should we bid in the simulator? | [Strategy comparison and live preview](application/simulator-strategy.md) |
| How are fills scored? | [Worked settlement example](hackathon/live-simulation.md#auction-and-settlement) |
| How do clearing and fills change a bid’s value? | [How to evaluate a bid](application/auction-bidding-and-evaluation.md) · [How call auctions allocate orders](finance/call-auctions.md) |
| What do commodities, outages and curves add? | [Thermal, commodities and curve impact research](application/thermal-commodities-curves-research.md) |
| What did the Czech market replays find? | [Historical strategy evidence](application/strategy-evidence.md) |

## Background

- [Second Foundation and previous events](hackathon/hackathon-index.md) · [Company research](company/company-index.md)
- [A Czech trading day](energy/czech-trading-day.md) · [Price drivers](energy/price-drivers-and-spreads.md) · [Public data](energy/public-power-data.md)
- [Financial trading strategies](finance/classical-trading-strategies.md) · [Which ideas transfer to energy](application/finance-to-power.md)
- [Historical experiments by market mechanism](methods/methods-index.md) · [Worked Czech spread](application/czech-spread-example.md) · [Historical spread baseline](application/spread-baseline-replay.md)

The [pre-briefing research snapshot](https://github.com/Krzysztof-Ad/SFHackathon/tree/391cc63a1ceb81896fc6a0bfab1dab6c7853b9a8/research) preserves the original studies, replays, paper orders and scorecard.
