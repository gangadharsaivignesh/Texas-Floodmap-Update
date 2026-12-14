import math, os, pandas as pd

os.makedirs("../week3", exist_ok=True)

def group(s):
    z = s.astype(str).str.strip().str.upper()
    g = pd.Series("other", index=s.index)
    g[z.str.match(r"^[AV]")] = "inside"
    g[z.str.match(r"^(B|C|X)")] = "outside"
    g[s.isna()] = "missing"
    return g

def county(s):
    return s.astype(str).str.extract(r"(\d+)")[0].str.zfill(5).str[:5].fillna("unknown")

# Claims, 2009-2025, rolled up by county, year, zone
c = pd.read_csv("tx_claims.csv", usecols=["yearOfLoss", "ratedFloodZone", "countyCode"], dtype=str)
c["year"] = pd.to_numeric(c["yearOfLoss"], errors="coerce")
c = c[c["year"].between(2009, 2025)].copy()
c["g"] = group(c["ratedFloodZone"])
c = c[c["g"].isin(["inside", "outside"])].copy()
c["county"] = county(c["countyCode"])
cl = c.groupby(["county", "year", "g"]).size().rename("claims")

# Policies, read in chunks, rolled up the same way
parts = []
cols = ["policyEffectiveDate", "ratedFloodZone", "policyCount", "censusGeoid"]
for ch in pd.read_csv("tx_policies.csv", usecols=cols, dtype=str, chunksize=2_000_000):
    ch["year"] = pd.to_numeric(ch["policyEffectiveDate"].str[:4], errors="coerce")
    ch = ch[ch["year"].between(2009, 2025)].copy()
    ch["g"] = group(ch["ratedFloodZone"])
    ch = ch[ch["g"].isin(["inside", "outside"])].copy()
    ch["county"] = county(ch["censusGeoid"])
    ch["n"] = pd.to_numeric(ch["policyCount"], errors="coerce").fillna(1)
    parts.append(ch.groupby(["county", "year", "g"])["n"].sum())
    print("  policy chunk done")
po = pd.concat(parts).groupby(level=[0, 1, 2]).sum().rename("policies")

r = pd.concat([cl, po], axis=1).fillna(0).reset_index()
r.columns = ["county", "year", "g", "claims", "policies"]
r["year"] = r["year"].astype(int)
r.to_csv("../week3/rollup_county_year_zone.csv", index=False)

print("\n0. ROLL-UP CHECK")
print("rows:", len(r), "| counties:", r["county"].nunique(), "| claims:", int(r["claims"].sum()), "| policies:", int(r["policies"].sum()))
print("sample county codes, claims:", c["county"].unique()[:5].tolist())
nopol = r.groupby(["county", "g"])["policies"].transform("sum") == 0
print("claims in a county+zone with no policies:", int(r.loc[nopol, "claims"].sum()))

def ratio(df):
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
        print(label, ": not enough data"); return
    print("%-22s outside %6.2f (%6d/%9d)  inside %6.2f (%6d/%8d)  ratio %.3f  CI %.3f-%.3f"
          % (label, x["ro"], x["a"], x["po"], x["ri"], x["b"], x["pi"], x["rr"], x["lo"], x["hi"]))

print("\n1. STATEWIDE")
show("2009-2025", ratio(r))
show("without 2017", ratio(r[r["year"] != 2017]))

print("\n2. BY YEAR (claims per 1,000 policies)")
for y in range(2009, 2026):
    show(str(y), ratio(r[r["year"] == y]))

print("\n3. PERIOD AGAINST PERIOD (2017 left out)")
p1, p2 = ratio(r[r["year"].between(2009, 2016)]), ratio(r[r["year"].between(2018, 2025)])
show("2009-2016", p1); show("2018-2025", p2)
z = (math.log(p2["rr"]) - math.log(p1["rr"])) / math.sqrt(p1["se"] ** 2 + p2["se"] ** 2)
print("change in ratio: x%.3f, z = %.2f, p = %.4f" % (p2["rr"] / p1["rr"], z, math.erfc(abs(z) / math.sqrt(2))))

print("\n4. OTHER CAUSE: COUNTY MIX")
h = r["county"] == "48201"
tot = r.groupby("g")[["claims", "policies"]].sum()
hh = r[h].groupby("g")[["claims", "policies"]].sum()
print("Harris share of outside policies %.1f%%, inside policies %.1f%%, outside claims %.1f%%, inside claims %.1f%%"
      % (100 * hh.loc["outside", "policies"] / tot.loc["outside", "policies"], 100 * hh.loc["inside", "policies"] / tot.loc["inside", "policies"],
         100 * hh.loc["outside", "claims"] / tot.loc["outside", "claims"], 100 * hh.loc["inside", "claims"] / tot.loc["inside", "claims"]))
show("Harris only", ratio(r[h])); show("all other counties", ratio(r[~h]))
show("Harris, no 2017", ratio(r[h & (r["year"] != 2017)])); show("others, no 2017", ratio(r[~h & (r["year"] != 2017)]))

def mh(df, keys):
    w = df.pivot_table(index=keys, columns="g", values=["claims", "policies"], aggfunc="sum", fill_value=0)
    a, b = w[("claims", "outside")], w[("claims", "inside")]
    n1, n0 = w[("policies", "outside")], w[("policies", "inside")]
    ok = (n1 > 0) & (n0 > 0)
    T = n1 + n0
    return (a * n0 / T)[ok].sum() / (b * n1 / T)[ok].sum()
print("ratio comparing within each county (Mantel-Haenszel): %.3f" % mh(r, ["county"]))
print("within each county and year: %.3f" % mh(r, ["county", "year"]))
print("within each county and year, no 2017: %.3f" % mh(r[r["year"] != 2017], ["county", "year"]))

print("\n5. COUNTIES (at least 1,000 policies in each zone, 2009-2025)")
rows = []
for k, df in r.groupby("county"):
    x = ratio(df)
    if x and x["po"] >= 1000 and x["pi"] >= 1000:
        x["county"] = k
        x2 = ratio(df[df["year"] != 2017])
        x["rr_no2017"] = x2["rr"] if x2 else float("nan")
        rows.append(x)
k = pd.DataFrame(rows).sort_values("rr", ascending=False)
print("counties that qualify:", len(k), "of", r["county"].nunique())
print("ratio above 1 with CI above 1:", int((k["lo"] > 1).sum()), "| CI includes 1:", int(((k["lo"] <= 1) & (k["hi"] >= 1)).sum()), "| CI below 1:", int((k["hi"] < 1).sum()))
print("counties with fewer than 100 outside claims among them:", int((k["a"] < 100).sum()))
print("\nTOP 10 by outside/inside ratio")
print(k.head(10)[["county", "a", "po", "ro", "b", "pi", "ri", "rr", "lo", "hi", "rr_no2017"]].round(3).to_string(index=False))
print("\nTOP 10 without 2017:", k.sort_values("rr_no2017", ascending=False).head(10)["county"].tolist())
k.to_csv("../week3/county_ratios.csv", index=False)
print("\nSaved week3/rollup_county_year_zone.csv and week3/county_ratios.csv")
