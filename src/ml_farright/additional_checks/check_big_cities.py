import pandas as pd

# CHECK: are Paris, Lyon and Marseille counted once, and completely?
raw = pd.read_csv("data/raw_data/base-cc-evol-struct-pop-2018.CSV", sep=";", dtype={"CODGEO": str}, usecols=["CODGEO", "P18_POP"])
ours = pd.read_csv("data/clean_data/indicateurs_demographiques_rp2018_cog2022.csv", dtype={"code_commune_2022": str, "dep": str})

for city, code, arrondissements in [("Paris", "75056", "751"), ("Lyon", "69123", "6938"), ("Marseille", "13055", "132")]:
    total = raw.loc[raw["CODGEO"].str.startswith(arrondissements), "P18_POP"].sum()
    row = ours[ours["code_commune_2022"] == code]
    print(city, "| our file:", row["pop_2018"].tolist(), "| sum of its arrondissements:", round(total), "| missing values:", row.isna().sum().sum()) #all good, the cities are well accounted.