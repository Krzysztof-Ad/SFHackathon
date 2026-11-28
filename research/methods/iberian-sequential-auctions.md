# Can the frozen two-auction bid transfer to the Iberian market?

**The frozen two-auction rule lost €138 in Spain and €31 in Portugal from January through October. It led all six active controls in November, earning €58 and €20, respectively. Neither zone met the large-advantage requirement across both windows.** All four active-control medians were below zero. At the €10/MWh stress fee, the rule lost money in every zone and window. The reader and secondary protocol were committed before downloading the first 2026 auction report. [Iberian freeze](https://github.com/Krzysztof-Ad/SFHackathon/commit/f9bdd2e) · [Frozen strategy](https://github.com/Krzysztof-Ad/SFHackathon/commit/ca077fc)

## Performance at the two cost assumptions

| Area and dates | Entry MWh | Unclosed MWh | Net at €2 | Net €/MWh | Net at €10 | Worst day / drawdown | Controls beaten | Active median | Best control and net | Paired difference, 95% interval |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| Spain, Jan–Oct | 79.075 | 0 | −€138.04 | −1.75 | −€770.64 | −€12.82 / €175.08 | 4/6 | −€349.56 | Direction, €39.13 | −€177.17 [−288, −74] |
| Spain, Nov 1–27 | 17.250 | 0 | €58.36 | 3.38 | −€79.64 | −€19.96 / €26.97 | 6/6 | −€43.18 | Direction, €22.10 | €36.26 [−32, 132] |
| Portugal, Jan–Oct | 173.825 | 0.025 | −€30.79 | −0.18 | −€1,421.39 | −€29.23 / €167.35 | 4/6 | −€223.37 | IDA1 ±€40, €41.06 | −€71.85 [−283, 147] |
| Portugal, Nov 1–27 | 13.975 | 0 | €19.79 | 1.42 | −€92.01 | −€14.19 / €22.24 | 6/6 | −€65.39 | IDA1 ±€40, €13.13 | €6.66 [−51, 77] |

The interval compares total net cash with that window’s strongest active control using the original circular seven-observation block bootstrap. Missing calendar dates can fall within an observation block. The uncertainty calculation conditions on the chosen comparator. Only one Portuguese 0.025 MWh lot lacked an eligible third-auction exit. Its assigned €6.25 loss plus fees is included. Aggregate local volume and strictly through-limit fills remain paper-execution assumptions. [Scoring code](replay_late_auctions.py)

| Control net at €2/MWh | Spain Jan–Oct | Spain November | Portugal Jan–Oct | Portugal November |
|---|---:|---:|---:|---:|
| IDA1 ±€2 | −€670.65 | −€114.27 | −€845.76 | −€126.87 |
| IDA1 ±€15 | −€147.54 | −€31.20 | −€112.38 | −€33.24 |
| IDA1 ±€40 | −€0.28 | €7.35 | €41.06 | €13.13 |
| Rolling median basis | −€552.54 | −€110.13 | −€573.96 | −€119.53 |
| Ridge fair value | −€551.59 | −€55.17 | −€334.36 | −€83.41 |
| Rolling direction | €39.13 | €22.10 | €17.38 | −€47.37 |
| No trade | €0 | €0 | €0 | €0 |

## Coverage and shared prices

The January–October replay had **266 eligible dates and 12,768 afternoon quarters** per area. Of 304 calendar dates, two were clock changes, two lacked an IDA1 price file in the directory (17 March and 12 August), and 34 had a published IDA1 file with a header and terminator but no price rows. Of the 12,768 IDA1 opportunities, 12,624 had an IDA2 price and 12,720 had an IDA3 price. The local-volume archive lacked IDA3 on 1 April, IDA2 on 16 April, both on 22 April, and IDA2 on 18 and 27 August. November had all three prices for all 1,296 afternoon quarters on all 27 days. An empty first auction produces no signal, while positions already entered retain the frozen exit treatment. [Example empty IDA1 report](https://www.omie.es/en/file-download?parents=marginalpibc&filename=marginalpibc_2026011401.1) · [Volume directory](https://www.omie.es/en/file-access-list?realdir=pibci_stot)

Zonal prices frequently coincided. Among all regular-day afternoon quarters with both zonal prices for a given session, January–October had equal Spanish and Portuguese prices in **9,445/12,768** IDA1 quarters, **10,420/14,304** IDA2 quarters and **10,563/14,400** IDA3 quarters. The latter two denominators include dates with unavailable IDA1. In November the three counts were **1,215, 1,194 and 1,176 out of 1,296**. The difference in traded MWh partly reflects separate fits to each zone’s historical prices. These two comparisons share many market outcomes. [OMIE price directory](https://www.omie.es/en/file-access-list?realdir=marginalpibc)



## Secondary geographic protocol

Apply the Czech/Slovak rule at commit ca077fc to Spain and Portugal with local monthly refits, unchanged features, ridge penalty, carry-through adjustment, limits, auction-clearing assumptions and six active controls. Score 1 January–31 October 2026 and 1–27 November separately in both zones. A large result in a zone requires positive net, at least 25% above a positive median of the six active controls, and a win against at least five of six in **each** window. Report the gap and paired seven-observation block interval against the best control. Spain and Portugal sometimes clear at the same zonal prices in the coupled auction, so they supply a test of geographic transfer with shared shocks. Report their price agreement. The implementation reads the original strategy and scoring functions directly. [Frozen design](https://github.com/Krzysztof-Ad/SFHackathon/commit/ca077fc) · [Iberian reader](replay_iberian_auctions.py)

Before opening any Iberian 2026 auction outcome, inspect only delivery on 15 December 2025. The six public trial files have IDA1/2 prices for quarters 1–96 and IDA3 for 49–96. At H13Q1, the three prices in both areas are €86.07, €85.49 and €91.29/MWh. IDA2 purchases and sales were 345 and 323.5 MWh in Spain and 11.75 and 33.75 MWh in Portugal. The corresponding IDA3 figures were 297.25/293.75 and 53.25/43.5 MWh. MARGINALPIBC prices are Portugal then Spain. PIBCI_STOT sums the magnitude of signed C (buy) and V (sell) local categories across acquisition, pumping and production units for each zone, then converts reported MW to MWh by multiplying by 0.25. Its MI total duplicates the jurisdictions and is excluded. Blank values within reported volume rows contribute zero, while absent reports remain missing. Some volume cells display whole MW. One 0.1 MW lot requires at least 1 MW reported on each relevant auction side under the 10% assumption. [OMIE file specification, §§5.2.1.1 and 5.2.2.5](https://www.omie.es/sites/default/files/2025-09/formato_ficheros_inf_pub_137.pdf) · [Example price file](https://www.omie.es/en/file-download?parents=marginalpibc&filename=marginalpibc_2025121503.1) · [Example volume file](https://www.omie.es/en/file-download?parents=pibci_stot&filename=pibci_stot_2025121503.1)

Download the latest numbered daily report versions listed by OMIE, excluding the local daylight-saving transition dates. Start on 9 October 2025 to supply the January fit’s 84-day history. For 2025 training only prices are required. For each 2026 regular day, cache three price files and the two local-volume reports needed by the fill proxy. The OMIE directories offer individual daily files for these years. The same files cover both areas. A missing IDA1 price removes the opportunity, an unavailable IDA2 entry cannot fill, and an entered position without a qualifying IDA3 offset takes the frozen €250/MWh debit plus fee. Report the publication coverage. No market outcomes in either 2026 window have been read in this study at protocol freeze. [Price directory](https://www.omie.es/en/file-access-list?realdir=marginalpibc) · [Volume directory](https://www.omie.es/en/file-access-list?realdir=pibci_stot)

```sh
python3 research/methods/replay_iberian_auctions.py /tmp/sfh-omie-auctions
```
