// COM7063 CW1 - step 4: indexes, with a before/after timing test.
// Run with:  mongosh 04_create_indexes.js

const database = db.getSiblingDB("graduate_insights");

// A typical dashboard query: first-degree graduates, five years on, latest tax year
const testFilter = {
  tax_year_start: 2023, qualification_id: "L6",
  years_after_graduation: 5, breakdown: ["subject"]
};
function measure(label) {
  // best of three runs, so that "before" and "after" are both measured with a warm cache
  let s = null;
  for (let i = 0; i < 3; i++) {
    const r = database.graduate_outcomes.find(testFilter).explain("executionStats").executionStats;
    if (s === null || r.executionTimeMillis < s.executionTimeMillis) s = r;
  }
  const stage = JSON.stringify(s.executionStages).includes("IXSCAN") ? "IXSCAN" : "COLLSCAN";
  print(`${label}: plan=${stage}, documents examined=${s.totalDocsExamined}, ` +
        `returned=${s.nReturned}, time=${s.executionTimeMillis} ms`);
}
database.graduate_outcomes.dropIndexes();
measure("Before indexing");

// graduate_outcomes
database.graduate_outcomes.createIndex(
  { tax_year_start: 1, qualification_id: 1, years_after_graduation: 1, subject_id: 1 },
  { name: "ix_year_qualification_yag_subject" });
database.graduate_outcomes.createIndex({ breakdown: 1 }, { name: "ix_breakdown_multikey" });
database.graduate_outcomes.createIndex(
  { subject_id: 1, "earnings.median": -1 },
  { name: "ix_subject_earnings", partialFilterExpression: { "suppressed.earnings": false } });

measure("After indexing ");

// subject_outcomes
database.subject_outcomes.createIndex(
  { tax_year_start: 1, qualification_id: 1, years_after_graduation: 1, sex: 1, "earnings.median": -1 },
  { name: "ix_year_qualification_yag_sex_earnings" });
database.subject_outcomes.createIndex({ "detailed_subject.code": 1 }, { name: "ix_detailed_subject" });

// labour_market_trends
database.labour_market_trends.createIndex(
  { year: 1, age_band: 1, graduate_type: 1 }, { name: "ux_year_age_type", unique: true });

// certifications
database.certifications.createIndex(
  { title: "text", "provider.name": "text" },
  { name: "tx_title_provider", weights: { title: 5, "provider.name": 1 } });
database.certifications.createIndex({ rating: -1, students_enrolled: -1 }, { name: "ix_rating_enrolled" });
database.certifications.createIndex({ "provider.id": 1 }, { name: "ix_provider" });
database.certifications.createIndex({ certificate_type: 1, difficulty: 1 }, { name: "ix_type_difficulty" });

// providers
database.providers.createIndex({ name: 1 }, { name: "ux_name", unique: true });

// international collections
database.countries.createIndex({ iso2: 1 }, { name: "ix_iso2" });
database.countries.createIndex({ income_group: 1 }, { name: "ix_income_group" });
database.eu_graduate_employment.createIndex(
  { "education_level.code": 1, years_since_graduation: 1, age_group: 1, sex: 1, year: -1 },
  { name: "ix_level_duration_age_sex_year" });
database.eu_graduate_employment.createIndex({ country_id: 1, year: 1 }, { name: "ix_country_year" });
database.oecd_employment_by_attainment.createIndex(
  { age_group: 1, sex: 1, "attainment.code": 1, year: -1 }, { name: "ix_age_sex_attainment_year" });
database.oecd_employment_by_attainment.createIndex({ country_id: 1, year: 1 }, { name: "ix_country_year" });
database.world_unemployment_by_education.createIndex(
  { country_id: 1, year: 1 }, { name: "ux_country_year", unique: true });

database.merged_country_year.createIndex(
  { country_id: 1, year: 1 }, { name: "ux_country_year", unique: true });

print("\nIndexes now in place:");
database.getCollectionNames().sort().forEach(function (c) {
  database[c].getIndexes().forEach(i => print(`  ${c}.${i.name}  ${JSON.stringify(i.key)}`));
});
