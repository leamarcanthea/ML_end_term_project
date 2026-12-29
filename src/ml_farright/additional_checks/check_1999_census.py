
import pandas as pd
 
# CHECK: are the 1999 census variables noisy in small communes? To run after 0_census_1999.py
#Quick remark: Bouët et al. (2024) and Berland et al. (2026) say that for old census (prior to 2000s) only 1 fourth of the communes population was selected, so very noisy with small villages.
 
raw = "data/raw_data/"
clean = "data/clean_data/"
 
df = pd.read_parquet(clean + "census_1999_per_commune.parquet")
df["size"] = pd.cut(df["population_1999"], [0, 100, 200, 500, 2000, 10000, 3000000], labels=["<100", "100-200", "200-500", "500-2,000", "2,000-10,000", ">10,000"])

age = pd.read_excel(raw + "pop-sexe-age-quinquennal6822.xlsx", sheet_name="COM_1999", header=13, dtype={"DR": str, "CR": str}, engine="calamine")

###1. Population in the sample, compared with the true population (INSEE counted everybody for the total)
corr = pd.read_parquet(clean + "correspondance_communes_2022.parquet")
age["code_insee"] = (age["DR"] + age["CR"]).map(dict(zip(corr["code_ancien"], corr["code_2022"])))
age["n_age"] = age.filter(like="ageq_rec").sum(axis=1)
df = df.merge(age.groupby("code_insee", as_index=False)["n_age"].sum(), on="code_insee", how="left")
df["error"] = 100 * (df["n_age"] - df["population_1999"]).abs() / df["population_1999"]
print("\n2. Median gap between the sample and the true population, in %:")
print(df.groupby("size", observed=True)["error"].median().round(1).to_string()) #of course bigger with smaller communes (11.1 for < 100, 6.4 for 100-200 etc)
 
###3. Extreme values: a rate of exactly 0% is rarely true, it often means that nobody was in the sample
print("\n3. Communes with exactly 0% (in % of the communes of each size):")
print((df.set_index("size")[["taux_chomage_1999", "part_diplome_sup_1999", "part_65p_1999"]] == 0).groupby(level=0, observed=True).mean().mul(100).round(1).to_string()) #noisy, we end up with 48.3% of the < 100 inhab communes with a 0% unemployement rate, then 21.8% for 100-200 inhab, etc
 
###4. Spread: if small communes are only noisier, the average stays similar but the standard deviation is much larger
print("\n4. Unemployment and higher education: average and standard deviation") #huge standard deviation for < 100 inhab, std decreasing with size more or less (although less true for the share of diplomas, and more std for biggest communes than for intermediates).
print(df.groupby("size", observed=True)[["taux_chomage_1999", "part_diplome_sup_1999"]].agg(["mean", "std"]).round(1).to_string())
print("\nCommunes per size:") #3803 communes under 100 inhab, 6102 between 6102
print(df["size"].value_counts().sort_index().to_string())