import os
import urllib.request
import pandas as pd
from pyproj import Transformer #converts coordinates
from scipy.spatial import cKDTree #finds the nearest point quickly

#BPE 2021 (geolocated): facilities on 1 January 2021, one row per facility.
#Output: one row per commune, with (A) cultural and indoor sports places and (B) distances to major services.
#Bars and restaurants are not here: they come from SIRENE (0_SIREN_clean.py).


# -----------------------------------------------------------------------------
# 0. Parameters
# -----------------------------------------------------------------------------

raw = os.path.join(os.getcwd(), "data", "raw_data")
clean = os.path.join(os.getcwd(), "data", "clean_data")

bpe_raw = os.path.join(raw, "bpe21_ensemble_xy.csv")                       
mairies_raw = os.path.join(raw, "communes_coordinates.json") #coordinates of the town halls (API Geo)
mairies_url = "https://geo.api.gouv.fr/communes?fields=code,mairie,centre"
corr_clean = os.path.join(clean, "correspondance_communes_2022.parquet")   #get the 2022 COG code for communes
bpe_clean = os.path.join(clean, "bpe_per_commune.parquet")

###1. Places where people can meet: BPE code -> variable name, in two groups. Indoor only: pitches, tennis, hiking trails etc are left out
places = {"culture": {"F303": "cinema",
                      "F305": "music_school",
                      "F307": "library",
                      "F312": "exhibition",  # exhibitions, museums...
                      "F315": "performing_arts"},
          "sport": {"F112": "specialised_hall",
                    "F114": "combat_hall",  # martial arts, boxing...
                    "F116": "nonspecialised_hall", # the closest to a multi-purpose hall
                    "F119": "bowling",
                    "F120": "fitness_room",
                    "F121": "gymnasium"}}

###2. Services for which we compute the distance: train stations only. Maternity, emergency (road time) and high schools (all types) come from public_services_clean.py
services = {"station": ["E107", "E108", "E109"]}  # national, regional, local train stations

###3. Coordinate system used by the BPE in each zone (x and y in metres)
projections = {"metro": 2154, "corsica": 2154, "971": 5490, "972": 5490, "973": 2972, "974": 2975}   #Mayotte (976): no coordinates in the BPE :/


# -----------------------------------------------------------------------------
# 1. Load the data
# -----------------------------------------------------------------------------

###1. BPE: only the columns we need, codes as text
bpe = pd.read_csv(bpe_raw, sep=";", dtype=str, usecols=["DEPCOM", "TYPEQU", "LAMBERT_X", "LAMBERT_Y"])
bpe["x"] = pd.to_numeric(bpe["LAMBERT_X"])
bpe["y"] = pd.to_numeric(bpe["LAMBERT_Y"])

###2.Final commune code
corr = pd.read_parquet(corr_clean)
vers_2022 = dict(zip(corr["code_ancien"], corr["code_2022"]))
bpe["code_insee"] = bpe["DEPCOM"].map(vers_2022)
print("BPE rows with an unknown commune code (expected: 0):", bpe["code_insee"].isna().sum())

###3. Final table: one row per commune, we will add the indicators to it
df = pd.DataFrame({"code_insee": sorted(corr["code_2022"].unique())})


# -----------------------------------------------------------------------------
# 2. (A) Number of cultural and indoor sports places in 2021
# -----------------------------------------------------------------------------

for group, types in places.items():
    ###1. One column per type of place (commune not in the BPE = no such place: 0)
    for code, name in types.items():
        n = bpe[bpe["TYPEQU"] == code].groupby("code_insee").size()
        df[f"n_{name}_2021"] = df["code_insee"].map(n).fillna(0).astype(int)

    ###2. Total of the group (n_culture_2021, n_sport_2021)
    df[f"n_{group}_2021"] = df[[f"n_{name}_2021" for name in types.values()]].sum(axis=1)

# BEWERE in a linear model, use EITHER the 2 groups OR the types, never both
#The numbers per 1,000 inhabitants will be computed later, once we have the population (census)


# -----------------------------------------------------------------------------
# 3. (B) Distance from each commune to the nearest service, in km
# -----------------------------------------------------------------------------
# si we measure the distance as a sraight-line distance from the town hall, like Coldefy et al. (2011),Combier et al. (2013). Geographic centre if the town hall is unknown).

###1. Coordinates of the communes (longitude, latitude)
if not os.path.exists(mairies_raw):
    urllib.request.urlretrieve(mairies_url, mairies_raw)  

communes = pd.read_json(mairies_raw, dtype={"code": str})
point = communes["mairie"].fillna(communes["centre"])  
communes["lon"] = [p["coordinates"][0] for p in point]
communes["lat"] = [p["coordinates"][1] for p in point]
communes["code_insee"] = communes["code"].map(vers_2022)
communes = communes[communes["code_insee"] == communes["code"]] # only the final communes
df = df.merge(communes[["code_insee", "lon", "lat"]], on="code_insee", how="left", validate="one_to_one")
print("Communes without coordinates :", df["lon"].isna().sum()) #0 so great.

###2. Zone of each commune and facility: we never look for a service on the other side of an ocean
def zone(code):
    z = code.str[:3].where(code.str.startswith("97"), "metro")     # "971", "972"... or "metro"
    return z.where(~code.str[:2].isin(["2A", "2B"]), "corsica")    # Corsica is an island too: otherwise its nearest station could be in Nice

df["zone"] = zone(df["code_insee"])
bpe["zone"] = zone(bpe["code_insee"])

gares = bpe[bpe["TYPEQU"].isin(services["station"])]
print("CHECK: stations in the BPE:", len(gares), "| with no coordinates (ignored):", gares["x"].isna().sum(), "| in Corsica:", (gares["zone"] == "corsica").sum()) #2,925 stations, not just SNCF cause 63 in Corsica. 0 commune with no coordinates

###3. For each zone and each service: distance to the nearest one
for service in services:
    df[f"dist_{service}"] = float("nan")

for z, epsg in projections.items():
    com = df[(df["zone"] == z) & df["lon"].notna()]
    x, y = Transformer.from_crs(4326, epsg, always_xy=True).transform(com["lon"].values, com["lat"].values) # degrees -> metres, like the BPE

    for service, types in services.items():
        fac = bpe[(bpe["zone"] == z) & bpe["TYPEQU"].isin(types) & bpe["x"].notna()]
        if len(fac) == 0:
            continue  # no such service in this zone (ex: no train station overseas): NaN
        dist, _ = cKDTree(fac[["x", "y"]].values).query(list(zip(x, y)))
        df.loc[com.index, f"dist_{service}"] = dist / 1000  # metres -> km

df = df.drop(columns=["lon", "lat", "zone"])


# -----------------------------------------------------------------------------
# 4. Controls
# -----------------------------------------------------------------------------

print("\nCommunes:", len(df), "| duplicates:", df["code_insee"].duplicated().sum()) #0 duplicates, 34846 communes, all good thank god.
print("\nPlaces: total number, and number of communes with at least one:")
cols = [c for c in df.columns if c.startswith("n_")]
print(pd.DataFrame({"total": df[cols].sum(), "communes": (df[cols] > 0).sum()}))
print("\nDistances in km:")
print(df[[f"dist_{s}" for s in services]].describe().round(1)) #average: 10.2, median: 8.4, std: 7.8
print("\nMissing distances:")
print(df[[f"dist_{s}" for s in services]].isna().sum()) #129 = exactly the nb of DROM communes, no train station there so expected. 489 if there is no Corsican station either (129 + 360 communes in Corsica)


# -----------------------------------------------------------------------------
# 5. Save clean data
# -----------------------------------------------------------------------------

df.to_parquet(bpe_clean, index=False)