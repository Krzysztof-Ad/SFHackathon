# Second Foundation hackathon research

**Prague, 28 November 2026.** The official kit describes hourly day-ahead auctions with automatic settlement at realised prices. The opening round runs **20:00–20:30 CET**. [Task guide](../task/README.md) · [Live simulation notes](hackathon/live-simulation.md)

## At the trading desk

- [[application/v6-crowd-footprint-and-orth4|V6 180 MW model: multi-horizon crowd-footprint tracker + Orth4 + convex limit-guarded execution]]
- [[application/v3-tight-ladder-and-tilt|Live ladder profile: tighter span, midday sells and physical tilt]]
- [[methods/strong-v3/README|Strong V3 signals, cap utilization and high-day returns]]

- [[application/v3-profits-during-highs|Actual exposure and rival profits on high-spread days]]
- [[application/v5-market-phase|Switching between full V5 and native V3]]
- [[application/v3-buffer-forward|Fresh tests of narrower 60 MW quotes]]

- [[fresh_market_20261128/README|Independent market strategy comparison]]

| Decision | Where to look |
|---|---|
| How do the leading teams earn their advantage? | [Public return attribution and execution tests](application/top-three-public-returns.md) |
| What should we bid in the simulator? | [Strategy comparison and live preview](application/simulator-strategy.md) |
| Which forecast providers, revisions & 15m features drive spread? | [Forecast providers, revisions, 15-minute structure and regimes](application/forecast-providers-and-renewables.md) |
| How do 60/180 MW ladders, 15m balancing & thermal notices affect P&L? | [Day-ahead curves, 15-minute balancing mechanics and thermal outage notices](application/curves-balancing-and-thermal-notices.md) |
| Do 24-hour day-profile & weather-front phase features add spread edge? | [24-hour synoptic day-profile and meteorological front phase-shift features](application/synoptic-day-profile-and-phase-shift.md) |
| Which targeted features improve V5's four physical sub-models? | [V5.1 surgical per-submodel feature routing on the pure physical architecture](application/v5-surgical-submodel-routing.md) · [V5.2 `th_gap` synergy (`th_jump` vs. notices), `solar_err` & capped V5 shift](application/v52-thgap-synergy-and-capped-v3.md) · [Forensic forecast accuracy audit & HGB regularization](application/forecast-accuracy-audit-and-regularization.md) |
| How are fills scored? | [Worked settlement example](hackathon/live-simulation.md#auction-and-settlement) |
| How do clearing and fills change a bid’s value? | [How to evaluate a bid](application/auction-bidding-and-evaluation.md) · [How call auctions allocate orders](finance/call-auctions.md) |
| What do commodities, outages and curves add? | [Thermal, commodities and curve impact research](application/thermal-commodities-curves-research.md) |
| Which execution fixes and uncertainty-sizing rules work? | [V3 execution, weather-to-price & uncertainty audit](application/v3-execution-and-pipeline-audit.md) · [Convex "hossa" destabilization & trend-confirmation accelerator](application/convex-hossa-destabilization.md) · [V3 vulnerabilities & capped V5 shift decomposition](application/v3-vulnerability-and-shift-decomposition.md) · [One-sided V3 tightening validation](application/one-sided-v3-tightening-validation.md) · [Uncertainty sizing, SNR ladders & 180 MW weight profiles](application/uncertainty-sizing-and-snr-ladders.md) · [Challenger paper tests](application/auction-challengers.md) |
| What did the Czech market replays find? | [Historical strategy evidence](application/strategy-evidence.md) |

## Background

- [Second Foundation and previous events](hackathon/hackathon-index.md) · [Company research](company/company-index.md)
- [A Czech trading day](energy/czech-trading-day.md) · [Price drivers](energy/price-drivers-and-spreads.md) · [Public data](energy/public-power-data.md)
- [Financial trading strategies](finance/classical-trading-strategies.md) · [Which ideas transfer to energy](application/finance-to-power.md)
- [Historical experiments by market mechanism](methods/methods-index.md) · [Worked Czech spread](application/czech-spread-example.md) · [Historical spread baseline](application/spread-baseline-replay.md)

The [pre-briefing research snapshot](https://github.com/Krzysztof-Ad/SFHackathon/tree/391cc63a1ceb81896fc6a0bfab1dab6c7853b9a8/research) preserves the original studies, replays, paper orders and scorecard.
