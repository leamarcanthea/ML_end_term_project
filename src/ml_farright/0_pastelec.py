import os
import pandas as pd

# Far-right share of the first round in past presidential elections, per commune (Cagé-Piketty data)


# -----------------------------------------------------------------------------
# 0. Parameters
# -----------------------------------------------------------------------------

raw = os.path.join(os.getcwd(), "data", "raw_data")
clean = os.path.join(os.getcwd(), "data", "clean_data")

elections = { #year: (date of the first round, far-right candidates)
    1995: ("1995-04-23", ["voixLEPEN"]), #4 unknown codes, less reliable than 2002 -> so we'll include 2002 election results instead of those of 1995.
    2002: ("2002-04-21", ["voixLEPEN", "voixMEGRET"]), #0 unknown and 6 empty, which are the villages for which no data, the villages destroyed during Verdun)
    2007: ("2007-04-22", ["voixLEPEN"]), #0 unknwon, 11 empty
    2012: ("2012-04-22", ["voixMLEPEN"]), #0 unknown, 9 empty
    2017: ("2017-04-23", ["voixMLEPEN"]),  #0 unknown, 12 empty
} #quick recall: for 2022, we had 19 empty (6 verdun + 13 communes which votes were cancelled by Conseil Constitutionnel lol)


# -----------------------------------------------------------------------------
# 1. Load the correspondence table and the INSEE events
# -----------------------------------------------------------------------------

corr = pd.read_parquet(os.path.join(clean, "correspondance_communes_2022.parquet"))
new_code = dict(zip(corr["code_ancien"], corr["code_2022"]))
new_code["26383"] = "26020" #La Répara-Auriples: old code, kept by Cagé-Piketty until 2007

###Communes that separated from another one (INSEE event 21): COM_AP = the commune that left, COM_AV = the commune it left
events = pd.read_csv(os.path.join(raw, "v_mvt_commune_2026.csv"), dtype=str)
splits = events[(events["MOD"] == "21") & (events["TYPECOM_AV"] == "COM") & (events["TYPECOM_AP"] == "COM")
                & (events["COM_AV"] != events["COM_AP"])]

###All our communes, mainland only (no overseas in Cagé-Piketty)
df = pd.DataFrame({"code_insee": sorted(corr["code_2022"].unique())})
df = df[~df["code_insee"].str.startswith("97")]


# -----------------------------------------------------------------------------
# 2. One election at a time
# -----------------------------------------------------------------------------

for year, (date, candidates) in elections.items():

    votes = pd.read_stata(os.path.join(raw, f"pres{year}comm.dta"), columns=["codecommune", "exprimes"] + candidates)

    ###1. Paris, Lyon and Marseille: we keep the whole city, not the arrondissements (otherwise counted twice)
    votes = votes[~votes["codecommune"].str.match(r"751\d\d|6938\d|132\d\d|\.")]

    ###2. Same communes as in the other datasets: we add up the votes, never the percentages
    votes["code_insee"] = votes["codecommune"].map(new_code)
    unknown = votes["code_insee"].isna().sum()
    votes["far_right"] = votes[candidates].sum(axis=1)
    votes = votes.groupby("code_insee")[["far_right", "exprimes"]].sum()
    votes = votes[votes["exprimes"] > 0] #no valid vote = no share

    share = 100 * votes["far_right"] / votes["exprimes"]
    df[f"far_right_{year}"] = df["code_insee"].map(share)

    ###3. Communes that did not exist yet, because they were part of another one: they get the share of that commune
    later = splits[splits["DATE_EFF"] > date]
    left_from = dict(zip(later["COM_AP"], later["COM_AV"].map(new_code)))
    empty_before = df[f"far_right_{year}"].isna().sum()
    df[f"far_right_{year}"] = df[f"far_right_{year}"].fillna(df["code_insee"].map(left_from).map(share))
    empty_after = df[f"far_right_{year}"].isna()

    print(f"\n{year}: {unknown} unknown codes | far right = {100 * votes['far_right'].sum() / votes['exprimes'].sum():.2f}% (mainland)")
    print(f"   empty: {empty_before}, then {empty_after.sum()} after step 3:", df.loc[empty_after, "code_insee"].tolist())


# -----------------------------------------------------------------------------
# 3. Save
# -----------------------------------------------------------------------------

print("\nCommunes:", len(df)) #34,717
df.to_parquet(os.path.join(clean, "past_votes_per_commune.parquet"), index=False)