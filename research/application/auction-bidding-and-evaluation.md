# Evaluate an auction bid and its settlement

Compare limit prices and sizes using signed filled MWh × (realised price − clearing price). Use abstention as a zero-P&L reference. The live auction can fill orders partially and settles filled positions automatically. [[live-simulation]]

## Replay the rules of the market

Model clearing prices, allocation and fills jointly with the realised price. Insert hypothetical orders into historical curves to test how size changes clearing prices and fills, including ties and partial fills. Vary assumptions about team price impact at settlement, since historical market outcomes exclude team orders. Use only information available at the gate to choose bids. [[call-auctions]] · [[live-simulation]]

## Compare completed days

Compare total P&L in EUR, worst day and filled volume for the same opportunity set. For a new signal, compare the same order policy with and without it on later days using information available at each gate. The Czech evidence includes separate tests of continuous exits and hypothetical settlement marks. [[strategy-evidence]]

For a measured comparison of raising both sides against cutting the side opposed by two gate-time signals, see [[v3-volume-sizing]].
