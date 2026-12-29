"""
Public services by commune (COG 2022): from the raw files in data/raw_data/public_services/
to one clean table per service in data/clean_data/public_services/.

What was asked, and the variable that answers it:
  1. Number of primary schools; a school closure between 2012 and 2021
        -> primary_schools_2012_2021.csv   (schools_Y, closures_Y, lost_last_school)
  2. GP accessibility (APL), level and change
        -> gp_access_apl_2015_2022.csv     (apl_Y, apl_change_2015_2021, underserved_Y)
  3. Time to the nearest emergency unit
        -> emergency_access_2015_2019.csv  (time_ed_or_smur_Y, over_30min_Y)
  4. Time to the nearest maternity ward
        -> maternity_access_2000_2008_2017.csv (time_mat_Y, over_45min_Y)
  5. Distance to the nearest lycée
        -> lycee_distance_2012_2021.csv    (km_lycee_Y, km_lycee_gt_Y, km_lycee_pro_Y)
  6. Distance to the nearest train station
        -> station_distance_2015_2021.csv  (km_station_Y, km_station_incl_unlisted_Y)
  7. Presence of a France Services centre before 2022
        -> france_services.csv             (france_services_before_2022)
  + commune_points_cog2022.csv: the town-hall point of each commune, used for all distances.

Every table has one row per commune of 1 January 2022 (34,955 rows, key code_insee),
like the other clean files of the project. Codes of other years are converted with
the INSEE passage table (passage_2003_2022.parquet, built by passage_2003_22.py), and
Paris/Lyon/Marseille arrondissements are mapped to the city (same rules as SIREN_clean.py).

Run from the project root, after COG_clean.py and passage_2003_22.py:
    uv run python src/ml_farright/public_services_clean.py
"""
import json
import os
import re
import unicodedata

import numpy as np
import pandas as pd


# -----------------------------------------------------------------------------
# 0. Parameters
# -----------------------------------------------------------------------------

raw = os.path.join(os.getcwd(), "data", "raw_data", "public_services")
clean = os.path.join(os.getcwd(), "data", "clean_data", "public_services")
os.makedirs(clean, exist_ok=True)

COG_2022 = os.path.join(os.getcwd(), "data", "clean_data", "COG_2022_INSEE.parquet")              # official list of communes, 2022
passage_2003_2022 = os.path.join(os.getcwd(), "data", "clean_data", "correspondance_communes_2022.parquet")  # any commune code -> final code

###0. Raw files (sources in data/raw_data/public_services/README.md)
schools_open_raw = os.path.join(raw, "education_etablissements_ouverts.csv")     # Education nationale: schools open today
schools_closed_raw = os.path.join(raw, "education_etablissements_fermes.csv")    # Education nationale: closed schools (RAMSESE)
apl_raw = os.path.join(raw, "drees_apl_medecins_generalistes_2015_2022.xlsx")     # DREES: APL to GPs, one sheet per year
urgences_raw = {2015: os.path.join(raw, "drees_soins_urgents_2015.xls"),          # DREES-DGOS: access to emergency care
                2019: os.path.join(raw, "drees_soins_urgents_2019.xlsx")}
maternites_raw = {y: os.path.join(raw, f"drees_maternites_metric_{y}.xlsx") for y in (2000, 2008, 2017)}  # DREES: nearest maternity
gares_freq_raw = os.path.join(raw, "sncf_frequentation_gares_2015_2024.csv")      # SNCF: passengers per station and year
gares_list_raw = os.path.join(raw, "sncf_gares_de_voyageurs.csv")                 # SNCF: current stations with coordinates
fs_raw = os.path.join(raw, "anct_france_services_20261217.csv")                   # ANCT: France Services centres
communes_2026_raw = os.path.join(raw, "communes_france_2026.csv")                 # town-hall coordinates (2026 communes)
etalab_raw = os.path.join(raw, "etalab_decoupage_administratif_communes_2026.json")  # 2026 communes and the codes they absorbed

###1. Years
years_schools = list(range(2012, 2022))   # school years (rentrée) 2012 to 2021
years_lycee = [2002] + years_schools      # high schools: we add 2002-2003 (= open on 1 January 2003), like the bars and the primary schools (in 0_school_closure.py)
years_apl = [2015, 2016, 2017, 2018, 2019, 2021]  # DREES editions (no 2020 edition)
years_gares = list(range(2015, 2022))     # SNCF ridership starts in 2015

###2. School types (nature codes of the Education nationale)
nature_primary = range(101, 170)          # 101-169: maternelle, élémentaire/primaire, specialised... (170 = no permanent pupils, excluded)
nature_lycee_all = [300, 301, 302, 306, 307, 315, 320]          # LEGT, techno, general, polyvalent, agricultural, experimental, vocational
nature_lycee_gt = [300, 301, 302, 306, 307, 315, 335]           # offering general/technological courses (335 = GT section in a LP)
nature_lycee_pro = [320, 306, 307, 334]                         # offering vocational courses (334 = vocational section in a lycée)

###3. Thresholds
apl_underserved = 2.5      # DREES: under-served commune if APL <= 2.5 consultations per year per inhabitant
emergency_far = 30         # minutes (government target: emergency care within 30 minutes)
maternity_far = 45         # minutes (DREES threshold)


# -----------------------------------------------------------------------------
# 1. Common tools
# -----------------------------------------------------------------------------

###1. Get the 2022 geography + our fusions.
cog = pd.read_parquet(COG_2022)
communes = (cog.loc[cog["TYPECOM"] == "COM", ["COM", "LIBELLE", "DEP"]]
            .rename(columns={"COM": "code_insee", "LIBELLE": "libelle", "DEP": "dep"})
            .reset_index(drop=True))
cog_com = set(communes["code_insee"])
arm = cog[cog["TYPECOM"] == "ARM"]
arm_vers_commune = dict(zip(arm["COM"], arm["COMPARENT"]))      # Paris, Lyon, Marseille arrondissements -> city
passage = pd.read_parquet(passage_2003_2022)
vers_2022 = dict(zip(passage["code_ancien"], passage["code_2022"]))
communes = pd.DataFrame({"code_insee": sorted(set(passage["code_2022"]))}).merge(communes, on="code_insee", how="left")  # our 34,846 final communes
communes["dep"] = communes["dep"].fillna(communes["code_insee"].str[:2])  # the few communes created after 2022
cog_com = set(communes["code_insee"])

def to_2022(code):
    """Any commune code (2003 to 2026) -> commune of 1 January 2022, or NaN (overseas collectivities, invalid codes)."""
    if not isinstance(code, str):
        return np.nan
    code = code.strip().zfill(5)
    if code in cog_com:            # also covers communes that absorbed others after 2022: they kept their 2022 code
        return code
    if code in arm_vers_commune:
        return arm_vers_commune[code]
    return vers_2022.get(code, np.nan)


def per_commune(df, cols, weight):
    """Several source rows can fall in the same 2022 commune (mergers since the source year):
    population-weighted mean of the given columns (simple mean if the weights are all 0).
    Returns one row per code_insee."""
    g = df["code_insee"]
    out = {}
    for c in cols:
        ok = df[c].notna()
        w = df[weight].fillna(0).where(ok, 0)
        sum_w = w.groupby(g).sum()
        sum_wv = (df[c].fillna(0) * w).groupby(g).sum()
        simple = df[c].groupby(g).mean()                                   # mean of non-missing values
        out[c] = (sum_wv / sum_w.where(sum_w > 0)).fillna(simple)          # missing when no value at all
    return pd.DataFrame(out)


def to_xyz(lat, lon):
    """Latitude/longitude -> points on the unit sphere (to compute great-circle distances)."""
    la, lo = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float))
    return np.c_[np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]


def nearest_km(points_lat, points_lon, targets_lat, targets_lon, chunk=2000):
    """For each point, straight-line (great-circle) distance in km to the nearest target."""
    P, T = to_xyz(points_lat, points_lon), to_xyz(targets_lat, targets_lon)
    best = np.empty(len(P))
    for i in range(0, len(P), chunk):
        best[i:i + chunk] = (P[i:i + chunk] @ T.T).max(axis=1)      # largest cosine = nearest target
    return np.round(2 * 6371.0 * np.arcsin(np.sqrt(np.clip(2 - 2 * best, 0, 4)) / 2), 2)


def school_year_open(d_open, d_close, year):
    """Open in school year Y: opened before 1 October Y and not closed before 1 October Y
    (most closures are dated 31 August, so a school closed on 31/08/2015 is missing from 2015)."""
    cut = pd.Timestamp(f"{year}-10-01")
    return (d_open < cut) & (d_close.isna() | (d_close >= cut))


def save(df, name):
    df.to_csv(os.path.join(clean, name), index=False)
    print(f"  saved {name}: {df.shape[0]} rows, {df.shape[1]} columns")


###2. Town-hall point of each 2022 commune (used for all distances)
pts_2026 = pd.read_csv(communes_2026_raw, dtype=str)
pts_2026["lat"] = pd.to_numeric(pts_2026["latitude_mairie"])
pts_2026["lon"] = pd.to_numeric(pts_2026["longitude_mairie"])
pts_2026 = pts_2026.set_index("code_insee")

# 95 communes of 2022 merged into another commune between 2023 and 2026: they are not in the 2026 file.
# The Etalab reference file says which 2026 commune absorbed them; they get that commune's town hall.
etalab = json.load(open(etalab_raw, encoding="utf-8"))
absorbe_par = {}
for x in etalab:
    if x["type"] == "commune-actuelle":
        for ancien in x.get("anciensCodes", []):
            absorbe_par.setdefault(ancien, x["code"])
    elif x["type"] in ("commune-deleguee", "commune-associee"):
        absorbe_par.setdefault(x["code"], x["chefLieu"])

points = communes.copy()
points["merged_after_2022"] = (~points["code_insee"].isin(pts_2026.index)).astype(int)
point_code = points["code_insee"].where(points["merged_after_2022"] == 0, points["code_insee"].map(absorbe_par))
points["lat"] = point_code.map(pts_2026["lat"])
points["lon"] = point_code.map(pts_2026["lon"])
points["point_source"] = np.where(points["merged_after_2022"] == 0, "town hall",
                                  "town hall of the commune that absorbed it after 2022")
points.loc[points["lat"].isna(), "point_source"] = "none"
points["population_2026_file"] = pd.to_numeric(points["code_insee"].map(pts_2026["population"]))
has_point = points["lat"].notna()


# -----------------------------------------------------------------------------
# 2. Primary schools: number of schools per school year, closures 2012-2021
# -----------------------------------------------------------------------------
print("\n2. Primary schools")

###1. Load and stack open and closed schools (same columns)
O = pd.read_csv(schools_open_raw, sep=";", dtype=str)
F = pd.read_csv(schools_closed_raw, sep=";", dtype=str)
etab = pd.concat([
    pd.DataFrame({"uai": O["Numéro d'UAI"], "nom": O["Appellation officielle"],
                  "nature": O["Code nature de l'UAI"].astype(int), "nature_lib": O["Libellé de la nature de l'UAI"],
                  "secteur": O["Secteur"], "code_source": O["Code INSEE de la commune"], "cp": O["Adresse : code postal"],
                  "adresse": O["Adresse : désignation de la voie"], "lat": O["Latitude WGS84"], "lon": O["Longitude WGS84"],
                  "d_open": O["Date de rentrée pédagogique"], "d_close": None}),     # opening date of open schools
    pd.DataFrame({"uai": F["numero_uai"], "nom": F["appellation_officielle"],
                  "nature": F["nature_uai"].astype(int), "nature_lib": F["nature_uai_libe"],
                  "secteur": None, "code_source": F["code_commune"], "cp": F["code_postal_uai"],
                  "adresse": F["adresse_uai"], "lat": F["latitude"], "lon": F["longitude"],
                  "d_open": F["date_ouverture"], "d_close": F["date_fermeture"]}),
], ignore_index=True)
etab["d_open"] = pd.to_datetime(etab["d_open"], errors="coerce")
etab["d_close"] = pd.to_datetime(etab["d_close"], errors="coerce")
etab[["lat", "lon"]] = etab[["lat", "lon"]].apply(pd.to_numeric, errors="coerce")
etab["code_insee"] = etab["code_source"].map(to_2022)

###2. Missing commune code: use the postal code when it belongs to a single 2022 commune
cp_unique = (pts_2026.reset_index().assign(cp=lambda d: d["code_postal"].str.zfill(5))
             .groupby("cp")["code_insee"].agg(lambda s: s.iloc[0] if s.nunique() == 1 else np.nan))
manque = etab["code_insee"].isna() & etab["code_source"].isna()
etab.loc[manque, "code_insee"] = etab.loc[manque, "cp"].map(cp_unique).map(to_2022)

###3. Primary schools open in each school year
prim = etab[etab["nature"].isin(nature_primary) & etab["code_insee"].notna()].copy()
for y in range(years_schools[0] - 2, years_schools[-1] + 2):          # 2010 to 2022, to see openings around the period
    prim[f"o{y}"] = school_year_open(prim["d_open"], prim["d_close"], y)
n_schools = pd.DataFrame({y: prim.groupby("code_insee")[f"o{y}"].sum() for y in range(years_schools[0] - 1, years_schools[-1] + 1)})
n_schools = n_schools.reindex(communes["code_insee"]).fillna(0).astype(int)

###4. Closures: open in Y-1, not open in Y, with a closure date
prim["closure_year"] = np.nan
prim["opening_year"] = np.nan
for y in years_schools:
    prim.loc[prim[f"o{y - 1}"] & ~prim[f"o{y}"] & prim["d_close"].notna(), "closure_year"] = y
for y in range(years_schools[0] - 1, years_schools[-1] + 2):
    prim.loc[~prim[f"o{y - 1}"] & prim[f"o{y}"], "opening_year"] = y

closures = prim[prim["closure_year"].notna()].copy()
closures["closure_year"] = closures["closure_year"].astype(int)
closures["schools_before"] = [n_schools.at[c, y - 1] for c, y in zip(closures["code_insee"], closures["closure_year"])]
closures["schools_after"] = [n_schools.at[c, y] for c, y in zip(closures["code_insee"], closures["closure_year"])]
openings = prim.loc[prim["opening_year"].notna(), ["code_insee", "uai", "opening_year"]]


def closure_type(row):
    """Last school of the commune / replaced by a new school (merger maternelle + élémentaire, rebuild) / commune keeps another school."""
    if row["schools_after"] == 0:
        return "last school in commune"
    new = openings[(openings["code_insee"] == row["code_insee"]) & (openings["uai"] != row["uai"])
                   & openings["opening_year"].between(row["closure_year"] - 1, row["closure_year"] + 1)]
    return "replaced by a new school in commune (+-1 year)" if len(new) else "commune keeps another school"


closures["closure_type"] = closures.apply(closure_type, axis=1)

###5. One row per commune
schools = communes.copy()
for y in years_schools:
    schools[f"schools_{y}"] = schools["code_insee"].map(n_schools[y])
for y in years_schools:
    schools[f"closures_{y}"] = schools["code_insee"].map(closures[closures["closure_year"] == y].groupby("code_insee").size()).fillna(0).astype(int)
schools["closures_2012_2021"] = schools[[f"closures_{y}" for y in years_schools]].sum(axis=1)
schools["any_closure_2012_2021"] = (schools["closures_2012_2021"] > 0).astype(int)
last = closures[closures["closure_type"] == "last school in commune"].groupby("code_insee")["closure_year"].min()
schools["lost_last_school"] = schools["code_insee"].isin(last.index).astype(int)
schools["year_lost_last_school"] = schools["code_insee"].map(last).astype("Int64")
schools["has_school_2021_if_lost"] = np.where(schools["lost_last_school"] == 1, (schools["schools_2021"] > 0).astype(int), np.nan)
save(schools, "primary_schools_2012_2021.csv")
save(closures[["uai", "nom", "nature_lib", "code_insee", "d_open", "d_close", "closure_year", "closure_type",
               "schools_before", "schools_after", "adresse", "lat", "lon"]]
     .rename(columns={"nom": "name", "nature_lib": "school_type", "d_open": "opening_date", "d_close": "closure_date",
                      "lat": "latitude", "lon": "longitude", "adresse": "address"})
     .sort_values(["closure_year", "code_insee"]), "primary_school_closures_2012_2021.csv")


# -----------------------------------------------------------------------------
# 3. GP accessibility (APL), DREES "méthode concertée V2"
# -----------------------------------------------------------------------------
print("\n3. GP accessibility (APL)")

apl_years = []
for y in years_apl:
    first_row = 12 if y == 2021 else 10              # the 2021 sheet has two more title rows
    d = pd.read_excel(apl_raw, sheet_name=f"APL_{y}", header=None, skiprows=first_row,
                      dtype={0: str}, engine="calamine").iloc[:, :6]
    d.columns = ["code", "nom", "apl", "apl65", "pop_std", "pop"]   # APL all GPs, APL GPs <= 65, standardised and total population
    d = d[d["code"].str.match(r"^\w{5}$", na=False)].copy()       # drop notes at the bottom of the sheet
    d[["apl", "apl65", "pop_std", "pop"]] = d[["apl", "apl65", "pop_std", "pop"]].apply(pd.to_numeric, errors="coerce")
    d["code_insee"] = d["code"].map(to_2022)
    d = d[d["code_insee"].notna() & d["apl"].notna()]
    apl_years.append(per_commune(d, ["apl", "apl65"], "pop_std").add_suffix(f"_{y}"))   # each edition: its own year's communes

apl = communes.merge(pd.concat(apl_years, axis=1).round(3), left_on="code_insee", right_index=True, how="left")
apl = apl[["code_insee", "libelle", "dep"] + [f"apl_{y}" for y in years_apl] + [f"apl65_{y}" for y in years_apl]]
apl["apl_change_2015_2021"] = (apl["apl_2021"] - apl["apl_2015"]).round(3)
apl["apl_pct_change_2015_2021"] = ((apl["apl_2021"] / apl["apl_2015"] - 1) * 100).round(1)
for y in (2015, 2021):
    apl[f"underserved_{y}"] = (apl[f"apl_{y}"] <= apl_underserved).where(apl[f"apl_{y}"].notna()).astype("Int64")
apl["became_underserved_2015_2021"] = ((apl["apl_2015"] > apl_underserved) & (apl["apl_2021"] <= apl_underserved)) \
    .where(apl["apl_2015"].notna() & apl["apl_2021"].notna()).astype("Int64")
save(apl, "gp_access_apl_2015_2022.csv")


# -----------------------------------------------------------------------------
# 4. Emergency care: road time to the nearest emergency department or SMUR (DREES-DGOS)
# -----------------------------------------------------------------------------
print("\n4. Emergency care")

urg_years = []
for y, f in urgences_raw.items():
    d = pd.read_excel(f, sheet_name=1, header=5, dtype={"Code commune Insee": str}, engine="calamine").iloc[:, 1:]
    pop_col = [c for c in d.columns if str(c).startswith("Population")][0]
    d = d.rename(columns={"Code commune Insee": "code", pop_col: "pop"})
    d = d[d["code"].notna()].copy()
    for c in ["tps_SU_SMUR", "tps_SU_SMUR_MCS", "tps_ycheli", "pop", "SU", "SMUR"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["code_insee"] = d["code"].map(to_2022)
    print(y, "unknown codes, dropped:", d.loc[d["code_insee"].isna(), "code"].tolist()) #none in 2015 or 2019
    d = d[d["code_insee"].notna()]
    t = per_commune(d, ["tps_SU_SMUR", "tps_SU_SMUR_MCS", "tps_ycheli"], "pop").round(1)
    t.columns = [f"time_ed_or_smur_{y}", f"time_ed_smur_or_mcs_{y}", f"time_incl_helicopters_{y}"]
    t[f"has_emergency_dept_{y}"] = d.groupby("code_insee")["SU"].max().astype("Int64")   # facility in the commune: maximum
    t[f"has_smur_{y}"] = d.groupby("code_insee")["SMUR"].max().astype("Int64")
    t[f"population_{y}_file"] = d.groupby("code_insee")["pop"].sum().astype("Int64")
    urg_years.append(t)

urg = communes.merge(pd.concat(urg_years, axis=1), left_on="code_insee", right_index=True, how="left")
urg["time_ed_or_smur_change_2015_2019"] = (urg["time_ed_or_smur_2019"] - urg["time_ed_or_smur_2015"]).round(1)
for y in urgences_raw:
    urg[f"over_{emergency_far}min_{y}"] = (urg[f"time_ed_or_smur_{y}"] > emergency_far).where(urg[f"time_ed_or_smur_{y}"].notna()).astype("Int64")
urg[f"became_over_{emergency_far}min"] = ((urg["time_ed_or_smur_2015"] <= emergency_far) & (urg["time_ed_or_smur_2019"] > emergency_far)) \
    .where(urg["time_ed_or_smur_2015"].notna() & urg["time_ed_or_smur_2019"].notna()).astype("Int64")
urg["lost_emergency_dept"] = ((urg["has_emergency_dept_2015"] == 1) & (urg["has_emergency_dept_2019"] == 0)).astype("Int64")
save(urg, "emergency_access_2015_2019.csv")


# -----------------------------------------------------------------------------
# 5. Maternity wards: road time and distance to the nearest maternity (DREES, Metric)
# -----------------------------------------------------------------------------
print("\n5. Maternity wards")

# Weights for communes merged after 2016: 2014 population of the APL 2016 edition (same geography)
w16 = pd.read_excel(apl_raw, sheet_name="APL_2016", header=None, skiprows=10, dtype={0: str}, engine="calamine").iloc[:, [0, 5]]
w16.columns = ["code", "pop"]
w16 = w16[w16["code"].str.match(r"^\w{5}$", na=False)].set_index("code")["pop"]

mat_years = []
for y, f in maternites_raw.items():
    for sheet, tag in [("Distances maternités", "mat"), ("Distances maternités types 3", "mat3")]:
        d = pd.read_excel(f, sheet_name=sheet, dtype={"COMR": str, "COME_Mater": str}, engine="calamine")
        for c in ["HC_Mater", "Temps_moy_Mater", "KM_Mater"]:
            d[c] = pd.to_numeric(d[c], errors="coerce")
            d.loc[d[c] >= 9999, c] = np.nan   #9999 = no route could be computed
        d["code_insee"] = d["COMR"].map(to_2022)
        print(y, tag, "unknown codes, dropped:", d.loc[d["code_insee"].isna(), "COMR"].tolist()) #none in all 3 years
        d["pop"] = pd.to_numeric(d["COMR"].map(w16), errors="coerce")
        d = d[d["code_insee"].notna()]
        t = per_commune(d, ["Temps_moy_Mater", "HC_Mater", "KM_Mater"], "pop").round(1)
        t.columns = [f"time_{tag}_{y}", f"time_offpeak_{tag}_{y}", f"km_{tag}_{y}"]
        if tag == "mat":
            t[f"has_maternity_{y}"] = d["Temps_moy_Mater"].eq(0).groupby(d["code_insee"]).any().astype(int)
        mat_years.append(t)

mat = communes.merge(pd.concat(mat_years, axis=1), left_on="code_insee", right_index=True, how="left")
mat = mat.drop(columns=[c for c in mat.columns if c.startswith("time_offpeak_mat3")])
mat["time_mat_change_2008_2017"] = (mat["time_mat_2017"] - mat["time_mat_2008"]).round(1)
mat["time_mat_change_2000_2017"] = (mat["time_mat_2017"] - mat["time_mat_2000"]).round(1)
for y in maternites_raw:
    mat[f"over_{maternity_far}min_{y}"] = (mat[f"time_mat_{y}"] > maternity_far).where(mat[f"time_mat_{y}"].notna()).astype("Int64")
mat[f"became_over_{maternity_far}min_2008_2017"] = ((mat["time_mat_2008"] <= maternity_far) & (mat["time_mat_2017"] > maternity_far)) \
    .where(mat["time_mat_2008"].notna() & mat["time_mat_2017"].notna()).astype("Int64")
mat["lost_maternity_2008_2017"] = ((mat["has_maternity_2008"] == 1) & (mat["has_maternity_2017"] == 0)).astype("Int64")
save(mat, "maternity_access_2000_2008_2017.csv") ##mainland: 29 min on average in 2017, and 22% of communes got further away since 2000. No time for 16 communes: islands with no road to the mainland


# -----------------------------------------------------------------------------
# 6. Lycées: straight-line distance from the town hall to the nearest open lycée
# -----------------------------------------------------------------------------
print("\n6. Lycées")

lyc = etab[etab["nature"].isin(set(nature_lycee_all + nature_lycee_gt + nature_lycee_pro))].copy()
no_xy = lyc["lat"].isna()                                                  # no coordinates: town hall of its commune
lyc.loc[no_xy, "lat"] = lyc.loc[no_xy, "code_insee"].map(points.set_index("code_insee")["lat"])
lyc.loc[no_xy, "lon"] = lyc.loc[no_xy, "code_insee"].map(points.set_index("code_insee")["lon"])
print("CHECK: high schools with no location (dropped):", lyc["lat"].isna().sum(), "| with no opening date (never counted as open):", lyc["d_open"].isna().sum(), "| out of", len(lyc)) #71 on 8,508, so 0.8%, all years combined. So not much issue with data coverage, even when inlcuding older periods. Also no high school with no opening date :)
lyc = lyc[lyc["lat"].notna()]

lycees = points[["code_insee", "libelle", "dep", "merged_after_2022"]].copy()
for y in years_lycee:
    ouverts = lyc[school_year_open(lyc["d_open"], lyc["d_close"], y)]
    print("CHECK:", y, "high schools open:", ouverts["nature"].isin(nature_lycee_all).sum()) #2002: 4,676, 2021:4,662, number very stable over the years, and not much variation. 
    lycees[f"n_lycee_{y}"] = lycees["code_insee"].map(ouverts[ouverts["nature"].isin(nature_lycee_all)].groupby("code_insee").size()).fillna(0).astype(int)
    for tag, codes in [("lycee", nature_lycee_all), ("lycee_gt", nature_lycee_gt), ("lycee_pro", nature_lycee_pro)]:
        q = ouverts[ouverts["nature"].isin(codes)]
        lycees.loc[has_point, f"km_{tag}_{y}"] = nearest_km(points.loc[has_point, "lat"], points.loc[has_point, "lon"], q["lat"], q["lon"])
order = (["code_insee", "libelle", "dep", "merged_after_2022"] + [f"n_lycee_{y}" for y in years_lycee]
         + [f"km_{t}_{y}" for t in ("lycee", "lycee_gt", "lycee_pro") for y in years_lycee])
for t in ("lycee", "lycee_gt", "lycee_pro"):
    lycees[f"km_{t}_change_2002_2021"] = (lycees[f"km_{t}_2021"] - lycees[f"km_{t}_2002"]).round(2)
lycees["lost_lycee_2012_2021"] = ((lycees["n_lycee_2012"] > 0) & (lycees["n_lycee_2021"] == 0)).astype(int)
lycees["gained_lycee_2012_2021"] = ((lycees["n_lycee_2012"] == 0) & (lycees["n_lycee_2021"] > 0)).astype(int)
save(lycees, "lycee_distance_2012_2021.csv")


# -----------------------------------------------------------------------------
# 7. Railway stations: straight-line distance to the nearest station in service (SNCF)
# -----------------------------------------------------------------------------
print("\n7. Railway stations")

###1. Ridership per station and year: a station is in service in year Y if it had passengers that year
freq = pd.read_csv(gares_freq_raw, sep=";", dtype=str, encoding="utf-8-sig")
for y in range(2015, 2025):
    freq[y] = pd.to_numeric(freq[f"Total Voyageurs {y}"], errors="coerce").fillna(0)

###2. Coordinates and commune from the current station list (one row per UIC code)
liste = pd.read_csv(gares_list_raw, sep=";", dtype=str, encoding="utf-8-sig")
liste = liste.assign(uic=liste["Code_UIC"].str.split(";")).explode("uic")
liste["uic"] = liste["uic"].str.strip()
liste["lat"] = liste["Position géographique"].str.split(",").str[0].astype(float)
liste["lon"] = liste["Position géographique"].str.split(",").str[1].astype(float)
liste["code_insee"] = liste["Code commune"].map(to_2022)
gares = freq.merge(liste[["uic", "Segment(s) DRG", "lat", "lon", "code_insee"]], left_on="Code UIC", right_on="uic", how="left")
gares["listed"] = gares["lat"].notna()
gares["segment"] = gares["Segment(s) DRG"].fillna(gares["Segmentation DRG"]).str.split(";").str[0]   # A national, B regional, C local

###3. 231 small halts are not in the current list (closed since 2015, or now served by coach):
# placed at the town hall of their commune, found from the postal code and the station name
def norm(s):
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower())


cp_communes = {}
for code, row in pts_2026.iterrows():
    for cp in str(row["codes_postaux"]).strip("[]").replace("'", "").split(","):
        if cp.strip():
            cp_communes.setdefault(cp.strip().zfill(5), []).append((code, row["nom_standard"], float(row["population"] or 0)))
gares["location_method"] = np.where(gares["listed"], "SNCF coordinates", "not located")
for i, row in gares[~gares["listed"]].iterrows():
    cands = cp_communes.get(str(row["Code postal"]).zfill(5), [])
    match = [c for c, nom, _ in cands if norm(nom) and (norm(nom) in norm(row["Nom de la gare"]) or norm(row["Nom de la gare"]).startswith(norm(nom)[:8]))]
    if match:
        gares.loc[i, ["code_insee", "location_method"]] = [to_2022(match[0]), "postal code + name"]
    elif cands:
        gares.loc[i, ["code_insee", "location_method"]] = [to_2022(max(cands, key=lambda t: t[2])[0]), "postal code, largest commune"]
pt = points.set_index("code_insee")
unl = ~gares["listed"] & gares["code_insee"].notna()
gares.loc[unl, "lat"] = gares.loc[unl, "code_insee"].map(pt["lat"])
gares.loc[unl, "lon"] = gares.loc[unl, "code_insee"].map(pt["lon"])

###4. Distances per year (no SNCF network in Corsica and overseas: left blank)
stations = points[["code_insee", "libelle", "dep", "merged_after_2022"]].copy()
no_network = stations["dep"].isin(["2A", "2B"]) | (stations["dep"].str.len() > 2)
stations["no_sncf_network"] = no_network.astype(int)
mainland = has_point & ~no_network
for y in years_gares:
    in_service = gares[(gares[y] > 0) & gares["lat"].notna()]
    sets = {"station": in_service[in_service["listed"]],
            "station_ab": in_service[in_service["listed"] & in_service["segment"].isin(["A", "B"])],
            "station_a": in_service[in_service["listed"] & (in_service["segment"] == "A")],
            "station_incl_unlisted": in_service}
    for tag, q in sets.items():
        stations.loc[mainland, f"km_{tag}_{y}"] = nearest_km(points.loc[mainland, "lat"], points.loc[mainland, "lon"], q["lat"], q["lon"])
    stations[f"n_station_{y}"] = stations["code_insee"].map(in_service[in_service["listed"]].groupby("code_insee").size()).fillna(0).astype(int)
    stations[f"n_station_incl_unlisted_{y}"] = stations["code_insee"].map(in_service.groupby("code_insee").size()).fillna(0).astype(int)
order = (["code_insee", "libelle", "dep", "merged_after_2022", "no_sncf_network"] + [f"n_station_{y}" for y in years_gares]
         + [f"km_{t}_{y}" for t in ("station", "station_ab", "station_a", "station_incl_unlisted") for y in years_gares]
         + [f"n_station_incl_unlisted_{y}" for y in years_gares])
stations = stations[order]
for t in ("station", "station_incl_unlisted"):
    stations[f"km_{t}_change_2015_2021"] = (stations[f"km_{t}_2021"] - stations[f"km_{t}_2015"]).round(2)
stations["lost_station_2015_2021"] = ((stations["n_station_incl_unlisted_2015"] > 0) & (stations["n_station_incl_unlisted_2021"] == 0)).astype(int)
stations["gained_station_2015_2021"] = ((stations["n_station_incl_unlisted_2015"] == 0) & (stations["n_station_incl_unlisted_2021"] > 0)).astype(int)
save(stations, "station_distance_2015_2021.csv")


# -----------------------------------------------------------------------------
# 8. France Services: presence before 2022 (labelling date in the ANCT list)
# -----------------------------------------------------------------------------
print("\n8. France Services")

fs = pd.read_csv(fs_raw, sep=";", dtype=str, encoding="utf-8-sig")
fs["date"] = pd.to_datetime(fs["labellisation_fs"].str.extract(r"(\d{2}/\d{2}/\d{4})")[0], format="%d/%m/%Y", errors="coerce")
fs.loc[fs["date"].dt.year < 2019, "date"] = pd.NaT               # one invalid date (year 0002, Strasbourg-Cronenbourg)
fs["code_insee"] = fs["insee_com"].map(to_2022)
fs["fixed"] = fs["format_fs"].isin(["Fixe", "Multisites", "Fixe_antenne(s)"])   # not bus or itinerant bases
fs[["latitude", "longitude"]] = fs[["latitude", "longitude"]].apply(pd.to_numeric)
before22, before21 = fs["date"] < "2022-01-01", fs["date"] < "2021-01-01"


def n_fs(mask):
    return points["code_insee"].map(fs[mask].groupby("code_insee").size()).fillna(0).astype(int)


fserv = points[["code_insee", "libelle", "dep", "merged_after_2022"]].copy()
fserv["france_services_before_2022"] = (n_fs(before22) > 0).astype(int)
fserv["france_services_fixed_before_2022"] = (n_fs(before22 & fs["fixed"]) > 0).astype(int)
fserv["france_services_before_2021"] = (n_fs(before21) > 0).astype(int)
fserv["n_france_services_before_2022"] = n_fs(before22)
fserv["first_france_services_date"] = fserv["code_insee"].map(fs[before22].groupby("code_insee")["date"].min()).dt.date
fserv["first_france_services_year"] = pd.to_datetime(fserv["first_france_services_date"]).dt.year.astype("Int64")
for name, mask in [("km_france_services_end_2020", before21 & fs["fixed"]), ("km_france_services_end_2021", before22 & fs["fixed"])]:
    q = fs[mask & fs["latitude"].notna()]
    fserv.loc[has_point, name] = nearest_km(points.loc[has_point, "lat"], points.loc[has_point, "lon"], q["latitude"], q["longitude"])
save(fserv, "france_services.csv")

save(points[["code_insee", "libelle", "dep", "lat", "lon", "point_source", "merged_after_2022", "population_2026_file"]]
     .rename(columns={"lat": "latitude", "lon": "longitude"}), "commune_points_cog2022.csv")


# -----------------------------------------------------------------------------
# 9. Controls
# -----------------------------------------------------------------------------
print("\n9. Controls")

###1. Records whose commune could not be converted to 2022 (expected: overseas collectivities only)
print("Schools/lycées without a 2022 commune:", etab["code_insee"].isna().sum(),
      etab.loc[etab["code_insee"].isna(), "code_source"].str[:3].value_counts().head(5).to_dict()) ##2,183: at least 1,016 are in overseas collectivities, most of the others probably have no commune code. High schools with coordinates still count in the distances
print("France Services without a 2022 commune:", fs["code_insee"].isna().sum())
print("Stations not located:", (gares["lat"].isna()).sum())

###2. Totals against official figures
print("Primary schools 2012 / 2021 (all sectors):", n_schools[2012].sum(), "/", n_schools[2021].sum(),
      "| official public + private under contract (DEPP RERS): 52,586 / 48,577") ##52,993 / 49,747: 1 to 2% above the official figures. Not used: our primary schools come from 0_school_closure.py (2003-2022)
w = apl["code_insee"].map(points.set_index("code_insee")["population_2026_file"])
print("Mean APL, simple, 2015 / 2018:", round(apl["apl_2015"].mean(), 2), "/", round(apl["apl_2018"].mean(), 2))
print("France Services main centres labelled before 2022:", int((before22 & (fs["type_fs"] == "Principale")).sum()),
      "| official at 1 November 2021: 1,745")
print("Communes with a maternity 2000 / 2008 / 2017:", [int(mat[f"has_maternity_{y}"].sum()) for y in maternites_raw]) ##516, 456, 403: -22% since 2000
print("Communes with an emergency department 2015 / 2019:", [int(urg[f"has_emergency_dept_{y}"].sum()) for y in urgences_raw]) ##530, 522: almost no change

###3. Every table has the 34,846 communes once
for name in sorted(os.listdir(clean)):
    if name.endswith(".csv") and "closures" not in name:
        t = pd.read_csv(os.path.join(clean, name), dtype={"code_insee": str}, usecols=["code_insee"])
        print(f"  {name}: {len(t)} rows, duplicates {t['code_insee'].duplicated().sum()}, all 2022 communes {set(t['code_insee']) == cog_com}")
