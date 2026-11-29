# One 6 MW rung when both books point the same way

We tested one small increase in hourly exposure when native V3 would fill between 6 and 18 MW in one direction at original V5's gate-time day-ahead forecast and full V5 would fill at least 30 MW in the same direction. The candidate moved V3’s outermost rung to the least aggressive same-side V5 price that crossed the forecast and kept the book uncrossed. All hours use ten rows and 60 MW per side. The selector reads the submitted native book or its pre-acceptance shadow and the frozen original V5 forecast and tapered price ladder. [Registered mechanics and evaluation dates](protocol.md)

## Twelve future delivery days

**Keep native V3.** The one-rung candidate earned −€44,927 on March 20–31, 2026. Pinned native V3 earned −€41,527 and full V5 earned −€214,051. The candidate trailed native by €3,399 gross, €4,656 at €5 per changed MWh and €7,170 at €15. Removing the two best incremental days at each stress left respective deficits of €4,353, €5,460 and €7,674. Native peak-to-trough cash loss was €80,566, the candidate's €84,919 and full V5's €274,563. [Forward scorecard](forward.summary.csv) · [Daily cash and changed energy](forward.daily.csv)

All twelve books were sealed at least 15.98 seconds before their real deadlines. Grading reproduced every price and all 5,760 order rows from the frozen native and original physical inputs. The candidate changed eight buy quotes and 45 sell quotes, moving net fills in 42 of 288 hours by 251.386 MWh. Compared with native, the buys lost €303 and the sells lost €3,096. Four days gained, six lost and two had identical cash. Queue bounds produced identical cash for all three alternatives throughout. [Gate receipts and complete books](forward/) · [Paired hourly results](forward.csv) · [Auction and book fingerprints](forward.sources.csv)

Across the 11 complete noon windows ending March 21–31, the candidate earned −€63,530, native −€60,111 and full V5 −€242,755. Actual returns were −€378,005 for aLLMighty, −€177,043 for gex, −€261,261 for Els and −€60,111 for our team. Holding rivals fixed on those windows, the candidate would have **increased the March 31 noon gap to third by €3,419**, from €138,566 to €141,986. Native protected our relative standing better than the proposed adjustment. [Matched official returns and projected gap](forward.noon.csv)

## Historical result

The candidate earned €329,325 across 135 delivery days, €3,218 more than native V3 (€326,107). Removing its two largest daily gains left a loss of €873 versus V3. After €5 per absolute changed net MWh the candidate trailed by €6,124, or €9,975 after removing the best two stressed days. At €15 the corresponding deficits were €24,807 and €28,178. The last 29 matched days, January 17–February 16, lost €1,957 raw and €3,907 at €5. January 24 lacked an accepted native book and January 28 lacked original V5’s frozen book. [Daily cash](historical.daily.csv) · [Totals, stresses, monthly splits and drawdowns](historical.summary.csv)

| Historical delivery dates | Days | Raw lift over V3 | Lift at €5/MWh | Lift at €15/MWh |
|---|---:|---:|---:|---:|
| October 3–31 | 29 | +€154 | −€1,675 | −€5,331 |
| November | 30 | −€1,282 | −€3,753 | −€8,695 |
| December | 31 | +€6,568 | +€4,378 | −€2 |
| January, matched days | 29 | −€2,639 | −€4,472 | −€8,137 |
| February 1–16 | 16 | +€418 | −€602 | −€2,642 |

The rule moved one quote in 458 of 3,240 hours. Re-clearing changed filled exposure in 315 hours by a total of 1,868.339 MWh. The 302 buy adjustments gained €87 on 1,332 changed MWh, and the 156 sell adjustments gained €3,131 on 537 changed MWh. Full V5 earned €261,024 more than native across all hours. Only €2,134 of its advantage occurred in the hours where the one-rung rule acted. The remaining €258,890 came from hours this rule left unchanged. [Hourly proxy, direction, re-cleared cash and signed fills](historical.csv)

The 132 complete noon-to-noon returns give the candidate €336,719, native €330,943 and full V5 €654,638. aLLMighty aLLMonds earned €90,905, gex €644,795, Els €450,834 and our team actually earned €333,018. On the final noon snapshot the actual gap to the third rival was €201,715. Replacing only our actual cash on those matched windows reduces that gap by €3,701 to €198,014 if the other teams’ scores stay fixed. Some intervening actual books were trials. The candidate’s improvement over native and over actual therefore differ. [Official scoreboard reconciliation](historical.noon.csv)

## Reproduction

The official March 2026 and historical books are 60 MW per side. Each hourly scorer strips the accepted team orders from the published curve, checks their reinserted price and fills, inserts native, one-rung or original V5, and multiplies its signed filled MWh by published settlement minus its independently re-cleared price. The experiment holds rival orders and published settlement fixed. The charge per absolute changed net MWh is a sensitivity to execution and settlement risk. Per-side volume and row limits are unchanged. Historical equal-price queue bounds had identical cash. [Shared auction engine](https://github.com/Krzysztof-Ad/SFHackathon/blob/e36c2a4ccd330384fa98b29e52f8601ff62a8f69/research/methods/score_wider_phase.py) · [Historical source fingerprints](historical.sources.csv)

Run from this directory with the repository’s Python environment and the local read-only archives.

```sh
python agreement.py grade 2025-10-03 2026-02-16
python agreement.py grade 2026-03-20 2026-03-31 --sealed --curves /private/tmp/sfh-thermal-gate/buffer180-fixed/router/curves --output forward.csv
python report.py historical.csv forward.csv
```
