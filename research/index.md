# Second Foundation hackathon research

The Prague hackathon ran on 28–29 November 2026. Teams bid in hourly day-ahead auctions. The game settled fills automatically at realised prices. [Task guide](../task/README.md) · [Live simulation notes](hackathon/live-simulation.md)

## Competition research

- [V6 forecasts and order sizing at 180 MW](application/v6-crowd-footprint-and-orth4.md)
- [Ladder widths, midday sells and physical tilt](application/v3-tight-ladder-and-tilt.md)
- [Strong V3 signals, cap utilization and high-day returns](methods/strong-v3/README.md)
- [Actual exposure and rival profits on high-spread days](application/v3-profits-during-highs.md)
- [Switching between full V5 and native V3](application/v5-market-phase.md)
- [Forward tests of narrower 60 MW quotes](application/v3-buffer-forward.md)
- [Independent market strategy comparison](fresh_market_20261128/README.md)

| Decision | Where to look |
|---|---|
| How do the leading teams earn their advantage? | [Public return attribution and execution tests](application/top-three-public-returns.md) |
| What should we bid in the simulator? | [Strategy comparison and live preview](application/simulator-strategy.md) |
| Which forecast providers, revisions & 15m features drive spread? | [Forecast providers, revisions, 15-minute structure and regimes](application/forecast-providers-and-renewables.md) |
| How do 60/180 MW ladders, 15m balancing & thermal notices affect P&L? | [Day-ahead curves, 15-minute balancing mechanics and thermal outage notices](application/curves-balancing-and-thermal-notices.md) |
| Do 24-hour day-profile & weather-front phase features add spread edge? | [24-hour synoptic day-profile and meteorological front phase-shift features](application/synoptic-day-profile-and-phase-shift.md) |
| Which features improve V5's four physical models? | [Features by model](application/v5-surgical-submodel-routing.md) · [Thermal and solar errors, plus a capped V5 shift](application/v52-thgap-synergy-and-capped-v3.md) · [Forecast accuracy and regularization](application/forecast-accuracy-audit-and-regularization.md) |
| How are fills scored? | [Worked settlement example](hackathon/live-simulation.md#auction-and-settlement) |
| How do clearing and fills change a bid’s value? | [How to evaluate a bid](application/auction-bidding-and-evaluation.md) · [How call auctions allocate orders](finance/call-auctions.md) |
| What do commodities, outages and curves add? | [Thermal, commodities and curve impact research](application/thermal-commodities-curves-research.md) |
| How did changes to execution and sizing affect P&L? | [V3 execution and forecasting review](application/v3-execution-and-pipeline-audit.md) · [Trend-based sizing](application/convex-hossa-destabilization.md) · [V3 losses and the capped V5 shift](application/v3-vulnerability-and-shift-decomposition.md) · [One-sided V3 tightening](application/one-sided-v3-tightening-validation.md) · [Uncertainty and ladder sizing at 180 MW](application/uncertainty-sizing-and-snr-ladders.md) · [Challenger paper tests](application/auction-challengers.md) |
| What did the Czech market replays find? | [Historical strategy evidence](application/strategy-evidence.md) |

## Late-round strategy reviews

- [V6 audit and leaderboard comparison](application/update_v6.md)
- [V7 analysis and proposed changes](application/optimize_v7.md)
- [V8 audit and V8.5 proposals](application/v8.5.md)
- [V9, V10 and V10.5 audit](application/Krzysztof_v9.md) · [V10 execution and model changes](application/v10.md)
- [V11 risk proposal](application/final_risk.md) · [V11 audit](../docs/team/tomek.md)

## Background

- [Second Foundation and previous events](hackathon/hackathon-index.md) · [Company research](company/company-index.md)
- [A Czech trading day](energy/czech-trading-day.md) · [Price drivers](energy/price-drivers-and-spreads.md) · [Public data](energy/public-power-data.md)
- [Financial trading strategies](finance/classical-trading-strategies.md) · [Which ideas transfer to energy](application/finance-to-power.md)
- [Historical experiments by market mechanism](methods/methods-index.md) · [Worked Czech spread](application/czech-spread-example.md) · [Historical spread baseline](application/spread-baseline-replay.md)

The [pre-briefing research snapshot](https://github.com/Krzysztof-Ad/SFHackathon/tree/391cc63a1ceb81896fc6a0bfab1dab6c7853b9a8/research) preserves the original studies, replays, paper orders and scorecard.
