import os
import sys
import pandas as pd

# Runs all the cleaning scripts in the right order, then checks that all the clean files use our communes.
# To run from the project root: python src/ml_farright/1_data_loading.py


# -----------------------------------------------------------------------------
# 1. Run the scripts
# -----------------------------------------------------------------------------

scripts = ["0_COG_clean.py", #official list of communes
           "0_passage_table.py", #correspondence table: all the scripts below need it
           "0_votes_2022_clean.py", #what we want to explain
           "0_pastelec.py", #past elections
           "0_SIREN_clean.py", #bars, bakeries, associations... (the longest one)
           "0_school_closure.py", #primary schools
           "0_BPE_geoloc_2021.py", #culture, sport, train stations
           "0_public_services_clean.py", #emergency, maternity, high schools, doctors
           "0_2002income.py", #income in 2002, population in 1999
           "0_rurality_clean.py", #rural/urban, population in 2019
           "0_construire_indicateurs_rp2018.py data/raw_data/census data/clean_data/demographic_data",  #census 2018 (raw folder, then clean folder)
           "0_construire_variations-demog_2013_2018.py data/raw_data/census data/clean_data/demographic_data"] #census, change 2013-2018

for script in scripts:
    print("\n ", script, flush=True)
    if os.system("python src/ml_farright/" + script) != 0:   #0 = it worked 
        sys.exit("This script failed, we stop here: " + script)


# -----------------------------------------------------------------------------
# 2. Check: are all the commune codes in our correspondence table?
# -----------------------------------------------------------------------------

files = ["vote_per_commune_2022.parquet",
         "past_votes_per_commune.parquet",
         "sirene_per_commune.parquet",
         "schools_per_commune.parquet",
         "bpe_per_commune.parquet",
         "public_services/emergency_access_2015_2019.csv",
         "public_services/maternity_access_2000_2008_2017.csv",
         "public_services/lycee_distance_2012_2021.csv",
         "public_services/gp_access_apl_2015_2022.csv",
         "income_2002_per_commune.parquet",
         "density_per_commune.parquet",
         "demographic_data/indicateurs_demographiques_rp2018_cog2022.csv",
         "demographic_data/variations_2013_2018_cog2022.csv"]

corr = pd.read_parquet("data/clean_data/correspondance_communes_2022.parquet")

print("\n CHECK (expected: 0 everywhere)")
for file in files:
    if file.endswith(".parquet"):
        df = pd.read_parquet("data/clean_data/" + file)
    else:
        df = pd.read_csv("data/clean_data/" + file, dtype=str)   #text, to keep the 0 of "01001"
    df = df.rename(columns={"code_commune_2022": "code_insee"})  #name used in Meriem's files
    print(file, "| unknown codes:", (~df["code_insee"].isin(corr["code_2022"])).sum(), "| duplicates:", df["code_insee"].duplicated().sum())