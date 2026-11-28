# One bounded V5 center trial at 60 MW

Pinned V3 at `f0b3bba` supplies the native 24-hour, ten-rung, 6 MW-per-rung book. This release allows one accepted book. For each hour it moves both sides by the difference between the untrailed V5 center and the native V3 center, capped at ±€5/MWh. The untrailed center is corrected DA plus pure physical spread divided by 0.45, limited to ±€35 from DA. Both ladders keep their original order and sizes.

The open-round reader verifies the game, round, gate, deadline, complete UTC product grid, official limits, registered forecast hash, pinned model block, and pricing source. The prior native book is the fallback when the evidence is absent or invalid. The writer records the selected book, matching full V3 shadow and forecast evidence before submission. The one-book watchdog inherited from `c3b3953` restores V3 after acceptance or on timeout.

On 26 registered 60 MW auctions from 31 July through 25 August, a subsequent same-curve replay of the bounded center earned €63,355 more than native V3. Early and late halves gained €43,801 and €19,555. The worst relative day lost €6,140. The bounded transform was designed after examining those auctions. An official comparison requires replaying the saved full V3 shadow after settlement.
