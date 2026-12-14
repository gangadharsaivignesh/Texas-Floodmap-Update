"""
Bayesian negative binomial mixed model (deck slide 6 and appendix A2), run separately because it
needs PyMC/Bambi and takes several minutes per window.

    python src/mixed_model.py               # all three windows: all, no2017, late
    python src/mixed_model.py --window late

Model: claims ~ outside + year + (1 + outside | county), offset log(policies), negative binomial.
A county's outside/inside ratio = exp(outside + that county's outside slope).
Input: results/rollup_county_year_zone.csv, written by src/flood_analysis.py.
Presented result (5 Dec 2026 run): no county's 95% interval clears 1 in any window
(typical county 0.985, 0.883-1.098); Willacy, Cameron and Randall rank in the top 5 in every window.
Used as a ranking check, not as the list (see README, "Why not the mixed model for the list").
"""
import argparse, os
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ap = argparse.ArgumentParser()
ap.add_argument("--rollup", default=os.path.join(ROOT, "results", "rollup_county_year_zone.csv"))
ap.add_argument("--window", choices=["all", "no2017", "late"], default=None)
ap.add_argument("--draws", type=int, default=1000)
a = ap.parse_args()
import bambi as bmb, arviz as az

NAMES = {"48489": "Willacy", "48061": "Cameron", "48381": "Randall", "48139": "Ellis",
         "48141": "El Paso", "48439": "Tarrant", "48029": "Bexar"}
for WINDOW in ([a.window] if a.window else ["all", "no2017", "late"]):
    r = pd.read_csv(a.rollup, dtype={"county": str})
    d = r[(r.policies > 0) & r.county.str.startswith("48")].copy()
    if WINDOW == "no2017": d = d[d.year != 2017]
    if WINDOW == "late": d = d[d.year >= 2018]
    d["outside"] = (d.g == "outside").astype(int); d["claims"] = d.claims.astype(int)
    d["logpol"] = np.log(d.policies); d["year"] = d.year.astype(str)
    print("\n== window", WINDOW, "| rows", len(d), "| counties", d.county.nunique(), "| claims", d.claims.sum())
    m = bmb.Model("claims ~ outside + year + (1 + outside | county) + offset(logpol)", d, family="negativebinomial")
    idata = m.fit(draws=a.draws, tune=1000, chains=4, cores=4, random_seed=696, target_accept=0.9)
    post = idata.posterior; b = post["outside"]; u = post["outside|county"]
    cdim = [x for x in u.dims if x not in ("chain", "draw")][0]
    lr = (b + u).stack(s=("chain", "draw")).values
    out = pd.DataFrame({"county": u[cdim].values.astype(str), "rr_mm": np.exp(np.median(lr, 1)),
                        "lo_mm": np.exp(np.quantile(lr, 0.025, 1)), "hi_mm": np.exp(np.quantile(lr, 0.975, 1))})
    out["rank"] = out.rr_mm.rank(ascending=False).astype(int)
    bs = b.values.ravel()
    print("typical-county ratio %.3f (95%% %.3f-%.3f)" % (np.exp(np.median(bs)), np.exp(np.quantile(bs, .025)), np.exp(np.quantile(bs, .975))))
    rh = az.rhat(idata); print("max r-hat: %.3f" % float(max(rh[v].max() for v in rh.data_vars)))
    print("counties with 95%% interval above 1: %d" % (out.lo_mm > 1).sum())
    print(out[out.county.isin(NAMES)].assign(name=lambda x: x.county.map(NAMES)).sort_values("rank").to_string(index=False))
    out.to_csv(os.path.join(ROOT, "results", "county_ratios_mixed_%s.csv" % WINDOW), index=False)
