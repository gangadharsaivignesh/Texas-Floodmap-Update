# Flood claims outside the flood zone: Texas, 2009–2025

**MSDS 696 Practicum II · Sai · Final project repository**
**Sponsor / audience:** Texas Water Development Board (TWDB), the state's NFIP coordinator and flood-mapping lead.

> **Bottom line.** Texas should update the flood maps in **Cameron, Willacy and Randall** counties first. There, insured homes *outside* FEMA's high-risk zone file **3.7 times** as many flood claims per policy as homes *inside* it (11.2 vs 3.0 claims per 1,000 policy-years). Statewide the zone works (outside homes file about half as often, 0.53×), so these three counties are where the line points the wrong way. Four more (Ellis, El Paso, Tarrant, Bexar) lean the same way but are not proven: watch, don't move.

The presented slides are in [`presentation/`](presentation/). Every number on them is recomputed by one script, [`src/flood_analysis.py`](src/flood_analysis.py), which writes a side-by-side check to [`results/deck_check.md`](results/deck_check.md). **The committed check is from a run on the full Texas files (13 Dec 2026): all 33 deck numbers match.**

---

## 1. The question and who acts on it

| | |
|---|---|
| **Question** | In Texas, how does the flood claim rate per insured policy **outside** the high-risk zone (the Special Flood Hazard Area, SFHA) compare with the rate **inside** it, is that gap growing, and which counties show the zone missing the most risk? |
| **Stakeholder** | TWDB flood-mapping program. |
| **Action** | Re-order the county map-update list: put first the counties where the current map misses the most risk. It changes the *order* of the list, not the amount of work. |
| **Why per policy** | Raw claim counts mislead: 55% of Texas claims are outside the zone, but 70% of insured homes are outside, so per home the outside rate is lower. The rate per 1,000 policy-years is the fair comparison. |

## 2. Data

| Source | What | Link |
|---|---|---|
| FIMA NFIP Redacted Claims v3 | Every NFIP claim; pulled for Texas (394,204 rows, 1978–2026, 84 columns) | API: https://www.fema.gov/api/open/v3/NfipClaims |
| FIMA NFIP Redacted Policies v3 | Every NFIP policy; pulled for Texas (11.6 million rows, 2009–2026) | API: https://www.fema.gov/api/open/v3/NfipPolicies |

**How Texas was separated from the national files.** Both datasets cover every NFIP claim and policy in the United States. Texas was pulled at the source: the OpenFEMA API was asked only for Texas rows (`$filter=state eq 'TX'` on claims, `propertyState eq 'TX'` on policies), paging 10,000 rows per request, giving `tx_claims.csv` and `tx_policies.csv`. Everything after that (years, zones, counties) is filtered locally in `src/flood_analysis.py`; Texas county FIPS codes all start with 48.

Both are public and need no key. API version 2 returned 0 rows for this pull, so version 3 is used. The raw files are **not committed** (they are large and anyone can re-download them): `python src/fetch_data.py` writes them to `data/`.

**Columns used:** claims `yearOfLoss`, `ratedFloodZone`, `countyCode`, and the three `amountPaidOn…` columns (paid-only check); policies `policyEffectiveDate`, `ratedFloodZone`, `policyCount`, `censusGeoid`.

**Analysed data after the decisions below:** 163,552 claims on 11,656,456 policy-years, 254 counties, 7,558 county × year × zone cells.

### Known limits of the data
1. **No map dates.** Neither file says when a county's flood map was last redrawn. If FEMA already redrew one of the three counties, the result describes the old map and that county comes off the list. TWDB holds those dates (next step on slide 10).
2. **Insured homes only.** Uninsured homes never appear. Outside-zone homes that choose to insure may be the riskier ones (selection). That would happen in every county, though, and in the rest of Texas outside homes still file half as often, so it cannot by itself explain three counties going the other way.
3. **Storms dominate.** Hurricane Harvey (2017) is 56% of 2009–2025 claims. Every headline is also shown without 2017 and on 2018–2025 alone.
4. **No policy end dates in the pull used for the deck.** `policyTerminationDate` was not among the columns in that policy file, so the presented policy-year split check uses the term length (weaker check, reported as such). The API does carry `policyTerminationDate`, and `src/fetch_data.py` requests it, so a fresh pull runs the split on real end dates; that check may then differ slightly from the presented one.
5. **Shows where, not why.** Terrain, drainage or new building could each explain a county; the data can't say which.

## 3. Preparation decisions and what each one costs

| # | Decision | Why | Cost / what it drops | Checked by |
|---|---|---|---|---|
| D1 | Window **2009–2025** | The policy file starts 1 Jan 2009, so earlier claims have no denominator; 2026 is a partial year. | Drops 1978–2008 claims (394,204 rows in the file → 165,230 in the window). No long-run history. | – |
| D2 | Zone from **`ratedFloodZone`**, not `floodZoneCurrent` | `floodZoneCurrent` is 95.5% missing before 2009 and 13–45% missing from 2022; `ratedFloodZone` is under 3% missing every year. It is also the map in force when the policy was rated, i.e. known *before* the flood. | The rated zone can be an older map than today's. | `results/profile_missing_by_year.csv` |
| D3 | **Inside** = zones starting A or V (A99 included, FEMA counts it as SFHA). **Outside** = B, C, X. **D** (undetermined), blank and other labels dropped. | Matches FEMA's SFHA definition; old (A1–A30, B, C) and new (AE, X) labels both map. | 43 zone-D claims and the claims with no zone (165,230 → 163,552 with county and zone known). | D counted as outside: state ratio 0.531 → 0.532, none of the 7 counties moves. |
| D4 | County = `countyCode` (claims), first 5 digits of `censusGeoid` (policies) | Only county key on both files. | Claims with no county are dropped; 1 claim sits in a county+zone with no policies. | Roll-up check printed by step 2. |
| D5 | Policies = sum of `policyCount` by the **year of `policyEffectiveDate`** | Simple, one pass over 11.6M rows. | A policy that starts in November counts in that year only. | Policy-year split: state ratio 0.528, none of the 7 moves. |
| D6 | **All claims**, paid or not | A filed claim is a flood that reached an insured building. | 18.6% of claims paid nothing. | Paid claims only: state ratio 0.522, the three first-tier counties stay above 1. |
| D7 | In the county-fixed-effect GLMs, counties with fewer than 20 claims share one "other" level | A county with 0 claims gives an infinite fixed effect; a county unseen in training can't be predicted. | Those small counties get no county effect of their own in the GLMs (the county list uses shrinkage instead, D8). | – |
| D8 | County ratios **shrunk toward the state average** (empirical Bayes) | Small counties produce extreme ratios on a handful of claims (Val Verde 8.06 on 45 vs 8 claims; Real 3.78 on 3). | Shrinkage pulls real but small effects toward the mean (conservative). | Raw vs shrunk top 10 in `results/county_ratios_shrunk.csv`. |

## 4. Method, and what it was chosen over

**Question shape.** A count per exposure (claims per policy-year), compared between two zones, across years and counties. Not a yes/no prediction, so the tool is count regression with `log(policies)` as the offset; exp(zone coefficient) *is* the outside/inside rate ratio, with a confidence interval.

| Step | Chosen | Over | Why (the decision, with the number) |
|---|---|---|---|
| Statewide comparison | Rate ratio with 95% CI on the log scale | Claim share | Share ignores how many homes are insured in each zone (55% of claims vs 70% of policies). |
| Spread model | **Negative binomial (NB2)** GLM: `claims ~ outside + outside:late + C(year) + C(county)`, offset log(policies) | **Poisson** GLM (same terms); a statewide two-rate table (baseline) | Poisson assumes variance = mean; Pearson χ²/df = 52, so Poisson CIs would be ~7× too narrow. Decided on a **holdout**: fit 2009–2021, score 2022–2025, because TWDB uses the result for the years ahead. Holdout log-likelihood per cell: **NB −1.21**, baseline −20.96, Poisson −28.41 (without 2017: −1.20 / −9.94 / −11.57). Switch rule set *before* the run: Poisson within 1% of NB → Poisson; neither beats baseline → table. NB won. |
| Weighting | Statewide ratio reported **policy-weighted** (quasi-Poisson), labelled | NB2's ratio (≈1, a "typical county-year") and NB1 | With large α, NB2 weights every cell about equally, so its ratio describes a typical county-year, not a typical policy. NB1 was fitted with custom maximum-likelihood code and lost on the same holdout (−1.30 vs −1.21). |
| Unseen years in the holdout | Average of the fitted training-year effects | A linear year trend; the last year | Year effects are storms, not a trend; a slope would extrapolate Harvey. |
| Is the gap growing? | Zone × year trend term (quasi-Poisson, county and year fixed) | Period-vs-period only | Period change is real (0.52 → 0.71) but the year-by-year trend is flat: ×0.993 per year, 95% CI 0.968–1.019, p = 0.60. |
| County list | **Empirical-Bayes shrinkage** (DerSimonian-Laird τ²) of each county's log ratio; listed if the shrunk 95% interval is above 1 in all three windows (2009–25, without 2017, 2018–25) | Raw county ratios; Bayesian NB mixed model | Raw ratios let tiny counties top the list by chance. The mixed model (Bambi) weights every county-year about equally and pulls everything to 1 (typical county 0.985, 0.88–1.10), so it can't clear 1 for anyone; it is used as a **ranking check** (the three stay in its top 5 in every window). |
| Storm years | **Cluster bootstrap** over years within county (2,000 draws) | The Poisson SE √(1/a + 1/b) | Claims come in storms, not one by one. Bootstrap SEs cut the list from 16 to 9 counties; the three first-tier counties hold, the four watch counties cross 1. That is why there are two tiers. |

## 5. Results (match the presented deck)

| Result | Value | Slide |
|---|---|---|
| Decision asked of TWDB | Move Cameron, Willacy and Randall to the top of the map-update list, **decision by 15 January 2027**; Ellis, El Paso, Tarrant, Bexar on watch | 8, 10 |
| Statewide, outside vs inside | 11.08 vs 20.86 claims per 1,000 policy-years; ratio **0.531 (95% CI 0.526–0.537)** | 2 |
| Without 2017 | 5.34 vs 9.06; ratio 0.589 (0.580–0.598) | – |
| Outside share | 55% of claims (90,265 of 163,552), 70% of policies (69.9%) | 3 |
| Gap over time | 0.52 (2009–16) → 0.71 (2018–25); no steady trend (×0.99 per year, p = 0.60); 2018–21 already 0.73 (0.71–0.75), before Risk Rating 2.0 | 3, A3 |
| **Update first: Cameron, Willacy, Randall** | 2,423 claims / 215,416 policy-years outside (11.25) vs 436 / 143,119 inside (3.05): **3.69×**; without 2017 3.74×; 2018–25 4.31× | 1, 4, 6, 8 |
| Cameron alone | 2,237 vs 358 claims; 10.8 vs 2.8 per 1,000 | 4 |
| Storm-year 95% ranges | Willacy 1.82–5.92, Cameron 1.37–4.83, Randall 1.07–4.67 | 6, A1 |
| Watch: Ellis, El Paso, Tarrant, Bexar | 6.55 vs 4.79 (1.37×); lose their margin when each storm year counts once | 7, 8 |
| Rest of Texas (247 counties) | 11.2 vs 22.5 (0.5×) | 4 chart |
| Robustness (zone D as outside, paid only, policy-year split) | None of the 7 drops; paid-only shrunk ratios Willacy 3.78, Cameron 5.14, Randall 3.65 | 6, A1 |
| Mixed model ranks (all / no 2017 / 2018–25) | Willacy 1/1/1, Cameron 5/5/3, Randall 4/4/5 | 6, A1 |
| 2025 | Cameron filed 1,044 of Texas's 1,757 outside-zone claims | A3 |

![Claims per 1,000 insured homes outside vs inside the high-risk zone, by tier](presented_results/figures/Wk8_chart_three_tiers.png)
*Deck slide 4. Outside-zone homes file 3.7× the inside rate in the three update-first counties, 1.4× in the four watch counties, and 0.5× in the rest of Texas.*

![County map of shrunk outside/inside claim-rate ratios, Texas 2009–2025](presented_results/figures/Wk8_county_map_notitle.png)
*Deck slide 7. Red: outside homes file more often than inside. Blue: the zone works. Hatched: not enough data. Outlined: the seven counties tested hardest.*

Slides round to one decimal (2,423 / 215,416 = 11.248 shows as 11.2; 436 / 143,119 = 3.046 as 3.0; 3.69 as 3.7×). The numbers above are from Sai's runs on the full files; the record of those runs is in [`presented_results/`](presented_results/).

## 6. How to run

```bash
pip install -r requirements.txt          # geopandas and bambi/pymc are optional
python src/fetch_data.py                 # ~394k claims (minutes) + ~11.6M policies (hours; resumes if stopped)
python src/flood_analysis.py             # all results, figures and results/deck_check.md (one pass over the policy file; use python3 on a Mac)
python src/mixed_model.py                # optional: Bayesian mixed model, a few minutes per window (needs Python 3.10+ for current PyMC)
```

- The first run builds `results/rollup_county_year_zone.csv` from the 11.6M policy rows and caches it; later runs take about a minute. `--rebuild` forces a fresh pass, `--no-map` skips the county map.
- The bootstrap uses a fixed seed (696), so a re-run on the same files gives the same ranges.
- The mixed model was not re-run for the final check (PyMC would not install on the Python 3.9 used for the 13 Dec run); its presented results are the Week 7 runs saved in `presented_results/wk7_county_ratios_mixed_*.csv`.
- `results/deck_check.md` lists every number on the slides next to the value the run just computed. The committed copy is from the full-data run on 13 Dec 2026 (all match). On a laptop the full run took a few minutes.

### Repository layout

```
README.md                  this file: question, data, decisions, method, results, limits, rubric map
requirements.txt
src/
  fetch_data.py            downloads the two OpenFEMA files for Texas (no key)
  flood_analysis.py        the whole analysis, steps 1-11, one script (the "updated code file")
  mixed_model.py           optional Bambi negative binomial mixed model (ranking check)
presentation/              the final deck as presented (11 Dec 2026)
figures/                   charts drawn by src/flood_analysis.py on the full data (13 Dec 2026 run): same values as the deck charts
presented_results/         outputs of Sai's full-data runs that the deck quotes (CSVs, key numbers, figures)
archive/                   the weekly working notebook and weekly scripts (history; superseded by src/)
```

## 7. What changed from the Week 1 proposal, and why

| Proposal said | Final | Why |
|---|---|---|
| Data "2009 onward"; 394,204 claims downloaded | 2009–2025; 163,552 claims analysed | 394,204 is every Texas claim in the file (1978–2026). The policy file starts in 2009 and 2026 is partial, and claims without a zone or county are dropped (D1–D4). |
| "52% of claims outside", ratio "about 0.4" | 55%, ratio 0.53 | Week 1 numbers were a first look; corrected in Week 3 from the full roll-up. |
| Trend test decides "growing gap" | No steady trend (p = 0.60) | The proposal's own rule: "if the trend interval includes zero, rank counties on the current gap, not the trend." That is what the recommendation does. |
| "If the top counties change when 2017 is dropped, don't use the ranking alone" | They don't: the three hold without 2017 and on 2018–25 | Rule applied; plus storm-year bootstrap and mixed-model ranking added for the Week 7 panel. |
| Stretch: link map effective dates (FEMA NFHL), test older maps | Not done | Map dates are not in the NFIP files and the NFHL join did not fit the timeline; it became TWDB's next step (limit 1). |
| Decision date: 1 December (Week 6 memo, 7 counties), then 9 December (Week 7, two tiers) | **15 January 2027** (final deck) | The earlier dates were my guesses at how long TWDB management would need to review and finalise a decision, and I could not judge that well from outside: 1 December passed while the list was still being stress-tested, and 9 December came before the final presentation on 11 December. 15 January 2027 allows realistic time for management to review, check the three counties' map dates (limit 1) and sign off. The analysis and the county list did not change with the date. |
| SQL (DuckDB) roll-up | pandas chunked roll-up | Same result with one fewer tool; see coverage map (MSDE 631). |
| Poisson vs NB comparison | Plus NB1, quasi-Poisson, mixed model, cluster bootstrap | Each answered a question raised in Weeks 4–7 (weighting, storm clustering). |

## 8. Statistics and validity

**The Week 1 statistics question, answered with the test it named.**
- *Comparison:* claims per policy outside vs inside the SFHA, by county and year.
- *Test / interval:* negative binomial count model with log(policies) offset → rate ratio with 95% CI; outside × year term for the trend; Poisson as the overdispersion check.
- *Answer:* statewide ratio 0.531 (0.526–0.537); Poisson rejected (χ²/df = 52; NB wins the holdout); trend ×0.993/yr (0.968–1.019), so no growing gap; three counties with shrunk and storm-year 95% intervals above 1.
- *Result that would have changed the recommendation:* trend interval excluding 1 (it didn't) or the top counties changing without 2017 (they didn't).

**The four questions.**

| Question | Answer |
|---|---|
| What defines the label? | Claim count per county × year × zone, year of loss from `yearOfLoss`, zone from `ratedFloodZone` (D2, D3). |
| Where do the negatives come from? | Insured policy-years with no claim, from the policy file (the denominator). Uninsured homes are never in either file (limit 2). |
| Which features existed at decision time? | `ratedFloodZone` is the map in force when the policy was rated, i.e. before the flood. `floodZoneCurrent` reflects later map changes, so it is not used. TWDB acts on past claims, not a forecast; the holdout (train ≤2021, test 2022–25) mimics that use. |
| What is the sampling frame? | NFIP-insured properties in Texas, policy-years 2009–2025. Results speak for insured homes, not all homes. |

## 9. Coverage map and new-to-me technique

| Course | Where this project shows it |
|---|---|
| MSDS 600 Intro to Data Science | Full lifecycle in Python: OpenFEMA pull, profiling, prep, modelling, communication. |
| MSDS 610 Data Engineering | Chunked roll-up of 11.6M policy rows to county × year × zone, cached and joined to claims; time-based holdout. |
| MSDS 640 Ethics / Privacy | Only aggregates from redacted data; the report says plainly that a low claim rate is not low risk where few people insure. |
| MSDS 650 Data Analytics | Rate-vs-share charts, county map, three-tier chart. |
| MSDS 660 Statistical Methods | Count regression with offset, overdispersion test, CIs, hypothesis test on the trend, Mantel-Haenszel check for county mix. |
| MSCC 697 Research Methods | Grounded in Highfield, Norman and Brody (2013), *Risk Analysis* 33(2), on losses outside the 100-year floodplain. |
| MSDE 631 SQL and NoSQL | **Gap:** the proposal planned DuckDB for the roll-up; pandas chunking did the same job, so SQL is not used. |
| MSDS 680 Machine Learning | Models compared on held-out years with a pre-set switch rule; LLM-written code checked and corrected (e.g. the missing `policyTerminationDate` column in the Week 7 robustness script). |
| MSDS 684 Reinforcement Learning | Not used. |
| MSDS 688 Artificial Intelligence | Not used. |
| **New to me** | Negative binomial regression with an exposure offset, and empirical-Bayes shrinkage of county ratios; later also a Bayesian NB mixed model (Bambi/PyMC) and a cluster (year) bootstrap. |

## 10. Rubric map (where each criterion is answered)

| Rubric criterion | Where |
|---|---|
| Problem framing | §1; deck slide 1 |
| Data appropriateness and preparation | §2 (sources, limits), §3 (each decision with its cost and check) |
| Method justification | §4 (chosen over what, deciding number, switch rule) |
| Defensible conclusions | §5, limits in §2; deck slides 6 and 9 |
| Reproducibility | §6; `src/`; `results/deck_check.md` after a run |
| Ambition delivered | §7 (floor and target met; stretch not, with reason) |
| Statistics and validity | §8 (Week 1 question answered; four questions) |
| New-to-me technique and coverage map | §9 |

---
Prior work: Highfield, W. E., Norman, S. A., & Brody, S. D. (2013). Examining the 100-year floodplain as a metric of risk, loss, and household adjustment. *Risk Analysis, 33*(2), 186–191.
