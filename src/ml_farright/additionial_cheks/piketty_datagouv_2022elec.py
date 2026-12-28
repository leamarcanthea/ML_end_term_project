import os
import pandas as pd

# Are the Cagé-Piketty votes better than the ones of the Ministry (data.gouv)? We have 2022 in both. We prepare the Cagé-Piketty file like ours, then compare commune by commune.


# -----------------------------------------------------------------------------
# 0. Parameters
# -----------------------------------------------------------------------------

piketty_raw = os.path.join(os.getcwd(), "data", "raw_data", "pres2022comm.dta") #Cagé-Piketty, 2022
votes_clean = os.path.join(os.getcwd(), "data", "clean_data", "vote_per_commune_2022.parquet") #ours, from the Ministry
corr_clean = os.path.join(os.getcwd(), "data", "clean_data", "correspondance_communes_2022.parquet") #correspondence table

numbers = {"inscrits": "inscrits", "votants": "votants", "exprimes": "exprimes", #name in Cagé-Piketty : name in our file
           "voixMLEPEN": "voix_lepen", "voixZEMMOUR": "voix_zemmour"}


# -----------------------------------------------------------------------------
# 1. Load the data
# -----------------------------------------------------------------------------

ours = pd.read_parquet(votes_clean)
corr = pd.read_parquet(corr_clean)

pik = pd.read_stata(piketty_raw, columns=["codecommune", "nomcommune"] + list(numbers))
pik = pik.rename(columns=numbers)
print("Rows in the Cagé-Piketty file:", len(pik)) #34 867


# -----------------------------------------------------------------------------
# 2. Prepare the Cagé-Piketty file like ours
# -----------------------------------------------------------------------------

###1. Paris, Lyon and Marseille are there twice: the whole city AND its arrondissements. We keep the whole city only, otherwise their votes would count double.
#751 = Paris, 6938 = Lyon, 132 = Marseille, "." = extra Paris row without code, already counted in Paris
twice = pik["codecommune"].str.match(r"751\d\d|6938\d|132\d\d|\.")
print("Rows removed (arrondissements):", twice.sum()) #47
pik = pik[~twice]
print("Communes left:", len(pik)) #34,820

###2. Communes with no valid vote: removed, as in our file
print("Communes with no valid vote:", (pik["exprimes"] == 0).sum()) #13
pik = pik[pik["exprimes"] > 0]

###3. Same communes as our file (we add up the votes of the communes that merged)
pik["code_insee"] = pik["codecommune"].map(dict(zip(corr["code_ancien"], corr["code_2022"])))
print("Codes not found in the correspondence table:", pik["code_insee"].isna().sum()) #0
pik = pik.groupby("code_insee", as_index=False)[list(numbers.values())].sum()
pik = pik.round() #their valid votes have tiny decimals (227.99999)


# -----------------------------------------------------------------------------
# 3. Which file is more complete?
# -----------------------------------------------------------------------------

df = ours.merge(pik, on="code_insee", how="outer", suffixes=("", "_pik"), indicator=True, validate="one_to_one")

only_ours = df[df["_merge"] == "left_only"]
only_pik = df[df["_merge"] == "right_only"]
print("\nCommunes in our file:", len(ours), "| in Cagé-Piketty:", len(pik)) #34,849 | 34,720, only a difference of 129, so the overseas departments
print("Only in our file:", len(only_ours), ", of which overseas:", only_ours["code_insee"].str.startswith("97").sum()) #indeed it is only the overseas departments!
print("Only in Cagé-Piketty:", len(only_pik)) #0


# -----------------------------------------------------------------------------
# 4. Are the numbers the same?
# -----------------------------------------------------------------------------

both = df[df["_merge"] == "both"].copy()

###1. For each column: number of communes that differ, and total in each file
for col in numbers.values():
    gap = both[col + "_pik"] - both[col]
    print(f"{col}: {(gap != 0).sum()} communes differ | ours {both[col].sum()} | Cagé-Piketty {both[col + '_pik'].sum()}") #0 difference !!

###2. Our outcome: the far-right share
both["share_pik"] = 100 * (both["voix_lepen_pik"] + both["voix_zemmour_pik"]) / both["exprimes_pik"]
both["gap_share"] = (both["share_pik"] - both["far_right_share"]).abs()
print("\nFar-right share: largest gap =", round(both["gap_share"].max(), 2), "points")
print("Communes with a gap above 0.1 point:", (both["gap_share"] > 0.1).sum())

###3. The communes that differ the most (top 10)
print(both.sort_values("gap_share", ascending=False)[["code_insee", "libelle_com", "exprimes", "exprimes_pik", "far_right_share", "share_pik"]].head(10).to_string(index=False)) #the code show them even when the gap is 0, which is the case. perfect!!!