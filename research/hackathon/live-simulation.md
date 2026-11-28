# Live simulation floor notes

Source for the timing and rules below is the team's oral update in Prague on 28 November 2026. See [[sf-quant-hackathon-2026|the event brief]] for the public announcement.

## Rules reported before the briefing

- Full details at **20:00 Prague time**. Order entry opens at **20:30**.
- One simulated day takes **one real minute**. Participants trade in one shared market.
- Buy and sell equal amounts of energy within each simulated day. No position carries into the next day.
- **Tentative.** We may be able to see trades before bidding. The score may be executed sale proceeds minus executed purchase cost. Confirm both at the briefing.

## Track fills through the close

Compute inventory as filled buys minus filled sells in MWh. In an illustrative day, we submit 3 MWh on each side. A 2 MWh buy fill at 40 per MWh leaves **+2 MWh**. A 2 MWh sell fill at 46 per MWh brings inventory to **0 MWh**. If those are the final fills, 1 MWh on each side went unfilled. Under the tentative cash scoring rule, the gross result is **2 × 46 − 2 × 40 = +12** in currency units. Open orders can still change the balance if they fill.

## Briefing and first simulated day

1. Get a worked example from the organizers. Confirm when the day closes, which contracts or intervals can offset each other, whether selling first is allowed, and how the score treats fees and any residual position. Establish how orders get matched, how fills are priced and reported, and which market data are available before each decision.
2. On day one, use the official clock and have one teammate track the day's confirmed fills and outstanding orders. If the briefing establishes a way to close in time, use the smallest allowed size to walk one buy and sell through submission, fills and scoring. Reserve time for partial fills and reconcile the final position and score with the simulator.

## Competitor-flow hypothesis

If the feed identifies trade aggressor side before our decision, test whether more buy-initiated than sell-initiated MWh in a fixed early window predicts a higher price for the same contract later that day. Fix the windows first, use only prints known at each cutoff, and exclude our trades if identifiable. Compare the later price change with days without a buy imbalance. Drop the signal if it fails to predict a larger rise. If prints or aggressor side are unavailable, use the minimum-size fill-and-close procedure as the baseline and keep the entries independent of estimated competitor flow.

The common deadline also gives us a test if the feed shows a two-sided book. Over several days, record how much of one minimum-size offset could execute at the displayed prices early in the day and just before the cutoff. Compare the same contract, size and side across those windows. If late exits repeatedly cost more or have less depth, start closing earlier. The daily balance rule alone gives no direction for the last price.
