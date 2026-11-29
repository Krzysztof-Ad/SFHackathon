# Can physical forecasts select when tighter native V3 quotes pay?

Across 131 available 60 MW delivery days from October 1 to February 10, a physical margin rule gained €10,679 over always using the €14 span. Removing its best decision reversed the difference to −€1,250. In January it earned €14,827 less than always tightening. This test provides little evidence for changing widths in response to physical weather or price forecasts. [Daily selection results](weather_span_results.csv) · [Gate and replay implementation](weather_span.py)

## The two decisions

Both rules retain the native V3 center and ten 6 MW orders per side. The aggressive book compresses the span from €30.50 to €14/MWh with a €4.50 inner buffer. The €22 span is a pre-specified secondary comparison. The tighter quotes use rank exponents of 1.35. The margin rule counts how many native and tighter bids and offers would fill strictly inside the original gate-time V5 auction-price forecast in each product. It multiplies the difference in signed MWh by V5's untrailed physical spread forecast and sums across all 24 hours. A strictly positive sum selects the tighter book for the full day.

The weather control also requires forecast uncertainty to be within the first sample's upper quartile. The score adds the day-mean cross-provider wind and solar standard deviations in MW to the maximum absolute one-hour forecast residual-demand ramp in MW. All three terms are divided by the day-mean load forecast. The July 31–September 30 weather-only 75th percentile was 0.29746. The gate uses four forecasts per physical variable, with residual demand equal to forecast load less wind and solar.

We fixed these formulas before comparing their cash. Forecasts and source panels had been saved before each respective deadline, but the switching decisions were reconstructed after outcomes were available. Neither the January sample nor the full period is a dedicated forward switching experiment. January 24 lacks a native quote source and January 28 lacks an original V5 confirmation. The economic rule uses no historical P&L labels. July–September set only the weather threshold. The archive uses separately re-cleared original offers on official curves. The February extension strips the submitted book, reproduces its actual fills and clearing, and inserts each alternative independently. [Underlying 60 MW replay](https://github.com/Krzysztof-Ad/SFHackathon/blob/d916003298ded621622318f48ed648e2353d9051/research/methods/thermal_gate/buffer_span.py)

## Paired cash relative to V3

| 60 MW period | Days | Always €14 | Positive physical margin | Margin and weather control |
|---|---:|---:|---:|---:|
| October–December | 92 | +€68,639 | +€94,145 | +€79,506 |
| January | 29 | +€38,339 | +€23,511 | +€4,474 |
| February 1–10 | 10 | −€5,226 | −€5,226 | +€9,782 |
| All after weather calibration | 131 | +€101,752 | +€112,431 | +€93,761 |

V3 earned €329,257 across the 131 common days. The positive-margin rule tightened 120 times. Among its eleven days on native, six avoided a loss and five missed a gain. October 24 alone avoided €11,929. Applying €5/MWh adverse movement per changed net MWh and the estimated settlement feedback of −€0.01843 per incremental net MW yields −€70,625 for always-tight, −€46,560 for the margin rule and −€18,136 for margin plus weather, each relative to native. All three lost €22,535 relative to native on their worst day.

The weather veto improved February's small sample while erasing January gains. It chose tight on just four of the ten February days. In the €22-span sensitivity test the €14 result failed to repeat, with the physical margin €1,603 behind always-tight and margin plus weather €20,475 behind it over all 131 days. [Both widths, stress and concentration](weather_span_results.csv)
