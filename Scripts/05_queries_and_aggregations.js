// COM7063 CW1 - step 5: queries and aggregation pipelines.
// Run with:  mongosh 05_queries_and_aggregations.js > Outputs/query_results.txt
//
// Part A answers "What are the best rated certifications?"
// Part B answers "Are qualifications enabling graduates to find work?" (United Kingdom)
// Part C asks whether the same pattern holds in other countries (OECD, Eurostat, World Bank)
//
// Pipelines with four or more stages: A2 (5), A3 (7), B2 (4), B3 (5), B6 (6), B10 (6),
// B11 (7), C1 (9), C2 (5), C3 (6), C4 (7), D2 (5), D3 (4).
// Part D uses merged_country_year, the collection that merges all five sources on country and year.

const database = db.getSiblingDB("graduate_insights");
function show(title, cursor) {
  print("\n=== " + title + " ===");
  cursor.forEach(d => print(JSON.stringify(d)));
}

// ------------------------------------------------------------------ PART A
// Q1  find + projection + sort: highest rated Professional Certificates
show("Q1 Top professional certificates by rating",
  database.certifications.find(
    { certificate_type: "Professional Certificate" },
    { _id: 0, title: 1, "provider.name": 1, rating: 1, students_enrolled: 1 })
  .sort({ rating: -1, students_enrolled: -1 }).limit(5));

// Q2  text search: certifications about data science, at least 4.7 stars
show("Q2 Text search 'data science' with rating >= 4.7",
  database.certifications.find(
    { $text: { $search: "\"data science\"" }, rating: { $gte: 4.7 } },
    { _id: 0, title: 1, "provider.name": 1, rating: 1, students_enrolled: 1 })
  .sort({ students_enrolled: -1 }).limit(5));

// Q3  comparison and logical operators: popular but demanding certifications
show("Q3 Intermediate/advanced certifications with 100k+ learners",
  database.certifications.find(
    { difficulty: { $in: ["Intermediate", "Advanced"] }, students_enrolled: { $gte: 100000 },
      rating: { $gte: 4.7 } },
    { _id: 0, title: 1, difficulty: 1, rating: 1, students_enrolled: 1 })
  .sort({ rating: -1, students_enrolled: -1 }).limit(5));

// A1  $group: rating and reach by certificate type
show("A1 Rating and enrolment by certificate type",
  database.certifications.aggregate([
    { $group: { _id: "$certificate_type", certifications: { $sum: 1 },
                average_rating: { $avg: "$rating" },
                median_enrolment: { $median: { input: "$students_enrolled", method: "approximate" } },
                total_enrolment: { $sum: "$students_enrolled" } } },
    { $project: { certifications: 1, average_rating: { $round: ["$average_rating", 3] },
                  median_enrolment: 1, total_enrolment: 1 } },
    { $sort: { average_rating: -1 } }
  ]));

// A2  $setWindowFields: weighted rating, so that a 4.9 from 2,000 learners
//     does not outrank a 4.8 from 500,000 learners.
//     score = (v / (v + m)) * R + (m / (v + m)) * C
//     R = rating, v = learners, C = catalogue mean, m = catalogue median learners
show("A2 Top 10 certifications by weighted rating",
  database.certifications.aggregate([
    { $setWindowFields: { output: {
        C: { $avg: "$rating" },
        m: { $median: { input: "$students_enrolled", method: "approximate" } } } } },
    { $addFields: { weighted_rating: { $round: [{ $add: [
        { $multiply: [{ $divide: ["$students_enrolled", { $add: ["$students_enrolled", "$m"] }] }, "$rating"] },
        { $multiply: [{ $divide: ["$m", { $add: ["$students_enrolled", "$m"] }] }, "$C"] }] }, 3] } } },
    { $sort: { weighted_rating: -1, students_enrolled: -1 } },
    { $limit: 10 },
    { $project: { _id: 0, title: 1, provider: "$provider.name", certificate_type: 1,
                  rating: 1, students_enrolled: 1, weighted_rating: 1 } }
  ]));

// A3  $group + $lookup: best providers with at least 10 certifications
show("A3 Best rated providers (10+ certifications)",
  database.certifications.aggregate([
    { $group: { _id: "$provider.id", certifications: { $sum: 1 },
                average_rating: { $avg: "$rating" }, learners: { $sum: "$students_enrolled" } } },
    { $match: { certifications: { $gte: 10 } } },
    { $lookup: { from: "providers", localField: "_id", foreignField: "_id", as: "provider" } },
    { $unwind: "$provider" },
    { $project: { _id: 0, provider: "$provider.name", certifications: 1,
                  average_rating: { $round: ["$average_rating", 3] }, learners: 1 } },
    { $sort: { average_rating: -1, learners: -1 } },
    { $limit: 10 }
  ]));

// A4  $bucket: how ratings are distributed
show("A4 Rating distribution",
  database.certifications.aggregate([
    { $bucket: { groupBy: "$rating", boundaries: [0, 4.0, 4.3, 4.5, 4.7, 4.9, 5.01],
                 output: { certifications: { $sum: 1 } } } }
  ]));

// A5  two-key $group: difficulty against rating
show("A5 Rating by difficulty",
  database.certifications.aggregate([
    { $group: { _id: "$difficulty", certifications: { $sum: 1 },
                average_rating: { $avg: "$rating" },
                average_enrolment: { $avg: "$students_enrolled" } } },
    { $project: { certifications: 1, average_rating: { $round: ["$average_rating", 3] },
                  average_enrolment: { $round: ["$average_enrolment", 0] } } },
    { $sort: { average_rating: -1 } }
  ]));

// ------------------------------------------------------------------ PART B
// B1  2024 labour market position by graduate type
show("B1 Employment rates in 2024 by graduate type",
  database.labour_market_trends.aggregate([
    { $match: { year: 2024 } },
    { $project: { _id: 0, population: 1, graduate_type: 1, employment: "$rates.employment",
                  high_skilled: "$rates.high_skilled_employment",
                  unemployment: "$rates.unemployment",
                  median_salary: "$median_salary.all.nominal" } },
    { $sort: { population: 1, employment: -1 } }
  ]));

// B2  pivot with $cond: the graduate premium, year by year (working age)
show("B2 Graduate premium over non-graduates, working age, 2007-2024",
  database.labour_market_trends.aggregate([
    { $match: { age_band: "16-64", graduate_type: { $in: ["Graduate", "Non-graduate"] } } },
    { $group: { _id: "$year",
        grad_emp: { $max: { $cond: [{ $eq: ["$graduate_type", "Graduate"] }, "$rates.employment", null] } },
        non_emp: { $max: { $cond: [{ $eq: ["$graduate_type", "Non-graduate"] }, "$rates.employment", null] } },
        grad_hs: { $max: { $cond: [{ $eq: ["$graduate_type", "Graduate"] }, "$rates.high_skilled_employment", null] } },
        non_hs: { $max: { $cond: [{ $eq: ["$graduate_type", "Non-graduate"] }, "$rates.high_skilled_employment", null] } },
        grad_pay: { $max: { $cond: [{ $eq: ["$graduate_type", "Graduate"] }, "$median_salary.all.nominal", null] } },
        non_pay: { $max: { $cond: [{ $eq: ["$graduate_type", "Non-graduate"] }, "$median_salary.all.nominal", null] } } } },
    { $project: { _id: 0, year: "$_id", graduate_employment: "$grad_emp", non_graduate_employment: "$non_emp",
                  employment_gap_pp: { $round: [{ $subtract: ["$grad_emp", "$non_emp"] }, 1] },
                  high_skilled_gap_pp: { $round: [{ $subtract: ["$grad_hs", "$non_hs"] }, 1] },
                  salary_premium_gbp: { $subtract: ["$grad_pay", "$non_pay"] } } },
    { $sort: { year: 1 } }
  ]));

// B3  $lookup to the reference collection: headline outcomes by level
show("B3 Outcomes by qualification level and years after graduation, 2023-24",
  database.graduate_outcomes.aggregate([
    { $match: { tax_year_start: 2023, breakdown: [] } },
    { $lookup: { from: "qualification_levels", localField: "qualification_id",
                 foreignField: "_id", as: "q" } },
    { $unwind: "$q" },
    { $project: { _id: 0, qualification: "$q.name", rqf_level: "$q.rqf_level",
                  years_after_graduation: 1, graduates: "$cohort.graduates",
                  sustained_employment_pct: "$outcomes.sustained_employment_pct",
                  employment_or_study_pct: "$outcomes.employment_or_further_study_pct",
                  median_earnings: "$earnings.median" } },
    { $sort: { rqf_level: 1, years_after_graduation: 1 } }
  ]));

// B4  subject league table, first degree, five years after graduation
show("B4 Subjects ranked by median earnings (first degree, 5 years on, 2023-24)",
  database.graduate_outcomes.aggregate([
    { $match: { tax_year_start: 2023, qualification_id: "L6", years_after_graduation: 5,
                breakdown: ["subject"], "suppressed.earnings": false } },
    { $project: { _id: 0, subject: "$subject_name", graduates: "$cohort.graduates",
                  sustained_employment_pct: "$outcomes.sustained_employment_pct",
                  employment_or_study_pct: "$outcomes.employment_or_further_study_pct",
                  median_earnings: "$earnings.median" } },
    { $sort: { median_earnings: -1 } }
  ]));

// B5  trend across seven tax years
show("B5 First-degree trend by tax year (1 and 5 years after graduation)",
  database.graduate_outcomes.aggregate([
    { $match: { qualification_id: "L6", breakdown: [], years_after_graduation: { $in: [1, 5] } } },
    { $project: { _id: 0, tax_year: 1, years_after_graduation: 1,
                  sustained_employment_pct: "$outcomes.sustained_employment_pct",
                  employment_or_study_pct: "$outcomes.employment_or_further_study_pct",
                  median_earnings: "$earnings.median" } },
    { $sort: { years_after_graduation: 1, tax_year: 1 } }
  ]));

// B6  gender pay gap by subject
show("B6 Largest gender earnings gaps by subject (first degree, 5 years on, 2023-24)",
  database.graduate_outcomes.aggregate([
    { $match: { tax_year_start: 2023, qualification_id: "L6", years_after_graduation: 5,
                breakdown: ["sex", "subject"], "suppressed.earnings": false } },
    { $group: { _id: "$subject_name",
        female: { $max: { $cond: [{ $eq: ["$profile.sex", "Female"] }, "$earnings.median", null] } },
        male: { $max: { $cond: [{ $eq: ["$profile.sex", "Male"] }, "$earnings.median", null] } } } },
    { $match: { female: { $ne: null }, male: { $ne: null } } },
    { $project: { _id: 0, subject: "$_id", female: 1, male: 1,
                  gap_gbp: { $subtract: ["$male", "$female"] },
                  gap_pct: { $round: [{ $multiply: [{ $divide: [{ $subtract: ["$male", "$female"] }, "$male"] }, 100] }, 1] } } },
    { $sort: { gap_pct: -1 } },
    { $limit: 8 }
  ]));

// B7  where graduates live now
show("B7 Median earnings by current region (first degree, 5 years on, 2023-24)",
  database.graduate_outcomes.aggregate([
    { $match: { tax_year_start: 2023, qualification_id: "L6", years_after_graduation: 5,
                breakdown: ["current_region"], "suppressed.earnings": false } },
    { $project: { _id: 0, region: "$profile.current_region", graduates: "$cohort.graduates",
                  median_earnings: "$earnings.median" } },
    { $sort: { median_earnings: -1 } }
  ]));

// B8  $facet: best and worst paid detailed subjects in one pass
show("B8 Top and bottom detailed subjects (first degree, 5 years on, 2023-24, 500+ graduates)",
  database.subject_outcomes.aggregate([
    { $match: { tax_year_start: 2023, qualification_id: "L6", years_after_graduation: 5,
                sex: "All", "suppressed.earnings": false, "cohort.graduates": { $gte: 500 } } },
    { $project: { _id: 0, subject: "$detailed_subject.name", graduates: "$cohort.graduates",
                  employment_pct: "$outcomes.sustained_employment_pct", median: "$earnings.median" } },
    { $facet: {
        highest_paid: [{ $sort: { median: -1 } }, { $limit: 8 }],
        lowest_paid: [{ $sort: { median: 1 } }, { $limit: 8 }],
        summary: [{ $group: { _id: null, subjects: { $sum: 1 }, average_median: { $avg: "$median" } } }] } }
  ]));

// B9  degree class and other characteristics, 2024
show("B9 Employment by graduate characteristic, 2024",
  database.graduate_employment_breakdowns.find({},
    { _id: 0, characteristic: 1, group: 1, "rates.employment": 1, "rates.high_skilled_employment": 1 })
  .sort({ characteristic: 1, "rates.employment": -1 }));

// B10 earnings growth between year 1 and year 10 for each subject
show("B10 Earnings growth from 1 to 10 years after graduation (first degree, 2023-24)",
  database.graduate_outcomes.aggregate([
    { $match: { tax_year_start: 2023, qualification_id: "L6", breakdown: ["subject"],
                years_after_graduation: { $in: [1, 10] }, "suppressed.earnings": false } },
    { $group: { _id: "$subject_name",
        year1: { $max: { $cond: [{ $eq: ["$years_after_graduation", 1] }, "$earnings.median", null] } },
        year10: { $max: { $cond: [{ $eq: ["$years_after_graduation", 10] }, "$earnings.median", null] } } } },
    { $match: { year1: { $ne: null }, year10: { $ne: null } } },
    { $project: { _id: 0, subject: "$_id", year1: 1, year10: 1,
                  growth_pct: { $round: [{ $multiply: [{ $divide: [{ $subtract: ["$year10", "$year1"] }, "$year1"] }, 100] }, 0] } } },
    { $sort: { growth_pct: -1 } },
    { $limit: 8 }
  ]));

// B11 $setWindowFields + $merge: a "qualification scorecard" saved as its own
//     collection. Each subject gets a 0-100 score, half from employment and
//     half from earnings, so qualifications can be rated like certifications.
database.graduate_outcomes.aggregate([
  { $match: { tax_year_start: 2023, qualification_id: "L6", years_after_graduation: 5,
              breakdown: ["subject"], "suppressed.earnings": false } },
  { $setWindowFields: { output: {
      minE: { $min: "$earnings.median" }, maxE: { $max: "$earnings.median" },
      minW: { $min: "$outcomes.sustained_employment_pct" },
      maxW: { $max: "$outcomes.sustained_employment_pct" } } } },
  { $addFields: {
      earnings_score: { $multiply: [{ $divide: [{ $subtract: ["$earnings.median", "$minE"] }, { $subtract: ["$maxE", "$minE"] }] }, 100] },
      employment_score: { $multiply: [{ $divide: [{ $subtract: ["$outcomes.sustained_employment_pct", "$minW"] }, { $subtract: ["$maxW", "$minW"] }] }, 100] } } },
  { $addFields: { outcome_score: { $round: [{ $avg: ["$earnings_score", "$employment_score"] }, 1] } } },
  { $setWindowFields: { sortBy: { outcome_score: -1 }, output: { rank: { $rank: {} } } } },
  { $project: { _id: "$subject_id", subject: "$subject_name", rank: 1, outcome_score: 1,
                sustained_employment_pct: "$outcomes.sustained_employment_pct",
                median_earnings: "$earnings.median", graduates: "$cohort.graduates",
                tax_year: 1, basis: "First degree, 5 years after graduation" } },
  { $merge: { into: "subject_scorecard", whenMatched: "replace", whenNotMatched: "insert" } }
]);
show("B11 Qualification scorecard (top 10 of the merged collection)",
  database.subject_scorecard.find({}, { _id: 0, rank: 1, subject: 1, outcome_score: 1,
    sustained_employment_pct: 1, median_earnings: 1 }).sort({ rank: 1 }).limit(10));
show("B11 Qualification scorecard (bottom 5)",
  database.subject_scorecard.find({}, { _id: 0, rank: 1, subject: 1, outcome_score: 1,
    sustained_employment_pct: 1, median_earnings: 1 }).sort({ rank: -1 }).limit(5));

// ------------------------------------------------------------------ PART C
// C1  (9 stages) OECD: employment advantage of tertiary education, latest year per country
show("C1 Employment advantage of tertiary education by country (OECD, 25-64, latest year) - top 8",
  database.oecd_employment_by_attainment.aggregate([
    { $match: { age_group: "25-64", sex: "All", is_aggregate: false, year: { $gte: 2022 },
                "attainment.code": { $in: ["ISCED_5T8", "ISCED_0T2"] } } },
    { $sort: { year: -1 } },
    { $group: { _id: { country: "$country_id", level: "$attainment.code" },
                year: { $first: "$year" }, rate: { $first: "$employment_rate" } } },
    { $group: { _id: "$_id.country", year: { $max: "$year" },
        tertiary: { $max: { $cond: [{ $eq: ["$_id.level", "ISCED_5T8"] }, "$rate", null] } },
        below_upper_secondary: { $max: { $cond: [{ $eq: ["$_id.level", "ISCED_0T2"] }, "$rate", null] } } } },
    { $match: { tertiary: { $ne: null }, below_upper_secondary: { $ne: null } } },
    { $lookup: { from: "countries", localField: "_id", foreignField: "_id", as: "country" } },
    { $unwind: "$country" },
    { $project: { _id: 0, country: "$country.name", region: "$country.region", year: 1,
                  tertiary: 1, below_upper_secondary: 1,
                  advantage_pp: { $round: [{ $subtract: ["$tertiary", "$below_upper_secondary"] }, 1] } } },
    { $sort: { advantage_pp: -1 } }
  ]).toArray().slice(0, 8));

// C2  (5 stages) Eurostat: recent graduates in work one to three years after leaving education
show("C2 Recent graduates in work 1-3 years after leaving education, 2025 (Eurostat) - top 8",
  database.eu_graduate_employment.aggregate([
    { $match: { year: 2025, years_since_graduation: "1 to 3 years", age_group: "20-34", sex: "All",
                "education_level.code": { $in: ["ED5-8", "ED3_4"] } } },
    { $group: { _id: "$country_id", country: { $first: "$country_name" },
        tertiary: { $max: { $cond: [{ $eq: ["$education_level.code", "ED5-8"] }, "$employment_rate", null] } },
        upper_secondary: { $max: { $cond: [{ $eq: ["$education_level.code", "ED3_4"] }, "$employment_rate", null] } } } },
    { $match: { tertiary: { $ne: null }, upper_secondary: { $ne: null } } },
    { $addFields: { tertiary_premium_pp: { $round: [{ $subtract: ["$tertiary", "$upper_secondary"] }, 1] } } },
    { $sort: { tertiary: -1 } }
  ]).toArray().slice(0, 8));

// C3  (6 stages) World Bank: unemployment by level of education and national income group
show("C3 Unemployment by education level and income group, 2019-2024 (World Bank)",
  database.world_unemployment_by_education.aggregate([
    { $match: { year: { $gte: 2019, $lte: 2024 }, is_aggregate: false } },
    { $lookup: { from: "countries", localField: "country_id", foreignField: "_id", as: "country" } },
    { $unwind: "$country" },
    { $group: { _id: "$country.income_group", countries: { $addToSet: "$country_id" },
                advanced: { $avg: "$unemployment.advanced_education" },
                intermediate: { $avg: "$unemployment.intermediate_education" },
                basic: { $avg: "$unemployment.basic_education" } } },
    { $project: { _id: 0, income_group: "$_id", countries: { $size: "$countries" },
                  advanced: { $round: ["$advanced", 1] }, intermediate: { $round: ["$intermediate", 1] },
                  basic: { $round: ["$basic", 1] },
                  basic_minus_advanced_pp: { $round: [{ $subtract: ["$basic", "$advanced"] }, 1] } } },
    { $sort: { advanced: 1 } }
  ]));

// C4  (7 stages) $unionWith: UK graduate employment rate from three independent sources
show("C4 UK graduate employment rate from DfE, OECD and Eurostat ($unionWith)",
  database.labour_market_trends.aggregate([
    { $match: { age_band: "16-64", graduate_type: "Graduate" } },
    { $project: { _id: 0, year: 1, source: "DfE", rate: "$rates.employment" } },
    { $unionWith: { coll: "oecd_employment_by_attainment", pipeline: [
        { $match: { country_id: "GBR", age_group: "25-64", sex: "All", "attainment.code": "ISCED_5T8" } },
        { $project: { _id: 0, year: 1, source: "OECD", rate: "$employment_rate" } }] } },
    { $unionWith: { coll: "eu_graduate_employment", pipeline: [
        { $match: { country_id: "GBR", age_group: "20-34", sex: "All", "education_level.code": "ED5-8",
                    years_since_graduation: "1 to 3 years" } },
        { $project: { _id: 0, year: 1, source: "Eurostat", rate: "$employment_rate" } }] } },
    { $match: { year: { $gte: 2012 } } },
    { $group: { _id: "$year",
        dfe_england_16_64: { $max: { $cond: [{ $eq: ["$source", "DfE"] }, "$rate", null] } },
        oecd_uk_25_64: { $max: { $cond: [{ $eq: ["$source", "OECD"] }, "$rate", null] } },
        eurostat_uk_recent_graduates: { $max: { $cond: [{ $eq: ["$source", "Eurostat"] }, "$rate", null] } } } },
    { $sort: { _id: 1 } }
  ]));

// ------------------------------------------------------------------ PART D
// D0  the merged document for the United Kingdom in 2019 holds values from all five sources
print("\n=== D0 Merged document: United Kingdom, 2019 (five sources) ===");
printjson(database.merged_country_year.findOne({ country_id: "GBR", year: 2019 }, { _id: 0 }));

// D1  (3 stages) how many sources cover each country-year document
show("D1 Number of sources in each merged document",
  database.merged_country_year.aggregate([
    { $group: { _id: "$source_count", rows: { $sum: 1 }, countries: { $addToSet: "$country_id" } } },
    { $project: { _id: 0, sources_in_row: "$_id", rows: 1, countries: { $size: "$countries" } } },
    { $sort: { sources_in_row: 1 } }
  ]));

// D2  (5 stages) countries covered by at least four sources in 2019
show("D2 Countries with four or more sources in 2019, ranked by graduate employment advantage",
  database.merged_country_year.aggregate([
    { $match: { year: 2019, source_count: { $gte: 4 } } },
    { $addFields: { advantage_pp: { $round: [{ $subtract: ["$oecd.tertiary_employment",
                                                           "$oecd.below_upper_secondary_employment"] }, 1] } } },
    { $sort: { advantage_pp: -1 } },
    { $limit: 12 },
    { $project: { _id: 0, country: "$country_name", sources: "$source_count",
                  oecd_tertiary_employment: "$oecd.tertiary_employment",
                  eurostat_recent_graduates: "$eurostat.recent_tertiary_employment",
                  world_bank_unemployment_advanced: "$world_bank.unemployment_advanced_education",
                  kaggle_certifications: "$kaggle.certifications",
                  kaggle_average_rating: "$kaggle.average_rating", advantage_pp: 1 } }
  ]));

// D3  (4 stages) the sources side by side, by national income group
show("D3 Sources side by side by income group, 2019-2024",
  database.merged_country_year.aggregate([
    { $match: { year: { $gte: 2019, $lte: 2024 } } },
    { $group: { _id: "$income_group", countries: { $addToSet: "$country_id" },
                oecd_tertiary_employment: { $avg: "$oecd.tertiary_employment" },
                eurostat_recent_graduates: { $avg: "$eurostat.recent_tertiary_employment" },
                world_bank_unemployment_advanced: { $avg: "$world_bank.unemployment_advanced_education" } } },
    { $project: { _id: 0, income_group: "$_id", countries: { $size: "$countries" },
                  oecd_tertiary_employment: { $round: ["$oecd_tertiary_employment", 1] },
                  eurostat_recent_graduates: { $round: ["$eurostat_recent_graduates", 1] },
                  world_bank_unemployment_advanced: { $round: ["$world_bank_unemployment_advanced", 1] } } },
    { $sort: { world_bank_unemployment_advanced: 1 } }
  ]));

// Validation check: a document that breaks the rules must be rejected
print("\n=== V1 Schema validation test ===");
try {
  database.certifications.insertOne({ _id: "BAD1", title: "Broken", rating: 9.9 });
  print("ERROR: invalid document was accepted");
} catch (e) { print("Invalid document rejected as expected: " + e.message.split("\n")[0]); }
