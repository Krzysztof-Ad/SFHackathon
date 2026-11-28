# Evaluate an entry and its same-day offset

Compare a simple early offset with waiting for a better price at the same permitted size and close deadline. Use abstention as a reference if the rules allow it. Define the conditions for entering, the last viable offset opportunity and the response to partial fills before comparing returns. [[live-simulation]]

## Replay the rules of the market

- **If orders clear in a call auction**, score candidate price and quantity pairs across the same scenarios. Model clearing prices, allocation and actual fills for both legs jointly, including ties, partial fills and any separate close-out auction. Insert our orders into the available curves to test how size changes prices and allocation. If the curves are unavailable, vary the fill and price-impact assumptions. Use only information available at each decision. [[call-auctions]]
- **If orders can execute continuously**, use contemporaneous executable prices and available size when reported. Model both sides' possible fill shortfalls and the remaining time to offset them. A public print gives price and traded volume. Queue position, additional depth and our price impact require their own evidence or sensitivity assumptions. [Czech trade-window replay](../methods/czech-trade-windows.md)

## Compare completed days

Compare the official score, share of days closed flat, unmatched MWh at the cutoff and worst day for the same opportunity set. Account for both legs' actual prices, fees and the official treatment of any residual. Report unresolved inventory explicitly whenever the replay lacks a close-out rule or executable offset price. For any new signal, compare the same order policy with and without it on later days using information available at the time. [[strategy-evidence]]
