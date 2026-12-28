import os
import duckdb
import pandas as pd

# CHECK: which commune codes does our SIRENE file use, those of 2022 or more recent ones?
#Idea: take the communes absorbed by another one. Do we still find establishments under their old code (not just bars all establishments, so even small communes are recorded)?

raw = os.path.join(os.getcwd(), "data", "raw_data")
sirene_stock_raw = os.path.join(raw, "stock-stocketablissement-parquet.parquet")
evenements_raw = os.path.join(raw, "v_mvt_commune_2026.csv")

###1. Communes absorbed since 2015 (B = old code, A = commune that absorbed it)
ev = pd.read_csv(evenements_raw, dtype=str)
fusions = ev[(ev["DATE_EFF"] >= "2015-01-01")
             & ev["MOD"].isin(["31", "32", "33"])
             & (ev["TYPECOM_AV"] == "COM") & (ev["TYPECOM_AP"] == "COM")
             & (ev["COM_AV"] != ev["COM_AP"])].drop_duplicates("COM_AV", keep="last")
fusions = pd.DataFrame({"code_b": fusions["COM_AV"], "annee_fusion": fusions["DATE_EFF"].str[:4]})
duckdb.register("fusions", fusions)

###2. Establishments still recorded under the old code B: open (A) and closed (F)
res = duckdb.sql(f"""
    SELECT f.annee_fusion, f.code_b,
           COUNT(e.siret)                                                     AS etab,
           COUNT(*) FILTER (WHERE e.etatAdministratifEtablissement = 'A')     AS ouverts,
           COUNT(*) FILTER (WHERE e.etatAdministratifEtablissement = 'F')     AS fermes
    FROM fusions AS f
    LEFT JOIN '{sirene_stock_raw}' AS e ON e.codeCommuneEtablissement = f.code_b
    GROUP BY f.annee_fusion, f.code_b
""").df()

###3. Summary by year of merger
bilan = res.groupby("annee_fusion").agg(
    communes_absorbees=("code_b", "count"),
    encore_presentes=("etab", lambda x: (x > 0).sum()),   # communes with at least one establishment under their old code
    etab_ouverts=("ouverts", "sum"),
    etab_fermes=("fermes", "sum"))
print(bilan) #in the end, btw 2022 and 2026, only 87 communes have been merged (so out of 34,955 that's 0.25% 

###4. Date of the file: last update of an establishment
print(duckdb.sql(f"SELECT MAX(dateDernierTraitementEtablissement) AS last_update FROM '{sirene_stock_raw}'"))