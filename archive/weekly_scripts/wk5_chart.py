import pandas as pd, numpy as np, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
L = pd.read_csv("wk5_county_list.csv", dtype={"county": str}).sort_values("rr")
robust = L.in_no2017 & L.in_late
INK, INK2, BLUE, GREY = "#0b0b0b", "#52514e", "#2a78d6", "#9a9994"
fig, ax = plt.subplots(figsize=(9, 6.6), facecolor="#fcfcfb"); ax.set_facecolor("#fcfcfb")
y = np.arange(len(L))
for yi, (_, x), rb in zip(y, L.iterrows(), robust):
    c = BLUE if rb else GREY
    ax.plot([x.lo, x.hi], [yi, yi], color=c, lw=2, solid_capstyle="round")
    ax.plot(x.rr, yi, "o", ms=9, color=c if rb else "#fcfcfb", mec=c, mew=2)
    ax.text(x.hi * 1.04, yi, "%.1f×" % x.rr, va="center", fontsize=9, color=INK if rb else INK2)
ax.set_yticks(y); ax.set_yticklabels(L.name, fontsize=10)
for t, rb in zip(ax.get_yticklabels(), robust):
    t.set_color(INK if rb else INK2); t.set_fontweight("bold" if rb else "normal")
ax.set_xscale("log"); ax.set_xlim(0.4, 12)
ax.set_xticks([0.5, 1, 2, 4, 8]); ax.set_xticklabels(["0.5×", "1×", "2×", "4×", "8×"])
ax.axvline(1, color=INK, lw=1); ax.axvline(0.531, color=INK2, lw=1, ls=(0, (3, 3)))
ax.text(1.03, len(L) - 0.3, "same rate\ninside and outside", fontsize=8, color=INK, va="top")
ax.text(0.545, len(L) - 0.3, "Texas overall:\noutside homes claim\nhalf as often (0.53×)", fontsize=8, color=INK2, va="top")
ax.set_xlabel("Claim rate per insured policy, outside the high-risk zone ÷ inside (shrunk estimate, 95% interval)", fontsize=9, color=INK2)
for s in ["top", "right", "left"]: ax.spines[s].set_visible(False)
ax.tick_params(axis="y", length=0); ax.grid(axis="x", color="#e6e5e1", lw=0.6); ax.set_axisbelow(True)
fig.suptitle("In 7 Texas counties, insured homes outside the flood zone file more\nflood claims per policy than homes inside it, in every check",
             x=0.02, ha="left", fontsize=13.5, fontweight="bold", color=INK, y=0.985)
ax.set_title("● Blue: above 1× on 2009–2025, without Harvey (2017), and on 2018–2025 alone   ○ Grey: above 1× on 2009–2025, not on 2018–2025",
             loc="left", fontsize=8.5, color=INK2, pad=10)
fig.text(0.02, 0.01, "Source: OpenFEMA NFIP Redacted Claims v3 and Policies v3, Texas 2009–2025; 16 of 150 counties with claims in both zones have an interval above 1×.\n"
         "Each county's ratio is pulled toward the state mean in proportion to its noise (empirical Bayes). Ratios above 1× mean the high-risk zone points the wrong way.",
         fontsize=7.5, color=INK2)
fig.subplots_adjust(left=0.13, right=0.97, top=0.84, bottom=0.15)
fig.savefig("Wk5_Recommendation_Card_chart.png", dpi=200, facecolor="#fcfcfb")
