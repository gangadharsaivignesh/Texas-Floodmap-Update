"""
Flood claims outside the flood zone: Texas, 2009-2025
MSDS 696 Practicum II, Sai. Sponsor: Texas Water Development Board (TWDB).

One script that reproduces every number in the final presentation
(presentation/MSDS696_Wk8_Final_Presentation_Sai.pptx) from the two OpenFEMA files.
It replaces the weekly scripts (wk1_numbers.py, wk3_rollup.py, wk5_models.py,
wk7_raw_checks.py, wk7_year_bootstrap.py, wk7_county_map.py) with one pipeline that runs
top to bottom. The weekly logic is kept exactly, so the numbers match what was presented.

    python src/fetch_data.py                 # once: writes data/tx_claims.csv, data/tx_policies.csv
    python src/flood_analysis.py             # everything below; writes results/ and figures/
    python src/flood_analysis.py --no-map    # skip the county map (needs geopandas + internet)

Steps (each prints a header; the deck slide each one feeds is in brackets):
  1. Load claims, profile missing values, group zones                     [A4]
  2. One pass over the 11.6M policy rows -> county x year x zone roll-up    [2, 3]
     (the same pass also builds the zone-D and policy-year-split denominators for step 9)
  3. Statewide rates, 95% CI, period change, county-mix check              [2, 3, A3]
  4. Overdispersion, NB vs Poisson vs baseline on the 2022-25 holdout       [5, A2]
  5. Is the gap growing? zone x year trend                                 [3, A3]
  6. 2025 by county                                                        [A3]
  7. County ratios with empirical-Bayes shrinkage, three windows, two tiers [1, 4, 7, 8, A1]
  8. Storm-year (cluster bootstrap) check                                  [6, A1]
  9. Raw-file robustness: zone D, paid claims only, policy-year split      [6, A1]
 10. Figures: three-tier chart, county map                                 [4, 7]
 11. Deck check: every presented number next to the recomputed one         -> results/deck_check.md
The Bayesian mixed model (deck slide 6 and A2) is in src/mixed_model.py because it needs
PyMC/Bambi and takes several minutes per window.
"""
import argparse, math, os, sys, time, warnings
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
pd.set_option("display.width", 180)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ap = argparse.ArgumentParser()
ap.add_argument("--data-dir", default=os.path.join(ROOT, "data"))
ap.add_argument("--results-dir", default=os.path.join(ROOT, "results"))
ap.add_argument("--figures-dir", default=os.path.join(ROOT, "figures"))
ap.add_argument("--rebuild", action="store_true", help="re-read the policy file even if the roll-up exists")
ap.add_argument("--no-map", action="store_true", help="skip the county map (needs geopandas and the county GeoJSON)")
ap.add_argument("--geojson", default=None, help="local copy of the US counties GeoJSON (else downloaded)")
ap.add_argument("--boot", type=int, default=2000, help="bootstrap draws for the storm-year check")
args = ap.parse_args()

CLAIMS_FILE = os.path.join(args.data_dir, "tx_claims.csv")
POLICY_FILE = os.path.join(args.data_dir, "tx_policies.csv")
RES, FIG = args.results_dir, args.figures_dir
os.makedirs(RES, exist_ok=True); os.makedirs(FIG, exist_ok=True)
ROLLUP_FILE = os.path.join(RES, "rollup_county_year_zone.csv")
ROBUST_FILE = os.path.join(RES, "rollup_county_zone_robustness.csv")
CHUNK = 2_000_000
Y0, Y1 = 2009, 2025                    # policy file starts 2009; 2026 is a partial year
TRAIN, TEST = (2009, 2021), (2022, 2025)
MIN_COUNTY_CLAIMS = 20                 # counties with fewer claims share one "other" level in the GLMs
SEED = 696

NAMES = {"48489": "Willacy", "48465": "Val Verde", "48061": "Cameron", "48381": "Randall", "48329": "Midland",
         "48273": "Kleberg", "48213": "Henderson", "48325": "Medina", "48441": "Taylor", "48139": "Ellis",
         "48251": "Johnson", "48249": "Jim Wells", "48485": "Wichita", "48141": "El Paso", "48439": "Tarrant",
         "48029": "Bexar", "48201": "Harris", "48265": "Kerr", "48167": "Galveston", "48339": "Montgomery",
         "48157": "Fort Bend", "48039": "Brazoria", "48245": "Jefferson", "48361": "Orange", "48355": "Nueces",
         "48215": "Hidalgo", "48113": "Dallas", "48453": "Travis", "48491": "Williamson", "48209": "Hays",
         "48091": "Comal", "48187": "Guadalupe", "48385": "Real", "48493": "Wilson", "48375": "Potter", "48025": "Bee",
         "48171": "Gillespie", "48259": "Kendall", "48019": "Bandera", "48271": "Kinney", "48463": "Uvalde"}
nm = lambda c: NAMES.get(c, c)
FIRST = ["48489", "48061", "48381"]                     # Willacy, Cameron, Randall: update first
WATCH = ["48139", "48141", "48439", "48029"]            # Ellis, El Paso, Tarrant, Bexar: watch
SEVEN = FIRST + WATCH

CHECK = []                                              # (slide, what, presented, recomputed)
def check(slide, what, presented, value):
    CHECK.append((slide, what, presented, value))

def header(t):
    print("\n" + "=" * 100 + "\n" + t + "\n" + "=" * 100, flush=True)


# ----------------------------------------------------------------------------- helpers
def group(s, d_outside=False):
    """Zone rule. inside = A*/V* (SFHA, A99 included); outside = B*/C*/X*;
    D (undetermined) left out unless d_outside; blank -> missing; anything else -> other."""
    z = s.astype(str).str.strip().str.upper()
    g = pd.Series("other", index=s.index)
    g[z.str.match(r"^[AV]")] = "inside"
    g[z.str.match(r"^(B|C|X)")] = "outside"
    if d_outside:
        g[z.str.match(r"^D")] = "outside"
    g[s.isna()] = "missing"
    return g

def county(s):
    """5-digit county FIPS: countyCode on claims, first 5 digits of censusGeoid on policies."""
    return s.astype(str).str.extract(r"(\d+)")[0].str.zfill(5).str[:5].fillna("unknown")

def ratio(df):
    """Outside/inside rate ratio with a 95% CI on the log scale (Poisson counts)."""
    t = df.groupby("g")[["claims", "policies"]].sum().reindex(["outside", "inside"]).fillna(0)
    a, b = t.loc["outside", "claims"], t.loc["inside", "claims"]
    po_, pi_ = t.loc["outside", "policies"], t.loc["inside", "policies"]
    if min(a, b, po_, pi_) == 0:
        return None
    ro, ri = 1000 * a / po_, 1000 * b / pi_
    rr, se = ro / ri, math.sqrt(1 / a + 1 / b)
    return dict(ro=ro, ri=ri, rr=rr, lo=rr * math.exp(-1.96 * se), hi=rr * math.exp(1.96 * se),
                a=int(a), b=int(b), po=int(po_), pi=int(pi_), se=se)

def show(label, x):
    if x is None:
        print("%-26s not enough data" % label); return
    print("%-26s outside %6.2f (%6d/%9d)  inside %6.2f (%6d/%8d)  ratio %.3f  CI %.3f-%.3f"
          % (label, x["ro"], x["a"], x["po"], x["ri"], x["b"], x["pi"], x["rr"], x["lo"], x["hi"]))

def shrink(logrr, se):
    """Empirical Bayes: pull each county's log ratio toward the state mean by its noise.
    tau^2 (real spread between counties) by DerSimonian-Laird; weight B = tau^2 / (tau^2 + se^2)."""
    wt = 1 / se ** 2
    mfe = (wt * logrr).sum() / wt.sum()
    Q = (wt * (logrr - mfe) ** 2).sum()
    tau2 = max(0, (Q - (len(logrr) - 1)) / (wt.sum() - (wt ** 2).sum() / wt.sum()))
    wr = 1 / (se ** 2 + tau2)
    mre = (wr * logrr).sum() / wr.sum()
    B = tau2 / (tau2 + se ** 2)
    ls, ss = mre + B * (logrr - mre), np.sqrt(B) * se
    return np.exp(ls), np.exp(ls - 1.96 * ss), np.exp(ls + 1.96 * ss), tau2, mre

def county_table(cl_, po_):
    """county-level a (outside claims), b (inside claims), po, pi from claim and policy series indexed (county, g)."""
    t = pd.concat([cl_.rename("claims"), po_.rename("policies")], axis=1).fillna(0).reset_index()
    t.columns = ["county", "g", "claims", "policies"]
    w = t.pivot_table(index="county", columns="g", values=["claims", "policies"], aggfunc="sum", fill_value=0)
    w = pd.DataFrame({"a": w[("claims", "outside")], "b": w[("claims", "inside")],
                      "po": w[("policies", "outside")], "pi": w[("policies", "inside")]})
    return w

def county_eb(w):
    """Shrunk county ratios from a county table with a, b, po, pi (only counties with both zones)."""
    w = w[(w[["a", "b", "po", "pi"]] > 0).all(1)].copy()
    w["logrr"] = np.log((w.a / w.po) / (w.b / w.pi)); w["se"] = np.sqrt(1 / w.a + 1 / w.b)
    w["rr"], w["lo"], w["hi"], tau2, mre = shrink(w.logrr, w.se)
    w["rr_raw"] = np.exp(w.logrr); w["lo_raw"] = np.exp(w.logrr - 1.96 * w.se)
    return w

def pooled(r, counties, years=None):
    """Pooled outside/inside rates for a set of counties (deck slides 4, 7, 8)."""
    x = r[r.county.isin(counties)]
    if years is not None:
        x = x[years(x.year)]
    return ratio(x)


# ============================================================================= 1. claims
header("1. LOAD AND PROFILE THE CLAIMS")
for f in (CLAIMS_FILE,):
    if not os.path.exists(f):
        sys.exit("Missing %s. Run: python src/fetch_data.py" % f)
raw = pd.read_csv(CLAIMS_FILE, dtype=str, low_memory=False)
raw["year"] = pd.to_numeric(raw["yearOfLoss"], errors="coerce")
print("claims rows (all years): %d | columns: %d | years of loss %d-%d"
      % (len(raw), raw.shape[1], raw.year.min(), raw.year.max()))
check("A4", "Texas claims in the file, all years (Week 1 count)", "394,204", "{:,}".format(len(raw)))
w = raw[raw.year.between(Y0, Y1)].copy()
print("claims %d-%d: %d (%.1f%% of the file)" % (Y0, Y1, len(w), 100 * len(w) / len(raw)))
yr_label = np.where(raw.year < Y0, "before 2009", raw.year.astype("Int64").astype(str))
cols_miss = [c for c in ["floodZoneCurrent", "ratedFloodZone", "countyCode"] if c in raw.columns]
miss = raw.groupby(yr_label)[cols_miss].agg(lambda s: round(100 * s.isna().mean(), 1))
miss["claims"] = raw.groupby(yr_label).size()
print("\n% missing by year of loss (why ratedFloodZone, not floodZoneCurrent)")
print(miss.to_string())
miss.to_csv(os.path.join(RES, "profile_missing_by_year.csv"))
print("Harvey (2017) share of 2009-2025 claims: %.1f%%" % (100 * (w.year == 2017).mean()))

w["g"] = group(w["ratedFloodZone"])
print("\nclaims 2009-2025 by zone group (missing/other are dropped):")
print(w["g"].value_counts().to_string())
pay = [p for p in ["amountPaidOnBuildingClaim", "amountPaidOnContentsClaim",
                   "amountPaidOnIncreasedCostOfComplianceClaim"] if p in w.columns]
w["paid"] = sum(pd.to_numeric(w[p], errors="coerce").fillna(0) for p in pay) > 0 if pay else True
w["gD"] = group(w["ratedFloodZone"], d_outside=True)
w["county"] = county(w["countyCode"])
w["year"] = w["year"].astype(int)
print("zone D claims: %d | paid share: %.3f | pay columns: %s"
      % (int(w["ratedFloodZone"].astype(str).str.upper().str.startswith("D").sum()), w["paid"].mean(), pay))
c = w[w.g.isin(["inside", "outside"])].copy()


# ============================================================================= 2. policies
header("2. ROLL UP THE POLICIES (county x year x zone) AND JOIN TO THE CLAIMS")
if os.path.exists(ROLLUP_FILE) and os.path.exists(ROBUST_FILE) and not args.rebuild:
    print("using cached", ROLLUP_FILE, "and", ROBUST_FILE, "(--rebuild to redo)")
    po = pd.read_csv(ROLLUP_FILE, dtype={"county": str}).set_index(["county", "year", "g"])["policies"]
    po = po[po > 0]
    rob = pd.read_csv(ROBUST_FILE, dtype={"county": str}).set_index(["county", "g"])
else:
    if not os.path.exists(POLICY_FILE):
        sys.exit("Missing %s. Run: python src/fetch_data.py" % POLICY_FILE)
    phdr = set(pd.read_csv(POLICY_FILE, nrows=0).columns)
    END = "policyTerminationDate" if "policyTerminationDate" in phdr else None
    TERM = "policyTermIndicator" if "policyTermIndicator" in phdr else None
    cols = ["policyEffectiveDate", "ratedFloodZone", "policyCount", "censusGeoid"] + [x for x in (END, TERM) if x]
    print("policy-year split uses:", END or (TERM and "policyTermIndicator") or "a 1-year term for every policy")
    T0, T1 = pd.Timestamp("%d-01-01" % Y0), pd.Timestamp("%d-01-01" % (Y1 + 1))
    parts, pz, pD, psplit = [], [], [], []
    t0, nrows = time.time(), 0
    for ch in pd.read_csv(POLICY_FILE, usecols=cols, dtype=str, chunksize=CHUNK):
        nrows += len(ch)
        ch["county"] = county(ch["censusGeoid"])
        ch["n"] = pd.to_numeric(ch["policyCount"], errors="coerce").fillna(1)
        ch["eff"] = pd.to_datetime(ch["policyEffectiveDate"].str[:10], errors="coerce")
        ch["year"] = ch["eff"].dt.year
        ch["g"] = group(ch["ratedFloodZone"]); ch["gD"] = group(ch["ratedFloodZone"], True)
        iny = ch["year"].between(Y0, Y1)
        pz.append(ch[iny].groupby("g")["n"].sum())
        b = ch[iny & ch.g.isin(["inside", "outside"])]
        parts.append(b.groupby(["county", b.year.astype(int), "g"])["n"].sum())
        dd = ch[iny & ch.gD.isin(["inside", "outside"])]
        pD.append(dd.groupby(["county", "gD"])["n"].sum().rename_axis(["county", "g"]))
        # policy-year split: each term spread over the days it covers inside 2009-2025
        if END:
            ch["end"] = pd.to_datetime(ch[END].str[:10], errors="coerce")
        else:
            yrs = pd.to_numeric(ch[TERM], errors="coerce").fillna(1).clip(1, 3) if TERM else 1
            ch["end"] = ch["eff"] + pd.to_timedelta(365 * yrs, unit="D")
        s = ch[ch.g.isin(["inside", "outside"]) & ch.eff.notna()].copy()
        s["end"] = s["end"].where(s["end"] > s["eff"], s["eff"] + pd.Timedelta(days=365))
        term = (s["end"] - s["eff"]).dt.days.clip(lower=1)
        days_in = (s["end"].clip(upper=T1) - s["eff"].clip(lower=T0)).dt.days.clip(lower=0)
        s["w"] = s["n"] * days_in / term
        psplit.append(s.groupby(["county", "g"])["w"].sum())
        print("  %d policy rows read (%.0fs)" % (nrows, time.time() - t0), flush=True)
    print("\npolicies 2009-2025 by zone group (sum of policyCount):")
    print(pd.concat(pz).groupby(level=0).sum().astype(int).to_string())
    po = pd.concat(parts).groupby(level=[0, 1, 2]).sum().rename("policies")
    po.index = po.index.set_names(["county", "year", "g"])
    rob = pd.concat([pd.concat(pD).groupby(level=[0, 1]).sum().rename("policies_zoneD"),
                     pd.concat(psplit).groupby(level=[0, 1]).sum().rename("policies_split")], axis=1).fillna(0)
    rob.index = rob.index.set_names(["county", "g"])
    rob.reset_index().to_csv(ROBUST_FILE, index=False)

cl = c.groupby(["county", "year", "g"]).size().rename("claims")
r = pd.concat([cl, po], axis=1).fillna(0).reset_index()
r.columns = ["county", "year", "g", "claims", "policies"]
r["year"] = r["year"].astype(int)
r.to_csv(ROLLUP_FILE, index=False)
print("roll-up: %d rows | %d counties | %d claims | %d policy-years"
      % (len(r), r.county.nunique(), r.claims.sum(), r.policies.sum()))
nopol = r.groupby(["county", "g"])["policies"].transform("sum") == 0
print("claims in a county+zone with no policies:", int(r.loc[nopol, "claims"].sum()))
check("2", "Claims 2009-2025, zone known", "163,552", "{:,}".format(int(r.claims.sum())))
check("2", "Policy-years 2009-2025", "11.66 million", "%.2f million" % (r.policies.sum() / 1e6))
check("A4", "Counties", "254", str(r.county.nunique()))


# ============================================================================= 3. statewide
header("3. STATEWIDE: RATES, 95% CI, PERIOD CHANGE, COUNTY MIX")
tot = r.groupby("g")[["claims", "policies"]].sum()
sh_c = tot.loc["outside", "claims"] / tot["claims"].sum()
sh_p = tot.loc["outside", "policies"] / tot["policies"].sum()
print("outside share of claims %.1f%% (%d of %d) | of policies %.1f%%"
      % (100 * sh_c, tot.loc["outside", "claims"], tot["claims"].sum(), 100 * sh_p))
share = (r.pivot_table(index="year", columns="g", values="claims", aggfunc="sum")
         .pipe(lambda t: t["outside"] / (t["outside"] + t["inside"])))
print("outside share of claims by year: %.2f to %.2f" % (share.min(), share.max()))
check("3", "Outside share of claims", "55% (90,265 of 163,552)",
      "%.0f%% (%s of %s)" % (100 * sh_c, "{:,}".format(int(tot.loc["outside", "claims"])), "{:,}".format(int(tot["claims"].sum()))))
check("3", "Outside share of insured homes", "70%", "%.1f%%" % (100 * sh_p))

S = ratio(r); show("2009-2025", S)
S17 = ratio(r[r.year != 2017]); show("without 2017", S17)
check("2", "Outside rate per 1,000 policies", "11.1", "%.2f" % S["ro"])
check("2", "Inside rate per 1,000 policies", "20.9", "%.2f" % S["ri"])
check("2", "Rate ratio outside/inside (95% CI)", "0.53 (0.53-0.54)", "%.3f (%.3f-%.3f)" % (S["rr"], S["lo"], S["hi"]))

print("\nby year:")
by_year = []
for y in range(Y0, Y1 + 1):
    x = ratio(r[r.year == y]); show(str(y), x)
    if x: by_year.append(dict(year=y, **x))
by_year = pd.DataFrame(by_year); by_year.to_csv(os.path.join(RES, "statewide_by_year.csv"), index=False)

print("\nperiod against period (2017 left out):")
p1, p2 = ratio(r[r.year.between(2009, 2016)]), ratio(r[r.year.between(2018, 2025)])
show("2009-2016", p1); show("2018-2025", p2)
z = (math.log(p2["rr"]) - math.log(p1["rr"])) / math.sqrt(p1["se"] ** 2 + p2["se"] ** 2)
print("change x%.3f, z = %.1f" % (p2["rr"] / p1["rr"], z))
p3 = ratio(r[r.year.between(2018, 2021)]); show("2018-2021 (before RR2.0)", p3)
check("3/A3", "Statewide ratio 2009-16 -> 2018-25", "0.52 -> 0.71", "%.3f -> %.3f" % (p1["rr"], p2["rr"]))
check("A3", "Ratio 2018-2021, before Risk Rating 2.0", "0.73 (0.71-0.75)", "%.3f (%.3f-%.3f)" % (p3["rr"], p3["lo"], p3["hi"]))

print("\nother-cause check: county mix (Harris = 48201)")
h = r.county == "48201"
show("Harris only", ratio(r[h])); show("all other counties", ratio(r[~h]))
def mh(df, keys):
    q = df.pivot_table(index=keys, columns="g", values=["claims", "policies"], aggfunc="sum", fill_value=0)
    a, b = q[("claims", "outside")], q[("claims", "inside")]
    n1, n0 = q[("policies", "outside")], q[("policies", "inside")]
    ok = (n1 > 0) & (n0 > 0); T = n1 + n0
    return (a * n0 / T)[ok].sum() / (b * n1 / T)[ok].sum()
print("Mantel-Haenszel ratio within county %.3f | within county-year %.3f | county-year no 2017 %.3f"
      % (mh(r, ["county"]), mh(r, ["county", "year"]), mh(r[r.year != 2017], ["county", "year"])))


# ============================================================================= 4. models
header("4. METHOD CHOICE: OVERDISPERSION AND THE 2022-2025 HOLDOUT")
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats
from scipy.optimize import minimize_scalar

d = r[r.policies > 0].copy()
d["outside"] = (d.g == "outside").astype(int)
d["logpol"] = np.log(d.policies); d["claims"] = d.claims.astype(int)
d["late"] = (d.year >= 2018).astype(int)
F = "claims ~ outside + outside:late + C(year) + C(county_m)"

def pool_counties(df, ref):
    keep = ref.groupby("county")["claims"].sum()
    keep = set(keep[keep >= MIN_COUNTY_CLAIMS].index)
    return df["county"].where(df["county"].isin(keep), "other")

def ll_pois(y, mu): return stats.poisson.logpmf(y, mu)
def ll_nb(y, mu, a): return stats.nbinom.logpmf(y, 1 / a, 1 / (1 + a * mu))

def fit_pois(f, df):
    return smf.glm(f, df, family=sm.families.Poisson(), offset=df["logpol"]).fit()

def fit_qp(f, df):
    return smf.glm(f, df, family=sm.families.Poisson(), offset=df["logpol"]).fit(scale="X2")

def fit_nb(f, df):
    """NB2 (variance = mu + alpha mu^2); alpha by profile likelihood, then the GLM refit at it."""
    def negll(la):
        m = smf.glm(f, df, family=sm.families.NegativeBinomial(alpha=np.exp(la)), offset=df["logpol"]).fit()
        return -ll_nb(df["claims"], m.mu, np.exp(la)).sum()
    a = float(np.exp(minimize_scalar(negll, bounds=(np.log(1e-4), np.log(20)), method="bounded").x))
    m = smf.glm(f, df, family=sm.families.NegativeBinomial(alpha=a), offset=df["logpol"]).fit()
    m.alpha_hat = a
    return m

d["county_m"] = pool_counties(d, d)
print("cells: %d | mean claims per cell %.2f, variance %.0f (var/mean %.0f)"
      % (len(d), d.claims.mean(), d.claims.var(), d.claims.var() / d.claims.mean()))
qp_all = fit_qp(F, d)
print("Poisson Pearson chi2/df with county and year held fixed: %.1f (about 1 means Poisson is fine)" % qp_all.scale)
check("A2", "Poisson chi2/df (overdispersion)", "52", "%.0f" % qp_all.scale)
check("A2", "Poisson CIs too narrow by", "about 7x", "%.1fx (sqrt of chi2/df)" % math.sqrt(qp_all.scale))

def holdout(df, label):
    tr = df[df.year.between(*TRAIN)].copy(); te = df[df.year.between(*TEST)].copy()
    tr["county_m"] = pool_counties(tr, tr); te["county_m"] = pool_counties(te, tr)
    tr["late"] = (tr.year >= 2018).astype(int); te["late"] = 1
    rate = tr.groupby("outside")["claims"].sum() / tr.groupby("outside")["policies"].sum()
    mu_base = te["outside"].map(rate) * te["policies"]
    yrs = sorted(tr.year.unique())
    def predict_avg_year(m):
        # unseen years get the average of the fitted training-year effects (we don't know which storms come)
        eff = np.array([0.0] + [m.params.get("C(year)[T.%d]" % y, 0.0) for y in yrs[1:]])
        ref = te.assign(year=yrs[0])
        return m.predict(ref, offset=ref["logpol"]) * np.exp(eff).mean()
    mp, mn = fit_pois(F, tr), fit_nb(F, tr)
    mu_p, mu_n = predict_avg_year(mp), predict_avg_year(mn)
    y = te["claims"].values
    out = pd.DataFrame({"holdout log-lik per cell": [ll_pois(y, mu_base).mean(), ll_pois(y, mu_p).mean(),
                                                     ll_nb(y, mu_n, mn.alpha_hat).mean()],
                        "predicted claims": [mu_base.sum(), mu_p.sum(), mu_n.sum()],
                        "actual claims": [y.sum()] * 3},
                       index=["Baseline: one rate per zone", "Poisson GLM", "Negative binomial GLM (chosen)"])
    print("HOLDOUT %s | train %d cells, test %d cells, NB alpha %.3f" % (label, len(tr), len(te), mn.alpha_hat))
    print(out.round(3).to_string())
    return out

def decide(score):
    ll = score.iloc[:, 0]; b, p, n = ll.iloc[0], ll.iloc[1], ll.iloc[2]
    if max(p, n) <= b: return "Neither model beats the baseline: report the two-rate table."
    if abs(n - p) / abs(n) <= 0.01: return "Poisson within 1% of NB: use Poisson."
    if n > p: return "NB beats Poisson and the baseline: keep negative binomial."
    return "Poisson beats NB by more than 1%: switch to Poisson."

h_all = holdout(d, "(all years)"); print("switch rule ->", decide(h_all))
h_17 = holdout(d[d.year != 2017].copy(), "(2017 left out)"); print("switch rule ->", decide(h_17))
pd.concat({"all years": h_all, "without 2017": h_17}).to_csv(os.path.join(RES, "model_holdout.csv"))
v = h_all.iloc[:, 0]; v17 = h_17.iloc[:, 0]
check("5/A2", "Holdout log-lik per cell: NB / baseline / Poisson",
      "-1.21 / -20.96 / -28.41", "%.2f / %.2f / %.2f" % (v.iloc[2], v.iloc[0], v.iloc[1]))
check("A2", "Same, without 2017", "-1.20 / -9.94 / -11.57", "%.2f / %.2f / %.2f" % (v17.iloc[2], v17.iloc[0], v17.iloc[1]))


# ============================================================================= 5. trend
header("5. IS THE GAP GROWING? ZONE x YEAR TREND (quasi-Poisson, county and year held fixed)")
for lab, df in [("all years", d), ("without 2017", d[d.year != 2017].copy())]:
    df = df.copy(); df["county_m"] = pool_counties(df, df); df["yc"] = df.year - 2017
    m = fit_qp("claims ~ outside + outside:yc + C(year) + C(county_m)", df)
    b, s = m.params["outside:yc"], m.bse["outside:yc"]
    p = 2 * stats.norm.sf(abs(b / s))
    print("%-13s ratio changes x%.3f per year (95%% CI %.3f-%.3f), p = %.2f"
          % (lab, math.exp(b), math.exp(b - 1.96 * s), math.exp(b + 1.96 * s), p))
    if lab == "all years":
        check("3/A3", "Change in ratio per year (p)", "x0.99 (p = 0.60)", "x%.3f (p = %.2f)" % (math.exp(b), p))


# ============================================================================= 6. 2025
header("6. 2025 BY COUNTY")
y25 = r[r.year == 2025].pivot_table(index="county", columns="g", values="claims", aggfunc="sum", fill_value=0)
o25 = y25["outside"].sum()
top = y25.sort_values("outside", ascending=False).head(5)
for k, x in top.iterrows():
    print("  %-10s outside %5d (%.0f%% of 2025 outside claims), inside %4d" % (nm(k), x.outside, 100 * x.outside / o25, x.inside))
cam25 = int(y25.loc["48061", "outside"]) if "48061" in y25.index else 0
check("A3", "Cameron's share of 2025 outside-zone claims", "1,044 of 1,757", "{:,} of {:,}".format(cam25, int(o25)))


# ============================================================================= 7. county list
header("7. COUNTY RATIOS WITH EMPIRICAL-BAYES SHRINKAGE, THREE WINDOWS, TWO TIERS")
def eb_from_rollup(df):
    q = df.groupby(["county", "g"])[["claims", "policies"]].sum()
    return county_eb(county_table(q["claims"], q["policies"]))
eb = eb_from_rollup(r); eb17 = eb_from_rollup(r[r.year != 2017]); ebl = eb_from_rollup(r[r.year >= 2018])
L = eb[eb.lo > 1].sort_values("rr", ascending=False)
L17, Ll = set(eb17[eb17.lo > 1].index), set(ebl[ebl.lo > 1].index)
L = L.assign(name=L.index.map(nm), in_no2017=L.index.isin(L17), in_late=L.index.isin(Ll))
robust = L[L.in_no2017 & L.in_late]
print("counties with claims in both zones: %d | shrunk interval above 1: %d (2009-25), %d (no 2017), %d (2018-25)"
      % (len(eb), len(L), len(L17), len(Ll)))
print("above 1 in all three windows (%d):" % len(robust), ", ".join(robust.name))
print(L[["name", "a", "b", "po", "pi", "rr_raw", "rr", "lo", "hi", "in_no2017", "in_late"]].round(2).to_string())
eb.assign(name=eb.index.map(nm)).to_csv(os.path.join(RES, "county_ratios_shrunk.csv"), index_label="county")
L.to_csv(os.path.join(RES, "county_list.csv"), index_label="county")
check("A1", "Counties above 1 (shrunk, 2009-25) / in all three windows", "16 / 7", "%d / %d" % (len(L), len(robust)))
presented_eb = {"48489": 4.62, "48061": 3.86, "48381": 3.13, "48139": 1.83, "48141": 1.33, "48439": 1.28, "48029": 1.23}
check("A1", "Shrunk ratios, the 7 counties", " ".join("%.2f" % presented_eb[k] for k in SEVEN),
      " ".join("%.2f" % eb.loc[k, "rr"] if k in eb.index else "n/a" for k in SEVEN))
check("A1", "The 7 robust counties", ", ".join(nm(k) for k in SEVEN), ", ".join(nm(k) for k in robust.index))

cam = ratio(r[r.county == "48061"])
show("Cameron", cam)
check("4", "Cameron outside vs inside claims (rates)", "2,237 vs 358 (10.8 vs 2.8)",
      "{:,} vs {:,} ({:.1f} vs {:.1f})".format(cam["a"], cam["b"], cam["ro"], cam["ri"]))
T1_ = pooled(r, FIRST); T1n = pooled(r, FIRST, lambda y: y != 2017); T1l = pooled(r, FIRST, lambda y: y >= 2018)
T2_ = pooled(r, WATCH); REST = ratio(r[~r.county.isin(SEVEN)])
show("Update first (3)", T1_); show("  without 2017", T1n); show("  2018-2025", T1l)
show("Watch (4)", T2_); show("Rest of Texas", REST)
check("1/4/8", "Three counties: outside claims/policy-years", "2,423 / 215,416", "{:,} / {:,}".format(T1_["a"], T1_["po"]))
check("4/8", "Three counties: inside claims/policy-years", "436 / 143,119", "{:,} / {:,}".format(T1_["b"], T1_["pi"]))
check("1/4/8", "Three counties: rates and ratio", "11.2 vs 3.0 (3.7x)", "%.2f vs %.2f (%.2fx)" % (T1_["ro"], T1_["ri"], T1_["rr"]))
check("6", "Three counties without 2017 / 2018-2025", "3.7x / 4.3x", "%.2fx / %.2fx" % (T1n["rr"], T1l["rr"]))
check("7/8", "Watch counties: rates and ratio", "6.6 vs 4.8 (1.4x)", "%.2f vs %.2f (%.2fx)" % (T2_["ro"], T2_["ri"], T2_["rr"]))
check("chart", "Rest of Texas: rates", "11.2 vs 22.5 (0.5x)", "%.2f vs %.2f (%.2fx)" % (REST["ro"], REST["ri"], REST["rr"]))
nr = r[r.county.isin(FIRST) & (r.g == "outside")].groupby("county").claims.sum()
check("9", "Randall outside claims", "62", str(int(nr.get("48381", 0))))


# ============================================================================= 8. storm-year bootstrap
header("8. STORM-YEAR CHECK: EACH COUNTY'S YEARS RESAMPLED (cluster bootstrap, %d draws)" % args.boot)
rng = np.random.default_rng(SEED)
rt = r[r.county.str.startswith("48")]
q = rt.pivot_table(index=["county", "year"], columns="g", values=["claims", "policies"], aggfunc="sum", fill_value=0)
q = pd.DataFrame({"ci": q[("claims", "inside")], "co": q[("claims", "outside")],
                  "pi": q[("policies", "inside")], "po": q[("policies", "outside")]}).reset_index()
rows = []
for k, x in q.groupby("county"):
    a, b, po_, pi_ = x.co.sum(), x.ci.sum(), x.po.sum(), x.pi.sum()
    if min(a, b, po_, pi_) == 0: continue
    X = x[["co", "ci", "po", "pi"]].values; n = len(X)
    Sb = X[rng.integers(0, n, (args.boot, n))].sum(1); ok = (Sb > 0).all(1)
    bl = np.log((Sb[ok, 0] / Sb[ok, 2]) / (Sb[ok, 1] / Sb[ok, 3]))
    sp = math.sqrt(1 / a + 1 / b)
    rows.append(dict(county=k, a=a, b=b, logrr=math.log((a / po_) / (b / pi_)), se_pois=sp,
                     se_boot=max(bl.std() if len(bl) > 1 else 0, sp), nyears=n))
e = pd.DataFrame(rows).set_index("county")
e["rr_p"], e["lo_p"], e["hi_p"], _, _ = shrink(e.logrr, e.se_pois)
e["rr_b"], e["lo_b"], e["hi_b"], _, _ = shrink(e.logrr, e.se_boot)
print("interval above 1: Poisson SE %d counties | year-bootstrap SE %d counties" % ((e.lo_p > 1).sum(), (e.lo_b > 1).sum()))
print(e.loc[[k for k in SEVEN if k in e.index], ["a", "b", "rr_b", "lo_b", "hi_b"]].rename(index=nm).round(2).to_string())
e.to_csv(os.path.join(RES, "county_ratios_yearboot.csv"))
check("6/A1", "Counties above 1, storm years as clusters", "9", str(int((e.lo_b > 1).sum())))
pres_boot = {"48489": "1.82-5.92", "48061": "1.37-4.83", "48381": "1.07-4.67", "48139": "0.92-3.02",
             "48141": "0.77-2.09", "48439": "0.92-1.72", "48029": "0.84-1.75"}
check("6/A1", "Storm-year 95% ranges (Willacy, Cameron, Randall)",
      ", ".join(pres_boot[k] for k in FIRST), ", ".join("%.2f-%.2f" % (e.loc[k, "lo_b"], e.loc[k, "hi_b"]) for k in FIRST if k in e.index))
check("A1", "Storm-year 95% ranges (watch counties)",
      ", ".join(pres_boot[k] for k in WATCH), ", ".join("%.2f-%.2f" % (e.loc[k, "lo_b"], e.loc[k, "hi_b"]) for k in WATCH if k in e.index))
print("(the bootstrap is random: with the fixed seed the ranges repeat exactly on the same data;"
      " a different seed moves them in the second decimal)")


# ============================================================================= 9. raw robustness
header("9. RAW-FILE ROBUSTNESS: ZONE D AS OUTSIDE, PAID CLAIMS ONLY, POLICY-YEAR SPLIT")
pol_base = r.groupby(["county", "g"])["policies"].sum()
cl_base = c.groupby(["county", "g"]).size()
cl_D = w[w.gD.isin(["inside", "outside"])].groupby(["county", "gD"]).size().rename_axis(["county", "g"])
cl_paid = c[c.paid].groupby(["county", "g"]).size()
variants = {"Week 5 baseline": (cl_base, pol_base),
            "zone D as outside": (cl_D, rob["policies_zoneD"]),
            "paid claims only": (cl_paid, pol_base),
            "policy-year split": (cl_base, rob["policies_split"])}
rrows = []
for name, (a_, p_) in variants.items():
    t = county_table(a_, p_); tt = t.sum()
    st = (tt.a / tt.po) / (tt.b / tt.pi)
    q_ = county_eb(t)
    cells = []
    for k in SEVEN:
        if k in q_.index:
            cells.append("%s %.2f (%.2f)" % (nm(k), q_.loc[k, "rr"], q_.loc[k, "lo"]))
            rrows.append(dict(check=name, county=nm(k), rr=q_.loc[k, "rr"], lo=q_.loc[k, "lo"], state_ratio=st))
    print("%-20s state %.3f | list %2d | %s" % (name, st, (q_.lo > 1).sum(), "; ".join(cells)))
rr_df = pd.DataFrame(rrows); rr_df.to_csv(os.path.join(RES, "robustness_raw_checks.csv"), index=False)
paid = rr_df[rr_df.check == "paid claims only"].set_index("county")
check("6/A1", "Paid claims only, shrunk ratio (Willacy, Cameron, Randall)", "3.78, 5.14, 3.65",
      ", ".join("%.2f" % paid.loc[nm(k), "rr"] for k in FIRST if nm(k) in paid.index))
check("6", "Paid claims only: lower bounds of the three above 1", "Yes",
      "Yes" if all(paid.loc[nm(k), "lo"] > 1 for k in FIRST if nm(k) in paid.index) else "NO")


# ============================================================================= 10. figures
header("10. FIGURES")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
ORANGE, BLUE, INK, INK2 = "#f37431", "#2580e0", "#1a1a1a", "#6b6b6b"
fig, ax = plt.subplots(figsize=(10, 5.2))
groups = [("Cameron, Willacy, Randall\n(update first)", T1_), ("Ellis, El Paso, Tarrant, Bexar\n(watch)", T2_),
          ("Rest of Texas\n(%d counties)" % (r.county.nunique() - len(SEVEN)), REST)]
x = np.arange(len(groups)); wd = 0.36
for i, (lab, t) in enumerate(groups):
    for dx, val, col in [(-wd / 2 - 0.01, t["ro"], ORANGE), (wd / 2 + 0.01, t["ri"], BLUE)]:
        ax.bar(i + dx, val, wd, color=col)
        ax.text(i + dx, val + 0.3, "%.1f" % val, ha="center", va="bottom", fontsize=12, color=INK)
    ax.text(i, max(t["ro"], t["ri"]) + 2.2, "outside is %.1f× inside" % t["rr"], ha="center",
            fontsize=11, style="italic", color=INK2)
ax.set_xticks(x); ax.set_xticklabels([g_[0] for g_ in groups], fontsize=11)
ax.set_ylabel("Flood claims per 1,000 insured homes per year", color=INK2)
ax.bar([0], [0], color=ORANGE, label="Outside the high-risk zone"); ax.bar([0], [0], color=BLUE, label="Inside the high-risk zone")
ax.legend(frameon=False, loc="upper left", fontsize=11)
for s_ in ["top", "right", "left"]: ax.spines[s_].set_visible(False)
ax.grid(axis="y", color="#e8e8e8"); ax.set_axisbelow(True); ax.tick_params(axis="y", length=0)
fig.tight_layout(); fig.savefig(os.path.join(FIG, "three_tiers.png"), dpi=200); plt.close(fig)
print("saved figures/three_tiers.png (deck slide 4)")

if not args.no_map:
    try:
        import geopandas as gpd
        from matplotlib.colors import LinearSegmentedColormap, LogNorm
        geo = args.geojson or "https://raw.githubusercontent.com/plotly/datasets/master/geojson-counties-fips.json"
        g = gpd.read_file(geo)
        g = g[g["id"].str.startswith("48")].rename(columns={"id": "county"})
        g = g.merge(eb[["rr"]].reset_index(), how="left", on="county").to_crs(3083)
        cmap = LinearSegmentedColormap.from_list("d", ["#257de0", "#efefef", "#ec4647"])
        fig, ax = plt.subplots(figsize=(10, 9.4), dpi=150)
        g[g.rr.isna()].plot(ax=ax, color="#f7f7f7", edgecolor="#d0d0d0", linewidth=0.3, hatch="////")
        g[g.rr.notna()].plot(ax=ax, column="rr", cmap=cmap, norm=LogNorm(0.25, 4), edgecolor="white", linewidth=0.3)
        s7 = g[g.county.isin(SEVEN)]; s7.boundary.plot(ax=ax, color=INK, linewidth=1.6)
        for _, xx in s7.iterrows():
            p = xx.geometry.representative_point()
            ax.annotate("%s %.1f×" % (nm(xx.county), xx.rr), (p.x, p.y), xytext=(8, 4), textcoords="offset points",
                        fontsize=9, color=INK, bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8))
        ax.set_axis_off()
        smp = plt.cm.ScalarMappable(cmap=cmap, norm=LogNorm(0.25, 4))
        cb = fig.colorbar(smp, ax=ax, orientation="horizontal", fraction=0.035, pad=0.02, shrink=0.6)
        cb.set_ticks([0.25, 0.5, 1, 2, 4]); cb.set_ticklabels(["0.25", "0.5", "1 (same rate)", "2", "4"])
        cb.ax.minorticks_off(); cb.outline.set_visible(False)
        cb.set_label("Outside-zone claim rate ÷ inside-zone rate (shrunk toward the state average)", fontsize=9, color="#444")
        fig.text(0.12, 0.05, "Hatched: county without claims and policies in both zones. Outlined: the 7 counties tested hardest. "
                 "Data: OpenFEMA NFIP claims and policies v3, Texas 2009–2025.", fontsize=8, color="#666")
        fig.savefig(os.path.join(FIG, "county_map.png"), bbox_inches="tight", facecolor="white"); plt.close(fig)
        print("saved figures/county_map.png (deck slide 7) | counties shaded %d of %d" % (g.rr.notna().sum(), len(g)))
    except Exception as ex:
        print("county map skipped (%s). Install geopandas or pass --geojson, or run with --no-map." % ex)


# ============================================================================= 11. deck check
header("11. DECK CHECK: PRESENTED NUMBER vs RECOMPUTED")
dc = pd.DataFrame(CHECK, columns=["slide", "number", "presented (rounded on slides)", "recomputed by this script"])
print(dc.to_string(index=False))
with open(os.path.join(RES, "deck_check.md"), "w") as fh:
    fh.write("# Deck check\n\nEvery number in the final presentation, next to the value this run of "
             "`src/flood_analysis.py` computed. Slides round to one or two decimals.\n\n")
    fh.write("| Slide | Number | Presented | Recomputed |\n|---|---|---|---|\n")
    for row in CHECK:
        fh.write("| %s | %s | %s | %s |\n" % row)
print("\nsaved results/deck_check.md")
