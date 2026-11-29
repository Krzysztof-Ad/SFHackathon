# Can withholding the nearest sell protect V3 from shortages?

On the original 60 MW native book, remove the cheapest 6 MW sell on qualifying products, leaving the other nine sells and every buy untouched. The second dose removes the two cheapest sells. The matched reverse withholds the same number of highest-priced bids on the identical hours. Return is always the signed filled MWh times realized settlement minus the team's re-cleared price. Supplied V5 original forecasts and native bases were recorded by their simulated gate. The evaluation removes the submitted official book, checks reinstating it recovers price and gross fills, then inserts each candidate. All market inputs and both sides' remaining prices are shared. [Replay, return decomposition and sensitivities](short_deferral.py)

| Change vs native V3 | July 31–Aug 25 | Aug 26–Sept 9 | Sept 10–Oct 15 | Oct 16–Nov 21 |
| --- | ---: | ---: | ---: | ---: |
| Morning spread >€5, omit one sell | +€4,206 | −€178 | +€907 | +€129 |
| Morning spread >€5, omit two sells | +€7,719 | −€232 | +€1,246 | +€36 |
| Morning spread >€5, omit one buy | −€13,833 | −€154 | −€305 | −€4,832 |
| Morning spread >€5, add price-limited bid | +€16,047 | +€1,748 | +€574 | +€6,662 |
| All hours, spread >€0, omit one sell | +€10,203 | −€2,818 | +€120 | +€134 |
| All hours, spread >€0, omit two sells | +€15,989 | −€3,266 | −€670 | +€1,052 |
| All hours, spread >€0, omit one buy | −€36,360 | +€1,013 | −€60 | −€13,722 |

Morning is 06–11 UTC inclusive. On 114 dates the removal of one morning offer avoided €14,424 in losses on withdrawn shorts while giving up €9,445 of profits on withdrawn shorts, with +€85 of re-clearing effects. The 483 MWh of changed net exposure earned +€5,064 overall or +€2,649 at €5 adverse per changed MWh. The market-executable additional bid on the same gates earned +€25,031, or +€15,642 with that stress. Removing two morning offers earned +€8,769 or +€4,220 stressed. Removing active supply across all forecast-positive hours yielded +€7,639 gross but −€4,248 stressed; the rule avoided €54,759 of losing sell exposure and sacrificed €47,743 in profitable sells. Both adverse sells and missed buys matter. The price-limited buy recovered more cash over this sample. Leader P&L alone cannot identify their component positions.

## Fixed evening study

A separate rule applies **only at 18–23 UTC inclusive when the original untrailed V5 physical spread forecast is strictly positive**. It removes the nearest 6 MW sell at the original native V3 price. The placebo removes the nearest 6 MW buy on the same qualifying hours. All other orders retain their original sizes and prices. This rule uses no realized price to determine eligibility.

| Delivery dates | Eligible hours | Native V3 | Evening sell removal | Incremental EUR | Reverse increment | Increment after €5/changed MWh |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| July 31 only | 1 | €3,614 | €3,614 | €0 | €0 | €0 |
| August | 107 | €178,036 | €177,391 | −€645 | −€6,621 | −€1,646 |
| September | 78 | €172,059 | €170,352 | −€1,707 | −€3,189 | −€2,457 |
| October | 71 | −€57,329 | −€54,479 | +€2,850 | −€900 | +€2,143 |
| November 1–27 | 93 | €155,593 | €154,802 | −€791 | −€1,418 | −€1,361 |

Removing the evening short gained €3,052 on October 1–November 10. The full October result expired into weaker November performance. Across the October 16–November 21 subperiod the rule gained €2,329, and removing its best date leaves −€311.

Public comparisons use each interval's actual scoreboard change for gex, aLLMighty aLLMonds and Els Quantre Fantàstics. Only consecutive public cuts supported by all common private hourly curves enter, with zero overlap. The grader rejects a cut if the actual team cash fails to reconcile against our own public change within €3. The date group refers to the UTC month of the ending public release. There was no fully covered July public interval. The unequal historical cadence creates longer cuts in August–September. [Matched-window implementation](evening_grade.py) · [Shared historical cash by release](evening_historical_windows.csv)

| Ending release month | Cuts / hours | Evening sell removal | Native V3 | gex | aLLMighty | Els |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| August | 15 / 720 | €178,201 | €178,847 | €472,589 | €478,670 | €407,904 |
| September | 11 / 720 | €147,305 | €149,012 | €73,595 | €180,351 | €4,862 |
| October | 31 / 744 | −€34,315 | −€37,005 | €197,667 | €39,814 | −€13,439 |
| November through 27 | 27 / 648 | €153,763 | €153,592 | €211,204 | €135,456 | €188,816 |
| All matched | 84 / 2,832 | €444,955 | €444,446 | €955,056 | €834,291 | €588,143 |

## Prospective protocol

The evening rule registered from the authoritative public status at November 28 23:59:52.192 UTC, while the simulated November 27 delivery auction remained open. The next 12 delivery dates are November 28 through December 9, inclusive. The recorder writes native prices, full rung MW, qualifying products and alternative side MW before a final same-round open-status check. A verified submitted V3 ledger book and its original receipt can supply the baseline when the allocation snapshot is delayed. On a mixed trial it requires the explicitly saved pre-submission full V3 shadow. An additional report restricts comparisons to intervals fully covered by standalone before-deadline books. [Observer](evening_deferral.py)

The November 28 standalone book confirmation was missed. Native V3 had already been accepted at 00:00:07.846 UTC and the original V5 forecast sealed at 00:00:28.267 UTC, both before that auction's 00:00:30 deadline. The alternative for that date can therefore be calculated from the scope-fixed rule and independent predeadline inputs. The grader labels this date separately, and the dedicated-book-only table excludes any public interval touching it. The original registered dates are retained.

## Forward outcome

Across November 28–December 9, the evening rule earned **€34,227.61** versus native **€30,952.82** and reverse **€27,900.12**. Of 58 gate-qualified hours, 20 actually changed net fills, by a combined 116.91 MWh. Withholding the sell avoided €4,043 of losing sales and gave up €780 of winning sales. Changed clearing prices contributed €11.39. The €3,274.79 edge retained €1,672.97 after its best date was removed, €2,690.23 at €5 per incremental MWh and €1,521.12 at €15. Six dates improved, three worsened and three tied. Restricting to the 11 dedicated predeadline books gives a €2,992.75 edge, or €2,468.20 under the €5 stress.

| Exact official noon cuts | Evening sell removal | Native V3 | Reverse | gex | aLLMighty | Els |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All 11 complete intervals, 264 hours | €31,312 | €27,660 | €23,526 | €192,858 | €135,581 | €236,425 |
| 10 intervals using dedicated books throughout, 240 hours | €35,773 | €32,403 | €28,483 | €176,377 | €119,827 | €236,487 |

The first row uses the presealed-input reconstruction for the initial 12 hours of the first noon window. The alternative beat native by €3,652 over the matched 264 hours. The smallest of the three fixed peer returns still exceeded it by €104,269. The full-day and official-noon sums differ because 12-hour boundary slices belong to adjoining public releases. [Forward data by official cutoff](evening_forward_windows.csv) · [Daily cash and fill sensitivity](evening_forward_days.csv)
