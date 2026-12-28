import os
import pandas as pd

# Which median is best to fill the missing incomes: canton or departement? We take small villages whose income is known, hide it, guess it with the canton median, and compare with the truth.

df = pd.read_excel(os.path.join("data", "raw_data", "RFDU2002COM.xls"), sheet_name="D_UC", skiprows=6,
                   dtype={"COM": str, "CV": str, "DEP": str}, engine="calamine")
known = df[df["RFUCQ202"].notna()]
small = known[known["MEN99"] < 80]     # 50 to 80 households: the villages most like those with no income (fewer than 50)
print("Villages tested:", len(small))

for name, key in {"canton": "CV", "departement": "DEP"}.items():
    guess = small.apply(lambda v: known.loc[(known[key] == v[key]) & (known["COM"] != v["COM"]), "RFUCQ202"].median(), axis=1) #median of the other communes
    error = (guess - small["RFUCQ202"]).abs()
    print(f"{name} typical error: {error.median()} euros ({(error / small['RFUCQ202']).median()})") #department: 1,360.5 euros so 10%, canotn: 1,114.0 euros so 8% on average, abit better