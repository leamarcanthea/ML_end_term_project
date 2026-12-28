
import os
import duckdb
import pandas as pd

####NOT MANY CLOSURES SO PUT IT ASIDE FOR NOW
 
# Post offices, 2015 -> 2020: which communes kept, converted or lost their post office?
# Source: INSEE, BPE evolution 2015-2020-2025, COMMUNE level (presence = 1, absence = 0).
# 2025 is not used: it is after the April 2022 election.
# To run AFTER correspondance_communes.py.
 
 
# -----------------------------------------------------------------------------
# 0. Parameters
# -----------------------------------------------------------------------------
 
raw = os.path.join(os.getcwd(), "data", "raw_data")
clean = os.path.join(os.getcwd(), "data", "clean_data")
 
evol_raw = os.path.join(raw, "ds_bpe_evolution_com_2015_2025_geo_2026.csv")  # unzipped INSEE file (adapt the name if needed)
corr_clean = os.path.join(clean, "correspondance_communes_2022.parquet") # any commune code -> final code
post_clean = os.path.join(clean, "post_offices_per_commune.parquet") # output
 
###1. Types of postal service
types = {"A206": "office",    #full post office, run by La Poste
         "A207": "relay",     #sounter in a shop
         "A208": "agency"}    #counter run by the municipality
 
 
# -----------------------------------------------------------------------------
# 1. Load the data (only postal services, in 2015 and 2020)
# -----------------------------------------------------------------------------
 
post = duckdb.sql(f"""
    SELECT GEO AS code_commune,
           FACILITY_TYPE AS type,
           LEFT(TIME_PERIOD, 4) AS year,              -- "2015-01-01" -> "2015"
           CAST(OBS_VALUE AS DOUBLE) AS presence      -- 1 = present, 0 = absent
    FROM read_csv('{evol_raw}', all_varchar = true)   -- everything as text, to keep the 0 of "01001"
    WHERE FACILITY_TYPE IN ('A206', 'A207', 'A208')
      AND LEFT(TIME_PERIOD, 4) IN ('2015', '2020')
""").df()
print("Rows by type and year:")
print(post.groupby(["type", "year"])["presence"].agg(["size", "sum"]))
 
 
# -----------------------------------------------------------------------------
# 2. One row per final commune, one column per type and year
# -----------------------------------------------------------------------------
 
###1. Final commune code
corr = pd.read_parquet(corr_clean)
vers_2022 = dict(zip(corr["code_ancien"], corr["code_2022"]))
post["code_insee"] = post["code_commune"].map(vers_2022)
print("\nUnknown commune codes (expected: 0 or close):", post.loc[post["code_insee"].isna(), "code_commune"].nunique())
 
###2. Wide format: office_2015, office_2020, relay_2015... (max: present if at least one of the merged communes has it)
post["name"] = post["type"].map(types) + "_" + post["year"]
wide = post.pivot_table(index="code_insee", columns="name", values="presence", aggfunc="max").reset_index()
 
###3. Add the communes that are not in the file: no postal service (0)
df = pd.DataFrame({"code_insee": sorted(corr["code_2022"].unique())})
df = df.merge(wide, on="code_insee", how="left", validate="one_to_one").fillna(0)
 
 
# -----------------------------------------------------------------------------
# 3. Indicators
# -----------------------------------------------------------------------------
 
had_office = df["office_2015"] == 1
has_office = df["office_2020"] == 1
has_substitute = (df["relay_2020"] == 1) | (df["agency_2020"] == 1)
 
###1. No full post office in 2015: nothing to lose. ALWAYS use it together with the variables below.
df["no_post_office_2015"] = (~had_office).astype(int)
 
###2. Converted: the full office disappeared, but there is a relay or an agency in 2020
df["post_converted"] = (had_office & ~has_office & has_substitute).astype(int)
 
###3. Closed: the full office disappeared, and there is nothing left in 2020
df["post_closed"] = (had_office & ~has_office & ~has_substitute).astype(int)
 
###4. Lost its full post office, converted or closed (only about 40 communes have nothing left: too few to study alone)
df["lost_post_office"] = df["post_converted"] + df["post_closed"]
 
# In the models: lost_post_office + no_post_office_2015. Reference group (both = 0): communes that kept their full post office
 
 
# -----------------------------------------------------------------------------
# 4. Controls
# -----------------------------------------------------------------------------
 
print("\nCommunes:", len(df), "| duplicates:", df["code_insee"].duplicated().sum(), "| missing values:", df.isna().sum().sum())
print("Full post office in 2015:", had_office.sum(), "communes | in 2020:", has_office.sum())
print("Kept:", (had_office & has_office).sum())
print("Converted:", df["post_converted"].sum())
print("Closed:", df["post_closed"].sum())
print("Lost (converted + closed):", df["lost_post_office"].sum())
print("No post office in 2015:", df["no_post_office_2015"].sum())
 
 
# -----------------------------------------------------------------------------
# 5. Save clean data
# -----------------------------------------------------------------------------
 
df[["code_insee", "no_post_office_2015", "lost_post_office", "post_converted", "post_closed"]].to_parquet(post_clean, index=False)
 