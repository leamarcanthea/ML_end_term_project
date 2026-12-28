import os
import pandas as pd

# CHECK: do the access variables we keep from public_services_clean.py look plausible? (mainland only)

folder = os.path.join(os.getcwd(), "data", "clean_data", "public_services")
text = {"code_insee": str, "dep": str}
urg = pd.read_csv(os.path.join(folder, "emergency_access_2015_2019.csv"), dtype=text)
mat = pd.read_csv(os.path.join(folder, "maternity_access_2000_2008_2017.csv"), dtype=text)
lyc = pd.read_csv(os.path.join(folder, "lycee_distance_2012_2021.csv"), dtype=text)

df = urg[["code_insee", "libelle", "time_ed_or_smur_2015", "time_ed_or_smur_2019", "time_ed_or_smur_change_2015_2019"]]
df = df.merge(mat[["code_insee", "time_mat_2000", "time_mat_2017", "km_mat_2017", "time_mat_change_2000_2017"]], on="code_insee", validate="one_to_one")
df = df.merge(lyc[["code_insee", "km_lycee_2012", "km_lycee_2021", "km_lycee_change_2012_2021"]], on="code_insee", validate="one_to_one")
df = df[~df["code_insee"].str.startswith("97")]
print("Mainland communes:", len(df)) #34,717

###1. Missing values, and distribution
variables = [c for c in df.columns if c not in ["code_insee", "libelle"]]
print("\nMissing values:")
print(df[variables].isna().sum()) ##btw 16 and 7 misisng values
print("\nDistribution (minutes for time_, km for km_):") ##23 minutes to emergency care (both time periods), from 26 to 29 between 2000 and 2017 for maternity on average, so on average 2.6 minutes more, no much change for high shcools (10 minutes)
print(df[variables].describe().T.round(1).to_string()) 

###2. Communes with no travel time: which ones?
no_time = df[["time_ed_or_smur_2019", "time_mat_2017"]].isna().any(axis=1)
print("\nCommunes with a missing time:")
print(df.loc[no_time, ["code_insee", "libelle", "time_ed_or_smur_2019", "time_mat_2017"]].head(30).to_string(index=False)) #mostly communes in islands (île-Molène, île-de-batz, etc). Not suprising, as then no road to mainland i suppose

###3. Is the average speed realistic? (expected: roughly 30 to 90 km/h)
speed = df["km_mat_2017"] / (df["time_mat_2017"] / 60)
print("\nSpeed to the nearest maternity, km/h:") 
print(speed[df["time_mat_2017"] > 0].describe().round(1)) #49km per hour on average, so that's realistic !!!!!

###4. How many communes got further away, or closer?
for c in ["time_ed_or_smur_change_2015_2019", "time_mat_change_2000_2017", "km_lycee_change_2012_2021"]:
    print(f"\n{c}: further {(df[c] > 0).sum()} | same {(df[c] == 0).sum()} | closer {(df[c] < 0).sum()}")
    print(df.reindex(df[c].abs().sort_values(ascending=False).index)[["code_insee", "libelle", c]].head(5).to_string(index=False)) #the 5 largest changes. 
    
    
#In the end, we shouldn't include the change in time of these indicators (maybe just for the maternity) as there is not much change on average 