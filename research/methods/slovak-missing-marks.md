# What if we submit orders before knowing which intraday prices will be missing?

The first Slovak comparison omitted delivery days if even an unselected quarter would later have no published intraday index. A trader cannot identify those days in advance. This audit retains every ordinary calendar day and the original frozen forecasts, order budget and €2 hurdle. It is a retrospective sensitivity on both periods. The November primary result was available when this audit was committed. It tests a change in the **sample and settlement accounting**, with the same signals and rankings. [[external-market-transfer]]

Compare two gate rules. For the common gate all competitors need sufficient historical information before trading. For the individual gate each rule can operate whenever its own historical inputs are complete. An ineligible policy stays flat for the whole day. Both rules use only information through D−2 to decide whether to act. Fill at the day-ahead price, collect the exact native intraday mark of each selected quarter when available, and count every accepted order, including the ones with missing marks. Charge €2 on every original MWh. Where the index is absent, show three explicit gross closeout assumptions relative to entry: zero, €50 adverse and €250 adverse per MWh. Charge €10 on the same orders as a separate stress with the €50 residual. These penalties are scenarios. A real contest must specify its missing-price rule. [Replay](replay_missing_marks.py)

## Results

The hybrid’s January–October lead survives restoring the omitted dates. With each rule trading on its own available history and a €50/MWh adverse close on unmarked quarters, the hybrid earned **€18,860**, ahead of all six active controls. But the same accounting gives just **€1,025 in November**, fifth of seven active policies. The original 23-day replication showed it second. All 648 of its November MWh had an index price. The loss of rank comes from *which days were chosen*, independently of any penalty. [Source data and frozen rule](external-market-transfer.md)

| Gate and window | Hybrid active days / ordinary dates | MWh / unmarked MWh | Hybrid net at neutral / €50 / €250 adverse | Best control at €50 adverse | Hybrid net at €10 fee and €50 adverse |
|---|---:|---:|---:|---:|---:|
| All inputs, Jan–Oct | 245/302 | 5,703 / 14 | €19,096 / €18,396 / €15,596 | €11,392, median | −€27,228 |
| Own inputs, Jan–Oct | 277/302 | 6,466 / 18 | €19,760 / €18,860 / €15,260 | €12,733, auction-shape pairs | −€32,868 |
| All inputs, Nov 1–27 | 24/27 | 576 / 0 | €1,891 in all three | €2,388, mean | −€2,717 |
| Own inputs, Nov 1–27 | 27/27 | 648 / 0 | €1,025 in all three | €2,059, mean | −€4,159 |

January–October’s individually eligible €50 case gives the hybrid a break-even **all-in fee of €4.92/MWh** on those exact orders. November’s is €3.58/MWh. Neither case establishes that the complete native daily VWAP can be obtained for a 4 MW order in the selected quarter. An automatic contest index could make the calculation directly relevant. A physical exit would require a new fill model. [Data fields and observed liquidity](https://www.okte.sk/en/short-term-market/published-information-of-idm/intraday-detailed-overview/)

```sh
uv run python research/methods/replay_missing_marks.py /tmp/sfh-slovakia-holdout
```
