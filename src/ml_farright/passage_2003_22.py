import os
import pandas as pd


# -----------------------------------------------------------------------------
# 0. Parameters
# -----------------------------------------------------------------------------

passage_raw = os.path.join(os.getcwd(), "data", "raw_data", "table_passage_geo2003_geo2022.xlsx")  # INSEE: communes since 2003 -> 2022 (raw data)
COG_2022 = os.path.join(os.getcwd(), "data", "clean_data", "COG_2022_INSEE.parquet")                  # official list of communes, 2022
passage_clean = os.path.join(os.getcwd(), "data", "clean_data", "passage_2003_2022.parquet")      # clean data


# -----------------------------------------------------------------------------
# 1. Load the data
# -----------------------------------------------------------------------------

df = pd.read_excel(passage_raw,
                   sheet_name="Table de passage",  # the file has several sheets: we want the table itself
                   skiprows=5,# the first 5 rows are titles; row 6 holds the variable names
                   dtype=str) # keep "01001", "2A004" as text, to not lose the 0s

# -----------------------------------------------------------------------------
# 2. Tidying the data
# -----------------------------------------------------------------------------

###1. Rename the columns
df = df.rename(columns={"CODGEO_INI": "code_ancien", # code of a commune that existed since 2003
                        "CODGEO_2022": "code_2022", # its commune on 1 January 2022
                        "LIBGEO_2022": "libelle_2022"})

###2. Drop the 2 communes with no 2022 equivalent: Saint-Barthélemy (97123) and Saint-Martin (97127) were communes of Guadeloupe until 2007, then became overseas collectivities: no commune in 2022.
df = df[df["code_2022"].notna()]


# -----------------------------------------------------------------------------
# 3. Controls
# -----------------------------------------------------------------------------

cog = pd.read_parquet(COG_2022)
cog_com = set(cog.loc[cog["TYPECOM"] == "COM", "COM"])  # the 34,955 communes of 2022

###1. Each old code appears only once (expected: 0)
print("\nDuplicated old codes:", df["code_ancien"].duplicated().sum()) #all good

###2. Every 2022 code exists in the COG (expected: 0)
print("2022 codes not found in the COG:", (~df["code_2022"].isin(cog_com)).sum()) #yep

###3. Every 2022 commune is in the table (expected: 0)
print("COG communes missing from the table:", len(cog_com - set(df["code_2022"]))) #yup

###4. How many codes actually change (communes merged since 2003)
print("Old codes that change:", (df["code_ancien"] != df["code_2022"]).sum()) #1763.

# -----------------------------------------------------------------------------
# 4. Save clean data
# -----------------------------------------------------------------------------

os.makedirs(os.path.dirname(passage_clean), exist_ok=True)  # create data/clean_data/ if needed
df.to_parquet(passage_clean, index=False)