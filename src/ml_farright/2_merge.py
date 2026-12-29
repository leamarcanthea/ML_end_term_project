import pandas as pd

# Merges all the clean files into one dataset: one row per commune, mainland France only.
# To run after 1_data_loading.py


# -----------------------------------------------------------------------------
# 1. Load the clean files (only the columns we need)
# -----------------------------------------------------------------------------

clean = "data/clean_data/"
code = {"code_insee": str, "code_commune_2022": str}   #text, to keep the 0 of "01001"

###1. 2022 votes: what we want to explain. NEVER use as predictors: far_right_share_ext, far_right_logit, exprimes, small_commune (they come from the 2022 results)
votes = pd.read_parquet(clean + "vote_per_commune_2022.parquet", columns=[
    "code_insee", "libelle_com", "code_dep", "far_right_share", "far_right_share_ext", "far_right_logit", "exprimes", "small_commune"])

###2. Past elections
past = pd.read_parquet(clean + "past_votes_per_commune.parquet", columns=["code_insee", "far_right_2002", "far_right_2017"])

###3. Bars, bakeries (placebo), restaurants, associations
sirene = pd.read_parquet(clean + "sirene_per_commune.parquet", columns=[
    "code_insee",
    "bar_lost_half", "bar_loss_rate", "bar_none_left", "no_bar_2003", "stock_bar_2003", "stock_bar_2022", "bar_lost_half_2013", "bar_opened",
    "bar_loss_rate_2003_2007", "bar_loss_rate_2007_2012", "bar_loss_rate_2012_2017", "bar_loss_rate_2017_2022",   #timing: do older closures matter more?
    "bar_years_without", "bar_old_closure_unreplaced_rate",
    "bakery_lost_half", "bakery_loss_rate", "no_bakery_2003", "stock_bakery_2003", "stock_bakery_2022",
    "bartabac_lost_half", "no_bartabac_2003", "stock_bartabac_2003",
    "resto_lost_half", "no_resto_2003", "stock_resto_2003", "stock_resto_2022",
    "stock_asso_all_2003", "stock_asso_all_2022"])   #2003: for the interaction with bar closures. 2022: for the prediction

###4. Primary schools
schools = pd.read_parquet(clean + "schools_per_commune.parquet", columns=["code_insee", "lost_last_school", "lost_some_schools", "no_school_2003", "n_schools_2003"])

###5. Culture, sport, train stations
bpe = pd.read_parquet(clean + "bpe_per_commune.parquet", columns=["code_insee", "n_culture_2021", "n_sport_2021", "dist_station"])

###6. Public services (Milan)
emergency = pd.read_csv(clean + "public_services/emergency_access_2015_2019.csv", dtype=code, usecols=["code_insee", "time_ed_or_smur_2019"])
maternity = pd.read_csv(clean + "public_services/maternity_access_2000_2008_2017.csv", dtype=code, usecols=["code_insee", "time_mat_2017", "time_mat_change_2000_2017"])
high_school = pd.read_csv(clean + "public_services/lycee_distance_2012_2021.csv", dtype=code, usecols=["code_insee", "km_lycee_2021"])
doctors = pd.read_csv(clean + "public_services/gp_access_apl_2015_2022.csv", dtype=code, usecols=["code_insee", "apl_2021", "apl_change_2015_2021"])

###7. Income in 2002 and rural/urban
income = pd.read_parquet(clean + "income_2002_per_commune.parquet", columns=["code_insee", "log_income_2002", "income_missing"])
density = pd.read_parquet(clean + "density_per_commune.parquet", columns=["code_insee", "rural", "density_level", "population_2019"])

###8. Census (Meriem): we drop the columns that we already have elsewhere. For the changes, we only keep the columns that start with "d_" (2018 - 2013, in points)
census = pd.read_csv(clean + "indicateurs_demographiques_rp2018_cog2022.csv", dtype=code, low_memory=False)
census = census.rename(columns={"code_commune_2022": "code_insee"})
census = census.drop(columns=["libelle", "dep", "reg", "nb_communes_2021_fusionnees", "pop_2018", "petite_commune_moins_200hab", "dom", "densite_hab_km2"])

census_change = pd.read_csv(clean + "variations_2013_2018_cog2022.csv", dtype=code, low_memory=False)
census_change = census_change.rename(columns={"code_commune_2022": "code_insee"})
census_change = census_change[["code_insee"] + [c for c in census_change.columns if c.startswith("d_")]]

###9. Situation in 1999, before the closures: controls of the main linear model
census_1999 = pd.read_parquet(clean + "census_1999_per_commune.parquet")


# -----------------------------------------------------------------------------
# 2. Merge, starting from the votes
# -----------------------------------------------------------------------------

df = votes[~votes["code_insee"].str.startswith("97")]   #no overseas: no data for the 2002 vote, the 2002 income and the train stations
print("Mainland communes:", len(df)) #34 698

for table in [past, sirene, schools, bpe, emergency, maternity, high_school, doctors, income, density, census, census_change, census_1999]:
    df = df.merge(table, on="code_insee", how="left", validate="one_to_one")   #left: we keep all the communes. one_to_one: error if a commune appears twice


# -----------------------------------------------------------------------------
# 3. The few communes with no data in 1999 (about 0.1%): median of their departement
# -----------------------------------------------------------------------------
# Median and not mean, because a few tiny communes have extreme values. No dummy: too few communes. Population, housing and growth are not filled.

print("\nFilled with the median of the departement:")
for column in ["part_sans_diplome_1999", "part_diplome_sup_1999", "part_65p_1999", "taux_chomage_1999", "part_etrangers_1999"]:
    print("  ", column, df[column].isna().sum())
    df[column] = df[column].fillna(df.groupby("code_dep")[column].transform("median"))


# -----------------------------------------------------------------------------
# 4. Numbers per 1,000 inhabitants
# -----------------------------------------------------------------------------

for column in ["stock_bar_2022", "stock_bakery_2022", "stock_resto_2022", "stock_asso_all_2022", "n_culture_2021", "n_sport_2021"]:
    df[column + "_per_1000"] = 1000 * df[column] / df["population_2019"]
df["stock_asso_all_2003_per_1000"] = 1000 * df["stock_asso_all_2003"] / df["population_1999"]   #2003 stock: closest population we have before


# -----------------------------------------------------------------------------
# 5. Starting level of the travel time to a maternity ward
# -----------------------------------------------------------------------------

df["time_mat_2000"] = df["time_mat_2017"] - df["time_mat_change_2000_2017"]   #travel time in 2000


# -----------------------------------------------------------------------------
# 6. Checks
# -----------------------------------------------------------------------------

print("After the merge:", len(df), "communes |", len(df.columns), "columns") #must still be 34 698
print("\nMissing values (columns that have some):")
print(df.isna().sum()[lambda n: n > 0].to_string())


# -----------------------------------------------------------------------------
# 7. Save
# -----------------------------------------------------------------------------

df.to_parquet(clean + "final_dataset.parquet", index=False)