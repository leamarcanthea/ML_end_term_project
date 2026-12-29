"""
Variations 2013 -> 2018 des indicateurs démographiques (modèle dynamique C).

Usage : python construire_variations_2013_2018.py DOSSIER_SOURCES DOSSIER_SORTIE

Principe : pour chaque indicateur, on calcule la part en 2013 et en 2018 avec la
MÊME définition, puis l'écart en points de pourcentage (100 x (part18 - part13)).
Aucune estimation. Les effectifs sont sommés par commune 2022 avant le calcul
des parts. Valeur manquante si l'un des deux millésimes est manquant.

Sources :
- 2013 et 2018 dans les mêmes bases communales RP2018 (variables P13_/C13_ et
  P18_/C18_, déjà en géographie 2021) : âge, diplômes, CSP, chômage, ménages,
  logements, lieu de travail.
- Immigrés 2013 : tableau BTT_TD_IMG1A_2013 du RP2013 (géographie au 01/01/2015),
  ramené à la géographie 2022 avec mvtcommune_2022.csv.
Paris, Lyon, Marseille : une ligne par ville dans le fichier communal ;
fichier séparé pour les 45 arrondissements.
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

SRC, OUT = Path("data/raw_data"), Path("data/clean_data")  # raw census files, results
OUT.mkdir(parents=True, exist_ok=True)
CS = [1, 2, 3, 4, 5, 6]


def base_cc(nom, cols):
    d = pd.read_csv(SRC / nom, sep=";", dtype={"CODGEO": str}, usecols=["CODGEO"] + cols)
    return d.set_index("CODGEO")


def img1a(nom, enc):
    d = pd.read_csv(SRC / nom, sep=";", dtype=str, encoding=enc, usecols=["NIVGEO", "CODGEO", "IMMI", "NB"])
    d = d[d.NIVGEO.isin(["COM", "ARM"])]
    d["NB"] = d.NB.astype(float)
    t = d.pivot_table(index="CODGEO", columns="IMMI", values="NB", aggfunc="sum")
    return pd.DataFrame({"immigres": t["1"], "pop_img": t.sum(axis=1, min_count=1)})


# ---------- 1. Effectifs, géographie 2021 (bases RP2018) ----------
cols = {}
for a in ("13", "18"):
    cols[a] = {
        "base-cc-evol-struct-pop-2018.CSV": [f"P{a}_POP", f"P{a}_POP1529", f"P{a}_H65P", f"P{a}_F65P"],
        "base-cc-diplomes-formation-2018.CSV": [f"P{a}_POP1824", f"P{a}_POP2529", f"P{a}_NSCOL15P", f"P{a}_NSCOL15P_DIPLMIN"]
            + ([f"P13_NSCOL15P_SUP"] if a == "13" else ["P18_NSCOL15P_BEPC", "P18_NSCOL15P_SUP2", "P18_NSCOL15P_SUP34", "P18_NSCOL15P_SUP5"]),
        "base-cc-emploi-pop-active-2018.CSV": [f"P{a}_ACT1564", f"P{a}_CHOM1564"] + [f"C{a}_ACT1564_CS{i}" for i in CS],
        "base-cc-caract_emp-2018.CSV": [f"P{a}_ACTOCC15P", f"P{a}_ACTOCC15P_ILT2P"],
        "base-cc-coupl-fam-men-2018.CSV": [f"C{a}_PMEN", f"C{a}_PMEN_MENPSEUL"],
        "base-cc-serie-historique-2018.CSV": [f"P{a}_LOG", f"P{a}_LOGVAC"],
    }
fichiers = cols["13"].keys()
E21 = pd.concat([base_cc(f, cols["13"][f] + cols["18"][f]) for f in fichiers], axis=1)
E21 = E21.loc[:, ~E21.columns.duplicated()]
E21 = E21.join(img1a("BTT_TD_IMG1A_2018.CSV", "utf-8").add_suffix("_18"))
E15 = img1a("BTT_TD_IMG1A_2013.txt", "latin-1").add_suffix("_13")   # géographie 2015

# ---------- 2. Passage vers le COG 2022 ----------
cog = pd.read_csv("data/raw_data/commune_2022.csv", dtype=str)
com22 = set(cog[cog.TYPECOM == "COM"].COM)
arm = cog[cog.TYPECOM == "ARM"].set_index("COM")
parent = cog[cog.TYPECOM.isin(["COMD", "COMA"])].set_index("COM")["COMPARENT"].to_dict()
mvt = pd.read_csv("data/raw_data/v_mvt_commune_2026.csv", dtype=str)
corr = pd.read_parquet("data/clean_data/correspondance_communes_2022.parquet")
corr = dict(zip(corr["code_ancien"], corr["code_2022"]))  # any commune code -> final code


def table_passage(codes, depuis):
    m = mvt[(mvt.DATE_EFF > depuis) & (mvt.TYPECOM_AV == "COM") & (mvt.TYPECOM_AP == "COM")
            & (mvt.MOD != "21")]
    succ = m[m.COM_AV != m.COM_AP].groupby("COM_AV")["COM_AP"].last().to_dict()

    def vers(c):
        for _ in range(10):
            if c in com22 or c in arm.index:
                return c
            c = parent.get(c) or succ.get(c) or c
        return c if c in com22 else None
    return pd.Series({c: c if c in arm.index else corr.get(c) for c in codes})


def agrege(E, passage):
    E = E[passage.reindex(E.index).notna().values]
    cle = passage.reindex(E.index)
    S = E.groupby(cle).sum(min_count=1)
    return S.mask(E.isna().groupby(cle).any())


S21 = agrege(E21, table_passage(E21.index, "2021-01-01"))
S15 = agrege(E15, table_passage(E15.index, "2015-01-01"))
# Communes rétablies (scission) après 2015 : les valeurs 2013 des bases RP2018
# portent sur l'ancien périmètre fusionné (ex. Troarn 14712 inclut Sannerville 14666
# en 2013), et le RP2013 aussi pour Saint-Lucien / Sigy-en-Bray. On vide 2013 pour
# la commune rétablie et sa commune d'origine.
r = mvt[(mvt.DATE_EFF > "2015-01-01") & (mvt.DATE_EFF <= "2022-01-01") & (mvt.MOD == "21")]  # RP2013 = géographie 2015. We stop in 2022, as the register goes up to 2026
scission = sorted(set(r[r.TYPECOM_AP == "COM"].COM_AP) | set(r[r.TYPECOM_AV == "COM"].COM_AV))
S = S21.join(S15, how="left")
cols13 = [c for c in S.columns if c.startswith(("P13_", "C13_")) or c.endswith("_13")]
S.loc[S.index.isin(scission), cols13] = np.nan

# ---------- 3. Indicateurs 2013, 2018 et écarts ----------
def part(num, den):
    return pd.Series(np.where(den > 0, num / den, np.nan), index=num.index)


def niveaux(S, a):
    cs_tot = S[[f"C{a}_ACT1564_CS{i}" for i in CS]].sum(axis=1, min_count=6)
    sup = S["P13_NSCOL15P_SUP"] if a == "13" else S[["P18_NSCOL15P_SUP2", "P18_NSCOL15P_SUP34", "P18_NSCOL15P_SUP5"]].sum(axis=1, min_count=3)
    # « au plus BEPC » : en 2013 DIPLMIN inclut déjà le BEPC ; en 2018 il faut l'ajouter
    bepc = S["P13_NSCOL15P_DIPLMIN"] if a == "13" else S["P18_NSCOL15P_DIPLMIN"] + S["P18_NSCOL15P_BEPC"]
    return {
        "part_65p": part(S[f"P{a}_H65P"] + S[f"P{a}_F65P"], S[f"P{a}_POP"]),
        "part_15_29": part(S[f"P{a}_POP1529"], S[f"P{a}_POP"]),
        "part_18_29": part(S[f"P{a}_POP1824"] + S[f"P{a}_POP2529"], S[f"P{a}_POP"]),
        "part_au_plus_bepc": part(bepc, S[f"P{a}_NSCOL15P"]),
        "part_diplome_sup": part(sup, S[f"P{a}_NSCOL15P"]),
        "part_ouvriers": part(S[f"C{a}_ACT1564_CS6"], cs_tot),
        "part_cadres": part(S[f"C{a}_ACT1564_CS3"], cs_tot),
        "part_employes": part(S[f"C{a}_ACT1564_CS5"], cs_tot),
        "taux_chomage_rp": part(S[f"P{a}_CHOM1564"], S[f"P{a}_ACT1564"]),
        "part_immigres": part(S[f"immigres_{a}"], S[f"pop_img_{a}"]),
        "part_vivant_seules": part(S[f"C{a}_PMEN_MENPSEUL"], S[f"C{a}_PMEN"]),
        "part_logements_vacants": part(S[f"P{a}_LOGVAC"], S[f"P{a}_LOG"]),
        "part_travail_hors_commune": part(S[f"P{a}_ACTOCC15P_ILT2P"], S[f"P{a}_ACTOCC15P"]),
    }


def tableau(S):
    n13, n18 = niveaux(S, "13"), niveaux(S, "18")
    T = pd.DataFrame(index=S.index)
    T["pop_2013"], T["pop_2018"] = S["P13_POP"], S["P18_POP"]
    for k in n13:
        T[f"d_{k}_pts"] = 100 * (n18[k] - n13[k])
    for k in n13:
        T[f"{k}_2013"], T[f"{k}_2018"] = n13[k], n18[k]
    return T


est_arm = S.index.isin(arm.index)
C = tableau(S[~est_arm])
C.index.name = "code_commune_2022"
lib = cog[cog.TYPECOM == "COM"].set_index("COM")
C.insert(0, "libelle", lib["LIBELLE"].reindex(C.index))
C.insert(1, "dep", lib["DEP"].reindex(C.index))
C["perimetre_2013_modifie"] = C.index.isin(scission).astype(int)
C.reset_index().to_csv(OUT / "variations_2013_2018_cog2022.csv", index=False, float_format="%.6g")

A = tableau(S[est_arm])
A.index.name = "code_arrondissement"
A.insert(0, "libelle", arm.loc[A.index, "LIBELLE"])
A.insert(1, "code_commune_2022", arm.loc[A.index, "COMPARENT"])
A.reset_index().to_csv(OUT / "variations_2013_2018_arrondissements_PLM.csv", index=False, float_format="%.6g")
print("communes :", len(C), "| arrondissements :", len(A), "| scissions :", list(scission))
