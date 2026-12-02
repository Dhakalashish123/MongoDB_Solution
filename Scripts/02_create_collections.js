// COM7063 CW1 - step 2: create the database, collections and validation rules.
// Run with:  mongosh 02_create_collections.js
// The script drops and rebuilds the database, so it is safe to run again.

const database = db.getSiblingDB("graduate_insights");
database.dropDatabase();

const pct = { bsonType: ["number", "null"], minimum: 0, maximum: 100 };
const money = { bsonType: ["number", "null"], minimum: 0 };
const count = { bsonType: ["number", "null"], minimum: 0 };

const outcomeFields = {
  bsonType: "object",
  required: ["sustained_employment_pct", "further_study_pct"],
  properties: {
    sustained_employment_pct: pct,
    sustained_employment_only_pct: pct,
    further_study_pct: pct,
    employment_or_further_study_pct: pct,
    no_sustained_destination_pct: pct,
    activity_not_captured_pct: pct
  }
};
const earningsFields = {
  bsonType: "object",
  required: ["median"],
  properties: {
    graduates_included: count,
    lower_quartile: money,
    median: money,
    upper_quartile: money
  }
};
const qualificationIds = ["L6", "L7", "L7T", "L7R", "L8"];

// 1. Reference collection: qualification levels
database.createCollection("qualification_levels", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["_id", "name", "rqf_level", "group"],
    properties: {
      _id: { enum: qualificationIds },
      name: { bsonType: "string" },
      rqf_level: { bsonType: "int", minimum: 6, maximum: 8 },
      group: { enum: ["Undergraduate", "Postgraduate"] },
      description: { bsonType: "string" }
    }
  } }
});

// 2. Reference collection: subjects, with the detailed subjects embedded
database.createCollection("subjects", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["_id", "name", "detailed_subjects"],
    properties: {
      _id: { bsonType: "string" },
      name: { bsonType: "string" },
      classification: { bsonType: "string" },
      detailed_subjects: {
        bsonType: "array",
        items: {
          bsonType: "object",
          required: ["code", "name"],
          properties: { code: { bsonType: "string" }, name: { bsonType: "string" } }
        }
      }
    }
  } }
});

// 3. Main fact collection: graduate outcomes (DfE LEO)
database.createCollection("graduate_outcomes", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["tax_year", "tax_year_start", "graduation_year", "years_after_graduation",
               "qualification_id", "subject_id", "breakdown", "profile",
               "cohort", "outcomes", "earnings", "suppressed"],
    properties: {
      tax_year: { bsonType: "string", pattern: "^[0-9]{4}-[0-9]{2}$" },
      tax_year_start: { bsonType: "int", minimum: 2017, maximum: 2030 },
      graduation_year: { bsonType: "string", pattern: "^[0-9]{4}/[0-9]{2}$" },
      years_after_graduation: { enum: [1, 3, 5, 10] },
      qualification_id: { enum: qualificationIds },
      qualification_level: { bsonType: "string" },
      subject_id: { bsonType: "string" },
      subject_name: { bsonType: "string" },
      breakdown: { bsonType: "array", items: { bsonType: "string" } },
      profile: {
        bsonType: "object",
        required: ["sex", "current_region", "provider_nation"],
        properties: { sex: { enum: ["All", "Female", "Male"] } }
      },
      cohort: {
        bsonType: "object",
        required: ["graduates"],
        properties: { graduates: count, graduates_uk: count, matched: count,
                      unmatched_pct: pct, overseas_pct: pct }
      },
      outcomes: outcomeFields,
      earnings: earningsFields,
      suppressed: {
        bsonType: "object",
        required: ["outcomes", "earnings"],
        properties: { outcomes: { bsonType: "bool" }, earnings: { bsonType: "bool" } }
      }
    }
  } },
  validationLevel: "strict",
  validationAction: "error"
});

// 4. Detailed (CAH level 3) subject outcomes
database.createCollection("subject_outcomes", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["tax_year", "years_after_graduation", "qualification_id", "sex",
               "subject_id", "detailed_subject", "cohort", "outcomes", "earnings"],
    properties: {
      tax_year: { bsonType: "string", pattern: "^[0-9]{4}-[0-9]{2}$" },
      years_after_graduation: { enum: [1, 3, 5, 10] },
      qualification_id: { enum: qualificationIds },
      sex: { enum: ["All", "Female", "Male"] },
      subject_id: { bsonType: "string" },
      detailed_subject: {
        bsonType: "object",
        required: ["code", "name"],
        properties: { code: { bsonType: "string" }, name: { bsonType: "string" } }
      },
      outcomes: outcomeFields,
      earnings: earningsFields
    }
  } }
});

// 5. Labour market trends (graduates v non-graduates, 2007 to 2024)
database.createCollection("labour_market_trends", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["_id", "year", "age_band", "graduate_type", "rates", "median_salary"],
    properties: {
      year: { bsonType: "int", minimum: 2007, maximum: 2030 },
      age_band: { enum: ["16-64", "21-30"] },
      graduate_type: { enum: ["Graduate", "Postgraduate", "Non-graduate"] },
      rates: {
        bsonType: "object",
        required: ["employment", "high_skilled_employment", "unemployment", "inactivity"],
        properties: { employment: pct, high_skilled_employment: pct,
                      unemployment: pct, inactivity: pct }
      },
      median_salary: { bsonType: "object" }
    }
  } }
});

// 6. 2024 employment rates by graduate characteristic
database.createCollection("graduate_employment_breakdowns", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["_id", "year", "characteristic", "group", "rates"],
    properties: {
      year: { bsonType: "int" },
      characteristic: { enum: ["Degree class", "Disability", "Ethnicity", "Sex"] },
      group: { bsonType: "string" },
      rates: { bsonType: "object" }
    }
  } }
});

// 7. Certifications (Coursera catalogue) with the provider partly embedded
database.createCollection("certifications", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["_id", "title", "provider", "certificate_type", "difficulty",
               "rating", "students_enrolled"],
    properties: {
      title: { bsonType: "string", minLength: 1 },
      provider: {
        bsonType: "object",
        required: ["id", "name"],
        properties: { id: { bsonType: "string" }, name: { bsonType: "string" } }
      },
      certificate_type: { enum: ["Course", "Specialization", "Professional Certificate"] },
      difficulty: { enum: ["Beginner", "Intermediate", "Mixed", "Advanced"] },
      rating: { bsonType: "number", minimum: 0, maximum: 5 },
      students_enrolled: { bsonType: "int", minimum: 0 },
      platform: { bsonType: "string" }
    }
  } }
});

// 8. Certification providers (universities and companies)
database.createCollection("providers", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["_id", "name", "certification_count", "average_rating"],
    properties: {
      name: { bsonType: "string" },
      certification_count: { bsonType: "int", minimum: 1 },
      average_rating: { bsonType: "number", minimum: 0, maximum: 5 },
      total_students_enrolled: { bsonType: "number", minimum: 0 },
      certificate_types: { bsonType: "array", items: { bsonType: "string" } }
    }
  } }
});

// 9. Countries (World Bank list) - shared reference for the international collections
database.createCollection("countries", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["_id", "iso2", "name", "region", "income_group", "is_aggregate"],
    properties: {
      _id: { bsonType: "string" },
      iso2: { bsonType: "string" },
      name: { bsonType: "string" },
      region: { bsonType: "string" },
      income_group: { enum: ["High income", "Upper middle income", "Lower middle income",
                             "Low income", "Not classified", "Aggregates"] },
      is_aggregate: { bsonType: "bool" }
    }
  } }
});

// 10. Eurostat: employment rates of recent graduates
database.createCollection("eu_graduate_employment", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["country_id", "year", "education_level", "years_since_graduation",
               "age_group", "sex", "employment_rate"],
    properties: {
      country_id: { bsonType: "string" },
      country_name: { bsonType: "string" },
      is_aggregate: { bsonType: "bool" },
      year: { bsonType: "int", minimum: 2000, maximum: 2030 },
      education_level: {
        bsonType: "object",
        required: ["code", "name"],
        properties: { code: { bsonType: "string" }, name: { bsonType: "string" } }
      },
      years_since_graduation: { bsonType: "string" },
      age_group: { enum: ["15-34", "18-34", "20-34"] },
      sex: { enum: ["All", "Female", "Male"] },
      employment_rate: { bsonType: "number", minimum: 0, maximum: 100 },
      flags: { bsonType: "array", items: { bsonType: "string" } }
    }
  } }
});

// 11. OECD: employment rates of adults by educational attainment
database.createCollection("oecd_employment_by_attainment", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["country_id", "year", "age_group", "sex", "attainment", "employment_rate"],
    properties: {
      country_id: { bsonType: "string" },
      country_name: { bsonType: "string" },
      is_aggregate: { bsonType: "bool" },
      year: { bsonType: "int", minimum: 2000, maximum: 2030 },
      age_group: { enum: ["25-64", "25-34"] },
      sex: { enum: ["All", "Female", "Male"] },
      attainment: {
        bsonType: "object",
        required: ["code", "name", "is_tertiary"],
        properties: { code: { bsonType: "string" }, name: { bsonType: "string" },
                      is_tertiary: { bsonType: "bool" } }
      },
      employment_rate: { bsonType: "number", minimum: 0, maximum: 100 },
      status: { bsonType: "string" }
    }
  } }
});

// 12. World Bank: unemployment by level of education
database.createCollection("world_unemployment_by_education", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["country_id", "year", "unemployment"],
    properties: {
      country_id: { bsonType: "string" },
      country_name: { bsonType: "string" },
      is_aggregate: { bsonType: "bool" },
      year: { bsonType: "int", minimum: 2000, maximum: 2030 },
      unemployment: {
        bsonType: "object",
        properties: { advanced_education: pct, intermediate_education: pct, basic_education: pct }
      }
    }
  } }
});

// 13. Merged dataset: one document per country and year with fields from all five sources
database.createCollection("merged_country_year", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["country_id", "country_name", "year", "sources", "source_count"],
    properties: {
      country_id: { bsonType: "string" },
      country_name: { bsonType: "string" },
      region: { bsonType: "string" },
      income_group: { bsonType: "string" },
      year: { bsonType: "int", minimum: 2010, maximum: 2030 },
      oecd: { bsonType: "object",
              properties: { tertiary_employment: pct, below_upper_secondary_employment: pct } },
      eurostat: { bsonType: "object",
                  properties: { recent_tertiary_employment: pct, recent_upper_secondary_employment: pct } },
      world_bank: { bsonType: "object",
                    properties: { unemployment_advanced_education: pct, unemployment_basic_education: pct } },
      dfe: { bsonType: "object",
             properties: { graduate_employment: pct, non_graduate_employment: pct } },
      kaggle: { bsonType: "object",
                properties: { certifications: count, learners: count,
                              average_rating: { bsonType: ["number", "null"], minimum: 0, maximum: 5 } } },
      sources: { bsonType: "array",
                 items: { enum: ["OECD", "Eurostat", "World Bank", "DfE", "Kaggle"] } },
      source_count: { bsonType: "int", minimum: 1, maximum: 5 }
    }
  } }
});

print("Collections created in graduate_insights:");
database.getCollectionNames().sort().forEach(n => print("  - " + n));
