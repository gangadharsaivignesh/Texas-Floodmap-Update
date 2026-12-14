# Week 5: NB1 vs NB2 vs quasi-Poisson on the same holdout, zone x year trend,
# the 2025 flip by county, a median-year prediction, and the numbers for the Recommendation Card.
# Input: rollup_county_year_zone.csv (county, year, g, claims, policies) from wk3_rollup.py / the notebook.
# Needs: pandas numpy scipy statsmodels matplotlib
import math, sys, warnings
import numpy as np, pandas as pd
import statsmodels.api as sm, statsmodels.formula.api as smf
from scipy import stats
from scipy.optimize import minimize_scalar
warnings.filterwarnings("ignore")

ROLLUP = sys.argv[1] if len(sys.argv) > 1 else "rollup_county_year_zone.csv"
r = pd.read_csv(ROLLUP, dtype={"county": str})
TRAIN, TEST, MINC = (2009, 2021), (2022, 2025), 20
NAMES = {"48489": "Willacy", "48465": "Val Verde", "48061": "Cameron", "48381": "Randall", "48329": "Midland",
         "48273": "Kleberg", "48213": "Henderson", "48325": "Medina", "48441": "Taylor", "48139": "Ellis",
         "48251": "Johnson", "48249": "Jim Wells", "48485": "Wichita", "48141": "El Paso", "48439": "Tarrant",
         "48029": "Bexar", "48201": "Harris", "48265": "Kerr", "48167": "Galveston", "48339": "Montgomery",
         "48157": "Fort Bend", "48039": "Brazoria", "48245": "Jefferson", "48361": "Orange", "48355": "Nueces",
         "48215": "Hidalgo", "48113": "Dallas", "48453": "Travis", "48491": "Williamson", "48209": "Hays",
         "48091": "Comal", "48187": "Guadalupe", "48385": "Real", "48493": "Wilson", "48375": "Potter", "48025": "Bee",
         "48171": "Gillespie", "48259": "Kendall", "48019": "Bandera", "48271": "Kinney", "48463": "Uvalde"}
nm = lambda c: NAMES.get(c, c)

d = r[r["policies"] > 0].copy()
d["outside"] = (d["g"] == "outside").astype(int)
d["logpol"] = np.log(d["policies"]); d["claims"] = d["claims"].astype(int)
d["late"] = (d["year"] >= 2018).astype(int)

def pool(df, ref):
    k = ref.groupby("county")["claims"].sum(); k = set(k[k >= MINC].index)
    return df["county"].where(df["county"].isin(k), "other")

def ll_pois(y, mu): return stats.poisson.logpmf(y, mu)
def ll_nb2(y, mu, a): return stats.nbinom.logpmf(y, 1 / a, 1 / (1 + a * mu))
def ll_nb1(y, mu, dl): return stats.nbinom.logpmf(y, mu / dl, 1 / (1 + dl))   # var = mu (1 + delta)

def fit_nb2(F, df):
    def negll(la):
        m = smf.glm(F, df, family=sm.families.NegativeBinomial(alpha=np.exp(la)), offset=df["logpol"]).fit()
        return -ll_nb2(df["claims"], m.mu, np.exp(la)).sum()
    a = float(np.exp(minimize_scalar(negll, bounds=(np.log(1e-4), np.log(20)), method="bounded").x))
    m = smf.glm(F, df, family=sm.families.NegativeBinomial(alpha=a), offset=df["logpol"]).fit(); m.alpha_hat = a
    return m

class NB1Fit:
    pass

def fit_nb1(F, df):
    # NB1: variance = mu (1 + delta). Not a GLM family, so fitted directly: for each delta the
    # coefficients maximise the NB1 log-likelihood (L-BFGS, analytic gradient, started from Poisson),
    # and delta is profiled. Coefficient SEs from the inverse of the numerical Hessian at the optimum.
    from scipy.optimize import minimize
    from scipy.special import gammaln, digamma
    import patsy
    yv, Xd = patsy.dmatrices(F, df, return_type="dataframe")
    y, X, off = yv.values.ravel(), Xd.values, df["logpol"].values
    b0 = smf.glm(F, df, family=sm.families.Poisson(), offset=df["logpol"]).fit().params.values
    def nll(b, dl):
        mu = np.exp(np.clip(X @ b + off, -50, 30)); k = mu / dl
        ll = gammaln(y + k) - gammaln(k) - gammaln(y + 1) - k * np.log1p(dl) + y * np.log(dl / (1 + dl))
        g = (mu / dl) * (digamma(y + k) - digamma(k) - np.log1p(dl))
        return -ll.sum(), -(X.T @ g)
    cache = {}
    def prof(ld):
        r_ = minimize(nll, cache.get("b", b0), args=(np.exp(ld),), jac=True, method="L-BFGS-B", options=dict(maxiter=5000))
        cache["b"] = r_.x; return r_.fun
    ld = minimize_scalar(prof, bounds=(np.log(0.01), np.log(500)), method="bounded", options=dict(xatol=1e-3)).x
    dl = float(np.exp(ld))
    r_ = minimize(nll, cache["b"], args=(dl,), jac=True, method="L-BFGS-B", options=dict(maxiter=10000, gtol=1e-8))
    b = r_.x
    # observed information for b (expected-information approximation is fine here): X' W X
    mu = np.exp(X @ b + off); k = mu / dl
    from scipy.special import polygamma
    h = (mu / dl) ** 2 * (polygamma(1, y + k) - polygamma(1, k)) + (mu / dl) * (digamma(y + k) - digamma(k) - np.log1p(dl))
    H = -(X.T * h) @ X
    cov = np.linalg.pinv(H)
    m = NB1Fit(); m.params = pd.Series(b, index=Xd.columns); m.cov = pd.DataFrame(cov, index=Xd.columns, columns=Xd.columns)
    m.bse = pd.Series(np.sqrt(np.diag(cov)), index=Xd.columns); m.delta_hat = dl; m.llf = -r_.fun; m.mu = mu
    m.cov_params = lambda: m.cov
    return m

def fit_qp(F, df):
    return smf.glm(F, df, family=sm.families.Poisson(), offset=df["logpol"]).fit(scale="X2")

def ratios(m, label):
    p, cv = m.params, m.cov_params()
    b0, se0 = p["outside"], math.sqrt(cv.loc["outside", "outside"])
    b1 = p["outside"] + p["outside:late"]
    v1 = cv.loc[["outside", "outside:late"], ["outside", "outside:late"]].values.sum()
    bc, sec = p["outside:late"], math.sqrt(cv.loc["outside:late", "outside:late"])
    f = lambda b, s: "%.3f (%.3f-%.3f)" % (math.exp(b), math.exp(b - 1.96 * s), math.exp(b + 1.96 * s))
    pv = 2 * stats.norm.sf(abs(bc / sec))
    print("%-30s before 2018 %s | 2018 on %s | change x%s, p=%.3g" % (label, f(b0, se0), f(b1, math.sqrt(v1)), f(bc, sec), pv))

F = "claims ~ outside + outside:late + C(year) + C(county_m)"

print("=" * 30, "1. ALL YEARS: NB1 vs NB2 vs quasi-Poisson ratios")
d["county_m"] = pool(d, d)
nb2 = fit_nb2(F, d); nb1 = fit_nb1(F, d); qp = fit_qp(F, d)
print("NB2 alpha %.3f | NB1 delta %.2f | QP scale %.1f" % (nb2.alpha_hat, nb1.delta_hat, qp.scale))
ll2 = ll_nb2(d["claims"], nb2.mu, nb2.alpha_hat).sum()
ll1 = nb1.llf
print("in-sample log-lik: NB2 %.1f, NB1 %.1f (same number of parameters) | AIC NB2 %.1f, NB1 %.1f"
      % (ll2, ll1, -2 * ll2 + 2 * (len(nb2.params) + 1), -2 * ll1 + 2 * (len(nb1.params) + 1)))
ratios(nb2, "NB2"); ratios(nb1, "NB1"); ratios(qp, "Quasi-Poisson")

print("=" * 30, "2. HOLDOUT 2022-2025 (fit 2009-2021), same deciding number")
def holdout(df, label):
    tr = df[df["year"].between(*TRAIN)].copy(); te = df[df["year"].between(*TEST)].copy()
    tr["county_m"] = pool(tr, tr); te["county_m"] = pool(te, tr); te["late"] = 1
    rate = tr.groupby("outside")["claims"].sum() / tr.groupby("outside")["policies"].sum()
    mu_b = (te["outside"].map(rate) * te["policies"]).values
    yrs = sorted(tr["year"].unique())
    m2 = fit_nb2(F, tr); m1 = fit_nb1(F, tr); mq = fit_qp(F, tr)
    import patsy
    di = patsy.dmatrix(F.split("~")[1], tr, return_type="dataframe").design_info
    te0 = te.assign(year=yrs[0])
    X = np.asarray(patsy.build_design_matrices([di], te0, return_type="dataframe")[0])
    out = {}
    for name, pr in [("NB2", m2.params), ("NB1", m1.params), ("Quasi-Poisson", mq.params)]:
        base = np.exp(X @ pr.values + te0["logpol"].values)
        eff = np.array([0.0] + [pr.get("C(year)[T.%d]" % y, 0.0) for y in yrs[1:]])
        out[name] = dict(avg=base * np.exp(eff).mean(), med=base * np.median(np.exp(eff)))
    y = te["claims"].values
    def dev(mu):
        t = np.where(y > 0, y * np.log(np.where(y > 0, y, 1) / mu), 0.0); return float(np.mean(2 * (t - (y - mu))))
    rows = []
    for yr in ["avg", "med"]:
        rows.append(("Baseline table", yr, ll_pois(y, mu_b).mean(), dev(mu_b), mu_b.sum()))
        rows.append(("Poisson (QP means)", yr, ll_pois(y, out["Quasi-Poisson"][yr]).mean(), dev(out["Quasi-Poisson"][yr]), out["Quasi-Poisson"][yr].sum()))
        # quasi-Poisson has no likelihood; score its means with an NB1 spread at the QP scale (delta = scale - 1)
        rows.append(("Quasi-Poisson as NB1 spread", yr, ll_nb1(y, out["Quasi-Poisson"][yr], mq.scale - 1).mean(), dev(out["Quasi-Poisson"][yr]), out["Quasi-Poisson"][yr].sum()))
        rows.append(("NB2", yr, ll_nb2(y, out["NB2"][yr], m2.alpha_hat).mean(), dev(out["NB2"][yr]), out["NB2"][yr].sum()))
        rows.append(("NB1", yr, ll_nb1(y, out["NB1"][yr], m1.delta_hat).mean(), dev(out["NB1"][yr]), out["NB1"][yr].sum()))
    t = pd.DataFrame(rows, columns=["model", "year effect", "holdout loglik/cell", "mean deviance", "pred claims"])
    print("HOLDOUT %s | actual claims %d | NB2 alpha %.2f | NB1 delta %.2f | QP scale %.1f" % (label, y.sum(), m2.alpha_hat, m1.delta_hat, mq.scale))
    print(t.round(3).to_string(index=False))
    o = te["outside"].values == 1
    rt = lambda mu: (mu[o].sum() / te["policies"].values[o].sum()) / (mu[~o].sum() / te["policies"].values[~o].sum())
    print("holdout ratio actual %.3f | baseline %.3f | QP %.3f | NB2 %.3f | NB1 %.3f"
          % (rt(y.astype(float)), rt(mu_b), rt(out["Quasi-Poisson"]["avg"]), rt(out["NB2"]["avg"]), rt(out["NB1"]["avg"])))
    return t
h_all = holdout(d, "(all years)")
h_17 = holdout(d[d["year"] != 2017].copy(), "(2017 left out)")

print("=" * 30, "3. ZONE x YEAR TREND (policy-weighted, quasi-Poisson; and NB1)")
for lab, df in [("all years", d), ("without 2017", d[d["year"] != 2017].copy())]:
    df = df.copy(); df["county_m"] = pool(df, df); df["yc"] = df["year"] - 2017
    Ft = "claims ~ outside + outside:yc + C(year) + C(county_m)"
    for name, m in [("QP", fit_qp(Ft, df)), ("NB1", fit_nb1(Ft, df))]:
        b, s = m.params["outside:yc"], m.bse["outside:yc"]
        print("%-13s %-4s ratio changes x%.3f per year (95%% CI %.3f-%.3f), p=%.3g; ratio in 2017 %.3f"
              % (lab, name, math.exp(b), math.exp(b - 1.96 * s), math.exp(b + 1.96 * s), 2 * stats.norm.sf(abs(b / s)), math.exp(m.params["outside"])))
# ratio by year, policy-weighted within county (QP with zone x year)
dd = d.copy(); dd["county_m"] = pool(dd, dd)
my = fit_qp("claims ~ C(year) + C(year):outside + C(county_m)", dd)
print("by-year ratio, county held fixed (QP):")
for yv in range(2009, 2026):
    k = "C(year)[%d]:outside" % yv
    b, s = my.params[k], my.bse[k]
    print("  %d  %.3f (%.3f-%.3f)" % (yv, math.exp(b), math.exp(b - 1.96 * s), math.exp(b + 1.96 * s)))

print("=" * 30, "4. THE 2025 FLIP BY COUNTY")
y25 = r[r["year"] == 2025].pivot_table(index="county", columns="g", values=["claims", "policies"], aggfunc="sum", fill_value=0)
y25.columns = ["ci", "co", "pi", "po"]
tot = y25.sum(); print("2025: outside %d claims / %d pol (%.2f), inside %d / %d (%.2f), ratio %.3f"
      % (tot.co, tot.po, 1000 * tot.co / tot.po, tot.ci, tot.pi, 1000 * tot.ci / tot.pi, (tot.co / tot.po) / (tot.ci / tot.pi)))
y25["share_out_claims"] = y25["co"] / tot.co
top25 = y25.sort_values("co", ascending=False).head(8)
for c_, x in top25.iterrows():
    print("  %-10s outside %4d claims (%.0f%% of 2025 outside), inside %4d" % (nm(c_), x.co, 100 * x.share_out_claims, x.ci))
for drop in [["48265"], list(top25.index[:3])]:
    z = y25.drop(drop).sum()
    print("2025 without %s: ratio %.3f" % ("+".join(nm(c) for c in drop), (z.co / z.po) / (z.ci / z.pi)))

print("=" * 30, "5. CARD NUMBERS: county list")
def county_eb(df):
    rows = []
    for k_, x in df.groupby("county"):
        t = x.groupby("g")[["claims", "policies"]].sum().reindex(["outside", "inside"]).fillna(0)
        a, b, po_, pi_ = t.loc["outside", "claims"], t.loc["inside", "claims"], t.loc["outside", "policies"], t.loc["inside", "policies"]
        if min(a, b, po_, pi_) > 0:
            rows.append(dict(county=k_, a=a, b=b, po=po_, pi=pi_, logrr=math.log((a / po_) / (b / pi_)), se=math.sqrt(1 / a + 1 / b)))
    eb = pd.DataFrame(rows); w = 1 / eb.se ** 2
    mfe = (w * eb.logrr).sum() / w.sum(); Q = (w * (eb.logrr - mfe) ** 2).sum()
    tau2 = max(0, (Q - (len(eb) - 1)) / (w.sum() - (w ** 2).sum() / w.sum()))
    wr = 1 / (eb.se ** 2 + tau2); mre = (wr * eb.logrr).sum() / wr.sum()
    eb["B"] = tau2 / (tau2 + eb.se ** 2); eb["ls"] = mre + eb.B * (eb.logrr - mre); eb["ss"] = np.sqrt(eb.B) * eb.se
    eb["rr"] = np.exp(eb.ls); eb["lo"] = np.exp(eb.ls - 1.96 * eb.ss); eb["hi"] = np.exp(eb.ls + 1.96 * eb.ss)
    eb["rr_raw"] = np.exp(eb.logrr); eb["lo_raw"] = np.exp(eb.logrr - 1.96 * eb.se)
    return eb
eb = county_eb(r); eb17 = county_eb(r[r["year"] != 2017]); ebl = county_eb(r[r["year"] >= 2018])
L = eb[eb.lo > 1].sort_values("rr", ascending=False)
L17 = set(eb17[eb17.lo > 1].county); Ll = set(ebl[ebl.lo > 1].county)
q = eb[(eb.po >= 1000) & (eb.pi >= 1000)]
print("shrunk list (interval above 1): %d | raw, >=1,000 pol each zone: %d of %d | shrunk without 2017: %d | shrunk 2018-2025 only: %d"
      % (len(L), int((q.lo_raw > 1).sum()), len(q), len(L17), len(Ll)))
print("in all three shrunk lists:", len(set(L.county) & L17 & Ll), sorted(nm(c) for c in set(L.county) & L17 & Ll))
print("dropped without 2017:", [nm(c) for c in set(L.county) - L17], "| added:", [nm(c) for c in L17 - set(L.county)])
print("dropped 2018 on:", [nm(c) for c in set(L.county) - Ll], "| added:", [nm(c) for c in Ll - set(L.county)])
a, b, po_, pi_ = L.a.sum(), L.b.sum(), L.po.sum(), L.pi.sum()
print("16-county list: outside %.2f per 1,000 (%d / %d), inside %.2f (%d / %d), ratio %.2f"
      % (1000 * a / po_, a, po_, 1000 * b / pi_, b, pi_, (a / po_) / (b / pi_)))
rest = r[~r.county.isin(L.county)].groupby("g")[["claims", "policies"]].sum()
print("rest of state: outside %.2f, inside %.2f, ratio %.3f" % (1000 * rest.loc["outside", "claims"] / rest.loc["outside", "policies"],
      1000 * rest.loc["inside", "claims"] / rest.loc["inside", "policies"],
      (rest.loc["outside", "claims"] / rest.loc["outside", "policies"]) / (rest.loc["inside", "claims"] / rest.loc["inside", "policies"])))
print("outside claims in the 16, per year: %.0f; share of state outside claims %.1f%%; outside policies per year %.0f"
      % (a / 17, 100 * a / r[r.g == "outside"].claims.sum(), po_ / 17))
L = L.assign(name=L.county.map(nm), in_no2017=L.county.isin(L17), in_late=L.county.isin(Ll))
print(L[["county", "name", "a", "b", "po", "pi", "rr_raw", "rr", "lo", "hi", "in_no2017", "in_late"]].round(2).to_string(index=False))
L.to_csv("wk5_county_list.csv", index=False); eb.to_csv("wk5_county_ratios_shrunk.csv", index=False)
