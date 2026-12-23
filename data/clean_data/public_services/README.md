# Public services: clean data (communes of 1 January 2022)

Built by `src/ml_farright/public_services_clean.py` from `data/raw_data/public_services/`
(`uv run python src/ml_farright/public_services_clean.py`, about 40 seconds).

Every file has **one row per commune of 2022 (34,955 rows)**, key `code_insee` (text: keep the leading zeros and `2A`/`2B`), like the other clean files of the project. Communes merged since the source year are combined (population-weighted means for times and APL, sums for counts, maximum for presence). Paris, Lyon and Marseille are one row each.

`merged_after_2022 = 1` marks the 95 communes of 2022 that merged into another commune between 2023 and 2026. Facilities still open today in those communes are recorded under the commune that absorbed them, and their distances start from that commune's town hall, so their values are approximate.

## Files and main variables

| File | Asked | Main variables |
|---|---|---|
| `primary_schools_2012_2021.csv` | Number of primary schools; a closure 2012–2021 | `schools_Y` (open in school year Y), `closures_Y`, `any_closure_2012_2021`, `lost_last_school`, `year_lost_last_school` |
| `primary_school_closures_2012_2021.csv` | (detail) | One row per closure, with `closure_type`: last school in commune / replaced by a new school within a year (often an administrative merger) / commune keeps another school |
| `gp_access_apl_2015_2022.csv` | GP accessibility (APL), level and change | `apl_Y` (all GPs), `apl65_Y` (GPs aged 65 or under), `apl_change_2015_2021`, `apl_pct_change_2015_2021`, `underserved_Y` (APL ≤ 2.5), `became_underserved_2015_2021` |
| `emergency_access_2015_2019.csv` | Time to the nearest emergency unit | `time_ed_or_smur_Y` (road minutes to the nearest emergency department or SMUR), `over_30min_Y`, `became_over_30min`, `has_emergency_dept_Y`, `lost_emergency_dept` |
| `maternity_access_2000_2008_2017.csv` | Time to the nearest maternity | `time_mat_Y` (road minutes), `km_mat_Y`, `time_mat3_Y` (type 3), `over_45min_Y`, `became_over_45min_2008_2017`, `has_maternity_Y`, `lost_maternity_2008_2017` |
| `lycee_distance_2012_2021.csv` | Distance to the nearest lycée | `km_lycee_Y` (any), `km_lycee_gt_Y` (general/technological), `km_lycee_pro_Y` (vocational), `n_lycee_Y`, `lost_lycee_2012_2021` |
| `station_distance_2015_2021.csv` | Distance to the nearest train station | `km_station_Y` (stations of the current SNCF list), `km_station_ab_Y` (national/regional), `km_station_incl_unlisted_Y` (also counts 231 small halts, use it to capture closures), `lost_station_2015_2021`; blank in Corsica and overseas (`no_sncf_network`) |
| `france_services.csv` | France Services before 2022 | `france_services_before_2022`, `france_services_fixed_before_2022` (no bus bases), `first_france_services_year`, `km_france_services_end_2021` |
| `commune_points_cog2022.csv` | (support) | Town-hall latitude/longitude used for all straight-line distances |

## Definitions and limits

- **Years.** School years are rentrées (school open on 1 October of year Y). APL editions: 2015–2019, 2021, 2022 (no 2020). Emergency: 31/12/2015 and 31/12/2019 only. Maternity: 2000, 2008, 2017 only. Stations: 2015–2021 (no SNCF data before 2015).
- **Minutes vs km.** Emergency and maternity are road times by car from DREES (INSEE Metric), from the commune's main village. Lycées, stations and France Services are straight-line km from the town hall, computed here; they are not road times.
- **Schools** include public and private (also hors contrat), because the closed-schools file has no sector; counts are about 1–2% above the official DEPP series (public + private under contract), with the same trend.
- **Stations.** A station is in service in year Y if it had at least one passenger. Some unlisted halts may now be served by coach only. 2020–2021 include COVID suspensions.
- **France Services** started on 1 January 2020; the list contains structures labelled today, so a few centres closed since may be missing (1,741 main centres labelled before 2022 here, 1,745 officially at 1 November 2021).
- **Controls** printed at the end of the script compare the totals with official figures.
