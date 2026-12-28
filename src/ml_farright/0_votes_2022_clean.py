
import os
import pandas as pd
import numpy as np
 
 
# -----------------------------------------------------------------------------
# 0. Parameters
# -----------------------------------------------------------------------------
 
###0. Databases
votes_per_commune_raw = os.path.join( os.getcwd(), "data", "raw_data", "resultats-par-niveau-subcom-t1-france-entiere.xlsx") #raw data
votes_per_commune = os.path.join( os.getcwd(), "data", "clean_data", "vote_per_commune_2022.parquet") #clean data. MODIF 1: Parquet instead of Excel, so that "01001" stays a text and never becomes 1001
 
###1. Column names
colonnes = [ #first columns: long format
    "code_dep", "libelle_dep", "code_com", "libelle_com", "etat_saisie",
    "inscrits", "abstentions", "pct_abs_ins", "votants", "pct_vot_ins",
    "blancs", "pct_blancs_ins", "pct_blancs_vot", "nuls", "pct_nuls_ins",
    "pct_nuls_vot", "exprimes", "pct_exp_ins", "pct_exp_vot",
]
 
for i in range(1, 13): #then columns per candidate: wide format, missing col names. 12 candidates in the 2022 elections.
    colonnes += [f"c{i}_panneau", f"c{i}_sexe", f"c{i}_nom", f"c{i}_prenom",
                 f"c{i}_voix", f"c{i}_pct_ins", f"c{i}_pct_exp"]
 
 
# -----------------------------------------------------------------------------
# 1. Load the data
# -----------------------------------------------------------------------------
 
df = pd.read_excel(votes_per_commune_raw, 
                   header=None, #don't keep the existing header, we will rename the columns below
                   skiprows=1, #drop then the row corresponding to the header
                   names=colonnes, #rename the cols
                   engine='openpyxl',
                   dtype=str) #for the region code, for example 'Ain', we want to keep the '0' before the '1', to get INSEE codes by region (see below)
 
 
# -----------------------------------------------------------------------------
# 3. Tidying the data
# -----------------------------------------------------------------------------
 
###0. Convert columns to numeric
 
for col in ["inscrits", "abstentions", "votants", "blancs", "nuls", "exprimes"]:
    df[col] = pd.to_numeric(df[col])
for i in range(1, 13):
    df[f"c{i}_voix"] = pd.to_numeric(df[f"c{i}_voix"])
    
 
###1.One column per % votes for each candidate, with the candidate's name as column name
 
blocs = [] #first: create a long format dataframe with one row per candidate, per commune
for i in range(1, 13):
    bloc = df[["code_dep", "code_com", f"c{i}_nom", f"c{i}_voix"]].copy()
    bloc.columns = ["code_dep", "code_com", "nom", "voix"]   # same names for all blocs.
    blocs.append(bloc)
long = pd.concat(blocs)
 
voix = long.pivot_table(index=["code_dep", "code_com"], columns="nom", #then, wide again. Now the columns are the candidates' names, and the values are the votes for each candidate.
                        values="voix", aggfunc="sum").reset_index()
#print(voix.columns.tolist())
 
voix = voix.rename(columns={ #before, the variables were named after the candidates, with spaces and accents. Now, we rename them to have no space nor accent, and a prefix "voix_"
    "ARTHAUD": "voix_arthaud",
    "ROUSSEL": "voix_roussel",
    "MACRON": "voix_macron",
    "LASSALLE": "voix_lassalle",
    "LE PEN": "voix_lepen",
    "ZEMMOUR": "voix_zemmour",
    "MÉLENCHON": "voix_melenchon",
    "HIDALGO": "voix_hidalgo",
    "JADOT": "voix_jadot",
    "PÉCRESSE": "voix_pecresse",
    "POUTOU": "voix_poutou",
    "DUPONT-AIGNAN": "voix_dupont_aignan",
})
#print(voix.columns.tolist())
 
df = df.merge(voix, on=["code_dep", "code_com"], how="left") #merge the data back to the original dataframe, to keep the other columns (e.g. inscrits, abstentions)
 
 
###2 Removing communes from collectivités d'outre-mer and French citizens living abroad, which are coded by the ministry as "Z..." ; we keep only the 5 overseas departments (DROM). We do so because, unfortunately, we won't have much data on collectivtés d'outre-mer nor French citizens living abroad.
 
df["code_dep"] = df["code_dep"].str.strip()
df["code_com"] = df["code_com"].str.strip()
 
drom = {"ZA": "971",   # Guadeloupe
        "ZB": "972",   # Martinique
        "ZC": "973",   # Guyane
        "ZD": "974",   # La Réunion
        "ZM": "976"}   # Mayotte
 
df = df[~df["code_dep"].str.startswith("Z") | df["code_dep"].isin(drom.keys())]
 
 
# -----------------------------------------------------------------------------
# 4. Create variables
# -----------------------------------------------------------------------------
 
###1. Number of far right votes (Le Pen + Zemmour; with Dupont-Aignan in the "ext" version) in the first round of the 2022 presidential elections
df["far_right_votes"] = df["voix_lepen"] + df["voix_zemmour"] 
df["far_right_votes_ext"] = df["far_right_votes"] + df["voix_dupont_aignan"]
 
df["code_insee"] = df["code_dep"].str.zfill(2) + df["code_com"].str.zfill(3) #Metropolitan France: department code (2 digits) + commune code (3 digits). For example, for Paris, the department code is 75 and the commune code is 056, so the INSEE code is 75056. We use str.zfill() to add leading zeros if necessary.
 
est_drom = df["code_dep"].isin(drom.keys()) 
df.loc[est_drom, "code_insee"] = "97" + df.loc[est_drom, "code_com"] #DROM: "97" + commune number from the ministry. For example, Les Abymes: "ZA" + "101" -> "97101"
 
df["code_dep"] = df["code_dep"].replace(drom) #Department code in the INSEE format. For example, "ZA" (Guadeloupe) becomes "971". This is useful for joining with other datasets that use the INSEE department codes.
df["drom"] = est_drom
 
 
# -----------------------------------------------------------------------------
# 5. Controls against the official list of communes from INSEE (COG 2022)
# -----------------------------------------------------------------------------
 
###0. Load the official list of communes from INSEE (COG 2022)
COG_2022_raw = os.path.join( os.getcwd(), "data", "raw_data", "commune_2022.csv") #raw data
cog = pd.read_csv(COG_2022_raw, dtype=str)
cog = cog[cog["TYPECOM"] == "COM"]   #we only keep communes, not arrondissements or other types of administrative divisions.
 
###1. Each code exists in COG?
inconnus = df[~df["code_insee"].isin(cog["COM"])]
print("Not found in the COG :", len(inconnus)) #0
print(inconnus[["code_dep", "code_com", "libelle_com", "code_insee"]])
 
###2. Check for duplicates in the INSEE code
print("Duplicates :", df["code_insee"].duplicated().sum()) #0
 
###3. Number of communes (incl. DROM) and number of DROM communes (expected: 129 in DROM)
print("Communes in my file:", len(df)) #34,949 = 34,955 in the COG - 6 destroyed villages
print("  incl. outre-mer :", df["drom"].sum()) #129
 
###4. Check for communes in COG that are not in my file
missing = cog[~cog["COM"].isin(df["code_insee"])] ##These 6 communes are in the Meuse department. They are missing from the ministry's data because they were actually destroyed during Verdun battle, and never rebuilt. They are still in the COG because they are still considered communes, but they have no population and no votes. 
print("Missing communes :", len(missing)) #6
print(missing[["COM", "LIBELLE"]].head(20))
 
 
# -----------------------------------------------------------------------------
# 6. Controls in the number of votes per commune
# -----------------------------------------------------------------------------
 
colonnes_voix = [c for c in df.columns if c.startswith("voix_")]  # the 12 candidate columns
 
###0. The pivot found all 12 candidates, with no missing values
print("\nCandidate columns:", len(colonnes_voix), "(expected: 12)")
print("Missing values in vote columns:", df[colonnes_voix].isna().sum().sum(), "(expected: 0)")
 
###1.Votes of the 12 candidates add up to the valid votes (exprimés)
gap = df[colonnes_voix].sum(axis=1) != df["exprimes"]
print("\nCommunes où somme des voix ≠ exprimés :", gap.sum()) #0
if gap.sum() > 0:
    print(df.loc[gap, ["code_dep", "code_com", "libelle_com", "exprimes"]].head())
 
###2. Exprimés = votants - blancs - nuls
gap = df["exprimes"] != df["votants"] - df["blancs"] - df["nuls"]
print("Exprimés ≠ votants - blancs - nuls :", gap.sum()) #0
if gap.sum() > 0:
    print(df.loc[gap, ["code_dep", "code_com", "libelle_com", "votants", "blancs", "nuls", "exprimes"]].head())
 
###3. Inscrits = votants + abstentions
gap = df["inscrits"] != df["votants"] + df["abstentions"]
print("Inscrits ≠ votants + abstentions :", gap.sum()) #0
if gap.sum() > 0:
    print(df.loc[gap, ["code_dep", "code_com", "libelle_com", "inscrits", "votants", "abstentions"]].head())
 
###4. Communes with no valid vote (exprimés = 0): their vote share is undefined
zero_exprimes = df[df["exprimes"] == 0]
print("Communes with 0 exprimés:", len(zero_exprimes)) #these 13 communes did vote (votants > 0), but for many of them,all their votes were annulled for irregularities (will have to cite the Conseil constitutionnel, decision of 13 April 2022).
print(zero_exprimes[["code_insee", "libelle_dep", "libelle_com", "inscrits", "votants"]])
df = df[df["exprimes"] > 0] #we should drop them.
 
###5. National score, to compare with official national score: Le Pen 23,15 % + Zemmour
#    7,07 % = 30,22 %. Small gap is expected without COM and French people living abroad.
print("Part Le Pen + Zemmour sur le fichier :",
      round(100 * df["far_right_votes"].sum() / df["exprimes"].sum(), 2), "%") #30.48%
 
 
# -----------------------------------------------------------------------------
# 6b. MODIF 2: group the communes that merged after 2022 or separated between 2002 and 2022 (same grouping as in all the other datasets)
# -----------------------------------------------------------------------------
# Must be done BEFORE computing the shares: we add up the votes, we never add up percentages.
 
corr = pd.read_parquet(os.path.join(os.getcwd(), "data", "clean_data", "correspondance_communes_2022.parquet"))
vers_2022 = dict(zip(corr["code_ancien"], corr["code_2022"]))
 
df["code_final"] = df["code_insee"].map(vers_2022)
print("\nCodes not found in the correspondence table (expected: 0):", df["code_final"].isna().sum()) #0
df["principale"] = df["code_insee"] == df["code_final"]          # True for A, False for the absorbed communes
df = df.sort_values("principale", ascending=False)               # A first: we keep its name
 
a_sommer = ["inscrits", "abstentions", "votants", "blancs", "nuls", "exprimes"] + colonnes_voix + ["far_right_votes", "far_right_votes_ext"]
a_garder = ["code_dep", "libelle_dep", "libelle_com", "drom"]
print("Communes before grouping:", len(df)) #34936 = 34949 - 13 communes with no valid vote
df = df.groupby("code_final", as_index=False).agg({**{c: "sum" for c in a_sommer}, **{c: "first" for c in a_garder}})
df = df.rename(columns={"code_final": "code_insee"})
print("Communes after grouping:", len(df)) #34827: 34 936 - 87 communes absorbed since 2022 (added to the commune that absorbed them) - 22 communes that separated between 2002 and 2022 (put back with the commune they left
 
 
# -----------------------------------------------------------------------------
# 7. Target variable: far-right vote share
# -----------------------------------------------------------------------------
 
exprimes = df["exprimes"].replace(0, np.nan)  # NaN if 0 valid votes, to avoid dividing by 0
 
df["far_right_share"] = 100 * df["far_right_votes"] / exprimes # Share of valid votes (exprimés), in %
df["far_right_share_ext"] = 100 * df["far_right_votes_ext"] / exprimes  # with Dupont-Aignan, for robustness
 
df["rn_share"] = 100 * df["voix_lepen"] / exprimes  # MODIF 3: Le Pen only, for robustness (Fernandes & Tavares find an effect for the RN, not for the other far-right parties)
 
df["far_right_logit"] = np.log((df["far_right_votes"] + 0.5) /
                               (df["exprimes"] - df["far_right_votes"] + 0.5)) # Smoothed logit, for linear models (defined even at 0% or 100%)
 
df["small_commune"] = df["exprimes"] < 50 #small communes: very noisy share, to weight or exclude in robustness checks, we'll see.
 
 
# -----------------------------------------------------------------------------
# 8. Save the clean data
# -----------------------------------------------------------------------------
 
colonnes_finales = (["code_insee", "code_dep", "libelle_dep", "libelle_com", "drom",
                     "inscrits", "abstentions", "votants", "blancs", "nuls", "exprimes"]
                    + colonnes_voix
                    + ["far_right_votes", "far_right_votes_ext",
                       "far_right_share", "far_right_share_ext", "rn_share", "far_right_logit",
                       "small_commune"])
 
os.makedirs(os.path.dirname(votes_per_commune), exist_ok=True)  # create data/clean_data/ if needed
 
print("\nFinal number of communes:", len(df), "| duplicates:", df["code_insee"].duplicated().sum(), "| missing values:", df[colonnes_finales].isna().sum().sum()) #34827 | 0 | 0. The 19 communes missing compared with the other datasets (34 868) = 6 destroyed villages + 13 with no valid vote
print("Le Pen + Zemmour after grouping (expected: same as before):", round(100 * df["far_right_votes"].sum() / df["exprimes"].sum(), 2), "%") #30.48%, unchanged
df[colonnes_finales].to_parquet(votes_per_commune, index=False)