import os
import numpy as np
import pandas as pd
 
# Income in 2002 (before the closures): median declared income per consumption unit
# Output: one row per final commune, with income_2002, income_missing, log_income_2002 and population_1999
# Communes in the file are those of 1 January 2003, so no big issues with communes' fusions etc. Mainland France only :/ + only communes with at least 50 households covered.
 
 
# -----------------------------------------------------------------------------
# 0. Parameters
# -----------------------------------------------------------------------------
 
raw = os.path.join(os.getcwd(), "data", "raw_data")
clean = os.path.join(os.getcwd(), "data", "clean_data")
 
income_raw = os.path.join(raw, "RFDU2002COM.xls")  #Insee source: https://www.insee.fr/fr/statistiques/1893281 (U = per consumption unit)
corr_clean = os.path.join(clean, "correspondance_communes_2022.parquet") #corres table
income_clean = os.path.join(clean, "income_2002_per_commune.parquet") 
 
 
# -----------------------------------------------------------------------------
# 1. Load the data
# -----------------------------------------------------------------------------
 
df = pd.read_excel(income_raw, sheet_name="D_UC", skiprows=6, dtype={"COM": str, "CV": str}, engine="calamine")   # text, to keep the 0 of "01001", 'calamine' cause the excels are in old format (xls) & remove the title (rows: 6)
df = df[["COM", "CV", "PSDC99", "NBUC02", "RFUCQ202"]]
df.columns = ["COM", "canton", "population_1999", "n_units", "income"] #canton = code of the canton in 2003, n_units = number of consumption units, income = median, in euros
n_2003, n_missing_2003 = len(df), df["income"].isna().sum()  #no income > fewer than 50 households
 
 
# -----------------------------------------------------------------------------
# 2. Final commune codes
# -----------------------------------------------------------------------------
 
corr = pd.read_parquet(corr_clean)
vers_2022 = dict(zip(corr["code_ancien"], corr["code_2022"]))
df["code_insee"] = df["COM"].map(vers_2022)
print("Unknown codes:", df["code_insee"].isna().sum()) 
 
 
# -----------------------------------------------------------------------------
# 3. One row per final commune
# -----------------------------------------------------------------------------
#Medians can't be summed: for merged communes, we take their average, weighted by the number of consumption units. This is an approximation of the true median. If A has an income and B doesn't, the final commune A+B simply gets A's income: nothing is filled in at this stage.
 
df["income_x_units"] = df["income"] * df["n_units"]
canton = df.sort_values("population_1999", ascending=False).groupby("code_insee")["canton"].first()  #canton of the most populated commune   
df = df.groupby("code_insee")[["population_1999", "n_units", "income_x_units"]].sum(min_count=1) 
df["canton"] = canton
df["income_2002"] = df["income_x_units"] / df["n_units"]
 
df = df[["income_2002", "population_1999", "canton"]].reindex(sorted(set(corr["code_2022"]))) #Add the final communes that are not in the file (overseas, communes created after 2003)
df = df.rename_axis("code_insee").reset_index()
 
###Missing incomes BEFORE any replacement
mainland = ~df["code_insee"].str.startswith("97")
print("\nMissing incomes, mainland, before any replacement:")
print("  > 2003 communes: ", n_missing_2003, "out of", n_2003, f"({n_missing_2003 / n_2003})") #5867 out of 36554 (16.1%), quite a huge portion
print("  > final communes:", df.loc[mainland, "income_2002"].isna().sum(), "out of", mainland.sum(), f"({df.loc[mainland, 'income_2002'].isna().mean()})") #5520 out of 34739 (15.9%)
 
 
# -----------------------------------------------------------------------------
# 4. Replace the missing incomes (AFTER the communes have been merged)
# -----------------------------------------------------------------------------
 
###1. Dummy: 1 if the income is not known
df["income_missing"] = df["income_2002"].isna().astype(int)
 
###2. Fill with the median of the canton (closer to the true income than the departement: see check_income_filling.py)
overseas = df["code_insee"].str.startswith("97") #no data at all, so we leave it empty (a mainland median would be a bad proxy)
dep = df["code_insee"].str[:2]
filled = df["income_2002"].fillna(df.groupby("canton")["income_2002"].transform("median"))
print(df.loc[df["canton"].isna() & ~overseas, ["code_insee", "income_2002"]].to_string()) #30 communes for which no canton (overseas exlcuded)
filled = filled.fillna(df.groupby(dep)["income_2002"].transform("median")) # the few communes with no canton in the file: departement
df["log_income_2002"] = np.log(filled) #this is the variable for the model (empty overseas only); income_2002 keeps all its missing values
df = df.drop(columns="canton")
 
 
# -----------------------------------------------------------------------------
# 5. Checks
# -----------------------------------------------------------------------------
 
print("\nCommunes:", len(df), "| duplicates:", df["code_insee"].duplicated().sum()) #34868, 0
print("Income missing:", df["income_missing"].sum(), f"({df['income_missing'].mean()}), of which overseas:", (df["income_missing"] == 1)[overseas].sum()) #5649 (16.2%), 129
print("Population 1999 missing:", df["population_1999"].isna().sum(), "of which overseas:", df.loc[overseas, "population_1999"].isna().sum()) #159, 129
known = df["population_1999"].notna()
print("Share of the (mainland) population without income:", f"{df.loc[known & (df['income_missing'] == 1), 'population_1999'].sum() / df['population_1999'].sum()}") #0.8%
print("Log income still empty:", df["log_income_2002"].isna().sum(), "of which overseas:", df.loc[overseas, "log_income_2002"].isna().sum()) #129, 129
print("\nIncome in 2002, in euros:")
print(df["income_2002"].describe().round(0)) #14426.0 on average, median: 14003.0
 
 
# -----------------------------------------------------------------------------
# 6. Save clean data
# -----------------------------------------------------------------------------
 
df.to_parquet(income_clean, index=False)