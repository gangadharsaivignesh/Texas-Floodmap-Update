# Week 7 robustness on the raw files: does any of the 7 counties drop?
# Run in the folder with tx_claims.csv and tx_policies.csv (same files as wk3_rollup.py):
#     python wk7_raw_checks.py
# Three checks, each against the Week 3/5 baseline (zones A/V inside, B/C/X outside, policies by effective year):
#   1. Zone D (undetermined risk) counted as outside instead of dropped.
#   2. Paid claims only (building + contents + ICC paid > 0).
#   3. Policy-year split: each policy's term is spread over calendar years by days, not all put in its start year.
# Paste the whole printout back into the chat. Takes about as long as wk3_rollup.py (one pass over the policy file).
import math, numpy as np, pandas as pd

SEVEN = {"48489": "Willacy", "48061": "Cameron", "48381": "Randall", "48139": "Ellis",
         "48141": "El Paso", "48439": "Tarrant", "48029": "Bexar"}

def group(s, d_outside=False):
    z = s.astype(str).str.strip().str.upper()
    g = pd.Series("other", index=s.index)
    g[z.str.match(r"^[AV]")] = "inside"
    g[z.str.match(r"^(B|C|X)")] = "outside"
    if d_outside: g[z.str.match(r"^D")] = "outside"
    g[s.isna()] = "missing"
    return g

def county(s):
    return s.astype(str).str.extract(r"(\d+)")[0].str.zfill(5).str[:5].fillna("unknown")

# ---- claims
pay = ["amountPaidOnBuildingClaim", "amountPaidOnContentsClaim", "amountPaidOnIncreasedCostOfComplianceClaim"]
hdr = pd.read_csv("tx_claims.csv", nrows=0).columns
pay = [p for p in pay if p in hdr]
c = pd.read_csv("tx_claims.csv", usecols=["yearOfLoss", "ratedFloodZone", "countyCode"] + pay, dtype=str)
c["year"] = pd.to_numeric(c["yearOfLoss"], errors="coerce"); c = c[c["year"].between(2009, 2025)].copy()
c["county"] = county(c["countyCode"])
c["paid"] = sum(pd.to_numeric(c[p], errors="coerce").fillna(0) for p in pay) > 0
c["g"] = group(c["ratedFloodZone"]); c["gD"] = group(c["ratedFloodZone"], True)
print("claims 2009-2025:", len(c), "| zone D claims:", int(c["ratedFloodZone"].astype(str).str.upper().str.startswith("D").sum()),
      "| paid share:", round(c["paid"].mean(), 3), "| pay columns used:", pay)
cl = {"base": c[c.g.isin(["inside", "outside"])].groupby(["county", "g"]).size(),
      "zoneD": c[c.gD.isin(["inside", "outside"])].groupby(["county", "gD"]).size().rename_axis(["county", "g"]),
      "paid": c[c.g.isin(["inside", "outside"]) & c.paid].groupby(["county", "g"]).size()}

# ---- policies (one pass, three denominators)
phdr = set(pd.read_csv("tx_policies.csv", nrows=0).columns)
cols = ["policyEffectiveDate", "ratedFloodZone", "policyCount", "censusGeoid"]
END = "policyTerminationDate" if "policyTerminationDate" in phdr else None
TERM = "policyTermIndicator" if "policyTermIndicator" in phdr else None
cols += [x for x in (END, TERM) if x]
print("policy-year split uses:", END or (TERM and "policyTermIndicator (years)") or "a 1-year term for every policy")
P = {"base": [], "zoneD": [], "split": []}
Y0, Y1 = pd.Timestamp("2009-01-01"), pd.Timestamp("2026-01-01")
for ch in pd.read_csv("tx_policies.csv", usecols=cols, dtype=str, chunksize=2_000_000):
    ch["county"] = county(ch["censusGeoid"]); ch["n"] = pd.to_numeric(ch["policyCount"], errors="coerce").fillna(1)
    ch["eff"] = pd.to_datetime(ch["policyEffectiveDate"].str[:10], errors="coerce")
    if END: ch["end"] = pd.to_datetime(ch[END].str[:10], errors="coerce")
    else:
        yrs = pd.to_numeric(ch[TERM], errors="coerce").fillna(1).clip(1, 3) if TERM else 1
        ch["end"] = ch["eff"] + pd.to_timedelta(365 * yrs, unit="D")
    ch["year"] = ch["eff"].dt.year
    ch["g"] = group(ch["ratedFloodZone"]); ch["gD"] = group(ch["ratedFloodZone"], True)
    inyr = ch["year"].between(2009, 2025)
    b = ch[inyr & ch.g.isin(["inside", "outside"])]; P["base"].append(b.groupby(["county", "g"])["n"].sum())
    dd = ch[inyr & ch.gD.isin(["inside", "outside"])]; P["zoneD"].append(dd.groupby(["county", "gD"])["n"].sum().rename_axis(["county", "g"]))
    # split: days of each term inside 2009-2025, divided by term length (1 policy-year per full term)
    s = ch[ch.g.isin(["inside", "outside"]) & ch.eff.notna()].copy()
    s["end"] = s["end"].where(s["end"] > s["eff"], s["eff"] + pd.Timedelta(days=365))
    term = (s["end"] - s["eff"]).dt.days.clip(lower=1)
    inside_days = (s["end"].clip(upper=Y1) - s["eff"].clip(lower=Y0)).dt.days.clip(lower=0)
    s["w"] = s["n"] * inside_days / term
    P["split"].append(s.groupby(["county", "g"])["w"].sum())
    print("  policy chunk done")
po = {k: pd.concat(v).groupby(level=[0, 1]).sum() for k, v in P.items()}
variants = {"Week 5 baseline": (cl["base"], po["base"]), "1. zone D as outside": (cl["zoneD"], po["zoneD"]),
            "2. paid claims only": (cl["paid"], po["base"]), "3. policy-year split": (cl["base"], po["split"])}

def eb(cl_, po_):
    t = pd.concat([cl_.rename("claims"), po_.rename("policies")], axis=1).fillna(0).reset_index()
    t.columns = ["county", "g", "claims", "policies"]
    w = t.pivot_table(index="county", columns="g", values=["claims", "policies"], fill_value=0)
    w.columns = ["b", "a", "pi", "po"]  # claims inside, claims outside, policies inside, policies outside
    tot = w.sum(); state = (tot.a / tot.po) / (tot.b / tot.pi)
    w = w[(w[["a", "b", "po", "pi"]] > 0).all(1)].copy()
    w["logrr"] = np.log((w.a / w.po) / (w.b / w.pi)); w["se"] = np.sqrt(1 / w.a + 1 / w.b)
    wt = 1 / w.se ** 2; mfe = (wt * w.logrr).sum() / wt.sum(); Q = (wt * (w.logrr - mfe) ** 2).sum()
    tau2 = max(0, (Q - (len(w) - 1)) / (wt.sum() - (wt ** 2).sum() / wt.sum()))
    wr = 1 / (w.se ** 2 + tau2); mre = (wr * w.logrr).sum() / wr.sum(); B = tau2 / (tau2 + w.se ** 2)
    ls = mre + B * (w.logrr - mre); ss = np.sqrt(B) * w.se
    w["rr"], w["lo"] = np.exp(ls), np.exp(ls - 1.96 * ss)
    return state, w

print("\n%-22s %8s %6s | %s" % ("check", "state", "list", "the 7: shrunk ratio (lower 95% bound)"))
for name, (a_, p_) in variants.items():
    st, w = eb(a_, p_)
    cells = ["%s %.2f (%.2f)%s" % (SEVEN[k], w.loc[k, "rr"], w.loc[k, "lo"], "" if w.loc[k, "lo"] > 1 else " DROPS")
             if k in w.index else SEVEN[k] + " n/a" for k in SEVEN]
    print("%-22s %8.3f %6d | %s" % (name, st, int((w.lo > 1).sum()), "; ".join(cells)))
