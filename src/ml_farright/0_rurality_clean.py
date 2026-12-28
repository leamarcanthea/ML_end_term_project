import os
import pandas as pd

# Rural/urban: INSEE density grid (7 levels), communes on 1 January 2022
# Output: one row per final commune, with density_level (1 to 7), rural dummy (0/1) and population in 2019


# -----------------------------------------------------------------------------
# 0. Parameters
# -----------------------------------------------------------------------------

raw = os.path.join(os.getcwd(), "data", "raw_data")
clean = os.path.join(os.getcwd(), "data", "clean_data")

density_raw = os.path.join(raw, "grille_densite_7_niveaux_2022.xlsx")  #INSEE source: https://www.insee.fr/fr/information/6439600
corr_clean = os.path.join(clean, "correspondance_communes_2022.parquet") #corres table
density_clean = os.path.join(clean, "density_per_commune.parquet")  #output

rural_levels = [5, 6, 7] #rural: 5 = rural villages (bourgs), 6 = dispersed rural, 7 = very dispersed rural. We count all of them as rural.

# -----------------------------------------------------------------------------
# 1. Load the data
# -----------------------------------------------------------------------------

df = pd.read_excel(density_raw, sheet_name="Grille_Densite", skiprows=4, dtype={"CODGEO": str})  #keep the 0 of "01001"
print(df.columns)
df = df[["CODGEO", "DENS", "PMUN19"]] #only cares about the code, density and 2019 population (may or may not be kept in the end)
print("Communes in the file:", len(df)) #34955


# -----------------------------------------------------------------------------
# 2. Final commune codes
# -----------------------------------------------------------------------------

corr = pd.read_parquet(corr_clean)
vers_2022 = dict(zip(corr["code_ancien"], corr["code_2022"]))
df["code_insee"] = df["CODGEO"].map(vers_2022)
print("Unknown codes:", df["code_insee"].isna().sum()) #0, all good.


# -----------------------------------------------------------------------------
# 3. One row per final commune
# -----------------------------------------------------------------------------

df = df.sort_values("PMUN19", ascending=False)  ## A level can't be summed or averaged, so when several communes were merged, we keep the level of the most populated one.
df = df.groupby("code_insee", as_index=False).agg(density_level=("DENS", "first"),
                                                  population_2019=("PMUN19", "sum"))

df["rural"] = df["density_level"].isin(rural_levels).astype(int)


# -----------------------------------------------------------------------------
# 4. Checks
# -----------------------------------------------------------------------------

print("Communes:", len(df), "| duplicates:", df["code_insee"].duplicated().sum(), "| missing values:", df.isna().sum().sum()) #34,846, 0, 0
print("\nCommunes per level:")
print(df["density_level"].value_counts().sort_index()) #most communes at the bottom (6: 18,328, 7: 7,232), fe communes at the top (1: 771, 2; 545)
print("\nRural communes:", df["rural"].sum(), f"({df['rural'].mean()})")  #30,662 (88.0%)
print("Share of the population living in them:", f"{df.loc[df['rural'] == 1, 'population_2019'].sum() / df['population_2019'].sum()}") #rural communes only cover 32.6%


# -----------------------------------------------------------------------------
# 5. Save clean data
# -----------------------------------------------------------------------------

df.to_parquet(density_clean, index=False)
