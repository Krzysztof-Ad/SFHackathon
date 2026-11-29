# Does a strong spread justify a more aggressive V3 book?

S is V3's gate-time forecast of the hourly settlement price minus day-ahead clearing (EUR/MWh). A long signal wins when settlement exceeds clearing, and a short signal wins in the reverse case. A reported sign hit or an expected return on 1 MWh at the existing clearing price is different from the incremental payoff on an executable auction book.

For the April 26–May 1 simulation dates, reconstruct pinned V3 in a separate read-only process from the prior round's training state. Keep only forecasts that reproduce all 24 accepted native hourly fair values within the 0.0001 EUR price tick before the deadline. Register all components, the cap and the accepted submission fingerprint. Never infer the spread from the quoted midpoint alone.

The primary accelerator uses a threshold of EUR 15/MWh and exponent 1.35. On a qualifying hour shift the whole native center toward the signal by min(20, 10 × ((abs(S)−15)/10)^1.35) EUR/MWh. Evaluate equal weighting first to isolate the center change. Compare same-direction fixed EUR 10 and EUR 20 shifts, and leave every other hour native. Record changed MWh, high-capacity fills and negative outcomes at the same gate. Historical tranche and weight tests use the separate reconstructed signal sample and the zero-team archive.
