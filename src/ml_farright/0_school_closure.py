import os
import pandas as pd

# Schools (pre-primary and primary), 2003 -> 2022: which communes lost their last school?
# Source: Ministry of Education (RAMSESE register), open schools + closed schools.
# Same method as the bars: number of schools open on 1 January of each year.
# To run AFTER correspondance_communes.py.


# -----------------------------------------------------------------------------
# 0. Parameters
# -----------------------------------------------------------------------------

raw = os.path.join(os.getcwd(), "data", "raw_data")
clean = os.path.join(os.getcwd(), "data", "clean_data")

open_raw = os.path.join(raw, "fr-en-adresse-et-geolocalisation-etablissements-premier-et-second-degre.parquet")   # open schools
closed_raw = os.path.join(raw, "fr-etablissements-fermes.parquet")          # closed schools (adapt the name if needed)
corr_clean = os.path.join(clean, "correspondance_communes_2022.parquet")    # any commune code -> final code
schools_clean = os.path.join(clean, "schools_per_commune.parquet")          # output

###1. Types of school kept
natures = [101, 102, 103,    # pre-primary (maternelle)
           151, 152, 153]    # primary (elementaire and primaire)
#Left out: special schools, open-air schools, schools with no permanent pupils (a few dozen)

#Public AND private schools: the file of closed schools doesn't say which ones were public (too bad bc that would have been better to just trim public schools, more reflecting of the lack of access to public services)


# -----------------------------------------------------------------------------
# 1. Load the data
# -----------------------------------------------------------------------------

###1. Open schools have no closing date; closed schools have both dates
ouvertes = pd.read_parquet(open_raw, columns=["numero_uai", "nature_uai", "code_commune", "libelle_departement", "date_ouverture"])
fermees = pd.read_parquet(closed_raw, columns=["numero_uai", "nature_uai", "code_commune", "libelle_departement", "date_ouverture", "date_fermeture"])
ecoles = pd.concat([ouvertes, fermees], ignore_index=True)      # date_fermeture is empty for the open schools
ecoles = ecoles[ecoles["nature_uai"].isin(natures)]

###2. Dates
ecoles["date_ouverture"] = pd.to_datetime(ecoles["date_ouverture"])
ecoles["date_fermeture"] = pd.to_datetime(ecoles["date_fermeture"])
print("CHECK: schools with no opening date (never counted as open):", ecoles["date_ouverture"].isna().sum(), "out of", len(ecoles)) #0

###3. Final commune code
corr = pd.read_parquet(corr_clean)
vers_2022 = dict(zip(corr["code_ancien"], corr["code_2022"]))
ecoles["code_insee"] = ecoles["code_commune"].map(vers_2022)

###4. CHECK: schools without a valid commune code (dropped). Which ones, among those open after 1 January 2003?
perdues = ecoles[ecoles["code_insee"].isna() & ~(ecoles["date_fermeture"] < "2003-01-01")]
sans_code = perdues["code_commune"].isna()
print("Schools dropped:", len(perdues)) #936

# (a) Code not in the table: only overseas COLLECTIVITIES (COM), which are outside our sample. The overseas DEPARTMENTS (DROM) should be kept, see the check in section 4.
print("\n(a) Code not in our table (expected: only overseas collectivities):", (~sans_code).sum()) #Nouvelle-Calédonie (335), Polynésie Française (257), Saint-Martin (28), Wallis et Furtuna (16), St-Pierre-et-Miquelon (9), Saint-barth: 7
print(perdues.loc[~sans_code, "libelle_departement"].value_counts()) 

# (b) No commune code at all: 284 closed schools, almost all in mainland France. We can't place them, so they are dropped (0.5% of the schools open in 2003). Consequence: if a dropped school was the only one in its commune, that commune is counted as "no school in 2003" instead of "lost its last school". This concerns about 45 communes (estimated with the coordinates of the schools), compared with 2,625 that lost their last school. We can argue that this is negligible.
print("\n(b) No commune code at all:", sans_code.sum()) #284 closed schools have an empty commune code, so we don't know which commune they belong to, and they're dropped.
print(perdues.loc[sans_code, "libelle_departement"].value_counts().head(10)) #Calvados 37, Maine-et-Loire 28, Manche 24, Haute-Savoie 15...

ecoles = ecoles[ecoles["code_insee"].notna()]


# -----------------------------------------------------------------------------
# 2. Number of schools open on 1 January, per commune
# -----------------------------------------------------------------------------

df = pd.DataFrame({"code_insee": sorted(corr["code_2022"].unique())})  #one row per commune

for an in [2003, 2022]:
    jour = pd.Timestamp(an, 1, 1)
    ouverte = (ecoles["date_ouverture"] <= jour) & (ecoles["date_fermeture"].isna() | (ecoles["date_fermeture"] >= jour))
    n = ecoles[ouverte].groupby("code_insee").size()
    df[f"n_schools_{an}"] = df["code_insee"].map(n).fillna(0).astype(int)


# -----------------------------------------------------------------------------
# 3. Indicators
# -----------------------------------------------------------------------------

avant, apres = df["n_schools_2003"], df["n_schools_2022"]

###1. No school in 2003: nothing to lose. ALWAYS use it together with the variables below.
df["no_school_2003"] = (avant == 0).astype(int)

###2. Lost its last school: at least one in 2003, none in 2022 (main variable)
df["lost_last_school"] = ((avant > 0) & (apres == 0)).astype(int)

###3. Fewer schools than in 2003, but at least one left (placebo: Fernandes & Tavares find no effect in this case)
# Limitation: a pre-primary and a primary school that merge also count as one school fewer
df["lost_some_schools"] = ((apres < avant) & (apres > 0)).astype(int)

# Reference group (all three = 0): communes that had schools and kept as many (or more)


# -----------------------------------------------------------------------------
# 4. Controls
# -----------------------------------------------------------------------------

print("\nCommunes:", len(df), "| duplicates:", df["code_insee"].duplicated().sum(), "| missing values:", df.isna().sum().sum()) #no duplicate, no longer any misisng value!!
print("Schools in France: 2003:", avant.sum(), "| 2022:", apres.sum()) #2003: 57,625 | 2022: 49,722
print("Communes with a school: 2003:", (avant > 0).sum(), "| 2022:", (apres > 0).sum()) #2003: 24,102 | 2022: 21,569
print("No school in 2003:", df["no_school_2003"].sum()) #10,744 so 30.83% of all communes
print("Lost their last school:", df["lost_last_school"].sum()) #2,624, so 7.53% of all communes, and 10.9% of communes with a school in 2003
print("  > of which had only one school in 2003:", ((df["lost_last_school"] == 1) & (avant == 1)).sum()) #2,555: almost all of them, same case as Fernandes & Tavares (2026)
print("Lost some schools, but not the last one:", df["lost_some_schools"].sum()) #3,739, so 15.5% of the communes that had a school in 2003
print("No school in 2003 but at least one in 2022:", ((avant == 0) & (apres > 0)).sum()) #91

### CHECK: the 5 overseas departments (DROM) are in the data (expected: 32, 34, 22, 24 and 17 communes)
drom = df[df["code_insee"].str.startswith("97")] #129 communes are there, they have schools all good.
print("\nOverseas departments: number of communes, schools in 2003 and 2022:")
print(drom.groupby(drom["code_insee"].str[:3]).agg(communes=("code_insee", "count"), schools_2003=("n_schools_2003", "sum"), schools_2022=("n_schools_2022", "sum")))


# -----------------------------------------------------------------------------
# 5. Save clean data
# -----------------------------------------------------------------------------

df.to_parquet(schools_clean, index=False)