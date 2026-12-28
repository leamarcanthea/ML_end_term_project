import pandas as pd
import numpy as np
import os
import duckdb



# -----------------------------------------------------------------------------
# 0. Parameters
# -----------------------------------------------------------------------------

###0. Databases
sirene_hist_raw = os.path.join(os.getcwd(), "data", "raw_data", "stock-stocketablissementhistorique-parquet.parquet")  # periods of each establishment (state, activity over time)
#print(duckdb.sql(f"DESCRIBE SELECT * FROM '{sirene_hist_raw}'"))  #unfortunately, there is no municipality code in this dataset, so we will have to get current stock etablissement data.
sirene_stock_raw = os.path.join(os.getcwd(), "data", "raw_data", "stock-stocketablissement-parquet.parquet")  #current stock of establishments
sirene_ul_raw = os.path.join(os.getcwd(), "data", "raw_data", "stock-stockunitelegale-parquet.parquet")  #legal units (siren): legal category, to identify associations
correspondance = os.path.join(os.getcwd(), "data", "clean_data", "correspondance_communes_2022.parquet")  # MODIF 1: any commune code -> 2022 code (correspondance_communes.py)
sirene_clean = os.path.join(os.getcwd(), "data", "clean_data", "sirene_per_commune.parquet")   


###1. Activity codes (NAF), grouped into 4 categories
# Rev. 2 = since 2008 ; rev. 1 / 1993 = before 2008 (same codes in both older versions)
categories = { #mix of current (rev2) and old (rev1) NAF codes, as well as version from 1993 
    # Bars, cafés-tabacs, discos (Subtil's "social" places)
    "56.30Z": "bar",
    "55.4A": "bar", 
    "55.4B": "bar", 
    "55.4C": "bar",
    # Tobacconists without a bar
    "47.26Z": "tabac", 
    "52.2L": "tabac",
    #Bakeries (placebo, as in Subtil)
    "10.71C": "bakery", 
    "10.71D": "bakery", 
    "15.8C": "bakery", 
    "15.8D": "bakery",
    #traditional restaurants (also a "social" place for Subtil); fast food (56.10C) excluded
    "56.10A": "resto",
    "55.3A": "resto",
}
cats_commerce = ["bar", "tabac", "bakery", "resto"]  # shops: identified by their activity code (above)

###2. Associations: identified by the LEGAL CATEGORY of their legal unit, not by the activity code (an association can have any activity: sport, culture, crèche, home care...)
#only SIRENE, for consistency: covers all of France incl. Alsace-Moselle (the RNA excludes 57, 67, 68)
#Source: INSEE list of legal categories (family "Association"); codes stable over time
cj_asso = ["9220", # association déclarée (loi 1901)
           "9221", # association d'insertion par l'économique
           "9222", # association intermédiaire
           "9230", #association reconnue d'utilité publique
           "9260"] #association de droit local (Bas-Rhin, Haut-Rhin, Moselle)
#9223 (groupement d'employeurs) excluded: pooling of employees between firms, not associative life
#Sub-category "civic": associations whose activity is the generic associative code
naf_asso_civic = ["94.99Z",  #autres organisations fonctionnant par adhésion volontaire
                  "91.3E"]   # organisations associatives
cats_asso = ["asso_all", "asso_civic"]
#limitation: only associations with a SIRET (employers, subsidised, or with tax obligations). So small associations living only on membership fees may be missing (see coverage check, section 2)

###3. Years: stock of establishments on 1 January of each year
years = list(range(2003, 2023))  # 2003 to 2022 (1 January 2022 = just before the election) bc we don't have data yet on how to match communes codes prior to 2003 with current codes (INSEE's official list of communes only goes back to 2003)


# -----------------------------------------------------------------------------
# 1. Load SIRENE data
# -----------------------------------------------------------------------------
#As SIRENE data is huge, we will load it in DuckDB and then filter it to keep only the relevant columns and rows.

###0. Create data table with activity codes and categories, for SQL query later on
codes = pd.DataFrame({"activite": list(categories.keys()),
                      "categorie": list(categories.values())})
duckdb.register("codes", codes)

###1. Associations: siren of all legal units with an association legal category
cj_liste = ", ".join(f"'{c}'" for c in cj_asso)              # -> '9220', '9221', ... (for the SQL query)
naf_liste = ", ".join(f"'{c}'" for c in naf_asso_civic)
sirens_asso = duckdb.sql(f"""
    SELECT CAST(siren AS VARCHAR) AS siren
    FROM '{sirene_ul_raw}'
    WHERE CAST(categorieJuridiqueUniteLegale AS VARCHAR) IN ({cj_liste})
""").df()
duckdb.register("sirens_asso", sirens_asso)
print("Legal units with an association legal category:", len(sirens_asso)) #1,516,888

###2. Periods during which an establishment was ACTIVE ("A"):
#   - shops: with one of our activity codes
#   - associations: any activity (asso_all), or the generic associative code (asso_civic)
#an association in 94.99Z appears in both asso_all and asso_civic (each category is counted separately)
periodes = duckdb.sql(f"""
    SELECT h.siret,
           CAST(h.dateDebut AS DATE) AS debut,
           CAST(h.dateFin   AS DATE) AS fin,
           c.categorie
    FROM '{sirene_hist_raw}' AS h
    JOIN codes AS c ON h.activitePrincipaleEtablissement = c.activite
    WHERE h.etatAdministratifEtablissement = 'A'

    UNION ALL

    SELECT h.siret, CAST(h.dateDebut AS DATE) AS debut, CAST(h.dateFin AS DATE) AS fin, 'asso_all' AS categorie
    FROM '{sirene_hist_raw}' AS h
    WHERE h.etatAdministratifEtablissement = 'A'
      AND CAST(h.siren AS VARCHAR) IN (SELECT siren FROM sirens_asso)

    UNION ALL

    SELECT h.siret, CAST(h.dateDebut AS DATE) AS debut, CAST(h.dateFin AS DATE) AS fin, 'asso_civic' AS categorie
    FROM '{sirene_hist_raw}' AS h
    WHERE h.etatAdministratifEtablissement = 'A'
      AND CAST(h.siren AS VARCHAR) IN (SELECT siren FROM sirens_asso)
      AND h.activitePrincipaleEtablissement IN ({naf_liste}) 
""").df()
print(periodes["categorie"].value_counts()) 


# -----------------------------------------------------------------------------
# 2. Checks on the dates, and removal of the errors
# -----------------------------------------------------------------------------

###0. SQL query to check the number of rows, filled and valid dates, and min/max dates (shops only: bars, tabacs, bakeries)
check = duckdb.sql(f"""
    SELECT COUNT(*)                                   AS n_rows,
           COUNT(h.dateDebut)                         AS n_debut_filled,   -- COUNT(column) skips NULLs
           COUNT(h.dateFin)                           AS n_fin_filled,
           COUNT(TRY_CAST(h.dateDebut AS DATE))       AS n_debut_valid,    -- TRY_CAST gives NULL instead of an error
           COUNT(TRY_CAST(h.dateFin   AS DATE))       AS n_fin_valid,
           MIN(h.dateDebut) AS first_debut, MAX(h.dateDebut) AS last_debut,
           MIN(h.dateFin)   AS first_fin,   MAX(h.dateFin)   AS last_fin
    FROM '{sirene_hist_raw}' AS h
    JOIN codes AS c ON h.activitePrincipaleEtablissement = c.activite
    WHERE h.etatAdministratifEtablissement = 'A'
""").df()
#print(check.T)   # .T = one line per indicator, easier to read. 650,100 periods, all start dates filled and valid, 111,533 periods with no end date (= still running today, so ok)

###1. Same number of rows as periodes -> nothing lost in the query (shops only, since periodes now also has associations)
#print("Same number of rows:", check["n_rows"][0] == (periodes["categorie"].isin(cats_commerce)).sum()) #0, all good

###1b. Same checks on all periods, associations included
#print("Missing start dates:", periodes["debut"].isna().sum()) #0
#print("Periods with no end date (= still running today):", periodes.groupby("categorie")["fin"].apply(lambda f: f.isna().sum())) #honeslty many observations
#print("First / last start:", periodes["debut"].min(), "/", periodes["debut"].max())

###2. Distribution of start years (look for odd years or holes)
#print(periodes["debut"].dt.year.value_counts().sort_index()) #weird: 1 start date is 24, another is 205, probably typos but we will remove them. 

###3. CHECK: problematic periods for the 2003-2022 stocks
fin_future    = periodes["fin"] > pd.Timestamp("2026-12-31") # end date in the future = typo
fin_avant     = periodes["fin"] < periodes["debut"]  # ends before it starts
debut_absurde = periodes["debut"].dt.year < 1800  # start in year 24 or 205 = typo 
#print("End date after 2026:", fin_future.sum()) #22 
#print("End before start:", fin_avant.sum()) #0
#print("Absurd start dates (before 1800):", debut_absurde.sum()) #23 
#print(periodes[fin_future | fin_avant | debut_absurde]) #typos, like year written as 0017, 3025, etc, we'll drop these obs

erreurs = fin_future | fin_avant | debut_absurde 
#print("Periods removed, by category:", periodes.loc[erreurs, "categorie"].value_counts()) #30 asso, 5 restaurants, 2 bakeries, 2 bars
periodes = periodes[~erreurs] #removal of these errors 

###3b. "bartabac" = bar OR tabac. A bar-tabac whose main activity is tobacco is coded 47.26Z, not 56.30Z:
# it is missing from "bar", and a café that switches from one code to the other looks like a closure.
# An establishment counts once, even if it had both codes (COUNT DISTINCT in section 5).
bartabac = periodes[periodes["categorie"].isin(["bar", "tabac"])].assign(categorie="bartabac")
periodes = pd.concat([periodes, bartabac], ignore_index=True)
cats_commerce = cats_commerce + ["bartabac"]

###4. CHECK: SIRENE coverage of associations (compare with INSEE: 1.3 million active associations in 2018,
#170,000 employers and 1.1 million non-employers - Insee Première n° 1857, 2021)
asso = periodes[periodes["categorie"] == "asso_all"].copy()
asso["siren"] = asso["siret"].str[:9]                     # legal unit = first 9 digits of the siret
actives_2018 = asso[(asso["debut"] <= "2018-12-31") & (asso["fin"].isna() | (asso["fin"] >= "2018-01-01"))]
#print("Associations active in 2018 in SIRENE:", actives_2018["siren"].nunique()) #1,013,559, so almost 80% of what INSEE found.


# -----------------------------------------------------------------------------
# 3. Municipality code of each establishment
# -----------------------------------------------------------------------------
#The history file has no municipality code: we take it from the current stock file.
#Limitation: it is the last known address so an establishment that moved is placed where it ended up.

###1. Municipality code of our establishments (from the current stock file)
duckdb.register("periodes", periodes)
communes_etab = duckdb.sql(f"""
    SELECT e.siret, e.codeCommuneEtablissement AS code_commune,
           e.numeroVoieEtablissement       AS numero,      -- street number (12)
           e.indiceRepetitionEtablissement AS indice,      -- B = bis, T = ter...
           e.typeVoieEtablissement         AS type_voie,   -- RUE, AV, PL...
           e.libelleVoieEtablissement      AS voie         -- street name (DE LA REPUBLIQUE)
    FROM '{sirene_stock_raw}' AS e
    WHERE e.siret IN (SELECT DISTINCT siret FROM periodes)
""").df()
"""print("Establishments found in the stock file:", len(communes_etab),
      "out of", periodes["siret"].nunique()) #2,833,740 out of 2,833,740
"""

# -----------------------------------------------------------------------------
# 4. Municipality codes in the final geography (communes of 2022, those merged since then grouped)
# -----------------------------------------------------------------------------

###1. 1 single table for all the conversions (arrondissements, mergers since 2003)
corr = pd.read_parquet(correspondance)
vers_2022 = dict(zip(corr["code_ancien"], corr["code_2022"]))
source = dict(zip(corr["code_ancien"], corr["source"]))

###2. Diagnosis: what kind of code does each establishment have?
code = communes_etab["code_commune"]
communes_etab["type_code"] = code.map(source).fillna("unknown") # unknown = overseas collectivities, abroad, communes that disappeared before 2003: dropped
communes_etab.loc[code.isna(), "type_code"] = "missing" #no commune code: dropped
#print("\nType of municipality code:") 
#print(communes_etab["type_code"].value_counts()) #99,83 % of establishments have a valid code. 4,941 dropped: overseas collectivities (Saint-Martin, Saint-Barthélemy, New Caledonia...) and 454 with no code.

###3. Conversion to the final code
communes_etab["code_insee"] = code.map(vers_2022)

###4. MODIF 2: list of the final communes = 2022 communes, where those merged since 2022 are grouped (see correspondance_communes.py)
communes_finales = set(corr["code_2022"])

###5. What still isn't in the list? (expected: overseas collectivities, abroad, missing codes)
reste = communes_etab[~communes_etab["code_insee"].isin(communes_finales)]
#print("\nEstablishments with no valid code (dropped):", len(reste)) #4941
#print(reste["code_commune"].value_counts(dropna=False).head(20)) #indeed mostly COM codes (Saint-Martin, Nouvelle-Calédonie, Saint-Barthélemy, Saint-Pierre-et-Miquelon, Wallis-et-Futuna), and some missing codes (NaN). We will drop them.
communes_etab = communes_etab[communes_etab["code_insee"].isin(communes_finales)]

###6. Address key: commune + number + repetition index + street type + street name, cleaned
morceaux = communes_etab[["numero", "indice", "type_voie", "voie"]].fillna("").astype(str)
adresse = (morceaux["numero"] + " " + morceaux["indice"] + " " + morceaux["type_voie"] + " " + morceaux["voie"])
adresse = adresse.str.upper().str.replace(r"\s+", " ", regex=True).str.strip()   # same case, single spaces
communes_etab["adresse"] = communes_etab["code_insee"] + " | " + adresse
# No street name, or address hidden ("[ND]" = not diffusible): no address -> cannot be matched
sans_adresse = (morceaux["voie"].str.strip() == "") | morceaux["voie"].str.contains("[ND]", regex=False)
communes_etab.loc[sans_adresse, "adresse"] = pd.NA
#print("\nEstablishments with no usable address:", sans_adresse.sum(), "out of", len(communes_etab)) #4,3 %. When a bar's address is missing, we cannot check whether it was taken over, so we count it as not replaced. This may slightly overstate permanent closures.


# -----------------------------------------------------------------------------
# 5. Stock of establishments per commune, on 1 January of each year
# -----------------------------------------------------------------------------

###0. Attach the commune to each period
periodes = periodes.merge(communes_etab[["siret", "code_insee", "adresse"]], on="siret", how="inner")

###1. An establishment counts in the stock of year y if one of its active periods covers 1 January y
duckdb.register("periodes_com", periodes)
duckdb.register("annees", pd.DataFrame({"annee": years}))
stock_long = duckdb.sql("""
    SELECT p.code_insee, p.categorie, a.annee,
           COUNT(DISTINCT p.siret) AS stock
    FROM periodes_com AS p
    JOIN annees AS a
      ON (p.debut IS NULL OR p.debut <= make_date(a.annee, 1, 1))
     AND (p.fin   IS NULL OR p.fin   >= make_date(a.annee, 1, 1))
    GROUP BY p.code_insee, p.categorie, a.annee
""").df()

###2. Wide format: one row per commune, one column per category x year (e.g. stock_bar_2003)
stock = stock_long.pivot_table(index="code_insee", columns=["categorie", "annee"],
                               values="stock", fill_value=0)
stock.columns = [f"stock_{cat}_{an}" for cat, an in stock.columns]
stock = stock.reset_index()

# If a category x year never appears (e.g. on a test sample), create the column with 0
cats = cats_commerce + cats_asso  # all category names (shops + associations), used in the loops below
for cat in cats:
    for an in years:
        if f"stock_{cat}_{an}" not in stock.columns:
            stock[f"stock_{cat}_{an}"] = 0

# Communes that never had any of these establishments are not in the table: we add them with 0
stock = pd.DataFrame({"code_insee": sorted(communes_finales)}).merge(stock, on="code_insee", how="left").fillna(0)
cols_stock = [c for c in stock.columns if c.startswith("stock_")]
stock[cols_stock] = stock[cols_stock].astype(int)   # counts = integers

### CHECK: national stock each year (look for sudden jumps, e.g. in 2008 with the NAF change)
#print("\nNational stock on 1 January:")
"""print(pd.DataFrame({cat: [stock[f"stock_{cat}_{an}"].sum() for an in years] for cat in cats},
                   index=years).astype(int)) #National stock: bars -11% over 2003-2013, then +26% over 2013-2022 (+12% overall). No jump in 2008, so the NAF change is well handled. Associations +95%: probably a bit overstated, as inactive ones often stay in SIRENE"""

### CHECK: number of communes with at least one bar, each year
#print(pd.Series({an: (stock[f"stock_bar_{an}"] > 0).sum() for an in years}, name="communes_with_a_bar")) #between 2004 and 2013, the number of communes with a bar have decreased (11905 in 2004 vs. 10794 in 2013). Then the number of communes with a bar have consistently increased until 2020 (11671). Don't really known why, also does not match fully Subtil's findings with FDJ. After covid, the number of bars have decreased slightly. Although bars grew much faster than communes with a bar, so the rise is mostly in communes that already had some


# -----------------------------------------------------------------------------
# 6. Closure variables per commune
# -----------------------------------------------------------------------------

stock = stock.copy()   #avoids the "DataFrame is highly fragmented" warnings

# MODIF: communes with no establishment in 2003 get 0 (they had nothing to lose) + a dummy no_bar_2003, instead of NaN.
# So we don't lose these communes, and they are not mixed with those that kept their bars.
#we should then ALWAYS put the dummy in the model with these variables, or restrict to no_bar_2003 == 0 (main linear model).
for cat in cats_commerce:
    debut, fin = stock[f"stock_{cat}_2003"], stock[f"stock_{cat}_2022"]
    base = debut.where(debut > 0)   # denominator: 2003 stock (NaN if 0, to avoid dividing by 0)

    ###0. No establishment in 2003
    stock[f"no_{cat}_2003"] = (debut == 0).astype(int)

    ###1. Net change in the stock (works even with relocations, see report)
    stock[f"{cat}_net_change"] = fin - debut

    ###2. Net loss rate relative to the initial stock
    stock[f"{cat}_loss_rate"] = ((debut - fin).clip(lower=0) / base).fillna(0)

    ###3. Lost more than 50% of the initial stock (Subtil's definition of "treated")
    stock[f"{cat}_lost_half"] = (stock[f"{cat}_loss_rate"] > 0.5).astype(int)

    ###4. None left in 2022, while there was at least one in 2003
    stock[f"{cat}_none_left"] = ((debut > 0) & (fin == 0)).astype(int)

    ###5. Net loss by sub-period (lets the model find the time profile; 2003-07 is 1 year shorter). Relative to the 2003 stock, like the other indicators: share of the 2003 establishments lost during the sub-period.
    for a, b in [(2003, 2007), (2007, 2012), (2012, 2017), (2017, 2022)]:
        perte = (stock[f"stock_{cat}_{a}"] - stock[f"stock_{cat}_{b}"]).clip(lower=0)
        stock[f"{cat}_loss_rate_{a}_{b}"] = (perte / base).fillna(0)
    
    ###6. Robustness: loss over 2003-2013 only, before the rise in the number of bars (event bars?)
    for cat in ["bar", "bartabac"]:
        debut, fin = stock[f"stock_{cat}_2003"], stock[f"stock_{cat}_2013"]
        perte = ((debut - fin) / debut.where(debut > 0)).fillna(0)
        stock[f"{cat}_lost_half_2013"] = (perte > 0.5).astype(int)

###7. Bars: years since the last bar disappeared (0 if the commune still has a bar)
annee_dernier_bar = pd.Series(pd.NA, index=stock.index, dtype="Int64")
for an in years:
    annee_dernier_bar[stock[f"stock_bar_{an}"] > 0] = an   # last year with at least one bar
stock["bar_years_without"] = 2022 - annee_dernier_bar
stock.loc[stock["stock_bar_2022"] > 0, "bar_years_without"] = 0
stock.loc[stock["no_bar_2003"] == 1, "bar_years_without"] = 0   #with MODIF: no bar in 2003: identified by no_bar_2003, not by this counter
stock["bar_years_without"] = stock["bar_years_without"].astype(int)
#Also our simple timing variable for the linear model (among communes that lost all their bars): does the vote increase with the time spent without a bar? Replaces Subtil's event-time analysis, which a single-election cross-section cannot reproduce cleanly (takeover gaps notably, few issues.)

#print("\nCommunes that lost all their bars over 2003-2022:", stock["bar_none_left"].sum()) #3,199, so 27.4% of the 11,678 communes that had a bar in 2003
#print("Communes that lost more than half of their bars:", stock["bar_lost_half"].sum()) #3,579, so 30.6% (includes those that lost all their bars)


###8. Bars: net openings (Subtil's symmetry test). We fllow Subtil's definition: first increase in the stock, after which the stock never decreases again
annee_ouverture = pd.Series(pd.NA, index=stock.index, dtype="Int64")
for i in range(1, len(years)):
    an, an_avant = years[i], years[i - 1]
    hausse = stock[f"stock_bar_{an}"] > stock[f"stock_bar_{an_avant}"]                  # increase this year
    jamais_baisse = pd.concat([stock[f"stock_bar_{a}"] for a in years[i:]], axis=1).min(axis=1) >= stock[f"stock_bar_{an}"]  # never below afterwards
    nouvelle = hausse & jamais_baisse & annee_ouverture.isna()                           # keep only the FIRST such year
    annee_ouverture[nouvelle] = an
stock["bar_years_since_opening"] = 2022 - annee_ouverture         # NaN = no lasting increase

# Border years excluded: an increase in the last 3 years (2020-2022) has too few later years
stock["bar_opened"] = (stock["bar_years_since_opening"] >= 3).fillna(False).astype(int)   #1 = lasting increase (2004-2019)
#print("Communes with a lasting increase (at least 3 years) in bars (2004-2019):", stock["bar_opened"].sum()) #6,194


###9. Bars: closures of long-established bars (open more than 10 years when they closed), transposition of Bolet's "community pubs" (old, rooted pubs). 1 Limitation though: a change of owner usually creates a new SIRET, so the age is that of the current operator
duckdb.register("periodes_bar", periodes[periodes["categorie"] == "bar"])
vieux_bars = duckdb.sql("""
    WITH vie AS (                                    -- one row per bar: first opening, last closure
        SELECT siret, code_insee, adresse,
               MIN(debut) AS ouverture,
               CASE WHEN COUNT(*) = COUNT(fin) THEN MAX(fin) END AS fermeture   -- NULL if a period is still running
        FROM periodes_bar
        GROUP BY siret, code_insee, adresse
    ),
    vieux AS (                                       -- closed between 2003 and 2022, after more than 10 years
        SELECT * FROM vie
        WHERE fermeture >= DATE '2003-01-01' AND fermeture < DATE '2022-01-01'
          AND fermeture >= ouverture + INTERVAL 10 YEAR
          AND ouverture <= DATE '2003-01-01'             -- MODIF 6: already open in 2003, like the denominator (2003 stock). Otherwise the rate can exceed 1
    )
    SELECT v.code_insee, v.siret,
           -- "replaced" = another bar opens AT THE SAME ADDRESS between 6 months before and 24 months after
           -- the closure (= change of owner: new SIRET, same café). NULL if the address is unknown.
           CASE WHEN v.adresse IS NULL THEN NULL
                ELSE EXISTS (SELECT 1 FROM vie AS n
                             WHERE n.adresse = v.adresse AND n.siret <> v.siret -- same address, different SIRET
                               AND n.ouverture BETWEEN v.fermeture - INTERVAL 6 MONTH -- there may be some overlap, in general closures may happen later (liquidation, closure declared after the fact, etc.)
                                                   AND v.fermeture + INTERVAL 24 MONTH
                               AND n.ouverture <= DATE '2022-01-01') -- MODIF 7: nothing after 1 January 2022, otherwise we use information later than the election. why 24 months? Gives a café time to stay closed between owners and finding a buyer + renovation work + the licence transfer. After 24 months, we consider it more like a new bar opening at the same address, rather than a change of owner (quasi same result when taking 12 months (false: 13901, true: 5172))
           END AS remplace
    FROM vieux AS v
""").df()
#print("\nLong-established bar closures taken over at the same address (True), not taken over (False), address unknown (None):")
#print(vieux_bars["remplace"].value_counts(dropna=False)) # false: 11,123, true: 4,187, NA: 1,418

# Count per commune: all closures, and closures NOT taken over (= cafés that really disappeared)
# Unknown address -> counted as not taken over (we cannot show it was taken over)
vieux_bars["non_remplace"] = ~(vieux_bars["remplace"] == True).fillna(False).astype(bool)
par_commune = vieux_bars.groupby("code_insee").agg(
    bar_old_closures=("siret", "count"),
    bar_old_closures_unreplaced=("non_remplace", "sum"))
stock = stock.merge(par_commune.reset_index(), on="code_insee", how="left")
for col in ["bar_old_closures", "bar_old_closures_unreplaced"]:
    stock[col] = stock[col].fillna(0).astype(int)
# Rates relative to the 2003 stock (0 if no bar in 2003, see no_bar_2003)
stock["bar_old_closure_rate"] = (stock["bar_old_closures"] / stock["stock_bar_2003"].where(stock["stock_bar_2003"] > 0)).fillna(0).clip(upper=1)
stock["bar_old_closure_unreplaced_rate"] = (stock["bar_old_closures_unreplaced"] / stock["stock_bar_2003"].where(stock["stock_bar_2003"] > 0)).fillna(0).clip(upper=1)
#print("Long-established bars closed 2003-2022:", stock["bar_old_closures"].sum(),
#      "in", (stock["bar_old_closures"] > 0).sum(), "communes") #16,728 in 6,839 communes
#print("  > of which not replaced:", stock["bar_old_closures_unreplaced"].sum(),
#      "in", (stock["bar_old_closures_unreplaced"] > 0).sum(), "communes") #12,541 in 6,026 communes


###10. Associations: change over 2003-2022
# (to be divided by population once merged with census data: associations per 1,000 inhabitants)
for cat in cats_asso:
    debut, fin = stock[f"stock_{cat}_2003"], stock[f"stock_{cat}_2022"]
    stock[f"{cat}_net_change"] = fin - debut  # gain or loss of associations
    stock[f"{cat}_growth_rate"] = ((fin - debut) / debut.where(debut > 0)).fillna(0)   #0 if no association in 2003...
    stock[f"no_{cat}_2003"] = (debut == 0).astype(int) #+ the dummy
#print("\nCommunes with no association in 2022:", (stock["stock_asso_all_2022"] == 0).sum()) #2119

### CHECK: Alsace-Moselle is covered (absent from the RNA, present in SIRENE through category 9260)
alsace_moselle = stock["code_insee"].str[:2].isin(["57", "67", "68"])
#print("Associations in Alsace-Moselle in 2022:", stock.loc[alsace_moselle, "stock_asso_all_2022"].sum()) #36,504 associations, so yes, SIRENE covers Alsace-Moselle (RNA does not). These associations would have been missed if we had used the RNA instead of SIRENE.




# -----------------------------------------------------------------------------
# 7. Save the clean data
# -----------------------------------------------------------------------------

#print("\nMissing values left in the table (expected: only bar_years_since_opening):")
#print(stock.isna().sum()[lambda n: n > 0]) #26,831: 8,015 communes (34,846 − 26,831) had a lasting increase in barx
#print("Communes:", len(stock)) #34846, all good.

os.makedirs(os.path.dirname(sirene_clean), exist_ok=True) #creates data/clean_data/ if needed
stock.to_parquet(sirene_clean, index=False)