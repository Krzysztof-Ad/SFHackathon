# One-sided sale reduction, October 4–15

The rule cuts expected V3 sales in half when both frozen gate spread forecasts are positive. Buy quantities and prices on both sides remain those of pinned V3. The September study suggested this narrowing, which was registered before the October evaluation. All 12 predeadline books were confirmed with 11.64–17.29 seconds left on the server clock. They contained 20 sale-reduction decisions across 288 hourly products. The symmetric purchase-only comparator activated on 10 hours. [Registration](design.json) · [Server confirmation](precommit.json) · [Gate receipt and source index](receipt-index.csv)

| Book | P&L | Gross MWh | Worst day | Daily-close drawdown | Sale-only gain over book | Sale-only wins / ties / losses |
|---|---:|---:|---:|---:|---:|---:|
| Sale-only | −€62,789 | 4,282.2 | −€37,960 | €65,474 | +€0 | 0 / 12 / 0 |
| Full V3 | −€58,867 | 4,435.2 | −€37,547 | €65,061 | −€3,922 | 2 / 6 / 4 |
| Purchase-only | −€54,246 | 4,291.2 | −€37,547 | €60,366 | −€8,543 | 3 / 3 / 6 |
| Either opposing side | −€58,168 | 4,138.2 | −€37,960 | €60,779 | −€4,621 | 1 / 9 / 2 |
| Both sides reduced on sale triggers | −€61,146 | 4,342.2 | −€37,754 | €65,267 | −€1,643 | 4 / 4 / 4 |
| Purchases reduced on sale triggers | −€59,511 | 4,402.2 | −€37,547 | €65,061 | −€3,278 | 4 / 4 / 4 |
| Half volume at all hours | −€29,515 | 2,244.2 | −€18,770 | €32,355 | −€33,274 | 6 / 0 / 6 |

The best sale-only date versus V3 was 2025-10-14 at +€985. The worst was 2025-10-10 at −€2,428. Removing the two best dates gives −€5,357 versus V3. Relative cash under €5 and €15 per executed MWh was −€3,157 and −€1,627. The preregistered linear settlement response gives −€3,896. Strict and inclusive fill-priority bounds differed by at most €0.00 across books. [Daily cash](daily.csv) · [All controls and risk measures](summary.csv) · [Hourly fills and cash](hourly.parquet)
