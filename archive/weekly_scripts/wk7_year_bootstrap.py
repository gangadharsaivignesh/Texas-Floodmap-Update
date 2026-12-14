# Week 7: does the empirical-Bayes county list survive when storm years are treated as clusters?
# Same pooled ratio as Week 5 (policy-weighted), but each county's standard error comes from
# resampling its years (cluster bootstrap, 2,000 draws) instead of the Poisson formula sqrt(1/a + 1/b).
import sys, math, numpy as np, pandas as pd
r = pd.read_csv(sys.argv[1] if len(sys.argv) > 1 else "rollup_county_year_zone.csv", dtype={"county": str})
r = r[r.county.str.startswith("48")]
L = pd.read_csv(sys.argv[2], dtype={"county": str}) if len(sys.argv) > 2 else None
rng = np.random.default_rng(696); B = 2000
w = r.pivot_table(index=["county", "year"], columns="g", values=["claims", "policies"], aggfunc="sum", fill_value=0)
w.columns = ["ci", "co", "pi", "po"]; w = w.reset_index()
rows = []
for c, x in w.groupby("county"):
    a, b, po, pi = x.co.sum(), x.ci.sum(), x.po.sum(), x.pi.sum()
    if min(a, b, po, pi) == 0: continue
    lr = math.log((a / po) / (b / pi)); X = x[["co", "ci", "po", "pi"]].values; n = len(X)
    idx = rng.integers(0, n, (B, n)); S = X[idx].sum(1)
    ok = (S > 0).all(1)
    bl = np.log((S[ok, 0] / S[ok, 2]) / (S[ok, 1] / S[ok, 3]))
    rows.append(dict(county=c, a=a, b=b, logrr=lr, se_pois=math.sqrt(1 / a + 1 / b), se_boot=max(bl.std(), math.sqrt(1 / a + 1 / b)), nyears=n))
e = pd.DataFrame(rows)
def shrink(se):
    wt = 1 / se ** 2; mfe = (wt * e.logrr).sum() / wt.sum(); Q = (wt * (e.logrr - mfe) ** 2).sum()
    tau2 = max(0, (Q - (len(e) - 1)) / (wt.sum() - (wt ** 2).sum() / wt.sum()))
    wr = 1 / (se ** 2 + tau2); mre = (wr * e.logrr).sum() / wr.sum(); Bk = tau2 / (tau2 + se ** 2)
    ls = mre + Bk * (e.logrr - mre); ss = np.sqrt(Bk) * se
    return np.exp(ls), np.exp(ls - 1.96 * ss), np.exp(ls + 1.96 * ss)
e["rr_p"], e["lo_p"], e["hi_p"] = shrink(e.se_pois)
e["rr_b"], e["lo_b"], e["hi_b"] = shrink(e.se_boot)
print("interval above 1, Poisson SE (Week 5 method):", int((e.lo_p > 1).sum()), "| year-bootstrap SE:", int((e.lo_b > 1).sum()))
print(e[e.lo_b > 1].sort_values("rr_b", ascending=False)[["county", "a", "b", "rr_b", "lo_b", "hi_b"]].round(2).to_string(index=False))
if L is not None:
    seven = L[L.in_no2017 & L.in_late][["county", "name"]]
    print(seven.merge(e)[["name", "a", "b", "se_pois", "se_boot", "rr_p", "lo_p", "rr_b", "lo_b", "hi_b"]].round(2).to_string(index=False))
e.to_csv("wk7_county_ratios_yearboot.csv", index=False)
