# Cleaned commune data

Predictors for the far-right vote share (Le Pen + Zemmour) in the first round of the 2022 French presidential election.
One row per commune, 34,851 rows per file, 2026 commune borders. Merge the files on `commune_code`.

| File | Asked | Main variables |
|---|---|---|
| `demog_indicators_2018.csv` | Who lives in the commune in 2018: age, education, occupation, immigration, isolation, mobility, housing | `age_18_29`, `age_65p`, `no_diploma`, `higher_edu`, `blue_collar`, `clerical`, `executives`, `immigrants`, `living_alone`, `unemployment`, `pop_growth_08_18`, `work_outside`, `log_density` |
| `demo_indicators_changes_2013_2018.csv` | How the commune changed between 2013 and 2018 | `d_X` (change in X, in percentage points), `X_2013`, `X_2018` (levels), with X = `age_65p`, `low_edu`, `higher_edu`, `blue_collar`, `unemployment`, `immigrants`, `living_alone`, `vacant_homes`… |
| `excess_deaths_2020.csv` | Excess mortality in 2020, the first Covid year, compared with 2015–2019 | `excess_death_rate` (main indicator, %), `excess_deaths` (%), `deaths_2020`, `deaths_avg_15_19`, `few_deaths` (1 = unreliable) |

## Before using the data

- **Units.** Shares and rates are proportions (0.25 = 25%). `d_` columns are percentage points (2 = up 2 points). `excess_` columns are percentages (10 = 10% above 2015–2019). `death_rate_` columns are per 1,000 inhabitants.
- **Empty cell** = not available. It never means 0.
- **Codes are text.** In pandas: `pd.read_csv(f, dtype={"commune_code": str, "dep": str, "region": str})`.
- **Repeated columns.** `commune_name`, `dep`, `pop_2018`, `split_commune` and `borders_2022` appear in several files. Keep one copy when merging.
- **Coverage.** Paris, Lyon and Marseille are one row each. Mayotte is absent.
- **Occupations.** The six shares (`farmers` to `blue_collar`) sum to 1. Leave one out in a linear regression.
- **Education.** `low_edu` replaces `no_diploma` in the changes file because Insee's definition of "no diploma" changed between 2013 and 2018.
- **Excess mortality.** It counts all deaths, not only Covid deaths, and is not adjusted for age.
- **Timing.** `pop_2020` was published on 29 December 2022, after the vote. `death_rate_2020` and `excess_death_rate` use it. `excess_deaths` does not.

Source: Insee (2013 and 2018 censuses, civil-registration deaths, legal populations).

## All columns

### `demog_indicators_2018.csv`

Formerly `indicateurs_demographiques_rp2018_cog2026.csv`.

| Column | Meaning | Old name |
|---|---|---|
| `commune_code` | Insee commune code, 2026 geography. Text: keep the leading zero | `code_commune_2026` |
| `commune_name` | Commune name | `libelle` |
| `dep` | Département code (text) | `dep` |
| `region` | Region code (text) | `reg` |
| `n_merged` | Number of 2021 communes grouped in the 2026 commune | `nb_communes_2021_fusionnees` |
| `pop_2018` | Population in 2018 | `pop_2018` |
| `age_18_29` | Aged 18–29 / population | `part_18_29` |
| `age_15_29` | Aged 15–29 / population | `part_15_29` |
| `age_65p` | Aged 65 or over / population | `part_65p` |
| `dependency_ratio` | (Aged 0–14 + aged 65 or over) / aged 15–64. Can exceed 1 | `ratio_dependance` |
| `no_diploma` | No diploma, or primary certificate (CEP) only / people aged 15+ out of school | `part_sans_diplome` |
| `higher_edu` | Higher-education degree (bac+2 or more) / people aged 15+ out of school | `part_diplome_sup` |
| `farmers` | Farmers / labour force aged 15–64 | `part_agriculteurs` |
| `business_owners` | Craftspeople, shopkeepers and business owners / labour force aged 15–64 | `part_artisans_commercants` |
| `executives` | Executives and higher professionals (cadres) / labour force aged 15–64 | `part_cadres` |
| `intermediate` | Intermediate professions / labour force aged 15–64 | `part_prof_intermediaires` |
| `clerical` | Clerical, sales and service staff (employés) / labour force aged 15–64 | `part_employes` |
| `blue_collar` | Blue-collar workers (ouvriers) / labour force aged 15–64 | `part_ouvriers` |
| `living_alone` | People living alone / population in households | `part_vivant_seules` |
| `immigrants` | Immigrants (born abroad as foreigners, some now French) / population | `part_immigres` |
| `foreigners` | Foreign nationals / population | `part_etrangers` |
| `pop_growth_08_18` | Population growth 2008–2018, relative to 2008 | `croissance_pop_2008_2018` |
| `pop_growth_13_18` | Population growth 2013–2018, relative to 2013 | `croissance_pop_2013_2018` |
| `net_migration_13_18` | Growth not explained by births and deaths, 2013–2018 / 2013 population | `taux_solde_migratoire_2013_2018` |
| `natural_change_13_18` | (Births − deaths) 2013–2018 / 2013 population | `taux_solde_naturel_2013_2018` |
| `work_outside` | Work outside their commune / employed residents | `part_travail_hors_commune` |
| `car_commute` | Go to work mainly by car / employed residents | `part_voiture_travail` |
| `unemployment` | Unemployed / labour force aged 15–64 (census definition, not ILO) | `taux_chomage_rp` |
| `density` | Inhabitants per km² | `densite_hab_km2` |
| `log_density` | log(1 + density) | `log_densite` |
| `vacant_homes` | Vacant homes / all homes | `part_logements_vacants` |
| `second_homes` | Second and occasional homes / all homes | `part_residences_secondaires` |
| `non_eu` | Non-EU foreign nationals / population. Published for 118 communes only | `part_etrangers_hors_ue` |
| `non_eu_dep` | Same share for the whole département. Empty overseas | `part_etrangers_hors_ue_dep` |
| `small_commune` | 1 = fewer than 200 inhabitants: noisy shares | `petite_commune_moins_200hab` |
| `overseas` | 1 = overseas commune | `dom` |
| `borders_2022` | 1 = commune split after 2022, kept whole with its 2022 borders (60054, 85084, 15141) | `perimetre_2022_conserve` |

### `demo_indicators_changes_2013_2018`

Formerly `variations_2013_2018_cog2026.csv`.

| Column | Meaning | Old name |
|---|---|---|
| `commune_code` | Insee commune code, 2026 geography. Text: keep the leading zero | `code_commune_2026` |
| `commune_name` | Commune name | `libelle` |
| `dep` | Département code (text) | `dep` |
| `pop_2013` | Population in 2013 | `pop_2013` |
| `pop_2018` | Population in 2018 | `pop_2018` |
| `d_age_65p` | Change 2013–2018, points: aged 65 or over | `d_part_65p_pts` |
| `d_age_15_29` | Change 2013–2018, points: aged 15–29 | `d_part_15_29_pts` |
| `d_age_18_29` | Change 2013–2018, points: aged 18–29 | `d_part_18_29_pts` |
| `d_low_edu` | Change 2013–2018, points: lower-secondary certificate (BEPC) at most, among people aged 15+ out of school | `d_part_au_plus_bepc_pts` |
| `d_higher_edu` | Change 2013–2018, points: higher-education degree | `d_part_diplome_sup_pts` |
| `d_blue_collar` | Change 2013–2018, points: blue-collar workers | `d_part_ouvriers_pts` |
| `d_executives` | Change 2013–2018, points: executives and higher professionals | `d_part_cadres_pts` |
| `d_clerical` | Change 2013–2018, points: clerical, sales and service staff | `d_part_employes_pts` |
| `d_unemployment` | Change 2013–2018, points: unemployment rate | `d_taux_chomage_rp_pts` |
| `d_immigrants` | Change 2013–2018, points: immigrants | `d_part_immigres_pts` |
| `d_living_alone` | Change 2013–2018, points: people living alone | `d_part_vivant_seules_pts` |
| `d_vacant_homes` | Change 2013–2018, points: vacant homes | `d_part_logements_vacants_pts` |
| `d_work_outside` | Change 2013–2018, points: work outside their commune | `d_part_travail_hors_commune_pts` |
| `age_65p_2013` | Level in 2013: aged 65 or over | `part_65p_2013` |
| `age_65p_2018` | Level in 2018: aged 65 or over | `part_65p_2018` |
| `age_15_29_2013` | Level in 2013: aged 15–29 | `part_15_29_2013` |
| `age_15_29_2018` | Level in 2018: aged 15–29 | `part_15_29_2018` |
| `age_18_29_2013` | Level in 2013: aged 18–29 | `part_18_29_2013` |
| `age_18_29_2018` | Level in 2018: aged 18–29 | `part_18_29_2018` |
| `low_edu_2013` | Level in 2013: lower-secondary certificate (BEPC) at most, among people aged 15+ out of school | `part_au_plus_bepc_2013` |
| `low_edu_2018` | Level in 2018: lower-secondary certificate (BEPC) at most, among people aged 15+ out of school | `part_au_plus_bepc_2018` |
| `higher_edu_2013` | Level in 2013: higher-education degree | `part_diplome_sup_2013` |
| `higher_edu_2018` | Level in 2018: higher-education degree | `part_diplome_sup_2018` |
| `blue_collar_2013` | Level in 2013: blue-collar workers | `part_ouvriers_2013` |
| `blue_collar_2018` | Level in 2018: blue-collar workers | `part_ouvriers_2018` |
| `executives_2013` | Level in 2013: executives and higher professionals | `part_cadres_2013` |
| `executives_2018` | Level in 2018: executives and higher professionals | `part_cadres_2018` |
| `clerical_2013` | Level in 2013: clerical, sales and service staff | `part_employes_2013` |
| `clerical_2018` | Level in 2018: clerical, sales and service staff | `part_employes_2018` |
| `unemployment_2013` | Level in 2013: unemployment rate | `taux_chomage_rp_2013` |
| `unemployment_2018` | Level in 2018: unemployment rate | `taux_chomage_rp_2018` |
| `immigrants_2013` | Level in 2013: immigrants | `part_immigres_2013` |
| `immigrants_2018` | Level in 2018: immigrants | `part_immigres_2018` |
| `living_alone_2013` | Level in 2013: people living alone | `part_vivant_seules_2013` |
| `living_alone_2018` | Level in 2018: people living alone | `part_vivant_seules_2018` |
| `vacant_homes_2013` | Level in 2013: vacant homes | `part_logements_vacants_2013` |
| `vacant_homes_2018` | Level in 2018: vacant homes | `part_logements_vacants_2018` |
| `work_outside_2013` | Level in 2013: work outside their commune | `part_travail_hors_commune_2013` |
| `work_outside_2018` | Level in 2018: work outside their commune | `part_travail_hors_commune_2018` |
| `split_commune` | 1 = commune separated from another one after 2015 (14666, 14712, 76601, 76676): changes are empty | `perimetre_2013_modifie` |
| `borders_2022` | 1 = commune split after 2022, kept whole with its 2022 borders (60054, 85084, 15141) | `perimetre_2022_conserve` |

### `excess_deaths_2020.csv`

Formerly `surmortalite_2020_cog2026.csv`.

| Column | Meaning | Old name |
|---|---|---|
| `commune_code` | Insee commune code, 2026 geography. Text: keep the leading zero | `code_commune_2026` |
| `commune_name` | Commune name | `libelle` |
| `dep` | Département code (text) | `dep` |
| `deaths_avg_15_19` | Average deaths per year, 2015–2019, by commune of residence | `deces_moy_2015_2019` |
| `deaths_2020` | Deaths in 2020, by commune of residence | `deces_2020` |
| `pop_avg_15_19` | Average population, 2015–2019 | `pop_moy_2015_2019` |
| `pop_2020` | Population in 2020 | `pop_2020` |
| `death_rate_15_19` | Deaths per 1,000 inhabitants, 2015–2019 average | `taux_2015_2019_pour_1000` |
| `death_rate_2020` | Deaths per 1,000 inhabitants, 2020 | `taux_2020_pour_1000` |
| `excess_deaths` | Number of deaths in 2020 vs 2015–2019 average, % change | `exces_deces_2020_pct` |
| `excess_death_rate` | Death rate in 2020 vs 2015–2019, % change. **Main indicator** | `exces_taux_2020_pct` |
| `few_deaths` | 1 = fewer than 20 deaths per year in 2015–2019: excess is unreliable (29,304 communes) | `petit_effectif` |
| `split_commune` | 1 = commune separated from another one after 2015 (14666, 14712, 76601, 76676): excess is empty | `perimetre_modifie` |
| `borders_2022` | 1 = commune split after 2022, kept whole with its 2022 borders (60054, 85084, 15141) | `perimetre_2022_conserve` |
