# Presented results (Sai's runs on the full OpenFEMA files)

These are the outputs the final deck quotes, saved from the weekly runs on the full Texas files
(163,552 claims, 11.66 million policy-years). `src/flood_analysis.py` recomputes all of them;
compare its `results/deck_check.md` with these.

| File | From | Deck |
|---|---|---|
| wk3_key_numbers.md | Week 3 roll-up run, 8 Nov 2026 | slides 2, 3 |
| wk5_county_list.csv | Week 5 empirical-Bayes county list (16 counties, three-window flags) | A1 |
| wk7_results.md | Week 7 robustness, storm-year bootstrap, mixed model, two tiers (5 Dec 2026) | 4, 6, 7, 8, A1, A2 |
| wk7_county_ratios_yearboot.csv | storm-year (cluster bootstrap) ratios, every county | 6, A1 |
| wk7_county_ratios_mixed_{all,no2017,late}.csv | Bambi NB mixed model, by window | 6, A1, A2 |
| figures/Wk8_chart_three_tiers.png, figures/Wk8_county_map_notitle.png | charts on slides 4 and 7 | 4, 7 |
| figures/Wk3_biggest_finding_chart.png | statewide outside vs inside rate | 2 |
