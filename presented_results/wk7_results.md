# Week 7 results (5 Dec 2026)

## Raw-file checks (Sai's run of code/wk7_raw_checks.py on tx_claims.csv + tx_policies.csv)
Claims 2009-2025 (all zones): 165,230; zone D claims 43; paid share 0.814. Policy file has no policyTerminationDate.
| check | state ratio | counties with shrunk CI > 1 | Willacy | Cameron | Randall | Ellis | El Paso | Tarrant | Bexar |
|---|---|---|---|---|---|---|---|---|---|
| Week 5 baseline | 0.531 | 16 | 4.62 (3.44) | 3.86 (3.46) | 3.13 (1.87) | 1.83 (1.17) | 1.33 (1.04) | 1.28 (1.12) | 1.23 (1.05) |
| zone D as outside | 0.532 | 16 | 4.61 (3.44) | 3.86 (3.46) | 3.12 (1.87) | 1.83 (1.17) | 1.33 (1.03) | 1.28 (1.12) | 1.23 (1.05) |
| paid claims only | 0.522 | 17 | 3.78 (2.55) | 5.14 (4.49) | 3.65 (1.94) | 1.69 (1.00) | 1.68 (1.19) | 1.47 (1.25) | 1.31 (1.07) |
| policy-year split | 0.528 | 16 | 4.64 (3.46) | 3.87 (3.46) | 3.06 (1.83) | 1.81 (1.16) | 1.33 (1.03) | 1.28 (1.12) | 1.22 (1.04) |
(shrunk ratio, lower 95% bound). Baseline matches Week 5 exactly.

## Storm-year check (code/wk7_year_bootstrap.py, years resampled within county, 2,000 draws)
9 counties CI > 1 (Week 5 method: 16). Willacy 3.29 (1.82-5.92), Cameron 2.57 (1.37-4.83), Randall 2.24 (1.07-4.67) hold.
Ellis 1.66 (0.92-3.02), El Paso 1.27 (0.77-2.09), Tarrant 1.26 (0.92-1.72), Bexar 1.21 (0.84-1.75) cross 1.

## Bambi NB mixed model (code/wk7_mixed_model.py): claims ~ outside + year + (1 + outside | county), offset log(policies)
No county CI > 1 in any window. Typical-county ratio: all 0.985 (0.883-1.098); no 2017 1.016; 2018-25 1.085. County slope SD 0.21 / 0.23 / 0.17. r-hat <= 1.012.
Ranks (all / no2017 / late): Willacy 1/1/1, Cameron 5/5/3, Randall 4/4/5, Ellis 13/8/6, El Paso 79/85/76, Tarrant 35/32/58, Bexar 90/84/74.

## Two-tier ask (Sai chose 5 Dec): Willacy, Cameron, Randall first; Ellis, El Paso, Tarrant, Bexar on watch. Deadline 9 December.
3 counties: outside 11.25 per 1,000 (2,423 / 215,416), inside 3.05 (436 / 143,119), ratio 3.69. No 2017: 3.74. 2018-25: 4.31.
4 watch counties: 6.55 vs 4.79, ratio 1.37.
