# Can a lagged switch improve on two fixed order books?

The safe book is pinned V3 with buffer €4.5 and span €30.5. The tight book retains the same center, inner €4.5 buffer, power and quantities, reducing only the span to €14. A logistic model forecasts whether tight will earn more than native after auction price impact and the modeled settlement feedback of €0.01843 per net MW change. A separate fit at each size uses the same specification. The hard switch enters tight at a probability of at least 55%, returns to native at 45% or below and retains the earlier choice in between. The soft book linearly interpolates each individual limit, then runs its own auction clearing. [Frozen design](registration.json) · [Inputs and fit](run.py) · [Counterfactual clearing](grade.py)

For delivery D, features and training labels end on D−4. Features are D−4 tight-minus-native cash, three-day and seven-day mean excess cash divided by capacity, the three-day mean settlement spread minus the preceding four-day mean, and seven-day mean absolute spread. The thresholds and L2 penalty C=0.25 were fixed before evaluating the router. Each fit standardizes only its training inputs and uses the most recent 120 eligible complete dates with at least 60. Seven consecutive marked days are required for the current features. Missing inputs default to native. The historical studies were reconstructed from gate-safe data on dates previously examined for fixed books. [Historical probabilities and state](historical/historical-routes.csv)

| Historical markets | Capacity | Hard vs native | Hard vs tight | Soft vs native | Soft vs tight | Hard accuracy when the better book changed |
|---|---:|---:|---:|---:|---:|---:|
| 183 complete 2024 July–December dates | 60 MW | +€87,097 | −€52,938 | +€73,842 | −€66,193 | 49% |
| Same background curves | 180 MW | +€54,985 | +€146,099 | +€7,783 | +€98,897 | 53% |
| 164 released August 1–January 12 dates | 60 MW | +€174,576 | −€68,189 | +€91,370 | −€151,396 | 51% |
| Same released rival books | 180 MW | +€134,990 | −€165,943 | +€144,096 | −€156,837 | 48% |

On released markets, the hard switch chose tight on 115 of 164 days at 60 MW and 96 at simulated 180 MW. It selected the better book on 54% and 50% of days respectively. The soft book gave up part of the tight book's upside while reducing the penalty on days when tight lost. Neither switch exceeded both fixed books on released data. The 180 MW case holds rival 60 MW books fixed. The router's regime label is the sign of the two policies' payoff difference, so switch accuracy does not describe a direct forecast of market direction. [Every day](historical/daily.parquet) · [All windows, transitions, upside capture and drawdown](historical/summary.csv)

Ten of the twelve registered February 15–26 dates had a sealed decision. At 60 MW, hard and soft beat native by €12,755 and €12,929, while finishing €18,098 and €17,924 below always tight. At simulated 180 MW, hard and soft also trailed always tight. [Prospective outcomes, coverage and official peers](forward/README.md)
