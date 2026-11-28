# When can a Czech power position change?

A contract identifies a bidding zone, a delivery interval and a quantity. A flat 4 MW sale for 18:00–18:15 commits 1 MWh. The same MW for an hour commits 4 MWh. A generator or retailer may delegate responsibility for deviations to a balance responsible party (BRP). OTE runs Czech short-term markets and settles BRP deviations. ČEPS operates the transmission system and calls balancing services to keep supply and demand aligned. The regulator ERÚ approves OTE business terms. [OTE glossary](https://www.ote-cr.cz/en/documentation/useful-information/glossary) · [OTE business terms, revision 40 effective 1 August 2026](https://www.ote-cr.cz/en/registration-and-agreements/electricity-agreements/business-terms) · [Commission opinion on Czechia, March 2026](https://webgate.ec.europa.eu/circabc-ewpp/d/d/workspace/SpacesStore/12a39a1e-e459-4e0c-89ef-cc6796e11158/download)

| Prague local time | Decision for delivery day D |
|---|---|
| Before D−1 | Agree bilateral volumes or hedge a financial index. Physical schedules and financial hedges serve different obligations. |
| D−1 noon | Czech day-ahead auction gate closes. Enter price/quantity bids before the coupled market calculates zonal clearing prices and accepted volumes. OTE accepts hourly and 15-minute products. |
| D−1 15:00 | First intraday auction closes for all of D. Continuous Czech trading opens at 15:00. |
| D−1 22:00 | Second intraday auction closes for all of D. |
| D 10:00 | Third intraday auction closes for 12:00–24:00 on D. Czech intraday auctions cover 15-minute products. |
| Until H−5 min | Czech domestic continuous matching for the delivery interval starting at H. A limit order requires an available counterparty at an acceptable price. Both quarter-hour and hourly contracts exist. |
| Delivery and settlement | Measure physical production and consumption, account for balancing activations and settle the BRP's residual for each quarter hour. |

OTE quotes spot products in EUR/MWh, with a 0.1 MW quantity increment. Czech imbalance settlement and continuous quarter-hour trading started on 1 July 2024. The coupled day-ahead market adopted quarter-hour delivery on 1 October 2025. Use the product definition effective on the historical delivery date. [OTE market parameters](https://www.ote-cr.cz/en/short-term-markets/electricity/parameters-of-short-term-markets) · [OTE transition dates](https://www.ote-cr.cz/en/documentation/electricity-documentation/information-to-switch-to-15-min-interval) · [IDA delivery windows](https://www.ote-cr.cz/en/about-ote/ote-news/sidc-ida-pre-launch-event-presentation.pdf)

## Which side of a border can supply a late trade?

The 14 January 2026 Czech implementation brought continuous cross-border closure to H−30 on the German and Austrian borders. The same announcement retained H−60 for Slovakia and Poland. For an 18:00 interval these gates correspond to 17:30, 17:00 and, within Czechia, 17:55. Available cross-border capacity can run out sooner. OTE also describes temporary withdrawal of cross-border capacity around intraday auctions while domestic matching continues. [OTE and ČEPS border announcement](https://www.ote-cr.cz/en/about-ote/ote-news/ote-and-ceps-expand-opportunities-for-cross-border-intraday-trading) · [OTE SIDC operating windows](https://www.ote-cr.cz/en/short-term-markets/market-coupling-intraday-market/sidc)

The coupled day-ahead auction considers bids and feasible zonal net exchanges together. In the Core region, flow-based coupling has operated since June 2022. A change in Czech net exports affects loading on several grid elements, including lines beyond a bilateral border. Scarce network capacity can sustain different clearing prices. An observed Czech–German spread of €15/MWh is an exposure measure. Monetizing it requires an eligible position on both legs or a transmission right with a matching payoff. [ENTSO-E Core day-ahead process](https://www.entsoe.eu/bites/ccr-core/day-ahead/)

Continue with [[price-drivers-and-spreads]], [[imbalance-and-flexibility]] and [[public-power-data]].
