# September 12 V5 cap5 trial

The actual V5 no-trail shift earned **€1,601.69**. Replacing all submitted orders with the precommitted full-size V3 book produces **−€601.40**, a difference of **+€2,203.09** at the same published settlement. V5 filled 558 MWh, including 78 bought and 480 sold. V3 filled 438 MWh, with 42 bought and 396 sold. V5's extra turnover was 27.4%. September 12 is one delivery day. [Published score and reconstruction hashes](grade.json) · [24 hourly comparisons](hourly.csv)

The server accepted revision 1 at 23:21:43.716 UTC, 16.284 seconds before deadline. All 24 hourly price ladders moved, with every 6 MW rung preserved and the displacement capped at €5/MWh in both directions. Scoring removes the actual 480 rows from the official curves and re-clears each full book. Re-insertion reproduced all published fills exactly and clearing prices within €0.000048/MWh. The fill-priority interval for the lift was a single value. [Grader and policy checks](../grade_live_ladder.py)

Eleven hours contributed positive paired cash, three were unchanged to the nearest cent and ten were adverse. Extra purchases contributed +€625 at 11 UTC and +€610 at 13 UTC. Additional sales at 04 UTC contributed +€551. The largest losses were −€486 at 17 UTC and −€401 at 15 UTC. At 17 UTC V5 sold 12 MWh while V3 would have had no execution. At 15 UTC V5 sold six fewer MWh. [Hourly cash and executed quantities](hourly.csv)

Charging each policy an additional €5 or €15 per executed MWh leaves V5 ahead by €1,603 or €403 respectively. The turnover charge that erases the observed gain is €18.36/MWh. The linear settlement sensitivity of −€0.0187/MWh per additional net MWh gives a €2,204 lift. These are hypothetical stresses. [Hourly positions](hourly.csv)
