# Week 7: Bambi negative binomial mixed model, checked against the Week 5 empirical-Bayes county list.
# Input: rollup_county_year_zone.csv (county, year, g, claims, policies) from wk3_rollup.py.
# Model: claims ~ outside + C(year) + (1 + outside | county), offset log(policies), negative binomial.
# A county's outside/inside rate ratio = exp(outside + county's outside slope). List = 95% interval above 1.
# Needs: bambi pymc arviz pandas numpy
import sys, numpy as np, pandas as pd, bambi as bmb, arviz as az
ROLLUP = sys.argv[1] if len(sys.argv) > 1 else "rollup_county_year_zone.csv"
WINDOW = sys.argv[2] if len(sys.argv) > 2 else "all"          # all | no2017 | late
r = pd.read_csv(ROLLUP, dtype={"county": str})
d = r[(r.policies > 0) & r.county.str.startswith("48")].copy()  # Texas county codes only
if WINDOW == "no2017": d = d[d.year != 2017]
if WINDOW == "late": d = d[d.year >= 2018]
d["outside"] = (d.g == "outside").astype(int); d["claims"] = d.claims.astype(int)
d["logpol"] = np.log(d.policies); d["year"] = d.year.astype(str)
print(WINDOW, "rows", len(d), "counties", d.county.nunique(), "claims", d.claims.sum())
m = bmb.Model("claims ~ outside + year + (1 + outside | county) + offset(logpol)", d, family="negativebinomial")
idata = m.fit(draws=1000, tune=1000, chains=4, cores=4, random_seed=696, target_accept=0.9)
post = idata.posterior
b = post["outside"]; u = post["outside|county"]
cdim = [x for x in u.dims if x not in ("chain", "draw")][0]
lr = (b + u).stack(s=("chain", "draw")).values             # county x samples
out = pd.DataFrame({"county": u[cdim].values.astype(str),
                    "rr_mm": np.exp(np.median(lr, 1)),
                    "lo_mm": np.exp(np.quantile(lr, 0.025, 1)), "hi_mm": np.exp(np.quantile(lr, 0.975, 1))})
s = az.summary(idata, var_names=["outside", "outside|county_sigma", "1|county_sigma", "alpha"], kind="all") if hasattr(az, "summary") else None
print(s)
bs = b.values.ravel(); print("statewide outside effect (typical county): ratio %.3f (95%% %.3f-%.3f)"
      % (np.exp(np.median(bs)), np.exp(np.quantile(bs, .025)), np.exp(np.quantile(bs, .975))))
try:
    rh = az.rhat(idata); print("max r-hat:", float(max(rh[v].max() for v in rh.data_vars)))
except Exception as e: print("rhat:", e)
out.to_csv(f"wk7_county_ratios_mixed_{WINDOW}.csv", index=False)
print("counties with 95% interval above 1:", int((out.lo_mm > 1).sum()))
