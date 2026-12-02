# %% [markdown]
# # COM7063 CW1 - Notebook 1: Data understanding and cleaning
#
# **Topic:** What are the best rated certifications? Are qualifications enabling graduates to find work?
#
# This notebook profiles the original downloads from **five different sources** and turns them into
# clean files that match the MongoDB schema. For every collection it writes two files into
# `Data/Cleaned Data/`:
#
# * `<collection>.csv` - flat, opens in Excel
# * `<collection>.jsonl` - one JSON document per line, used by `mongoimport`
#
# The last step **merges all five sources into one dataset** keyed on country and year.
#
# | # | Source | Publisher | Files |
# |---|---|---|---|
# | 1 | Graduate labour market outcomes (LEO) and Graduate labour market statistics | Department for Education (UK) | 5 CSV |
# | 2 | Coursera course dataset | Kaggle (Siddharth M) | 1 CSV |
# | 3 | Employment rates of recent graduates (edat_lfse_24) | Eurostat | 1 CSV |
# | 4 | Employment rates of adults by educational attainment (Education at a Glance) | OECD | 1 CSV |
# | 5 | Unemployment by level of education (World Development Indicators) and country list | World Bank | 3 CSV + 1 JSON |

# %%
import json
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd

pd.set_option("display.max_columns", 50)
pd.set_option("display.width", 200)

ROOT = Path.cwd() if (Path.cwd() / "Data").exists() else Path.cwd().parent
RAW = ROOT / "Data" / "Original Data"
OUT = ROOT / "Data" / "Cleaned Data"
OUT.mkdir(parents=True, exist_ok=True)
START = time.time()
SUMMARY = []          # filled in as each collection is saved


def read_raw(name, **kw):
    """Load every column as text so that nothing is silently converted."""
    return pd.read_csv(RAW / name, dtype=str, keep_default_na=False, **kw)


def to_num(series):
    """DfE marks suppressed cells 'c' and not-applicable cells 'z'. Both become missing (null)."""
    return pd.to_numeric(series.where(~series.isin(["", "c", "z", "x"])), errors="coerce")


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")


def put(doc, path, value):
    """Set doc['a']['b'] = value for the dotted path 'a.b'."""
    for key in path[:-1]:
        doc = doc.setdefault(key, {})
    doc[path[-1]] = value


def save_frame(name, flat, list_cols=()):
    """Save a flat DataFrame as CSV and as nested JSON Lines.
    Column names with dots ('earnings.median') become sub-documents.
    Columns in list_cols hold ';'-separated text and become arrays."""
    csv = flat.copy()
    for c in list_cols:
        csv[c] = csv[c].str.replace(";", "; ")
    csv.to_csv(OUT / f"{name}.csv", index=False)
    paths = [c.split(".") for c in flat.columns]
    obj = flat.astype(object).where(flat.notna(), None)
    with open(OUT / f"{name}.jsonl", "w", encoding="utf-8") as fh:
        for values in obj.itertuples(index=False, name=None):
            doc = {}
            for path, v in zip(paths, values):
                if path[0] in list_cols:
                    v = v.split(";") if v else []
                put(doc, path, v)
            fh.write(json.dumps(doc, ensure_ascii=False, default=lambda o: o.item()) + "\n")
    SUMMARY.append({"collection": name, "documents": len(flat), "fields": len(flat.columns)})
    print(f"saved {name:<34}{len(flat):>9,} documents")


def save_docs(name, docs):
    """Save a small list of ready-made documents."""
    def flatten(d, prefix=""):
        row = {}
        for k, v in d.items():
            if isinstance(v, dict):
                row.update(flatten(v, f"{prefix}{k}."))
            elif isinstance(v, list):
                row[f"{prefix}{k}"] = "; ".join(x["name"] if isinstance(x, dict) else str(x) for x in v)
            else:
                row[f"{prefix}{k}"] = v
        return row
    with open(OUT / f"{name}.jsonl", "w", encoding="utf-8") as fh:
        for d in docs:
            fh.write(json.dumps(d, ensure_ascii=False) + "\n")
    pd.DataFrame([flatten(d) for d in docs]).to_csv(OUT / f"{name}.csv", index=False)
    SUMMARY.append({"collection": name, "documents": len(docs), "fields": len(flatten(docs[0]))})
    print(f"saved {name:<34}{len(docs):>9,} documents")

# %% [markdown]
# ## 1. Inventory of the original files

# %%
SOURCES = {
    "dfe_leo_outcomes_and_earnings_2023-24.csv": "1 Department for Education",
    "dfe_leo_cah3_subject_data_2023-24.csv": "1 Department for Education",
    "dfe_glms_employment_rates_by_graduate_type_2024.csv": "1 Department for Education",
    "dfe_glms_salaries_by_graduate_type_and_sex_2024.csv": "1 Department for Education",
    "dfe_glms_graduate_breakdowns_employment_rates_2024.csv": "1 Department for Education",
    "coursera_course_dataset.csv": "2 Kaggle (Coursera)",
    "eurostat_recent_graduate_employment_edat_lfse_24.csv": "3 Eurostat",
    "oecd_employment_by_educational_attainment.csv": "4 OECD",
    "worldbank_unemployment_advanced_education.csv": "5 World Bank",
    "worldbank_unemployment_intermediate_education.csv": "5 World Bank",
    "worldbank_unemployment_basic_education.csv": "5 World Bank",
    "worldbank_countries.json": "5 World Bank",
}
rows = []
for name, source in SOURCES.items():
    path = RAW / name
    if name.endswith(".json"):
        n, k = len(json.load(open(path, encoding="utf-8"))[1]), ""
    else:
        skip = 4 if name.startswith("worldbank") else 0
        head = pd.read_csv(path, dtype=str, skiprows=skip, nrows=5)
        k = head.shape[1]
        with open(path, "rb") as fh:
            n = sum(1 for _ in fh) - 1 - skip
    rows.append({"source": source, "file": name, "rows": n, "columns": k, "size_MB": round(path.stat().st_size / 1e6, 2)})
inventory = pd.DataFrame(rows)
print("Total raw size:", round(inventory.size_MB.sum(), 1), "MB;  total rows:", f"{inventory.rows.sum():,}")
inventory

# %% [markdown]
# ## 2. Source 1 - Department for Education: LEO outcomes and earnings
# ### 2.1 Profile

# %%
leo = read_raw("dfe_leo_outcomes_and_earnings_2023-24.csv")
print("shape:", leo.shape)
leo.head(3)

# %%
# How many cells are suppressed ('c') or not applicable ('z')?
measure_cols = ["matched", "sust_emp_only", "sust_emp_with_or_without_fs", "earnings_median"]
pd.DataFrame({c: leo[c].isin(["c"]).sum() for c in measure_cols}, index=["suppressed (c)"]).T.assign(
    not_applicable_z=[leo[c].isin(["z"]).sum() for c in measure_cols],
    pct_of_rows=lambda d: (d["suppressed (c)"] / len(leo) * 100).round(1))

# %%
# The file is a cube: each row is a breakdown. Which characteristics does each row split by?
# column in raw file -> (field name in MongoDB, value that means "not broken down")
DIMS = [
    ("provider_nation", "provider_nation", "All providers"),
    ("region_name_current", "current_region", "Total"),
    ("country_of_domicile_grouped", "domicile_group", "UK"),
    ("nation_of_domicile", "domicile_nation", "Total"),
    ("sex", "sex", "Total"),
    ("subject_name", "subject", "Total"),
    ("ethnicity_major", "ethnicity_major", "Total"),
    ("ethnicity_minor", "ethnicity_minor", "Total"),
    ("inst_type", "provider_type", "Total"),
    ("study_mode", "study_mode", "Total"),
    ("age_band", "age_band", "Total"),
    ("POLAR4", "polar4_quintile", "Total"),
    ("prior_attainment", "prior_attainment_quintile", "Total"),
    ("FSM", "free_school_meals", "Total"),
    ("IDACI", "idaci_quintile", "Total"),
    ("region_name_origin", "home_region", "Total"),
    ("residence", "term_time_residence", "Total"),
]
breakdown = pd.Series("", index=leo.index)
for col, field, base in DIMS:
    breakdown = breakdown + np.where(leo[col] != base, field + ";", "")
breakdown = breakdown.str.rstrip(";")
print("national headline rows (no breakdown):", (breakdown == "").sum())
breakdown.replace("", "(headline)").value_counts().head(8).to_frame("rows")

# %% [markdown]
# ### 2.2 Clean and reshape
# * `c` / `z` -> null, with a `suppressed` flag so a hidden value is never read as zero
# * text -> numbers; `202324` -> `2023-24`; `3 YAG` -> `3`
# * `Total` / `All providers` -> `All`
# * subject names matched to CAH codes; qualification levels given short ids
# * related fields grouped into sub-documents (`profile`, `cohort`, `outcomes`, `earnings`)

# %%
cah = read_raw("dfe_leo_cah3_subject_data_2023-24.csv")

QUAL = {
    "First-degree":       {"_id": "L6",  "name": "First degree", "rqf_level": 6, "group": "Undergraduate",
                           "description": "Bachelor's degree (BA, BSc, BEng and similar)."},
    "Level 7":            {"_id": "L7",  "name": "Level 7 (all)", "rqf_level": 7, "group": "Postgraduate",
                           "description": "All master's-level awards, taught and research together."},
    "Level 7 (taught)":   {"_id": "L7T", "name": "Level 7 (taught)", "rqf_level": 7, "group": "Postgraduate",
                           "description": "Taught master's awards such as MSc, MA, MBA and PGCE."},
    "Level 7 (research)": {"_id": "L7R", "name": "Level 7 (research)", "rqf_level": 7, "group": "Postgraduate",
                           "description": "Research master's awards such as MRes and MPhil."},
    "Level 8":            {"_id": "L8",  "name": "Level 8", "rqf_level": 8, "group": "Postgraduate",
                           "description": "Doctoral awards (PhD, DPhil and professional doctorates)."},
}
QUAL_ID = {k: v["_id"] for k, v in QUAL.items()}
QUAL_NAME = {k: v["name"] for k, v in QUAL.items()}
PROVIDER_TYPE = {"HEI": "Higher education institution", "FEC": "Further education college", "AP": "Alternative provider"}

# subject look-up built from the detailed subject file (the main file has names only)
cah2 = cah[["CAH2_code", "CAH2_subject"]].drop_duplicates().set_index("CAH2_subject")["CAH2_code"].to_dict()
cah2.update({"PGCE": "PGCE", "MBA": "MBA", "Total": "ALL"})


def common_columns(df):
    return {
        "tax_year": df.time_period.str[:4] + "-" + df.time_period.str[4:],
        "tax_year_start": df.time_period.str[:4].astype(int),
        "graduation_year": df.academic_year.str[:5] + df.academic_year.str[-2:],
        "years_after_graduation": df.YAG.str.split().str[0].astype(int),
        "qualification_id": df.qualification_level.map(QUAL_ID),
        "qualification_level": df.qualification_level.map(QUAL_NAME),
    }


def measure_columns(df, with_extra=True):
    cols = {
        "cohort.graduates": to_num(df.grads).astype("Int64"),
        "cohort.graduates_uk": to_num(df.grads_uk).astype("Int64"),
        "cohort.matched": to_num(df.matched).round().astype("Int64"),
    }
    if with_extra:
        cols["cohort.unmatched_pct"] = to_num(df.unmatched_percent)
        cols["cohort.overseas_pct"] = to_num(df.overseas_percent)
    cols.update({
        "outcomes.sustained_employment_pct": to_num(df.sust_emp_with_or_without_fs),
        "outcomes.sustained_employment_only_pct": to_num(df.sust_emp_only),
        "outcomes.further_study_pct": to_num(df.fs_with_or_without_sust_emp),
        "outcomes.employment_or_further_study_pct": to_num(df.sust_emp_fs_or_both),
        "outcomes.no_sustained_destination_pct": to_num(df.no_sust_dest),
    })
    if with_extra:
        cols["outcomes.activity_not_captured_pct"] = to_num(df.activity_not_captured)
    cols.update({
        "earnings.graduates_included": to_num(df.earnings_include).round().astype("Int64"),
        "earnings.lower_quartile": to_num(df.earnings_LQ).round().astype("Int64"),
        "earnings.median": to_num(df.earnings_median).round().astype("Int64"),
        "earnings.upper_quartile": to_num(df.earnings_UQ).round().astype("Int64"),
        "suppressed.outcomes": df.sust_emp_only.eq("c"),
        "suppressed.earnings": df.earnings_median.eq("c"),
    })
    return cols


cols = common_columns(leo)
cols["subject_id"] = leo.subject_name.map(cah2)
cols["subject_name"] = leo.subject_name.replace({"Total": "All subjects"})
cols["breakdown"] = breakdown
for col, field, base in DIMS:
    if field == "subject":
        continue
    v = leo[col].str.strip().replace({"Not Known": "Not known", "Total": "All", "All providers": "All"})
    if field == "provider_type":
        v = v.replace(PROVIDER_TYPE)
    cols[f"profile.{field}"] = v
cols.update(measure_columns(leo))
graduate_outcomes = pd.DataFrame(cols)
assert graduate_outcomes.subject_id.notna().all() and len(graduate_outcomes) == len(leo)
save_frame("graduate_outcomes", graduate_outcomes, list_cols=["breakdown"])
graduate_outcomes[graduate_outcomes.breakdown == "subject"].head(3).T

# %%
# One cleaned document, exactly as MongoDB will store it
print(json.dumps(json.loads(open(OUT / "graduate_outcomes.jsonl", encoding="utf-8").readline()), indent=1)[:1500])

# %% [markdown]
# ### 2.3 Reference collections and detailed subjects

# %%
subjects = []
for name, code in sorted(cah2.items(), key=lambda kv: kv[1]):
    kids = cah[cah.CAH2_code == code][["CAH3_code", "CAH3_subject"]].drop_duplicates().sort_values("CAH3_code")
    subjects.append({"_id": code, "name": "All subjects" if code == "ALL" else name,
                     "classification": "CAH level 2" if code.startswith("CAH") else "DfE grouping",
                     "detailed_subjects": [{"code": r.CAH3_code, "name": r.CAH3_subject} for r in kids.itertuples()]})
save_docs("subjects", subjects)
save_docs("qualification_levels", list(QUAL.values()))

cols = common_columns(cah)
cols["sex"] = cah.sex.replace({"Total": "All"})
cols["subject_id"] = cah.CAH2_code
cols["subject_name"] = cah.CAH2_subject
cols["detailed_subject.code"] = cah.CAH3_code
cols["detailed_subject.name"] = cah.CAH3_subject
cols.update(measure_columns(cah, with_extra=False))
subject_outcomes = pd.DataFrame(cols)
save_frame("subject_outcomes", subject_outcomes)
subject_outcomes.head(3)

# %% [markdown]
# ## 3. Source 1 - Department for Education: Graduate labour market statistics

# %%
emp = read_raw("dfe_glms_employment_rates_by_graduate_type_2024.csv")
sal = read_raw("dfe_glms_salaries_by_graduate_type_and_sex_2024.csv")
brk = read_raw("dfe_glms_graduate_breakdowns_employment_rates_2024.csv")
print("employment:", emp.shape, " salaries:", sal.shape, " breakdowns:", brk.shape)
print("suppressed cells:", int((emp.filter(like="suppression") != "0").sum().sum()))
POPULATION = {"16-64": "Working age (16-64)", "21-30": "Young (21-30)"}

salary = {}
for r in sal.to_dict("records"):
    key = (r["time_period"], r["age_band"], r["graduate_type"])
    salary.setdefault(key, {})["all" if r["sex"] == "Total" else r["sex"].lower()] = {
        "nominal": int(r["median"]), "real": int(r["median_real"])}

trend_docs = [{
    "_id": f'{r["time_period"]}_{r["age_band"]}_{slug(r["graduate_type"])}',
    "year": int(r["time_period"]), "country": r["country_name"], "age_band": r["age_band"],
    "population": POPULATION[r["age_band"]], "graduate_type": r["graduate_type"],
    "rates": {"employment": float(r["employment_rate"]), "high_skilled_employment": float(r["hs_employment_rate"]),
              "unemployment": float(r["unemployment_rate"]), "inactivity": float(r["inactivity_rate"])},
    "median_salary": salary[(r["time_period"], r["age_band"], r["graduate_type"])],
} for r in emp.to_dict("records")]
save_docs("labour_market_trends", trend_docs)

brk_docs = [{
    "_id": f'{r["time_period"]}_{slug(r["graduate_characteristic"])}_{slug(r["graduate_breakdown"])}',
    "year": int(r["time_period"]), "country": r["country_name"],
    "characteristic": r["graduate_characteristic"].title().replace("Degree Class", "Degree class"),
    "group": r["graduate_breakdown"],
    "rates": {"employment": float(r["employment_rate"]), "high_skilled_employment": float(r["hs_employment_rate"]),
              "unemployment": float(r["unemployment_rate"]), "inactivity": float(r["inactivity_rate"])},
} for r in brk.to_dict("records")]
save_docs("graduate_employment_breakdowns", brk_docs)
pd.DataFrame(trend_docs).tail(3)

# %% [markdown]
# ## 4. Source 2 - Kaggle: Coursera certifications

# %%
cs = pd.read_csv(RAW / "coursera_course_dataset.csv").rename(columns={"Unnamed: 0": "source_row"}).sort_values("source_row")
print("shape:", cs.shape, "| missing values:", int(cs.isna().sum().sum()))
print("enrolment is text:", cs.course_students_enrolled.head(4).tolist())
cs.describe(include="all").T[["count", "unique", "top", "mean", "min", "max"]]

# %%
def enrolled(text):            # '5.3k' -> 5300, '1.3m' -> 1300000
    text = text.strip().lower()
    return int(round(float(text.rstrip("km")) * {"k": 1_000, "m": 1_000_000}.get(text[-1], 1)))


cs["title"] = cs.course_title.str.replace(r"\s+", " ", regex=True).str.strip()
cs["org"] = cs.course_organization.str.replace(r"\s+", " ", regex=True).str.strip()
cs["students"] = cs.course_students_enrolled.map(enrolled)
cs["ctype"] = cs.course_Certificate_type.str.title()
before = len(cs)
cs = cs.drop_duplicates(subset=["title", "org", "ctype"])
print("duplicate listings removed:", before - len(cs))

cert_docs = [{"_id": f"CERT{int(r.source_row):04d}", "title": r.title, "provider": {"id": slug(r.org), "name": r.org},
              "certificate_type": r.ctype, "difficulty": r.course_difficulty, "rating": float(r.course_rating),
              "students_enrolled": int(r.students), "platform": "Coursera"} for r in cs.itertuples()]
save_docs("certifications", cert_docs)

prov_docs = [{"_id": slug(org), "name": org, "platform": "Coursera", "certification_count": int(len(g)),
              "average_rating": round(float(g.course_rating.mean()), 2),
              "total_students_enrolled": int(g.students.sum()),
              "certificate_types": sorted(g.ctype.unique().tolist())} for org, g in cs.groupby("org")]
assert len({p["_id"] for p in prov_docs}) == len(prov_docs)
save_docs("providers", prov_docs)
pd.DataFrame(cert_docs).head(3)

# %% [markdown]
# ## 5. Source 5 - World Bank: country list (used as a shared reference collection)
# Eurostat uses two-letter country codes and the OECD and World Bank use three-letter codes.
# The World Bank country list carries both, so it becomes the `countries` reference collection
# and every international collection stores the same three-letter `country_id`.

# %%
wb_countries = json.load(open(RAW / "worldbank_countries.json", encoding="utf-8"))[1]
countries = [{"_id": c["id"], "iso2": c["iso2Code"], "name": c["name"].strip(),
              "region": c["region"]["value"].strip(), "income_group": c["incomeLevel"]["value"].strip(),
              "is_aggregate": c["region"]["value"] == "Aggregates"} for c in wb_countries]
# groupings published by Eurostat and the OECD that the World Bank list does not have
countries += [
    {"_id": "EU27_2020", "iso2": "EU27_2020", "name": "European Union (27 countries, from 2020)", "region": "Aggregates", "income_group": "Aggregates", "is_aggregate": True},
    {"_id": "EA21", "iso2": "EA21", "name": "Euro area (21 countries)", "region": "Aggregates", "income_group": "Aggregates", "is_aggregate": True},
    {"_id": "OECD", "iso2": "OECD", "name": "OECD average", "region": "Aggregates", "income_group": "Aggregates", "is_aggregate": True},
    {"_id": "EU25", "iso2": "EU25", "name": "European Union (25 countries, OECD definition)", "region": "Aggregates", "income_group": "Aggregates", "is_aggregate": True},
    {"_id": "G20", "iso2": "G20", "name": "G20", "region": "Aggregates", "income_group": "Aggregates", "is_aggregate": True},
]
save_docs("countries", countries)
ISO2_TO_ISO3 = {c["iso2"]: c["_id"] for c in countries}
ISO2_TO_ISO3.update({"EL": "GRC", "UK": "GBR"})      # Eurostat's own codes for Greece and the United Kingdom
COUNTRY_NAME = {c["_id"]: c["name"] for c in countries}
AGGREGATE = {c["_id"] for c in countries if c["is_aggregate"]}
pd.DataFrame(countries).query("_id in ['GBR', 'DEU', 'USA', 'EU27_2020']")

# %% [markdown]
# ## 6. Source 3 - Eurostat: employment rates of recent graduates

# %%
es = read_raw("eurostat_recent_graduate_employment_edat_lfse_24.csv")
print("shape:", es.shape, "| years:", es.TIME_PERIOD.min(), "-", es.TIME_PERIOD.max(), "| countries/areas:", es.geo.nunique())
print("missing values:", (es.OBS_VALUE == "").sum(), "| flagged values:", (es.OBS_FLAG != "").sum())
es.head(3)

# %%
ISCED = {"TOTAL": "All levels", "ED0-2": "Below upper secondary (levels 0-2)",
         "ED0-4": "Up to post-secondary non-tertiary (levels 0-4)",
         "ED3_4": "Upper secondary and post-secondary non-tertiary (levels 3-4)",
         "ED34_44": "Upper secondary and post-secondary non-tertiary, general",
         "ED35_45": "Upper secondary and post-secondary non-tertiary, vocational",
         "ED3-8": "Upper secondary to tertiary (levels 3-8)", "ED5-8": "Tertiary education (levels 5-8)"}
DURATION = {"TOTAL": "All", "Y1-3": "1 to 3 years", "Y_LE3": "3 years or less", "Y_GT3": "More than 3 years",
            "Y_LE5": "5 years or less", "Y_GT5": "More than 5 years"}
FLAG = {"b": "break in series", "u": "low reliability", "d": "definition differs"}

es = es[(es.OBS_VALUE != "") & (es.isced11 != "NRP")].copy()        # drop empty cells and 'no response'
assert es.geo.map(ISO2_TO_ISO3).notna().all(), "unmapped Eurostat country code"
cid = es.geo.map(ISO2_TO_ISO3)
eu_graduate_employment = pd.DataFrame({
    "country_id": cid,
    "country_name": cid.map(COUNTRY_NAME),
    "is_aggregate": cid.isin(AGGREGATE),
    "year": es.TIME_PERIOD.astype(int),
    "education_level.code": es.isced11,
    "education_level.name": es.isced11.map(ISCED),
    "years_since_graduation": es.duration.map(DURATION),
    "age_group": es.age.str[1:],
    "sex": es.sex.map({"T": "All", "M": "Male", "F": "Female"}),
    "employment_rate": es.OBS_VALUE.astype(float),
    "flags": es.OBS_FLAG.map(lambda f: ";".join(FLAG[ch] for ch in f)),
})
assert eu_graduate_employment.notna().all().all()
save_frame("eu_graduate_employment", eu_graduate_employment, list_cols=["flags"])
eu_graduate_employment.head(3)

# %% [markdown]
# ## 7. Source 4 - OECD: employment rates by educational attainment

# %%
oe = read_raw("oecd_employment_by_educational_attainment.csv")
oe.columns = [c.split(":")[0] for c in oe.columns]
print("shape:", oe.shape, "| years:", oe.TIME_PERIOD.min(), "-", oe.TIME_PERIOD.max(), "| countries/areas:", oe.REF_AREA.nunique())
print("empty observations:", (oe.OBS_VALUE == "").sum())
oe[["REF_AREA", "SEX", "AGE", "ATTAINMENT_LEV", "TIME_PERIOD", "OBS_VALUE", "OBS_STATUS"]].head(3)

# %%
ATTAINMENT = {
    "_T": "All levels", "ISCED11A_0": "Less than primary", "ISCED11A_1": "Primary", "ISCED11A_2": "Lower secondary",
    "ISCED11A_0T2": "Below upper secondary", "ISCED11A_3": "Upper secondary", "ISCED11A_34": "Upper secondary, general",
    "ISCED11A_35": "Upper secondary, vocational", "ISCED11A_4": "Post-secondary non-tertiary",
    "ISCED11A_44": "Post-secondary non-tertiary, general", "ISCED11A_45": "Post-secondary non-tertiary, vocational",
    "ISCED11A_3_4": "Upper secondary or post-secondary non-tertiary",
    "ISCED11A_34_44": "General upper secondary or post-secondary non-tertiary",
    "ISCED11A_35_45": "Vocational upper secondary or post-secondary non-tertiary",
    "ISCED11A_5": "Short-cycle tertiary", "ISCED11A_54": "Short-cycle tertiary, general",
    "ISCED11A_55": "Short-cycle tertiary, vocational", "ISCED11A_6": "Bachelor's or equivalent",
    "ISCED11A_7": "Master's or equivalent", "ISCED11A_8": "Doctoral or equivalent",
    "ISCED11A_7_8": "Master's, doctoral or equivalent", "ISCED11A_6T8": "Bachelor's, master's, doctoral or equivalent",
    "ISCED11A_5T8": "Tertiary education",
}
TERTIARY = {"ISCED11A_5", "ISCED11A_54", "ISCED11A_55", "ISCED11A_6", "ISCED11A_7", "ISCED11A_8",
            "ISCED11A_7_8", "ISCED11A_6T8", "ISCED11A_5T8"}
STATUS = {"A": "normal", "B": "break in series", "K": "data included in another category", "U": "low reliability"}

oe = oe[(oe.OBS_VALUE != "") & oe.ATTAINMENT_LEV.isin(ATTAINMENT.keys())].copy()   # keep published values with a clear level
oecd_employment = pd.DataFrame({
    "country_id": oe.REF_AREA,
    "country_name": oe.REF_AREA.map(COUNTRY_NAME),
    "is_aggregate": oe.REF_AREA.isin(AGGREGATE),
    "year": oe.TIME_PERIOD.astype(int),
    "age_group": oe.AGE.map({"Y25T64": "25-64", "Y25T34": "25-34"}),
    "sex": oe.SEX.map({"_T": "All", "M": "Male", "F": "Female"}),
    "attainment.code": oe.ATTAINMENT_LEV.str.replace("ISCED11A_", "ISCED_").replace({"_T": "ALL"}),
    "attainment.name": oe.ATTAINMENT_LEV.map(ATTAINMENT),
    "attainment.is_tertiary": oe.ATTAINMENT_LEV.isin(TERTIARY),
    "employment_rate": oe.OBS_VALUE.astype(float).round(2),
    "status": oe.OBS_STATUS.map(STATUS).fillna("normal"),
})
assert oecd_employment.notna().all().all(), oecd_employment.isna().sum()
save_frame("oecd_employment_by_attainment", oecd_employment)
oecd_employment.head(3)

# %% [markdown]
# ## 8. Source 5 - World Bank: unemployment by level of education
# The World Bank files are *wide* (one column per year). They are reshaped to *long* and the three
# indicators are merged into one document per country and year.

# %%
frames = []
for level in ["advanced", "intermediate", "basic"]:
    w = pd.read_csv(RAW / f"worldbank_unemployment_{level}_education.csv", skiprows=4, dtype=str)
    years = [c for c in w.columns if c.isdigit() and int(c) >= 2000]
    long = w.melt(id_vars=["Country Code"], value_vars=years, var_name="year", value_name=level)
    long[level] = pd.to_numeric(long[level], errors="coerce").round(2)
    frames.append(long.set_index(["Country Code", "year"]))
    print(f"{level:<13} wide shape {w.shape} -> {long[level].notna().sum():,} published values")
wb = pd.concat(frames, axis=1).dropna(how="all").reset_index()
world_unemployment = pd.DataFrame({
    "country_id": wb["Country Code"],
    "country_name": wb["Country Code"].map(COUNTRY_NAME),
    "is_aggregate": wb["Country Code"].isin(AGGREGATE),
    "year": wb.year.astype(int),
    "unemployment.advanced_education": wb.advanced,
    "unemployment.intermediate_education": wb.intermediate,
    "unemployment.basic_education": wb.basic,
})
world_unemployment = world_unemployment[world_unemployment.country_name.notna()].sort_values(["country_id", "year"])
save_frame("world_unemployment_by_education", world_unemployment)
world_unemployment[world_unemployment.country_id == "GBR"].tail(3)

# %% [markdown]
# ## 9. Merge the five sources into one dataset
# The five sources are joined on the two keys they share: **country** and **year**.
# The result has one row per country and year (2010 onwards) with columns from every source:
#
# | Source | Columns added | How it joins |
# |---|---|---|
# | OECD | employment rate of tertiary graduates and of adults below upper secondary (ages 25-64) | country + year |
# | Eurostat | employment rate of recent tertiary and upper-secondary leavers (ages 20-34, 1-3 years on) | country + year |
# | World Bank | unemployment rate with advanced and with basic education; region and income group | country + year |
# | Department for Education | graduate and non-graduate employment rate (England, ages 16-64) | United Kingdom + year |
# | Kaggle (Coursera) | number of certifications, average rating and learners of providers based in the country | country |
#
# Coursera providers have no country column, so each provider's home country was added by hand
# (providers not listed below are based in the United States).

# %%
PROVIDER_COUNTRY = {
    "GBR": ["Birkbeck, University of London", "Bloomsbury Learning Exchange", "Goldsmiths, University of London",
            "Imperial College London", "London Business School", "Royal Holloway, University of London",
            "SOAS University of London", "The University of Edinburgh", "UCL Institute of Education",
            "UCL School of Management", "University of London", "PwC"],
    "FRA": ["EDHEC Business School", "ESCP Business School", "ESSEC Business School", "HEC Paris", "INSEAD", "Sciences Po",
            "École Polytechnique", "École des Ponts ParisTech", "Ticket for Change"],
    "ESP": ["ESADE Business and Law School", "IE Business School", "IE School of Architecture & Design", "IESE Business School",
            "Universitat Autònoma de Barcelona", "Universitat de Barcelona"],
    "NLD": ["Eindhoven University of Technology", "Erasmus University Rotterdam", "Universiteit Leiden",
            "University of Amsterdam", "Kalshoven-Gieskes Forum"],
    "DNK": ["Copenhagen Business School", "Technical University of Denmark (DTU)", "University of Copenhagen"],
    "DEU": ["Ludwig-Maximilians-Universität München (LMU)"], "SWE": ["Lund University"], "ITA": ["Università Bocconi"],
    "CHE": ["University of Geneva", "University of Lausanne", "École Polytechnique Fédérale de Lausanne"],
    "ISR": ["Hebrew University of Jerusalem", "Tel Aviv University"], "CZE": ["JetBrains"],
    "RUS": ["American Institute of Business and Economics", "E-Learning Development Fund", "Mail.Ru Group",
            "Moscow Institute of Physics and Technology", "National Research University Higher School of Economics",
            "Novosibirsk State University", "Peter the Great St. Petersburg Polytechnic University",
            "Saint Petersburg State University", "ScrumTrek"],
    "CHN": ["Peking University", "Shanghai Jiao Tong University", "Tsinghua University"],
    "HKG": ["The Hong Kong University of Science and Technology", "The University of Hong Kong"],
    "SGP": ["Nanyang Technological University, Singapore"], "JPN": ["The University of Tokyo"], "KOR": ["Yonsei University"],
    "IND": ["Indian School of Business"],
    "AUS": ["Macquarie University", "The University of Melbourne", "The University of Sydney",
            "UNSW Sydney (The University of New South Wales)", "Atlassian"],
    "CAN": ["Luther College at the University of Regina", "McMaster University", "University of Alberta", "University of Toronto"],
    "MEX": ["Tecnológico de Monterrey", "Universidad Nacional Autónoma de México"],
    "CHL": ["Pontificia Universidad Católica de Chile", "Universidad de Chile"], "ARG": ["Universidad Austral"],
    "COL": ["Universidad de los Andes"], "ZAF": ["University of Cape Town"],
    "BRA": ["Fundação Instituto de Administração", "Universidade Estadual de Campinas", "Universidade de São Paulo"],
}
provider_to_country = {name: iso for iso, names in PROVIDER_COUNTRY.items() for name in names}
unknown = set(provider_to_country) - set(cs.org)
assert not unknown, unknown
cs["country_id"] = cs.org.map(provider_to_country).fillna("USA")
kaggle_part = cs.groupby("country_id").agg(**{"kaggle.certifications": ("title", "size"),
                                              "kaggle.average_rating": ("course_rating", "mean"),
                                              "kaggle.learners": ("students", "sum")}).round({"kaggle.average_rating": 2})
print("Coursera providers mapped to", kaggle_part.shape[0], "countries")

KEYS = ["country_id", "year"]
o = oecd_employment[(oecd_employment.age_group == "25-64") & (oecd_employment.sex == "All") & ~oecd_employment.is_aggregate]
oecd_part = (o[o["attainment.code"].isin(["ISCED_5T8", "ISCED_0T2"])]
             .pivot_table(index=KEYS, columns="attainment.code", values="employment_rate")
             .rename(columns={"ISCED_5T8": "oecd.tertiary_employment", "ISCED_0T2": "oecd.below_upper_secondary_employment"}))

e = eu_graduate_employment
e = e[(e.age_group == "20-34") & (e.sex == "All") & (e.years_since_graduation == "1 to 3 years") & ~e.is_aggregate & (e.year >= 2010)]
eurostat_part = (e[e["education_level.code"].isin(["ED5-8", "ED3_4"])]
                 .pivot_table(index=KEYS, columns="education_level.code", values="employment_rate")
                 .rename(columns={"ED5-8": "eurostat.recent_tertiary_employment", "ED3_4": "eurostat.recent_upper_secondary_employment"}))

w = world_unemployment[~world_unemployment.is_aggregate & (world_unemployment.year >= 2010)]
world_bank_part = w.set_index(KEYS)[["unemployment.advanced_education", "unemployment.basic_education"]].rename(
    columns={"unemployment.advanced_education": "world_bank.unemployment_advanced_education",
             "unemployment.basic_education": "world_bank.unemployment_basic_education"})

d = emp[emp.age_band == "16-64"].assign(country_id="GBR", year=lambda x: x.time_period.astype(int),
                                        rate=lambda x: x.employment_rate.astype(float))
dfe_part = (d.pivot_table(index=KEYS, columns="graduate_type", values="rate")[["Graduate", "Non-graduate"]]
            .rename(columns={"Graduate": "dfe.graduate_employment", "Non-graduate": "dfe.non_graduate_employment"}))

merged = (oecd_part.join(eurostat_part, how="outer").join(world_bank_part, how="outer")
          .join(dfe_part, how="left").reset_index().merge(kaggle_part.reset_index(), on="country_id", how="left"))
country_info = pd.DataFrame(countries).set_index("_id")
merged.insert(1, "country_name", merged.country_id.map(country_info.name).fillna(merged.country_id))
merged.insert(2, "region", merged.country_id.map(country_info.region).fillna("Not classified"))
merged.insert(3, "income_group", merged.country_id.map(country_info.income_group).fillna("Not classified"))
for c in ["kaggle.certifications", "kaggle.learners"]:
    merged[c] = merged[c].astype("Int64")

# which sources contributed to each row?
MARKER = {"OECD": "oecd.tertiary_employment", "Eurostat": "eurostat.recent_tertiary_employment",
          "World Bank": "world_bank.unemployment_advanced_education", "DfE": "dfe.graduate_employment",
          "Kaggle": "kaggle.certifications"}
sources = pd.Series("", index=merged.index)
for label, col in MARKER.items():
    sources = sources + np.where(merged[col].notna(), label + ";", "")
merged["sources"] = sources.str.rstrip(";")
merged["source_count"] = merged[list(MARKER.values())].notna().sum(axis=1).astype(int)
merged = merged[merged.source_count > 0].sort_values(KEYS).reset_index(drop=True)     # keep rows with a headline value
assert not merged.duplicated(KEYS).any()
save_frame("merged_country_year", merged, list_cols=["sources"])
print("rows:", len(merged), "| countries:", merged.country_id.nunique(), "| years:", merged.year.min(), "-", merged.year.max())
merged.source_count.value_counts().sort_index().rename_axis("sources in row").to_frame("rows").T

# %%
# The United Kingdom is the one country covered by all five sources
merged[(merged.country_id == "GBR") & (merged.year >= 2017)].drop(columns=["country_name", "region", "income_group"]).T

# %% [markdown]
# ## 10. Summary and checks

# %%
summary = pd.DataFrame(SUMMARY)
summary["jsonl_MB"] = [round((OUT / f"{c}.jsonl").stat().st_size / 1e6, 2) for c in summary.collection]
print("collections:", len(summary), "| total documents:", f"{summary.documents.sum():,}")
print("run time:", round(time.time() - START), "seconds")
summary

# %%
# Row counts carried through from raw to clean
checks = pd.DataFrame([
    {"check": "LEO rows kept", "raw": len(leo), "clean": len(graduate_outcomes)},
    {"check": "Detailed subject rows kept", "raw": len(cah), "clean": len(subject_outcomes)},
    {"check": "Certifications kept", "raw": before, "clean": len(cert_docs)},
    {"check": "Eurostat rows with a value", "raw": len(es), "clean": len(eu_graduate_employment)},
    {"check": "OECD rows with a value", "raw": len(oe), "clean": len(oecd_employment)},
])
checks["match"] = checks.raw == checks.clean
checks
