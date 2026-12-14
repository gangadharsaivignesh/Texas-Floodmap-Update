# Week 7: county map of the Week 5 shrunk outside/inside claim-rate ratios (Texas, 2009-2025).
# Inputs: wk5_county_ratios_shrunk.csv equivalent (rebuilt here from the roll-up), counties GeoJSON, county list.
import sys, math, json, numpy as np, pandas as pd, geopandas as gpd, matplotlib, matplotlib.ticker
matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, LogNorm
roll, geo, lst, out = sys.argv[1:5]
r = pd.read_csv(roll, dtype={"county": str}); r = r[r.county.str.startswith("48")]
rows = []
for k, x in r.groupby("county"):
    t = x.groupby("g")[["claims", "policies"]].sum().reindex(["outside", "inside"]).fillna(0)
    a, b, po, pi = t.loc["outside", "claims"], t.loc["inside", "claims"], t.loc["outside", "policies"], t.loc["inside", "policies"]
    if min(a, b, po, pi) > 0: rows.append(dict(county=k, logrr=math.log((a / po) / (b / pi)), se=math.sqrt(1 / a + 1 / b)))
e = pd.DataFrame(rows); w = 1 / e.se ** 2; mfe = (w * e.logrr).sum() / w.sum(); Q = (w * (e.logrr - mfe) ** 2).sum()
tau2 = max(0, (Q - (len(e) - 1)) / (w.sum() - (w ** 2).sum() / w.sum())); wr = 1 / (e.se ** 2 + tau2); mre = (wr * e.logrr).sum() / wr.sum()
e["rr"] = np.exp(mre + tau2 / (tau2 + e.se ** 2) * (e.logrr - mre))
g = gpd.read_file(geo); g = g[g["id"].str.startswith("48")].rename(columns={"id": "county"}).merge(e, how="left")
g = g.to_crs(3083)
L = pd.read_csv(lst, dtype={"county": str}); seven = L[L.in_no2017 & L.in_late]
cmap = LinearSegmentedColormap.from_list("d", ["#257de0", "#efefef", "#ec4647"])
fig, ax = plt.subplots(figsize=(10, 9.4), dpi=150)
g[g.rr.isna()].plot(ax=ax, color="#f7f7f7", edgecolor="#d0d0d0", linewidth=0.3, hatch="////")
g[g.rr.notna()].plot(ax=ax, column="rr", cmap=cmap, norm=LogNorm(0.25, 4), edgecolor="white", linewidth=0.3)
s = g[g.county.isin(seven.county)]; s.boundary.plot(ax=ax, color="#1a1a1a", linewidth=1.6)
for _, x in s.merge(seven[["county", "name"]]).iterrows():
    p = x.geometry.representative_point(); ax.annotate(f"{x['name']} {x.rr:.1f}×", (p.x, p.y), xytext=(8, 4), textcoords="offset points",
        fontsize=9, color="#1a1a1a", bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8))
ax.set_axis_off()
sm = plt.cm.ScalarMappable(cmap=cmap, norm=LogNorm(0.25, 4)); cb = fig.colorbar(sm, ax=ax, orientation="horizontal", fraction=0.035, pad=0.02, shrink=0.6)
cb.set_ticks([0.25, 0.5, 1, 2, 4]); cb.set_ticklabels(["0.25", "0.5", "1 (same rate)", "2", "4"]); cb.outline.set_visible(False); cb.ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
cb.set_label("Outside-zone claim rate ÷ inside-zone rate (shrunk toward the state average)", fontsize=9, color="#444")
ax.set_title("Outside the high-risk zone, claims per policy are higher than inside in a few Texas counties\n"
             "Red: outside homes file more often. Blue: the zone works. Outlined: the 7 listed counties.",
             fontsize=12, loc="left", color="#1a1a1a")
fig.text(0.12, 0.05, "Hatched: county without claims and policies in both zones. Data: OpenFEMA NFIP claims and policies v3, Texas 2009–2025.", fontsize=8, color="#666")
fig.savefig(out, bbox_inches="tight", facecolor="white"); print("saved", out, "| counties shaded", int(g.rr.notna().sum()), "of", len(g))
