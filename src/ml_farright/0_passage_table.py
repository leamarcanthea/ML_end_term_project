import os
import urllib.request
import pandas as pd


# Correspondence table: matches 'old' COG to those as stated by 1 January 2022
#
# How to use it in the other scripts:
#     corr = pd.read_parquet("data/clean_data/correspondance_communes_2022.parquet")
#     vers_2022 = dict(zip(corr["code_ancien"], corr["code_2022"])) #turn into dict with as a key: old code, and as val: new code.
#     df["code_insee"] = df["my_commune_code"].map(vers_2022) 
# then, as several old communes can fall into the same 2022 commune:
#     counts -> .groupby("code_insee").sum()  ;  0/1 presence -> .groupby("code_insee").max()
# Never sum rates or medians (income...): they need a weighted average.


# -----------------------------------------------------------------------------
# 0. Parameters
# -----------------------------------------------------------------------------

raw = os.path.join(os.getcwd(), "data", "raw_data")
clean = os.path.join(os.getcwd(), "data", "clean_data")

passage_raw = os.path.join(raw, "table_passage_geo2003_geo2022.xlsx") # INSEE:communes since 2003 -> 2022
evenements_raw = os.path.join(raw, "v_mvt_commune_2026.csv") #INSEE: all events on communes since 1943 (mergers, splits, code changes)
evenements_url = "https://www.insee.fr/fr/statistiques/fichier/8740222/v_mvt_commune_2026.csv"
COG_2022 = os.path.join(clean, "COG_2022_INSEE.parquet") #official list of communes in 2022

corr_clean = os.path.join(clean, "correspondance_communes_2022.parquet") # output 1: the correspondence table
fusions_clean = os.path.join(clean, "communes_fusionnees_apres_2022.parquet") #output 2: 2022 communes merged since then

date_ref = "2022-01-01" #reference geography, to be extra fancy.


# -----------------------------------------------------------------------------
# 1. Load the data
# -----------------------------------------------------------------------------

cog = pd.read_parquet(COG_2022)
cog_com = set(cog.loc[cog["TYPECOM"] == "COM", "COM"]) #the 34,955 communes of 2022

passage = pd.read_excel(passage_raw, sheet_name="Table de passage", skiprows=5, dtype=str) # text, to keep the 0 of "01001"
passage = passage[passage["CODGEO_2022"].notna()] # drops Saint-Barthélemy and Saint-Martin, no longer communes in 2022


# -----------------------------------------------------------------------------
# 2. Build the table
# -----------------------------------------------------------------------------
###1. All communes since 2003 (those that never changed are in it too: 01001 -> 01001)
t1 = pd.DataFrame({"code_ancien": passage["CODGEO_INI"], "code_2022": passage["CODGEO_2022"], "source": "commune"})

###2. Arrondissements of Paris, Lyon, Marseille -> their commune (75101 -> 75056)
arm = cog[cog["TYPECOM"] == "ARM"]
t2 = pd.DataFrame({"code_ancien": arm["COM"], "code_2022": arm["COMPARENT"], "source": "arrondissement"})

corr = pd.concat([t1, t2], ignore_index=True)

###3. Controls (expect 0 eahc time)
print("Duplicated old codes:", corr["code_ancien"].duplicated().sum())
print("2022 codes not found in the COG:", (~corr["code_2022"].isin(cog_com)).sum())
print("COG communes missing from the table:", len(cog_com - set(corr["code_2022"])))


# -----------------------------------------------------------------------------
# 3. Communes of 2022 that merged/changed code after 2022
# -----------------------------------------------------------------------------
#Useful for datasets which are using COG nomenclature from years after 2022 (like it is the case for the SIRENE database for instance). Mostly fusion. If 1 commune (B) has merged with another commune (A) after a given year (2023 for example), no establishment will be registered on this commune B, but on A. But in our model, that would count as every establishment in B has closed. Si we have to merge the communes together, even if the merging has happened after 2022.

if not os.path.exists(evenements_raw):
    urllib.request.urlretrieve(evenements_url, evenements_raw) 

ev = pd.read_csv(evenements_raw, dtype=str)
fusions = ev[(ev["DATE_EFF"] > "2022-01-01")
             & ev["MOD"].isin(["30", "31", "32", "33", "41", "50"]) #abolished communes (30), mergers (simple 31, new commune created 32, merger-association: 33), code changes (41,50). 
             & (ev["TYPECOM_AV"] == "COM") & (ev["TYPECOM_AP"] == "COM")
             & (ev["COM_AV"] != ev["COM_AP"])] #COM_AV (B) became COM_AP (A)
b_vers_a = dict(zip(fusions["COM_AV"], fusions["COM_AP"])) #creates a dictionary

###1. Replace B by A (twice, in case A itself merged later)
for _ in range(2):
    corr["code_2022"] = corr["code_2022"].replace(b_vers_a) #for each val in code_22, if it is in the dict as a key, then it is replaced by the corresponding value

###2. If A is a new code, that didn't exist in 2022, add it to the table (A1 -> A2)
nouveaux = sorted(set(corr["code_2022"]) - set(corr["code_ancien"]))
corr = pd.concat([corr, pd.DataFrame({"code_ancien": nouveaux, "code_2022": nouveaux, "source": "nouveau_code"})], ignore_index=True)

# -----------------------------------------------------------------------------
# 4. Communes that have merge before 2003
# -----------------------------------------------------------------------------
#Same register, for the communes that merged just BEFORE 2003 (needed for the 2002 votes and income). INSEE's correspondence table only starts in 2003. We start in 1995 because the Cagé-Piketty files sometimes keep an old code for years (88034, merged in 1995, is still used in 2002 and 2007).
old_mergers = ev[(ev["DATE_EFF"] >= "1995-01-01") & (ev["DATE_EFF"] <= "2003-01-01")
                 & ev["MOD"].isin(["30", "31", "32", "33", "41", "50"]) #same events as above
                 & (ev["TYPECOM_AV"] == "COM") & (ev["TYPECOM_AP"] == "COM")
                 & (ev["COM_AV"] != ev["COM_AP"])
                 & ~ev["COM_AV"].isin(corr["code_ancien"])] #only the codes that are not already in the table
old_mergers = old_mergers.drop_duplicates("COM_AV", keep="last")

vers = dict(zip(corr["code_ancien"], corr["code_2022"])) #old code -> final code
added = pd.DataFrame({"code_ancien": old_mergers["COM_AV"], "code_2022": old_mergers["COM_AP"].map(vers), "source": "before_2003"})
corr = pd.concat([corr, added], ignore_index=True)
print("Codes added (mergers 1995-2003):", len(added), "| not matched:", added["code_2022"].isna().sum()) #code added: 16, and 0 not matched.


# -----------------------------------------------------------------------------
# 5. Communes that separated between 2002 and 2022
# -----------------------------------------------------------------------------
#If B left A in 2012, B's data are counted in A before 2012, and in B after. To compare the same territory over time, we put B back with A in all the datasets (as for the mergers).
splits = ev[(ev["DATE_EFF"] >= "2002-04-21") & (ev["DATE_EFF"] <= "2022-01-01") #from the 2002 election to our reference date
            & (ev["MOD"] == "21") #21 = a commune separates from another one
            & (ev["TYPECOM_AV"] == "COM") & (ev["TYPECOM_AP"] == "COM")
            & (ev["COM_AV"] != ev["COM_AP"])] #COM_AP (B) left COM_AV (A)
b_back_to_a = dict(zip(splits["COM_AP"], splits["COM_AV"].map(vers)))
corr["code_2022"] = corr["code_2022"].replace(b_back_to_a)
print("Separated communes put back together:", len(b_back_to_a), "| not matched:", splits["COM_AV"].map(vers).isna().sum()) #22 | 0


# -----------------------------------------------------------------------------
# 6. Save clean data
# -----------------------------------------------------------------------------

#print("2022 communes grouped into another one:", len(cog_com & set(b_vers_a))) #92
print("Final number of communes:", corr["code_2022"].nunique(), "instead of", len(cog_com)) #34846  instead of 34955 when only looking at the number of communes in 2022 COG nomenclature. 
corr.to_parquet(corr_clean, index=False)