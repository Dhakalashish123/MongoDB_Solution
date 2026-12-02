#!/bin/bash
# COM7063 CW1 - step 3: load the cleaned JSON Lines files (macOS / Linux).
# Run from the project folder:  bash Scripts/03_import_data.sh
DATA="Data/Cleaned Data"
for c in qualification_levels subjects graduate_outcomes subject_outcomes \
         labour_market_trends graduate_employment_breakdowns certifications providers \
         countries eu_graduate_employment oecd_employment_by_attainment world_unemployment_by_education merged_country_year
do
  mongoimport --db graduate_insights --collection "$c" --file "$DATA/$c.jsonl" --numInsertionWorkers 4
done
