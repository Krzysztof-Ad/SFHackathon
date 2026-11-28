# Energy Hack 2025

Second Foundation's first hackathon took place in person at its Prague office on 29–30 November 2025. It was a 24-hour contest for four-person teams centered on backend engineering and performance. The fictional brief concerned a failing energy-system backend in a galactic crisis. The microsite directed participants to Discord. The organizer reported 18 teams, a scoreboard that shifted into the final hours, and three winning teams. [Event microsite](https://www.energyhack.cz/), [organizer announcement](https://www.linkedin.com/posts/secondfoundation_hackathon-activity-7391846106948595712-EHUB), [organizer recap](https://www.linkedin.com/posts/secondfoundation_energy-hack-2025-wrapped-up-we-welcomed-activity-7401878417731911682-iHTg)

## What teams built and how they scored

The Galactic Exchange team reports finishing second and published its Go exchange implementation. Its README describes a sequence of missions that unlocked further missions. Completing a mission awarded the listed points and updated the leaderboard. The repository includes copies of the mission texts committed on the event weekend. The contest-wide tie-break and final point totals remain unverified. [Team README](https://github.com/olexamatej/second-foundation), [event-weekend task files](https://github.com/olexamatej/second-foundation/tree/903aec5ecd3f098429530cb33e3656e24932b389/tasks)

| Mission | Requirement in the task file |
| --- | --- |
| Matching Engine (40 points) | Automatically match crossing orders within one delivery contract. Use best price first, then oldest order at the same price. Execute at the resting order's price and handle partial fills. It depended on earlier order functionality. |
| Exchange Persistence (45 points) | Preserve accounts, completed trades and active v2 orders across restarts. Active orders keep their priority, and trade IDs stay consistent. |
| Market Simulation Tier 0 (10 points) | Run a small end-to-end simulation correctly in 10 seconds. It required matching, order changes, order and trade queries, persistence and v2 serialization. |
| Market Simulation Tier 1 (50 points) | After Tier 0, complete a larger workload in 7.5 seconds, with correct state and no data corruption or races. |

[Matching Engine](https://github.com/olexamatej/second-foundation/blob/903aec5ecd3f098429530cb33e3656e24932b389/tasks/Matching%20Engine.md), [Exchange Persistence](https://github.com/olexamatej/second-foundation/blob/903aec5ecd3f098429530cb33e3656e24932b389/tasks/Exchange%20Persistence.md), [Tier 0](https://github.com/olexamatej/second-foundation/blob/903aec5ecd3f098429530cb33e3656e24932b389/tasks/Market%20Simulation%20Performance%20-%20Tier%200.md), [Tier 1](https://github.com/olexamatej/second-foundation/blob/903aec5ecd3f098429530cb33e3656e24932b389/tasks/Market%20Simulation%20Performance%20-%20Tier%201.md)

The runner-up cited profiling and persistence as central to its work. The mission dependencies show why teams had to get a correct path from order entry to trade records before speed work could earn points in the larger simulation. In 2026 the public brief puts teams on the bidding side of a live auction and evaluates strategies against an intraday market. Read the supplied rules and get a complete submission working early. The 2025 continuous matching rules, mission gates and runtime thresholds describe that earlier exchange-building problem. [Runner-up account](https://github.com/olexamatej/second-foundation), [[sf-quant-hackathon-2026]]

## Reported winner

Momin Musa's own post names SpeedMFF as the first-place team. A separate GitHub profile self-report also records a November 2025 EnergyHack win. Public searches of those participant leads, the SpeedMFF name, and the exchange terminology did not locate SpeedMFF's code or an organizer-owned task repository. The organizer's recap confirms three winning teams without naming them in the text. [Momin Musa's participant account](https://cz.linkedin.com/in/momin-musa-407aa1209), [GitHub profile accomplishment](https://github.com/krsion/krsion/blob/672bd501548f73a9bce20270e381feaaae018589/README.md), [organizer recap](https://www.linkedin.com/posts/secondfoundation_energy-hack-2025-wrapped-up-we-welcomed-activity-7401878417731911682-iHTg)
