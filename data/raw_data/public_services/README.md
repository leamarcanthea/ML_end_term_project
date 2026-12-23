# Public services: raw data

Files as downloaded (renamed only), used by `src/ml_farright/public_services_clean.py`.

| File | Source | Content |
|---|---|---|
| `education_etablissements_ouverts.csv` | Ministère de l'Éducation nationale (DEPP), "Adresse et géolocalisation des établissements d'enseignement du premier et second degrés", data.education.gouv.fr | Schools open today, with nature code, commune, coordinates, opening date ("Date de rentrée pédagogique") |
| `education_etablissements_fermes.csv` | Ministère de l'Éducation nationale (DEPP), "Établissements fermés" (RAMSESE), data.education.gouv.fr | Closed schools, with opening and closure dates, commune and coordinates |
| `drees_apl_medecins_generalistes_2015_2022.xlsx` | DREES, "Indicateur d'accessibilité potentielle localisée (APL) aux médecins généralistes", méthode concertée V2, data.gouv.fr | APL by commune, one sheet per edition: 2015–2019, 2021, 2022 (no 2020 edition). Extracted from the archive `Méthode_concertée_V2_2015-2022.7z` |
| `drees_soins_urgents_2015.xls`, `drees_soins_urgents_2019.xlsx` | DREES-DGOS, "Diagnostic d'accès aux soins urgents" at 31/12/2015 and 31/12/2019, data.gouv.fr | Emergency facilities in each commune and road time (INSEE Metric) to the nearest emergency department / SMUR |
| `drees_maternites_metric_2000.xlsx`, `_2008.xlsx`, `_2017.xlsx` | DREES, distances to the nearest maternity, files accompanying Études et Résultats n° 1201 (2021), drees.solidarites-sante.gouv.fr | Road time and distance (Metric) to the nearest maternity and type 3 maternity, communes of 1/1/2016 |
| `sncf_frequentation_gares_2015_2024.csv` | SNCF Gares & Connexions, "Fréquentation en gares 2015 – 2024 [Archive]", data.gouv.fr | Annual passengers per station, with UIC code and postal code |
| `sncf_gares_de_voyageurs.csv` | SNCF Gares & Connexions, "Gares de voyageurs", data.gouv.fr | Current stations with coordinates, commune and segment (A national, B regional, C local) |
| `anct_france_services_20261217.csv`, `anct_france_services_metadata.pdf` | ANCT, "Liste des structures labellisées France services", data.gouv.fr, extract of 17/12/2026 | France Services centres with labelling date, commune and coordinates |
| `communes_france_2026.csv` | "Communes et villes de France" 2026, data.gouv.fr | Town-hall coordinates of the 2026 communes (points used for straight-line distances) |
| `etalab_decoupage_administratif_communes_2026.json` | Etalab, `@etalab/decoupage-administratif` 6.1.0 (npm) | 2026 communes and the codes they absorbed: used only to place the 95 communes of 2022 that merged after 2022 |

Commune codes in these files follow the geography of their own year; the script converts them all to the communes of 1 January 2022 with `data/clean_data/passage_2003_2022.parquet`.
