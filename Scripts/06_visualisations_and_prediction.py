# %% [markdown]
# # COM7063 CW1 - Notebook 3: Visualisations and predictive insights
#
# Every chart is built from data read live out of the `graduate_insights` MongoDB database with
# PyMongo aggregation pipelines, so the figures always match what the queries return.
#
# * Part A - best rated certifications (Coursera, via Kaggle)
# * Part B - UK graduate outcomes (Department for Education)
# * Part C - international comparison (OECD, Eurostat, World Bank)
# * Prediction 1 - trend forecasts to 2027; Prediction 2 - earnings model
# * Interactive dashboard (Plotly) saved to `Visualisations/Interactive/dashboard.html`
#
# Requirements: `pip install pymongo pandas numpy scipy scikit-learn matplotlib plotly`

# %%
import sys
import json
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from pymongo import MongoClient
from scipy import stats
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

ROOT = Path.cwd() if (Path.cwd() / "Data").exists() else Path.cwd().parent
INLINE = "ipykernel" in sys.modules      # show charts inside the notebook, close them when run as a script
STATIC = ROOT / "Visualisations" / "Static"
INTERACTIVE = ROOT / "Visualisations" / "Interactive"
OUTPUTS = ROOT / "Outputs"
for p in (STATIC, INTERACTIVE, OUTPUTS):
    p.mkdir(parents=True, exist_ok=True)

db = MongoClient("mongodb://localhost:27017")["graduate_insights"]

# %%
# chart style: one validated colour-blind-safe palette used everywhere
BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
INK, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
TYPE_COLOUR = {"Postgraduate": AQUA, "Graduate": BLUE, "Non-graduate": ORANGE}
plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUTED,
    "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "axes.titlesize": 12.5, "axes.titleweight": "bold", "axes.titlelocation": "left",
})


def finish(fig, name, source):
    fig.text(0.01, -0.03, "Source: " + source, fontsize=7.5, color=MUTED, ha="left", va="top")
    fig.savefig(STATIC / name, dpi=200, bbox_inches="tight")
    print("saved", name)
    plt.show() if INLINE else plt.close(fig)


def hbar(ax, labels, values, colour=BLUE, fmt="{:,.0f}", highlight=None):
    y = np.arange(len(labels))[::-1]
    colours = [colour if (highlight is None or l in highlight) else "#9cbfe8" for l in labels]
    ax.barh(y, values, color=colours, height=0.68)
    ax.set_yticks(y, labels)
    ax.grid(axis="y", visible=False)
    ax.tick_params(length=0)
    for yi, v in zip(y, values):
        ax.text(v, yi, " " + fmt.format(v), va="center", ha="left", fontsize=8.5, color=INK)
    ax.set_xlim(0, max(values) * 1.12)


DFE_LEO = "DfE, Graduate labour market outcomes (LEO), tax year 2023-24"
DFE_GLMS = "DfE, Graduate labour market statistics, calendar year 2024"
COURSERA = "Coursera course dataset (Kaggle / S. M., 2020)"
OECD = "OECD, Education at a Glance database: employment rates by educational attainment"
EUROSTAT = "Eurostat, employment rates of recent graduates (edat_lfse_24)"
WORLD_BANK = "World Bank, World Development Indicators (SL.UEM.ADVN.ZS, SL.UEM.INTM.ZS, SL.UEM.BASC.ZS)"
results = {}

# %% [markdown]
# ## Part A - What are the best rated certifications?

# %%
certs = pd.DataFrame(db.certifications.aggregate([
    {"$setWindowFields": {"output": {
        "C": {"$avg": "$rating"},
        "m": {"$median": {"input": "$students_enrolled", "method": "approximate"}}}}},
    {"$addFields": {"weighted_rating": {"$add": [
        {"$multiply": [{"$divide": ["$students_enrolled", {"$add": ["$students_enrolled", "$m"]}]}, "$rating"]},
        {"$multiply": [{"$divide": ["$m", {"$add": ["$students_enrolled", "$m"]}]}, "$C"]}]}}},
    {"$project": {"_id": 0, "title": 1, "provider": "$provider.name", "certificate_type": 1,
                  "difficulty": 1, "rating": 1, "students_enrolled": 1, "weighted_rating": 1}},
]))
results["certifications"] = {
    "count": int(len(certs)), "mean_rating": round(float(certs.rating.mean()), 3),
    "median_enrolment": int(certs.students_enrolled.median()),
    "share_rated_4_5_plus": round(float((certs.rating >= 4.5).mean() * 100), 1),
    "rating_enrolment_correlation": round(float(np.corrcoef(certs.rating, np.log10(certs.students_enrolled))[0, 1]), 3),
}

# %%
# Fig 1 - top certifications by weighted rating
top = certs.sort_values(["weighted_rating", "students_enrolled"], ascending=False).head(10)
fig, ax = plt.subplots(figsize=(9, 4.6))
labels = [f"{t[:46] + '...' if len(t) > 49 else t}  ({p})" for t, p in zip(top.title, top.provider)]
hbar(ax, labels, top.weighted_rating.round(3).tolist(), fmt="{:.3f}")
ax.set_xlim(4.6, 4.93)
ax.set_xlabel("Weighted rating (out of 5)")
ax.set_title("Best rated certifications once popularity is taken into account")
finish(fig, "fig01_top_certifications.png", COURSERA + "; weighted by number of learners")

# %%
# Fig 2 - rating by certificate type and by difficulty (same scale, two panels)
fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), sharex=True)
for ax, col, title in zip(axes, ["certificate_type", "difficulty"],
                          ["By certificate type", "By difficulty level"]):
    g = certs.groupby(col).agg(r=("rating", "mean"), n=("rating", "size")).sort_values("r", ascending=False)
    hbar(ax, [f"{i} (n={n})" for i, n in zip(g.index, g.n)], g.r.round(2).tolist(), fmt="{:.2f}")
    ax.set_xlim(4.4, 4.8)
    ax.set_title(title)
    ax.set_xlabel("Average rating (out of 5)")
fig.tight_layout()
finish(fig, "fig02_rating_by_type_and_difficulty.png", COURSERA)

# %%
# Fig 3 - best providers with 10+ certifications
prov = certs.groupby("provider").agg(r=("rating", "mean"), n=("rating", "size"),
                                     learners=("students_enrolled", "sum"))
prov = prov[prov.n >= 10].sort_values("r", ascending=False).head(10)
fig, ax = plt.subplots(figsize=(9, 4.2))
hbar(ax, [f"{i} (n={n})" for i, n in zip(prov.index, prov.n)], prov.r.round(2).tolist(), fmt="{:.2f}")
ax.set_xlim(4.5, 4.87)
ax.set_xlabel("Average rating (out of 5)")
ax.set_title("Highest rated providers with at least ten certifications")
finish(fig, "fig03_top_providers.png", COURSERA)

# %% [markdown]
# ## Part B - Are qualifications enabling graduates to find work? (UK)

# %%
trends = pd.DataFrame(db.labour_market_trends.aggregate([
    {"$project": {"_id": 0, "year": 1, "age_band": 1, "graduate_type": 1,
                  "employment": "$rates.employment",
                  "high_skilled": "$rates.high_skilled_employment",
                  "unemployment": "$rates.unemployment",
                  "salary": "$median_salary.all.nominal",
                  "salary_real": "$median_salary.all.real"}}]))
wa = trends[trends.age_band == "16-64"]


# %%
def forecast(years, values, future):
    """Ordinary least squares trend with a 95% prediction interval."""
    x, y = np.asarray(years, float), np.asarray(values, float)
    n = len(x)
    slope, intercept, r, _, _ = stats.linregress(x, y)
    resid = y - (intercept + slope * x)
    s = np.sqrt((resid ** 2).sum() / (n - 2))
    f = np.asarray(future, float)
    pred = intercept + slope * f
    half = stats.t.ppf(0.975, n - 2) * s * np.sqrt(1 + 1 / n + (f - x.mean()) ** 2 / ((x - x.mean()) ** 2).sum())
    return pred, pred - half, pred + half, slope, r ** 2


FUTURE = [2025, 2026, 2027]
FIT_FROM = 2016          # the trend is fitted on the most recent nine years
BACKTEST = (2013, 2021)  # fit on these years, then compare with actual 2022-2024

# %%
# Fig 4 - employment rate trend
fig, ax = plt.subplots(figsize=(9, 4.4))
for gt in ["Postgraduate", "Graduate", "Non-graduate"]:
    d = wa[wa.graduate_type == gt].sort_values("year")
    ax.plot(d.year, d.employment, color=TYPE_COLOUR[gt], lw=2)
    ax.text(2024.2, d.employment.iloc[-1], f"{gt} {d.employment.iloc[-1]:.1f}%", color=INK, va="center", fontsize=9)
ax.set_xlim(2007, 2027.6)
ax.set_xticks(range(2007, 2025, 2))
ax.set_ylim(60, 95)
ax.set_ylabel("Employment rate (%)")
ax.set_title("Graduates have stayed far more likely to be in work than non-graduates")
finish(fig, "fig04_employment_rate_trend.png", DFE_GLMS + " (working age, 16-64, England)")

# %%
# Fig 5 - 2024 employment v high-skilled employment (two panels, same scale)
d24 = wa[wa.year == 2024].set_index("graduate_type").loc[["Postgraduate", "Graduate", "Non-graduate"]]
fig, axes = plt.subplots(1, 2, figsize=(9, 3), sharex=True)
for ax, col, title in zip(axes, ["employment", "high_skilled"],
                          ["In any employment, 2024", "In high-skilled employment, 2024"]):
    y = np.arange(3)[::-1]
    ax.barh(y, d24[col], color=[TYPE_COLOUR[i] for i in d24.index], height=0.62)
    ax.set_yticks(y, d24.index)
    ax.grid(axis="y", visible=False)
    ax.tick_params(length=0)
    for yi, v in zip(y, d24[col]):
        ax.text(v, yi, f" {v:.1f}%", va="center", fontsize=9)
    ax.set_xlim(0, 105)
    ax.set_title(title)
    ax.set_xlabel("% of working-age population")
fig.tight_layout()
finish(fig, "fig05_employment_2024.png", DFE_GLMS)

# %%
# subject table (first degree, UK domiciled, all tax years and YAG)
subj = pd.DataFrame(db.graduate_outcomes.aggregate([
    {"$match": {"breakdown": ["subject"], "suppressed.earnings": False, "earnings.median": {"$ne": None}}},
    {"$project": {"_id": 0, "tax_year": 1, "tax_year_start": 1, "yag": "$years_after_graduation",
                  "qualification_id": 1, "subject": "$subject_name", "graduates": "$cohort.graduates",
                  "employment": "$outcomes.sustained_employment_pct",
                  "emp_or_study": "$outcomes.employment_or_further_study_pct",
                  "median": "$earnings.median", "lq": "$earnings.lower_quartile",
                  "uq": "$earnings.upper_quartile"}}]))
fd5 = subj[(subj.qualification_id == "L6") & (subj.yag == 5) & (subj.tax_year_start == 2023)]

# %%
# Fig 6 - earnings by subject
d = fd5.sort_values("median", ascending=False)
fig, ax = plt.subplots(figsize=(9, 8.6))
hbar(ax, d.subject.tolist(), d["median"].tolist(), fmt="£{:,.0f}")
overall = db.graduate_outcomes.find_one({"tax_year_start": 2023, "qualification_id": "L6",
                                         "years_after_graduation": 5, "breakdown": []})
ax.axvline(overall["earnings"]["median"], color=MUTED, lw=1, ls="--", zorder=0.5)
ax.text(overall["earnings"]["median"], len(d) - 0.3, f" All subjects £{overall['earnings']['median']:,}",
        fontsize=8.5, color=INK, va="bottom")
for t in ax.texts[:-1]:
    t.set_bbox(dict(facecolor=SURFACE, edgecolor="none", pad=0.6))
ax.set_xlabel("Median annual earnings")
ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"£{v/1000:.0f}k"))
ax.set_title("What a first degree pays five years after graduation, by subject")
finish(fig, "fig06_earnings_by_subject.png", DFE_LEO + " (UK domiciled first-degree graduates)")

# %%
# Fig 7 - employment against earnings
fig, ax = plt.subplots(figsize=(9, 5.6))
ax.scatter(fd5.employment, fd5["median"], s=np.sqrt(fd5.graduates) * 1.6, color=BLUE,
           edgecolor=SURFACE, linewidth=1.2, alpha=0.9)
# (x offset, y offset, horizontal alignment) chosen so that labels do not collide
LABELS = {"Medicine and dentistry": (8, 4, "left"), "Economics": (8, 4, "left"),
          "Engineering": (10, 0, "left"), "Mathematical sciences": (-8, 6, "right"),
          "Computing": (8, 4, "left"), "Veterinary sciences": (6, 5, "left"),
          "Nursing and midwifery": (-12, 8, "right"), "Combined and general studies": (8, 4, "left"),
          "Philosophy and religious studies": (-8, 6, "right"), "Creative arts and design": (-12, -4, "right"),
          "Performing arts": (10, -4, "left"), "Sport and exercise sciences": (10, -2, "left")}
for r in fd5.itertuples():
    if r.subject in LABELS:
        dx, dy, ha = LABELS[r.subject]
        ax.annotate(r.subject, (r.employment, r.median), xytext=(dx, dy), textcoords="offset points",
                    fontsize=8.5, ha=ha)
ax.set_xlabel("In sustained employment (%)")
ax.set_ylabel("Median annual earnings")
ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"£{v/1000:.0f}k"))
ax.set_title("Finding work and being paid well are not the same thing")
finish(fig, "fig07_employment_vs_earnings.png", DFE_LEO + " (first degree, 5 years on; bubble size = cohort)")
results["employment_earnings_correlation"] = round(float(np.corrcoef(fd5.employment, fd5["median"])[0, 1]), 3)

# %%
# Fig 8 - earnings by qualification level over time since graduation
head = pd.DataFrame(db.graduate_outcomes.aggregate([
    {"$match": {"breakdown": []}},
    {"$project": {"_id": 0, "tax_year": 1, "tax_year_start": 1, "yag": "$years_after_graduation",
                  "qualification_level": 1, "qualification_id": 1,
                  "employment": "$outcomes.sustained_employment_pct",
                  "emp_or_study": "$outcomes.employment_or_further_study_pct",
                  "median": "$earnings.median"}}]))
h23 = head[head.tax_year_start == 2023]
LEVEL_COLOUR = {"L8": AQUA, "L7": ORANGE, "L6": BLUE}
LEVEL_NAME = {"L8": "Doctorate (Level 8)", "L7": "Master's (Level 7)", "L6": "First degree"}
fig, ax = plt.subplots(figsize=(9, 4.4))
for q in ["L8", "L7", "L6"]:
    d = h23[h23.qualification_id == q].sort_values("yag")
    ax.plot(d.yag, d["median"], color=LEVEL_COLOUR[q], lw=2, marker="o", ms=7, mec=SURFACE, mew=1.5)
    ax.text(10.25, d["median"].iloc[-1], f"{LEVEL_NAME[q]} £{d['median'].iloc[-1]:,}", va="center", fontsize=9)
ax.set_xticks([1, 3, 5, 10])
ax.set_xlim(0.5, 13.6)
ax.set_xlabel("Years after graduation")
ax.set_ylabel("Median annual earnings")
ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"£{v/1000:.0f}k"))
ax.set_title("Each step up in qualification level carries higher earnings")
finish(fig, "fig08_earnings_by_level.png", DFE_LEO + " (UK domiciled graduates)")

# %% [markdown]
# ## Part C - Is the pattern the same in other countries?

# %%
# %%
# Fig 11 - OECD: employment rate of tertiary graduates against adults without upper secondary education
def pick_level(code):
    return {"$max": {"$cond": [{"$eq": ["$_id.level", code]}, "$rate", None]}}


oecd = pd.DataFrame(db.oecd_employment_by_attainment.aggregate([
    {"$match": {"age_group": "25-64", "sex": "All", "year": {"$gte": 2022},
                "attainment.code": {"$in": ["ISCED_5T8", "ISCED_0T2"]}}},
    {"$sort": {"year": -1}},
    {"$group": {"_id": {"country": "$country_id", "level": "$attainment.code"}, "name": {"$first": "$country_name"},
                "year": {"$first": "$year"}, "rate": {"$first": "$employment_rate"}}},
    {"$group": {"_id": "$_id.country", "country": {"$first": "$name"}, "year": {"$max": "$year"},
                "tertiary": pick_level("ISCED_5T8"), "below": pick_level("ISCED_0T2")}},
    {"$match": {"tertiary": {"$ne": None}, "below": {"$ne": None}}},
    {"$sort": {"tertiary": 1}},
]))
oecd["country"] = oecd.country.replace({"China (People's Republic of)": "China"}).str.replace(r"^China.*", "China", regex=True)
show = oecd[~oecd["_id"].isin(["EU25", "G20"])].reset_index(drop=True)
fig, ax = plt.subplots(figsize=(9, 10.5))
y = np.arange(len(show))
ax.hlines(y, show.below, show.tertiary, color=GRID, lw=2.2, zorder=1)
ax.scatter(show.below, y, s=46, color=ORANGE, edgecolor=SURFACE, linewidth=1, zorder=2, label="Below upper secondary education")
ax.scatter(show.tertiary, y, s=46, color=BLUE, edgecolor=SURFACE, linewidth=1, zorder=2, label="Tertiary education")
ax.set_yticks(y, show.country)
for tick, cid in zip(ax.get_yticklabels(), show["_id"]):
    if cid in ("GBR", "OECD"):
        tick.set_fontweight("bold"); tick.set_color(INK)
ax.grid(axis="y", visible=False)
ax.tick_params(length=0)
ax.set_xlim(25, 100)
ax.set_ylim(-0.8, len(show) - 0.2)
ax.set_xlabel("Employment rate of 25 to 64 year-olds (%)")
ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2, frameon=False, fontsize=9)
ax.set_title("In almost every country, tertiary graduates are more likely to be in work", pad=26)
finish(fig, "fig11_international_oecd.png", OECD + " (latest year available, 2022-2025)")
uk, avg = oecd[oecd["_id"] == "GBR"].iloc[0], oecd[oecd["_id"] == "OECD"].iloc[0]
countries_only = oecd[~oecd["_id"].isin(["EU25", "G20", "OECD"])]
results["international"] = {"oecd": {
    "countries": int(len(countries_only)),
    "uk": {"tertiary": float(uk.tertiary), "below_upper_secondary": float(uk.below), "year": int(uk.year)},
    "oecd_average": {"tertiary": float(avg.tertiary), "below_upper_secondary": float(avg.below)},
    "countries_where_tertiary_higher": int((countries_only.tertiary > countries_only.below).sum()),
    "median_advantage_pp": round(float((countries_only.tertiary - countries_only.below).round(1).median()), 1)}}

# %%
# %%
# Fig 12 - Eurostat: recent graduates (1 to 3 years after leaving education), EU-27 trend
eu = pd.DataFrame(db.eu_graduate_employment.aggregate([
    {"$match": {"country_id": "EU27_2020", "years_since_graduation": "1 to 3 years", "age_group": "20-34", "sex": "All",
                "education_level.code": {"$in": ["ED5-8", "ED3_4"]}}},
    {"$project": {"_id": 0, "year": 1, "level": "$education_level.code", "rate": "$employment_rate"}},
    {"$sort": {"year": 1}},
]))
EU_LEVEL = {"ED5-8": ("Tertiary", BLUE), "ED3_4": ("Upper secondary", ORANGE)}
fig, ax = plt.subplots(figsize=(9, 4.4))
for code, (label, colour) in EU_LEVEL.items():
    d = eu[eu.level == code]
    ax.plot(d.year, d.rate, color=colour, lw=2)
    ax.text(d.year.iloc[-1] + 0.3, d.rate.iloc[-1], f"{label} {d.rate.iloc[-1]:.1f}%", va="center", fontsize=9)
ax.set_xlim(eu.year.min(), eu.year.max() + 5.2)
ax.set_xticks(range(int(eu.year.min()), int(eu.year.max()) + 1, 3))
ax.set_ylim(55, 95)
ax.set_ylabel("Employment rate (%)")
ax.set_title("Recent graduates in the EU: tertiary education keeps a ten-point lead")
finish(fig, "fig12_eu_recent_graduates.png", EUROSTAT + " (EU-27, aged 20-34, 1-3 years after leaving education)")
last = eu[eu.year == eu.year.max()].set_index("level").rate
results["international"]["eurostat"] = {"year": int(eu.year.max()), "tertiary": float(last["ED5-8"]),
                                        "upper_secondary": float(last["ED3_4"]),
                                        "tertiary_2015": float(eu[(eu.year == 2015) & (eu.level == "ED5-8")].rate.iloc[0])}

# %%
# %%
# Fig 13 - World Bank: unemployment by level of education, grouped by national income level
wbk = pd.DataFrame(db.world_unemployment_by_education.aggregate([
    {"$match": {"year": {"$gte": 2019, "$lte": 2024}, "is_aggregate": False}},
    {"$lookup": {"from": "countries", "localField": "country_id", "foreignField": "_id", "as": "country"}},
    {"$unwind": "$country"},
    {"$group": {"_id": "$country.income_group", "countries": {"$addToSet": "$country_id"},
                "advanced": {"$avg": "$unemployment.advanced_education"},
                "intermediate": {"$avg": "$unemployment.intermediate_education"},
                "basic": {"$avg": "$unemployment.basic_education"}}},
    {"$project": {"_id": 0, "income_group": "$_id", "countries": {"$size": "$countries"},
                  "advanced": 1, "intermediate": 1, "basic": 1}},
])).set_index("income_group").loc[["High income", "Upper middle income", "Lower middle income", "Low income"]]
WB_LEVEL = [("advanced", "Advanced education", BLUE), ("intermediate", "Intermediate education", AQUA), ("basic", "Basic education", ORANGE)]
fig, ax = plt.subplots(figsize=(9, 4.6))
y = np.arange(len(wbk))[::-1] * 1.0
for k, (col, label, colour) in enumerate(WB_LEVEL):
    pos = y + (1 - k) * 0.27
    ax.barh(pos, wbk[col], height=0.24, color=colour, label=label)
    for yi, v in zip(pos, wbk[col]):
        ax.text(v, yi, f" {v:.1f}%", va="center", fontsize=8.5)
ax.set_yticks(y, [f"{i}\n({n} countries)" for i, n in zip(wbk.index, wbk.countries)])
ax.grid(axis="y", visible=False)
ax.tick_params(length=0)
ax.set_xlim(0, 14.5)
ax.set_xlabel("Average unemployment rate, 2019 to 2024 (% of labour force with that level of education)")
ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=3, frameon=False, fontsize=9)
ax.set_title("Education protects against unemployment in rich countries, not in poor ones", pad=26)
finish(fig, "fig13_world_unemployment.png", WORLD_BANK)
results["international"]["world_bank"] = {g: {c: round(float(wbk.loc[g, c]), 1) for c in ["advanced", "intermediate", "basic"]}
                                          | {"countries": int(wbk.loc[g, "countries"])} for g in wbk.index}
pd.DataFrame(results["international"]["world_bank"]).T

# %%
# Fig 14 - merged dataset: OECD employment rate against World Bank unemployment rate for the same country and year
mg = pd.DataFrame(db.merged_country_year.aggregate([
    {"$match": {"year": 2023, "oecd.tertiary_employment": {"$ne": None},
                "world_bank.unemployment_advanced_education": {"$ne": None}}},
    {"$project": {"_id": 0, "country_id": 1, "country": "$country_name", "sources": "$source_count",
                  "employment": "$oecd.tertiary_employment", "unemployment": "$world_bank.unemployment_advanced_education"}},
    {"$sort": {"employment": 1}},
]))
fig, ax = plt.subplots(figsize=(9, 5.2))
other, uk_row = mg[mg.country_id != "GBR"], mg[mg.country_id == "GBR"]
ax.scatter(other.employment, other.unemployment, s=60, color=BLUE, edgecolor=SURFACE, linewidth=1.2)
ax.scatter(uk_row.employment, uk_row.unemployment, s=110, color=ORANGE, edgecolor=SURFACE, linewidth=1.2, zorder=3)
for r in pd.concat([mg.nsmallest(3, "employment"), mg.nlargest(2, "unemployment"), mg.nlargest(2, "employment"), uk_row]).drop_duplicates("country_id").itertuples():
    ax.annotate(r.country, (r.employment, r.unemployment), xytext=(7, 4), textcoords="offset points", fontsize=8.5,
                fontweight="bold" if r.country_id == "GBR" else "normal")
ax.set_xlabel("Employment rate of tertiary graduates aged 25-64, % (OECD)")
ax.set_ylabel("Unemployment rate with advanced education, % (World Bank)")
ax.set_title("Merged data: two independent sources tell the same story for each country")
finish(fig, "fig14_merged_sources.png", "merged_country_year collection (OECD and World Bank values for 2023; United Kingdom in orange)")
results["merged"] = {"year": 2023, "countries": int(len(mg)),
                     "correlation": round(float(np.corrcoef(mg.employment, mg.unemployment)[0, 1]), 2),
                     "documents": db.merged_country_year.count_documents({}),
                     "rows_with_all_five_sources": db.merged_country_year.count_documents({"source_count": 5})}
print(results["merged"])

# %% [markdown]
# ## Prediction 1 - trend forecasts to 2027
# A straight-line trend is fitted to the nine most recent years (2016-2024) for each graduate type and
# extended to 2027 with a 95% prediction interval. A back-test (fit on 2013-2021, predict 2022-2024)
# shows how far such a forecast can be wrong.

# %%
results["forecasts"] = {}
fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.2))
for ax, metric, ylabel, title in [
        (axes[0], "salary", "Median salary (nominal)", "Median salary forecast to 2027"),
        (axes[1], "high_skilled", "High-skilled employment (%)", "High-skilled employment forecast to 2027")]:
    for gt in ["Postgraduate", "Graduate", "Non-graduate"]:
        d = wa[wa.graduate_type == gt].sort_values("year")
        recent = d[d.year >= FIT_FROM]
        pred, lo, hi, slope, r2 = forecast(recent.year, recent[metric], FUTURE)
        bt = d[(d.year >= BACKTEST[0]) & (d.year <= BACKTEST[1])]
        actual = d[d.year > BACKTEST[1]]
        bt_pred = forecast(bt.year, bt[metric], actual.year)[0]
        mape = float(np.mean(np.abs(bt_pred - actual[metric]) / actual[metric]) * 100)
        ax.plot(d.year, d[metric], color=TYPE_COLOUR[gt], lw=2)
        ax.plot([2024] + FUTURE, [d[metric].iloc[-1]] + list(pred), color=TYPE_COLOUR[gt], lw=2, ls=":")
        ax.fill_between(FUTURE, lo, hi, color=TYPE_COLOUR[gt], alpha=0.15, lw=0)
        txt = f"{gt} £{pred[-1]:,.0f}" if metric == "salary" else f"{gt} {pred[-1]:.1f}%"
        ax.text(2027.3, pred[-1], txt, va="center", fontsize=8.5)
        results["forecasts"].setdefault(metric, {})[gt] = {
            "actual_2024": float(d[metric].iloc[-1]),
            "slope_per_year": round(float(slope), 2), "r_squared": round(float(r2), 3),
            "fitted_on": f"{FIT_FROM}-2024", "backtest_2022_24_mape_pct": round(mape, 1),
            "forecast": {str(y): round(float(p), 1) for y, p in zip(FUTURE, pred)},
            "interval_2027": [round(float(lo[-1]), 1), round(float(hi[-1]), 1)]}
    ax.axvline(2024.5, color=MUTED, lw=0.8, ls="--")
    ax.set_xlim(2007, 2032.5)
    ax.set_xticks(range(2007, 2028, 4))
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    if metric == "salary":
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"£{v/1000:.0f}k"))
fig.tight_layout()
finish(fig, "fig09_forecast_to_2027.png",
       DFE_GLMS + "; dotted lines are linear-trend forecasts (fitted 2016-2024) with 95% prediction bands")
pd.DataFrame([{"measure": m, "graduate_type": g, "actual_2024": v["actual_2024"], "forecast_2027": v["forecast"]["2027"],
               "low_95": v["interval_2027"][0], "high_95": v["interval_2027"][1], "r_squared": v["r_squared"],
               "backtest_error_pct": v["backtest_2022_24_mape_pct"]}
              for m, d in results["forecasts"].items() for g, v in d.items()])

# %% [markdown]
# ## Prediction 2 - what drives graduate earnings?
# Target: median earnings of a group of graduates. Features: subject, sex, qualification level, years after
# graduation and tax year. A linear regression is the baseline; gradient boosting is the main model.

# %%
ml = pd.DataFrame(db.graduate_outcomes.aggregate([
    {"$match": {"breakdown": {"$in": [["subject"], ["sex", "subject"]]},
                "suppressed.earnings": False, "earnings.median": {"$ne": None},
                "qualification_id": {"$in": ["L6", "L7", "L8"]}}},
    {"$project": {"_id": 0, "subject": "$subject_name", "sex": "$profile.sex",
                  "qualification": "$qualification_id", "years_after_graduation": 1,
                  "tax_year_start": 1, "median": "$earnings.median"}}]))
FEATURES = ["subject", "sex", "qualification", "years_after_graduation", "tax_year_start"]
ml = ml.sort_values(FEATURES + ["median"]).reset_index(drop=True)     # fixed order, so the split is reproducible
CATEGORICAL = ["subject", "sex", "qualification"]
X_train, X_test, y_train, y_test = train_test_split(ml[FEATURES], ml["median"], test_size=0.2, random_state=42)


def make(model):
    return Pipeline([("prep", ColumnTransformer(
        [("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL)],
        remainder="passthrough")), ("model", model)])


models = {"Linear regression": make(LinearRegression()),
          "Gradient boosting": make(HistGradientBoostingRegressor(random_state=42, max_iter=400, learning_rate=0.08))}
results["earnings_model"] = {"rows": int(len(ml)), "train_rows": int(len(X_train)), "test_rows": int(len(X_test))}
for name, m in models.items():
    m.fit(X_train, y_train)
    p = m.predict(X_test)
    results["earnings_model"][name] = {"r_squared": round(float(r2_score(y_test, p)), 3),
                                       "mae_gbp": int(round(mean_absolute_error(y_test, p)))}
best = models["Gradient boosting"]
pred = best.predict(X_test)
imp = permutation_importance(best, X_test, y_test, n_repeats=8, random_state=42)
importance = pd.Series(imp.importances_mean, index=FEATURES).sort_values(ascending=False)
results["earnings_model"]["feature_importance"] = {k: round(float(v), 3) for k, v in importance.items()}

print("rows:", len(ml), "| train:", len(X_train), "| test:", len(X_test))
pd.DataFrame({k: results["earnings_model"][k] for k in models}).T

# %%
# worked predictions for a few graduate profiles (5 years on, latest tax year)
examples = pd.DataFrame([
    {"subject": "Computing", "sex": "Female", "qualification": "L6"},
    {"subject": "Computing", "sex": "Female", "qualification": "L7"},
    {"subject": "Nursing and midwifery", "sex": "Male", "qualification": "L6"},
    {"subject": "Business and management", "sex": "Female", "qualification": "L7"},
    {"subject": "Creative arts and design", "sex": "Male", "qualification": "L6"},
]).assign(years_after_graduation=5, tax_year_start=2023)
examples["predicted_median"] = best.predict(examples[FEATURES]).round(-2).astype(int)
results["earnings_model"]["example_predictions"] = examples.to_dict("records")
examples

# %%
fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.4))
ax = axes[0]
ax.scatter(y_test, pred, s=8, color=BLUE, alpha=0.35, lw=0)
lim = [0, max(y_test.max(), pred.max()) * 1.03]
ax.plot(lim, lim, color=INK, lw=1, ls="--")
ax.set_xlim(lim); ax.set_ylim(lim)
fmt = matplotlib.ticker.FuncFormatter(lambda v, _: f"£{v/1000:.0f}k")
ax.xaxis.set_major_formatter(fmt); ax.yaxis.set_major_formatter(fmt)
ax.set_xlabel("Actual median earnings"); ax.set_ylabel("Predicted median earnings")
gb = results["earnings_model"]["Gradient boosting"]
ax.set_title(f"Predicted v actual (R² = {gb['r_squared']:.2f}, MAE = £{gb['mae_gbp']:,})")
nice = {"subject": "Subject studied", "sex": "Sex", "qualification": "Qualification level",
        "years_after_graduation": "Years after graduation", "tax_year_start": "Tax year"}
hbar(axes[1], [nice[i] for i in importance.index], importance.round(2).tolist(), fmt="{:.2f}")
axes[1].set_xlabel("Drop in R² when the feature is shuffled")
axes[1].set_title("What drives graduate earnings")
fig.tight_layout()
finish(fig, "fig10_earnings_model.png", DFE_LEO + "; gradient boosting model, 20% hold-out test set")

(OUTPUTS / "model_results.json").write_text(json.dumps(results, indent=2))
print("saved Outputs/model_results.json")

# %% [markdown]
# ## Interactive dashboard (Plotly)

# %%
LAYOUT = dict(paper_bgcolor=SURFACE, plot_bgcolor=SURFACE, font=dict(family="Segoe UI, Arial, sans-serif", color=INK, size=13),
              margin=dict(l=60, r=30, t=70, b=50), hoverlabel=dict(bgcolor="white", font_size=13),
              xaxis=dict(gridcolor=GRID, zeroline=False), yaxis=dict(gridcolor=GRID, zeroline=False))
parts = []


def add(fig, heading, note):
    parts.append(f"<section><h2>{heading}</h2><p>{note}</p>" +
                 pio.to_html(fig, full_html=False, include_plotlyjs=False, config={"displaylogo": False}) + "</section>")


# %%
# D1 labour market trend with metric switch
METRICS = [("employment", "Employment rate (%)"), ("high_skilled", "High-skilled employment rate (%)"),
           ("unemployment", "Unemployment rate (%)"), ("salary", "Median salary (£, nominal)"),
           ("salary_real", "Median salary (£, real terms)")]
fig = go.Figure()
for mi, (metric, label) in enumerate(METRICS):
    for gt in ["Postgraduate", "Graduate", "Non-graduate"]:
        d = wa[wa.graduate_type == gt].sort_values("year")
        fig.add_trace(go.Scatter(x=d.year, y=d[metric], name=gt, mode="lines+markers", visible=(mi == 0),
                                 line=dict(color=TYPE_COLOUR[gt], width=2), marker=dict(size=7),
                                 hovertemplate=f"{gt}<br>%{{x}}: %{{y:,.1f}}<extra></extra>"))
buttons = [dict(label=label, method="update",
                args=[{"visible": [i // 3 == mi for i in range(len(METRICS) * 3)]}, {"yaxis.title.text": label}])
           for mi, (_, label) in enumerate(METRICS)]
fig.update_layout(**LAYOUT, height=440, hovermode="x unified", yaxis_title=METRICS[0][1],
                  updatemenus=[dict(buttons=buttons, x=0, y=1.18, xanchor="left", showactive=True)],
                  legend=dict(orientation="h", y=1.16, x=1, xanchor="right"))
add(fig, "1. Do graduates do better in the labour market?",
    "Working-age population (16-64), England, 2007-2024. Use the menu to change the measure; click a legend entry to hide a group.")

# %%
# D2 subject earnings with years-after-graduation switch
fig = go.Figure()
fd23 = subj[(subj.qualification_id == "L6") & (subj.tax_year_start == 2023)]
YAGS = [1, 3, 5, 10]
for i, yag in enumerate(YAGS):
    d = fd23[fd23.yag == yag].sort_values("median")
    fig.add_trace(go.Bar(x=d["median"], y=d.subject, orientation="h", marker_color=BLUE, visible=(yag == 5),
                         customdata=np.stack([d.employment, d.graduates, d.lq, d.uq], axis=-1),
                         hovertemplate="<b>%{y}</b><br>Median £%{x:,.0f}<br>Lower-upper quartile £%{customdata[2]:,.0f} - £%{customdata[3]:,.0f}"
                                       "<br>In sustained employment %{customdata[0]:.1f}%<br>Graduates %{customdata[1]:,.0f}<extra></extra>"))
buttons = [dict(label=f"{y} year{'s' if y > 1 else ''} after graduation", method="update",
                args=[{"visible": [j == i for j in range(4)]}]) for i, y in enumerate(YAGS)]
fig.update_layout(**LAYOUT, height=900, xaxis_title="Median annual earnings (£)", showlegend=False,
                  updatemenus=[dict(buttons=buttons, active=2, x=0, y=1.06, xanchor="left")])
fig.update_layout(margin=dict(l=290))
add(fig, "2. Which first-degree subjects pay best?",
    "UK-domiciled first-degree graduates, tax year 2023-24. Hover over a bar for the earnings range, employment rate and cohort size.")

# %%
# D3 employment v earnings, animated by tax year
fd5all = subj[(subj.qualification_id == "L6") & (subj.yag == 5)].sort_values("tax_year_start")
years = sorted(fd5all.tax_year.unique())


def frame_trace(ty):
    d = fd5all[fd5all.tax_year == ty]
    return go.Scatter(x=d.employment, y=d["median"], mode="markers", text=d.subject,
                      marker=dict(size=np.sqrt(d.graduates) / 4 + 6, color=BLUE, line=dict(color=SURFACE, width=1.5), opacity=0.85),
                      customdata=d.graduates,
                      hovertemplate="<b>%{text}</b><br>In sustained employment %{x:.1f}%<br>Median earnings £%{y:,.0f}<br>Graduates %{customdata:,.0f}<extra></extra>")


fig = go.Figure(data=[frame_trace(years[-1])], frames=[go.Frame(data=[frame_trace(ty)], name=ty) for ty in years])
fig.update_layout(**LAYOUT, height=560, showlegend=False,
                  sliders=[dict(active=len(years) - 1, currentvalue=dict(prefix="Tax year: "), pad=dict(t=40),
                                steps=[dict(label=ty, method="animate",
                                            args=[[ty], dict(mode="immediate", frame=dict(duration=400, redraw=False),
                                                             transition=dict(duration=300))]) for ty in years])])
fig.update_xaxes(title="In sustained employment (%)", range=[76, 96])
fig.update_yaxes(title="Median annual earnings (£)", range=[15000, 60000])
add(fig, "3. Finding work versus being paid well",
    "Each bubble is a subject (first degree, five years after graduation); bubble size shows the number of graduates. Drag the slider to move through tax years.")

# %%
# D4 certifications explorer
fig = go.Figure()
for ct, colour in [("Course", BLUE), ("Specialization", ORANGE), ("Professional Certificate", AQUA)]:
    d = certs[certs.certificate_type == ct]
    fig.add_trace(go.Scatter(x=d.students_enrolled, y=d.rating, mode="markers", name=ct, text=d.title,
                             customdata=np.stack([d.provider, d.difficulty, d.weighted_rating.round(3)], axis=-1),
                             marker=dict(color=colour, size=9 if ct != "Professional Certificate" else 13,
                                         opacity=0.7, line=dict(color=SURFACE, width=1)),
                             hovertemplate="<b>%{text}</b><br>%{customdata[0]}<br>Rating %{y} | Learners %{x:,.0f}"
                                           "<br>%{customdata[1]} | Weighted rating %{customdata[2]}<extra></extra>"))
fig.update_layout(**LAYOUT, height=520, legend=dict(orientation="h", y=1.1, x=0))
fig.update_xaxes(type="log", title="Learners enrolled (log scale)")
fig.update_yaxes(title="Rating (out of 5)")
add(fig, "4. Which certifications are rated best?",
    "891 Coursera certifications. Hover for the title and provider; click legend entries to isolate a certificate type.")

# %%
# D5 top providers
fig = go.Figure(go.Bar(x=prov.r.round(3)[::-1], y=prov.index[::-1], orientation="h", marker_color=BLUE,
                       customdata=np.stack([prov.n[::-1], prov.learners[::-1]], axis=-1),
                       hovertemplate="<b>%{y}</b><br>Average rating %{x}<br>Certifications %{customdata[0]}"
                                     "<br>Learners %{customdata[1]:,.0f}<extra></extra>"))
fig.update_layout(**LAYOUT, height=440)
fig.update_layout(margin=dict(l=290))
fig.update_xaxes(range=[4.5, 4.9], title="Average rating (out of 5)")
add(fig, "5. Which providers are rated best?", "Providers with at least ten certifications in the catalogue.")

# %%
# D6 international comparison (OECD) with age-group switch
intl = pd.DataFrame(db.oecd_employment_by_attainment.aggregate([
    {"$match": {"sex": "All", "is_aggregate": False, "year": {"$gte": 2022}, "attainment.code": {"$in": ["ISCED_5T8", "ISCED_0T2"]}}},
    {"$sort": {"year": -1}},
    {"$group": {"_id": {"country": "$country_name", "age": "$age_group", "level": "$attainment.code"},
                "year": {"$first": "$year"}, "rate": {"$first": "$employment_rate"}}},
    {"$project": {"_id": 0, "country": "$_id.country", "age": "$_id.age", "level": "$_id.level", "year": 1, "rate": 1}},
]))
intl["country"] = intl.country.str.replace(r"^China.*", "China", regex=True)
fig = go.Figure()
AGES = ["25-64", "25-34"]
for ai, age in enumerate(AGES):
    wide = intl[intl.age == age].pivot_table(index="country", columns="level", values="rate").dropna().sort_values("ISCED_5T8")
    for code, label, colour in [("ISCED_0T2", "Below upper secondary", ORANGE), ("ISCED_5T8", "Tertiary", BLUE)]:
        fig.add_trace(go.Scatter(x=wide[code], y=wide.index, mode="markers", name=label, visible=(ai == 0),
                                 marker=dict(color=colour, size=10, line=dict(color=SURFACE, width=1)),
                                 customdata=(wide["ISCED_5T8"] - wide["ISCED_0T2"]).round(1),
                                 hovertemplate="<b>%{y}</b><br>" + label + " %{x:.1f}%<br>Tertiary advantage %{customdata} pp<extra></extra>"))
buttons = [dict(label=f"Aged {a}", method="update", args=[{"visible": [i // 2 == ai for i in range(4)]}]) for ai, a in enumerate(AGES)]
fig.update_layout(**LAYOUT, height=980, legend=dict(orientation="h", y=1.04, x=1, xanchor="right"),
                  updatemenus=[dict(buttons=buttons, x=0, y=1.05, xanchor="left")])
fig.update_layout(margin=dict(l=150))
fig.update_xaxes(title="Employment rate (%)", range=[20, 100])
add(fig, "6. Is it the same in other countries?",
    "Employment rate by level of education in OECD and partner countries, latest year available (2022-2025). Use the menu to switch age group.")

# %%
g24 = d24
tiles = [
    (f"{g24.loc['Graduate', 'employment']:.1f}%", "of working-age graduates were in work in 2024"),
    (f"{g24.loc['Non-graduate', 'employment']:.1f}%", "of non-graduates were in work in 2024"),
    (f"£{int(g24.loc['Graduate', 'salary'] - g24.loc['Non-graduate', 'salary']):,}", "median salary premium for graduates"),
    (f"£{overall['earnings']['median']:,}", "median first-degree earnings five years on"),
    (f"{results['certifications']['mean_rating']:.2f} / 5", "average rating across 891 certifications"),
]
html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Qualifications, certifications and graduate work - interactive dashboard</title>
<script src="plotly.min.js"></script>
<style>
 body {{ margin:0; background:{SURFACE}; color:{INK}; font-family:'Segoe UI',Arial,sans-serif; }}
 main {{ max-width:1100px; margin:0 auto; padding:28px 20px 60px; }}
 h1 {{ font-size:28px; margin:0 0 6px; }}
 .lede {{ color:{MUTED}; margin:0 0 22px; max-width:800px; line-height:1.5; }}
 .tiles {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:12px; margin-bottom:10px; }}
 .tile {{ background:#fff; border:1px solid {GRID}; border-radius:10px; padding:14px 16px; }}
 .tile b {{ display:block; font-size:26px; }}
 .tile span {{ color:{MUTED}; font-size:13px; }}
 section {{ background:#fff; border:1px solid {GRID}; border-radius:10px; padding:18px 18px 6px; margin-top:22px; }}
 h2 {{ font-size:19px; margin:0 0 4px; }}
 section p {{ color:{MUTED}; margin:0 0 6px; font-size:14px; }}
 footer {{ color:{MUTED}; font-size:12.5px; margin-top:26px; line-height:1.6; }}
</style></head><body><main>
<h1>Are qualifications enabling graduates to find work?</h1>
<p class="lede">Interactive companion to the COM7063 MongoDB technical report. Every chart is generated from the
<code>graduate_insights</code> MongoDB database: hover for exact values, use the menus and slider to change the view.</p>
<div class="tiles">{''.join(f'<div class="tile"><b>{a}</b><span>{b}</span></div>' for a, b in tiles)}</div>
{''.join(parts)}
<footer>Sources: Department for Education, Graduate labour market outcomes (LEO), tax year 2023-24;
Department for Education, Graduate labour market statistics, calendar year 2024 (both Open Government Licence v3.0);
Coursera course dataset, Kaggle (2020); OECD, Education at a Glance database; Eurostat (edat_lfse_24);
World Bank, World Development Indicators.</footer>
</main></body></html>"""
(INTERACTIVE / "dashboard.html").write_text(html, encoding="utf-8")
import plotly, shutil
shutil.copy(Path(plotly.__file__).parent / "package_data" / "plotly.min.js", INTERACTIVE / "plotly.min.js")
print("saved dashboard.html", round((INTERACTIVE / "dashboard.html").stat().st_size / 1e3), "KB")
