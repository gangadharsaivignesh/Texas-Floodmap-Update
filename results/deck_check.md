# Deck check

Every number in the final presentation, next to the value this run of `src/flood_analysis.py` computed. Slides round to one or two decimals.

Run on the full OpenFEMA Texas files (tx_claims.csv, tx_policies.csv) on Sai's laptop, 13 December 2026: `python3 src/flood_analysis.py --no-map`. Every number matches.

| Slide | Number | Presented | Recomputed |
|---|---|---|---|
| A4 | Texas claims in the file, all years (Week 1 count) | 394,204 | 394,204 |
| 2 | Claims 2009-2025, zone known | 163,552 | 163,552 |
| 2 | Policy-years 2009-2025 | 11.66 million | 11.66 million |
| A4 | Counties | 254 | 254 |
| 3 | Outside share of claims | 55% (90,265 of 163,552) | 55% (90,265 of 163,552) |
| 3 | Outside share of insured homes | 70% | 69.9% |
| 2 | Outside rate per 1,000 policies | 11.1 | 11.08 |
| 2 | Inside rate per 1,000 policies | 20.9 | 20.86 |
| 2 | Rate ratio outside/inside (95% CI) | 0.53 (0.53-0.54) | 0.531 (0.526-0.537) |
| 3/A3 | Statewide ratio 2009-16 -> 2018-25 | 0.52 -> 0.71 | 0.523 -> 0.713 |
| A3 | Ratio 2018-2021, before Risk Rating 2.0 | 0.73 (0.71-0.75) | 0.733 (0.712-0.754) |
| A2 | Poisson chi2/df (overdispersion) | 52 | 52 |
| A2 | Poisson CIs too narrow by | about 7x | 7.2x (sqrt of chi2/df) |
| 5/A2 | Holdout log-lik per cell: NB / baseline / Poisson | -1.21 / -20.96 / -28.41 | -1.21 / -20.96 / -28.41 |
| A2 | Same, without 2017 | -1.20 / -9.94 / -11.57 | -1.20 / -9.94 / -11.57 |
| 3/A3 | Change in ratio per year (p) | x0.99 (p = 0.60) | x0.993 (p = 0.60) |
| A3 | Cameron's share of 2025 outside-zone claims | 1,044 of 1,757 | 1,044 of 1,757 |
| A1 | Counties above 1 (shrunk, 2009-25) / in all three windows | 16 / 7 | 16 / 7 |
| A1 | Shrunk ratios, the 7 counties | 4.62 3.86 3.13 1.83 1.33 1.28 1.23 | 4.62 3.86 3.13 1.83 1.33 1.28 1.23 |
| A1 | The 7 robust counties | Willacy, Cameron, Randall, Ellis, El Paso, Tarrant, Bexar | Willacy, Cameron, Randall, Ellis, El Paso, Tarrant, Bexar |
| 4 | Cameron outside vs inside claims (rates) | 2,237 vs 358 (10.8 vs 2.8) | 2,237 vs 358 (10.8 vs 2.8) |
| 1/4/8 | Three counties: outside claims/policy-years | 2,423 / 215,416 | 2,423 / 215,416 |
| 4/8 | Three counties: inside claims/policy-years | 436 / 143,119 | 436 / 143,119 |
| 1/4/8 | Three counties: rates and ratio | 11.2 vs 3.0 (3.7x) | 11.25 vs 3.05 (3.69x) |
| 6 | Three counties without 2017 / 2018-2025 | 3.7x / 4.3x | 3.74x / 4.31x |
| 7/8 | Watch counties: rates and ratio | 6.6 vs 4.8 (1.4x) | 6.55 vs 4.79 (1.37x) |
| chart | Rest of Texas: rates | 11.2 vs 22.5 (0.5x) | 11.18 vs 22.49 (0.50x) |
| 9 | Randall outside claims | 62 | 62 |
| 6/A1 | Counties above 1, storm years as clusters | 9 | 9 |
| 6/A1 | Storm-year 95% ranges (Willacy, Cameron, Randall) | 1.82-5.92, 1.37-4.83, 1.07-4.67 | 1.82-5.92, 1.37-4.83, 1.07-4.67 |
| A1 | Storm-year 95% ranges (watch counties) | 0.92-3.02, 0.77-2.09, 0.92-1.72, 0.84-1.75 | 0.92-3.02, 0.77-2.09, 0.92-1.72, 0.84-1.75 |
| 6/A1 | Paid claims only, shrunk ratio (Willacy, Cameron, Randall) | 3.78, 5.14, 3.65 | 3.78, 5.14, 3.65 |
| 6 | Paid claims only: lower bounds of the three above 1 | Yes | Yes |
