import glob, math, pandas as pd

def group(s):
    z = s.astype(str).str.strip().str.upper()
    g = pd.Series("other", index=s.index)
    g[z.str.match(r"^[AV]")] = "inside"
    g[z.str.match(r"^(B|C|X)")] = "outside"
    g[s.isna()] = "missing"
    return g

c = pd.read_csv("tx_claims.csv", usecols=["yearOfLoss", "ratedFloodZone"], dtype=str)
c["year"] = pd.to_numeric(c["yearOfLoss"], errors="coerce")
c = c[c["year"].between(2009, 2025)]
c["g"] = group(c["ratedFloodZone"])
c = c[c["g"].isin(["inside", "outside"])]
share = c.groupby("year")["g"].apply(lambda s: (s == "outside").mean()).round(2)
print("1. OUTSIDE SHARE OF CLAIMS BY YEAR (2009-2025)")
print(share.to_string())
print("min", share.min(), "max", share.max())

files = [f for f in glob.glob("*.csv") + glob.glob("*.parquet") if "claim" not in f.lower()]
print("\nPolicy file(s) found:", files)
pf = files[0]
cols = ["policyEffectiveDate", "ratedFloodZone", "policyCount"]
p = pd.read_parquet(pf, columns=cols) if pf.endswith(".parquet") else pd.read_csv(pf, usecols=cols, dtype=str)
p["year"] = pd.to_datetime(p["policyEffectiveDate"], errors="coerce").dt.year
p["n"] = pd.to_numeric(p["policyCount"], errors="coerce").fillna(1)
p = p[p["year"].between(2009, 2025)]
p["g"] = group(p["ratedFloodZone"])
pol = p.groupby("g")["n"].sum()
print("\n2. POLICIES BY ZONE (sum of policyCount, 2009-2025)")
print(pol.to_string())
pin, pout = pol.get("inside", 0), pol.get("outside", 0)
print("outside share of policies: %.1f%%" % (100 * pout / (pin + pout)))

print("\n3. CLAIMS PER 1,000 POLICIES")
for label, keep in [("2009-2025", lambda y: y > 0), ("without 2017", lambda y: y != 2017)]:
    cc = c[keep(c["year"])]["g"].value_counts()
    pp = p[keep(p["year"])].groupby("g")["n"].sum()
    a, b = cc["outside"], cc["inside"]
    ro, ri = 1000 * a / pp["outside"], 1000 * b / pp["inside"]
    rr = ro / ri
    se = math.sqrt(1 / a + 1 / b)
    print("%s: outside %.2f (%d claims / %d policies), inside %.2f (%d / %d), ratio %.3f, 95%% CI %.3f-%.3f"
          % (label, ro, a, pp["outside"], ri, b, pp["inside"], rr, rr * math.exp(-1.96 * se), rr * math.exp(1.96 * se)))
