# Classical trading strategies

A trader who expects prices to rise, a dealer posting bids, a fund unwinding an order, and a producer protecting revenue can all buy the same contract for different reasons. Their success criteria differ. Directional and relative-value trades seek a return after costs. A dealer seeks spread income after inventory losses. Execution starts with a required quantity and minimizes the cost of completing it. A hedge starts with an exposure outside the trading account and measures the combined outcome.

## Directional signals

### Time-series momentum

Moskowitz, Ooi and Pedersen (2012) found that an instrument’s own past excess returns predicted returns in the same direction over one to twelve months across 58 liquid equity-index, currency, commodity and government-bond instruments. At longer horizons the effect partly reversed. Gradual incorporation of news is one interpretation. The published factor uses a twelve-month lookback and a one-month holding period. [Original paper](https://doi.org/10.1016/j.jfineco.2011.11.003) · [Authors’ factor data and construction](https://www.aqr.com/Insights/Datasets/Time-Series-Momentum-Original-Paper-Data)

To reproduce the decision, calculate each instrument’s trailing excess return at month-end, buy a positive signal and sell a negative one, then scale position size by a volatility estimate available at that time. Compare with a permanently long position using the same instrument universe, risk scaling and roll schedule. A market moving sideways can trigger repeated reversals and costs. A sharp turn after a sustained trend leaves the position pointing the wrong way until the signal catches up. Price histories stitched across futures expiries require an explicit roll convention.

### Short-horizon reversal

Nagel (2011 working paper, published 2012) interpreted short-term equity reversal returns as compensation for providing liquidity. A temporary wave of selling can push a stock below the price other investors will subsequently pay. His reversal portfolios earned higher expected returns when the VIX was elevated, consistent with liquidity providers withdrawing during market turmoil. This result concerns equity portfolios and a particular liquidity regime. [Nagel, *Evaporating Liquidity*](https://www.nber.org/papers/w17653)

A simple daily implementation ranks stocks by yesterday’s return relative to their peers, buys recent losers, shorts recent winners, and measures the next day’s long–short return. Compare fills at the next tradable quotes with the same decision valued at midquotes. Bid–ask bounce can make alternating transaction prices look predictable even when the midpoint never moves. Genuine adverse news can keep a loser falling, and spreads, short-borrow fees and forced liquidation can consume the premium precisely when the historical gross opportunity looks largest.

### Scheduled announcements

Andersen, Bollerslev, Diebold and Vega (2002 working paper, published 2003) matched real-time exchange-rate quotations to expectations and actual macroeconomic announcements. Unexpected news produced jumps in exchange rates, with responses depending on the sign of the surprise. The evidence establishes rapid price discovery. A strategy earns the jump only if it can take the relevant position in time. [Original FX announcement study](https://www.nber.org/papers/w8959)

Record the consensus available immediately before release, the first released value, its arrival time and the first quote accessible after processing. Estimate a separate response by release type and currency quote convention. For a post-release trade, compare subsequent price movement from that executable quote against matched non-announcement windows and a flat position. A revised release, a consensus collected after publication, or a fill at the pre-release quote can manufacture a result. Simultaneous announcements may carry conflicting surprises.

## Relative value and carry

### Pairs trading

Gatev, Goetzmann and Rouwenhorst’s 1999 working paper formed stock pairs by historical proximity of normalized price paths. It tested six-month trading periods over 1962–1997 and found annualized excess returns of up to 12% for some self-financing portfolios of top pairs. The authors explicitly discuss market microstructure as a possible contributor. The number describes selected historical portfolios and depends on the capital convention. [1999 working paper and original sample](https://www.nber.org/papers/w7032)

The rule uses a year to form pairs, opens opposite dollar positions when the normalized paths diverge by two historical standard deviations, and closes on convergence or at the end of the trading window. Selecting the nearest paths does not establish an economic tie. Compare with randomly paired stocks traded under identical entry, exit and sizing rules. Report P&L on gross exposure or committed capital because near-zero net investment gives a meaningless return denominator. Both legs must be borrowable and executable. A takeover can permanently reprice one leg, and a partial fill can turn a spread into outright exposure. [Formation and trading rules](https://www.nber.org/system/files/working_papers/w7032/w7032.pdf)

### Carry

Koijen, Moskowitz, Pedersen and Vrugt (2018) define carry as the return implied by holding an asset while underlying market conditions stay fixed. For commodity futures, the shape of the futures curve helps determine this return as a contract approaches maturity. Across eight asset classes, their portfolios buying high carry and selling low carry earned positive historical returns. In commodities, subsequent price changes on average offset part of the carry. [Authors’ accepted manuscript, especially sections 2 and 4](https://research-api.cbs.dk/ws/portalfiles/portal/57294842/lasse_heje_pedersen_et_al_carry_acceptedmanuscript.pdf)

For a simple commodity example, take simultaneous quotes for two adjacent maturities, estimate the price change as the deferred contract ages toward the nearby point on an unchanged curve, and express it per unit of time. Rank comparable contracts monthly, hold the selected traded maturities and book their actual changes before rolling. Compare against a passive portfolio rolled on identical dates. A curve inversion can reflect acute scarcity. The whole curve can move farther against the position than its estimated roll gain, and thin deferred markets can make entry expensive. Adding a separate roll credit to an already fully marked futures position double-counts P&L.

## Market making and execution

| Decision | Mechanism and baseline | How a plausible result fails |
|---|---|---|
| Where should a dealer quote? | Avellaneda and Stoikov (2008) model a dealer quoting around an inventory-adjusted reservation price. A long dealer lowers both quotes to encourage sales and discourage purchases. Compare with symmetric fixed-spread quotes under the same order arrivals, horizon and closing inventory valuation. The paper compares policies in simulation under stylized midprice and fill processes. [Original market-making model](https://math.nyu.edu/inmemoriam/avellaneda/HighFrequencyTrading.pdf) | A fill immediately before a price fall can erase many spreads. Touching a quote does not establish that an order reached the front of the queue. Fees, cancel latency and the cost of liquidating residual inventory change the economics. |
| How should a known order be completed? | Almgren and Chriss (2000 manuscript, published 2001) trade off expected market impact against the volatility risk of holding the unexecuted balance. For a sale, measure arrival-price shortfall as quantity times arrival midpoint minus sale proceeds, plus fees. Compare an optimized schedule with equal slices over the same deadline and with immediate completion. [Original execution model](https://doi.org/10.21314/JOR.2001.041) | Quicker execution reduces exposure to price changes but can consume depth. An understated impact coefficient favors oversized slices. Comparing average fill prices while one policy leaves its hardest shares unfilled rewards incomplete execution. |

A market maker chooses whether to expose inventory on either side of a book. An execution algorithm inherits the parent order’s side and completion obligation. Order-level fills and inventory records support the first comparison. A parent order, arrival benchmark, child fills, fees and terminal quantity support the second.

## Futures and option hedges

A producer expecting to sell one unit at cash price S at a future date can short a matching futures unit at F₀ and close at F₁ when selling. Ignoring fees, combined proceeds equal S + F₀ − F₁, or F₀ plus the closing cash-minus-futures basis. A put on the future struck at K instead gives expiry proceeds of S + max(K − F₁, 0) − premium, ignoring financing and fees. Its effective floor depends on the closing basis. CME demonstrates both structures for grain producers. [CME grain hedging course](https://www.cmegroup.com/education/courses/introduction-to-grains-and-oilseeds/how-to-hedge-grain-risk) · [CME hedgers’ guide, 2015](https://www.cmegroup.com/trading/agricultural/files/grain-oilseed-hedgers-guide.pdf)

For example, suppose the initial future is 100, the put strike is 100 and the premium is 4, all in currency units per unit sold. At expiry the local cash price is 67 and the future is 70. The unhedged producer receives 67, the short-futures hedge delivers 97, and the purchased put delivers 93. At cash 127 and futures 130, the corresponding figures are 127, 97 and 123. These are constructed payoffs with a closing basis of −3 in both scenarios.

Match contract size, grade, location, maturity and planned quantity to the exposure. Compare no hedge, a fixed hedge fraction and the chosen hedge on the distribution of total sale proceeds and on peak cash needed for margin. Rising futures can trigger margin calls before the physical sale produces cash. A crop shortfall can leave an excess short position. An expensive put can consume much of the margin the producer wanted to protect. The benchmark for a hedge is the producer’s revenue risk over its sale horizon.
