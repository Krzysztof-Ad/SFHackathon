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
