# Bounded 60 MW V5 volume-quantile blend trial

The pinned incumbent is V3 `f0b3bba`. This staged candidate uses a fixed 25 percent of the signed untrailed V5 price and 75 percent of the native V3 price, sampled separately at cumulative volume midpoints 3, 9 through 57 MW. All ten 6 MW rungs per side are preserved. A missing or unverified source, invalid limits or a rounded self-cross uses the original V3 book. The audit saves both full books and V5 receipt hashes before submission.

The single-writer watchdog permits one to three attempts, with one as the operator default. It restores pinned V3 on reaching the bound, timeout, health failure or loss on released marks. The early loss check uses the original shadow at the released market price. Compare settled books with exact curve reinsertion. [Historical and prospective replay](https://github.com/Krzysztof-Ad/SFHackathon/blob/3825195/research/methods/thermal_gate/quantile_blend.md)
