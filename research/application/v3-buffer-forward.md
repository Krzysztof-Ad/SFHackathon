# Does a smaller V3 margin earn more?

Registered 29 November 2026 before the simulated February 5–16 delivery days. The primary comparison is cumulative EUR for the same 24 auctions per day. A paper book changes only our orders. Competitors keep their actual submitted curves.

| Book | Buffer (EUR/MWh) | Span (EUR/MWh) |
|---|---:|---:|
| Pinned V3 | 4.5 | 30.5 |
| Margin only | 2.0 | 30.5 |
| Margin and span | 2.0 | 22.0 |

Keep the original V3 hourly fair, ten equal 6 MW rows per side and power 1.35. Recover the center from the closest native bid and ask only when the complete two-sided grid reproduces the pinned spacing within EUR 0.00011. Freeze the native source and proposed prices before each gate. Report missing gates and avoid substituting later dates.

Remove the team's accepted orders from each released curve, reproduce actual clearing and fills, and insert each alternative separately. Compare raw cash and estimated settlement feedback at EUR 0.01843/MWh per additional signed MW. Show EUR 5 and EUR 15 per changed MWh as sensitivity, the worst day, and the result without the two best days. The historical sweep and a hypothetical 180 MW replay are separate from this forward test. A change in fill volume alone does not justify deployment.

## Separate span-only test

Registered before February 12–23. Hold the buffer at EUR 4.50 and test spans of EUR 22 and EUR 14 against pinned V3. This isolates moving the outer quotes while preserving the first bid and ask. Use the same evidence requirements and scoring as above. These dates and candidates form a second comparison.

The teammate's proposed regime switch would choose between fixed books using information known at the gate. Its hurdle is to beat both always using the aggressive book and always using V3 on unseen dates. Define favorable and unfavorable regimes by the *relative* subsequent profit of the two books. That outcome can label historical examples but cannot select a book on the same date.

## Historical replay results

Across 183 matched 60 MW delivery days through January 30, the highest cumulative cash in the 15-case sweep came from a EUR 2.50 buffer and EUR 14 span. It gained EUR 309,355 before settlement feedback, EUR 259,985 after estimated feedback, and lost EUR 58,977 relative to V3 when both books also paid a hypothetical EUR 5 per filled MWh. The same 60 MW cap applied to each side of every book. Holding the original buffer with a span of EUR 22 produced a smaller estimated gain of EUR 123,095 and retained EUR 40,190 under that stress, including EUR 4,795 in January. Two January noon windows overlapped a missing native book. Even the highest reconstructed January 30 score ranked sixth.

At a hypothetical 180 MW against 164 days of released 60 MW competition, the EUR 4.50 buffer and EUR 22 span gained EUR 207,835 after estimated feedback, dropping to a EUR 5,973 loss with EUR 5 per changed MWh. In a separate 365-day zero-team archive the same comparison gained EUR 188,594 at the fitted feedback and lost EUR 277,316 at twice that coefficient. The actual 180 MW field can submit different rival orders.

For reproduction, run the capture and grading scripts in research/methods. The grader takes the directory containing the [auction engine at the evaluated revision](https://github.com/Krzysztof-Ad/SFHackathon/blob/e3bdc2b9aaa926dae0fe32c0db78b07c574ed484/research/methods/score_wider_phase.py), the paper receipt directory, the live state directory, the curve directory and a daily output CSV. The forward stress applies only to the absolute change in net filled MW; the historical 60 MW all-fill stress charges each policy's entire filled volume.

The [60 MW factorial replay](https://github.com/Krzysztof-Ad/SFHackathon/blob/d916003298ded621622318f48ed648e2353d9051/research/methods/thermal_gate/buffer_span.md) includes field ranks, missing dates, and monthly results. The [180 MW study](https://github.com/Krzysztof-Ad/SFHackathon/blob/0667674657307721ad9ed39a5c5e06925e5b2558/research/methods/physical_midpoint/buffer180/README.md) includes the 2024 archive and thinner 60 MW rival field as separate scenarios.

To diagnose a gain or loss, the forward grader breaks the gross cash change into the additional signed MWh evaluated at the native clearing price, plus the change in clearing price applied to the new position. The two terms sum to the raw difference. Settlement feedback is estimated separately.

## Registered February outcomes

All twelve margin-comparison books were sealed before deadline. Moving just the first margin from EUR 4.50 to EUR 2 lost EUR 1,680 versus native after estimated feedback. Compressing the span to EUR 22 as well gained EUR 3,102, but lost EUR 9,867 under the EUR 5 stress and lost EUR 12,688 excluding its two best days. On eight of twelve registered span-only days (February 12–19), holding the EUR 4.50 buffer and using a EUR 14 span gained EUR 12,388, or EUR 4,777 under the same stress. Dropping its two best days reversed the gain to a EUR 3,528 loss. The research capture stopped before the last four span-only days. These results support keeping the native book as fallback. [Margin outcomes](../methods/v3-buffer-forward/margin.csv) · [Span outcomes](../methods/v3-buffer-forward/span.csv)

The [power and sizing replay](https://github.com/Krzysztof-Ad/SFHackathon/blob/25e85d0/research/methods/thermal_gate/power_frontload.md) covers alternative weights. The separate [prospective narrower-book switch](https://github.com/Krzysztof-Ad/SFHackathon/blob/94d4bd71c83b7e7e6f6eb9bd01dfd0098ad02410/research/methods/physical_midpoint/buffer180/router/forward/README.md) trailed the fixed tight book on its ten recorded days.
