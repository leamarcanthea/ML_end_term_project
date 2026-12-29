"""
Construit la table communale des indicateurs démographiques RP2018 (Insee),
harmonisée au Code officiel géographique 2022, pour prédire le vote
Le Pen + Zemmour au 1er tour de la présidentielle 2022.

Usage : python construire_indicateurs_rp2018.py DOSSIER_SOURCES DOSSIER_SORTIE
DOSSIER_SOURCES contient les CSV extraits des ZIP Insee (voir README) et
commune_2022.csv, mvtcommune_2022.csv (COG 2022).

Principe : on agrège d'abord les EFFECTIFS par commune 2022 (somme des
communes fusionnées), puis on calcule les parts. Les valeurs manquantes
restent manquantes (jamais remplacées par 0).
Paris, Lyon, Marseille : une ligne par commune (arrondissements exclus).
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

SRC, OUT = Path("data/raw_data"), Path("data/clean_data")  # raw census files, results
OUT.mkdir(parents=True, exist_ok=True)


def base_cc(nom, cols):
    d = pd.read_csv(SRC / nom, sep=";", dtype={"CODGEO": str}, usecols=["CODGEO"] + cols)
    return d.set_index("CODGEO")


def btt(nom, var, modalites):
    """Tableau détaillé : effectifs par commune pour chaque modalité, + total."""
    d = pd.read_csv(SRC / nom, sep=";", dtype=str, usecols=["NIVGEO", "CODGEO", var, "NB"])
    d = d[d.NIVGEO == "COM"]
    d["NB"] = d["NB"].astype(float)
    t = d.pivot_table(index="CODGEO", columns=var, values="NB", aggfunc="sum")
    res = pd.DataFrame({nouveau: t[m] for m, nouveau in modalites.items()})
    res[f"{nom.split('_')[2]}_total"] = t.sum(axis=1, min_count=1)
    return res


# ---------- 1. Effectifs bruts (géographie 2021) ----------
struct = base_cc("base-cc-evol-struct-pop-2018.CSV",
                 ["P18_POP", "P18_POP0014", "P18_POP1529", "P18_H65P", "P18_F65P"])
dipl = base_cc("base-cc-diplomes-formation-2018.CSV",
               ["P18_POP1824", "P18_POP2529", "P18_NSCOL15P", "P18_NSCOL15P_DIPLMIN",
                "P18_NSCOL15P_SUP2", "P18_NSCOL15P_SUP34", "P18_NSCOL15P_SUP5"])
CS = [f"C18_ACT1564_CS{i}" for i in range(1, 7)]
emploi = base_cc("base-cc-emploi-pop-active-2018.CSV",
                 ["P18_POP1564", "P18_ACT1564", "P18_CHOM1564"] + CS)
caract = base_cc("base-cc-caract_emp-2018.CSV",
                 ["P18_ACTOCC15P", "P18_ACTOCC15P_ILT2P", "P18_ACTOCC15P_VOITURE"])
hist = base_cc("base-cc-serie-historique-2018.CSV",
               ["P18_POP", "P13_POP", "P08_POP", "SUPERF", "NAIS1318", "DECE1318",
                "P18_LOG", "P18_LOGVAC", "P18_RSECOCC"]).rename(columns={"P18_POP": "P18_POP_HIST"})
img = btt("BTT_TD_IMG1A_2018.CSV", "IMMI", {"1": "n_immigres"})        # 1 = immigré
nat = btt("BTT_TD_NAT1_2018.CSV", "INATC", {"2": "n_etrangers"})       # 2 = étranger
men = btt("BTT_TD_MEN7_2018.CSV", "MOCO", {"32": "n_vivant_seules"})   # 32 = personne seule

eff = pd.concat([struct, dipl, emploi, caract, hist, img, nat, men], axis=1)
eff.index.name = "code_rp2018"

# ---------- 2. Passage COG 2021 -> COG 2022 ----------
cog = pd.read_csv("data/raw_data/commune_2022.csv", dtype=str)
com22 = cog[cog.TYPECOM == "COM"].set_index("COM")
parent = cog[cog.TYPECOM.isin(["COMD", "COMA"])].set_index("COM")["COMPARENT"].to_dict()
mvt = pd.read_csv("data/raw_data/v_mvt_commune_2026.csv", dtype=str)
mvt = mvt[(mvt.DATE_EFF > "2021-01-01") & (mvt.TYPECOM_AV == "COM") & (mvt.TYPECOM_AP == "COM")]
succ = mvt[mvt.COM_AV != mvt.COM_AP].groupby("COM_AV")["COM_AP"].last().to_dict()


def vers_2022(code):
    for _ in range(5):
        if code in com22.index:
            return code
        code = parent.get(code) or succ.get(code) or code
    return code if code in com22.index else None


corr = pd.read_parquet("data/clean_data/correspondance_communes_2022.parquet")
corr = dict(zip(corr["code_ancien"], corr["code_2022"]))  # any commune code -> final code
arm = set(cog[cog.TYPECOM == "ARM"].COM)  # Paris, Lyon, Marseille: arrondissements left out (the whole city is already in the file)
passage = pd.Series({c: None if c in arm else corr.get(c) for c in eff.index}, name="code_commune_2022")
non_rattaches = passage[passage.isna()]
eff = eff.join(passage)
eff = eff[eff.code_commune_2022.notna()]
n_fusion = eff.groupby("code_commune_2022").size()
# min_count=1 : une somme de valeurs toutes manquantes reste manquante
E = eff.drop(columns="code_commune_2022").groupby(eff.code_commune_2022).sum(min_count=1)
# une valeur manquante dans une seule commune fusionnée rend la somme incomplète -> NaN
incomplet = eff.drop(columns="code_commune_2022").isna().groupby(eff.code_commune_2022).any()
E = E.mask(incomplet)

# ---------- 3. Indicateurs ----------
def part(num, den):
    return np.where(den > 0, num / den, np.nan)

I = pd.DataFrame(index=E.index)
I.index.name = "code_commune_2022"
I["libelle"] = com22["LIBELLE"].reindex(I.index)
I["dep"] = com22["DEP"].reindex(I.index)
I["reg"] = com22["REG"].reindex(I.index)
I["nb_communes_2021_fusionnees"] = n_fusion
I["pop_2018"] = E.P18_POP
# Âge
I["part_18_29"] = part(E.P18_POP1824 + E.P18_POP2529, E.P18_POP)
I["part_15_29"] = part(E.P18_POP1529, E.P18_POP)
I["part_65p"] = part(E.P18_H65P + E.P18_F65P, E.P18_POP)
I["ratio_dependance"] = part(E.P18_POP0014 + E.P18_H65P + E.P18_F65P, E.P18_POP1564)
# Éducation (15 ans ou plus non scolarisés)
I["part_sans_diplome"] = part(E.P18_NSCOL15P_DIPLMIN, E.P18_NSCOL15P)
I["part_diplome_sup"] = part(E.P18_NSCOL15P_SUP2 + E.P18_NSCOL15P_SUP34 + E.P18_NSCOL15P_SUP5, E.P18_NSCOL15P)
# Groupes sociaux parmi les actifs 15-64 ans (composition : somme = 1)
den_cs = E[CS].sum(axis=1, min_count=6)
for i, nom in enumerate(["agriculteurs", "artisans_commercants", "cadres",
                         "prof_intermediaires", "employes", "ouvriers"], 1):
    I[f"part_{nom}"] = part(E[f"C18_ACT1564_CS{i}"], den_cs)
# Isolement
I["part_vivant_seules"] = part(E.n_vivant_seules, E.MEN7_total)
# Immigration
I["part_immigres"] = part(E.n_immigres, E.IMG1A_total)
I["part_etrangers"] = part(E.n_etrangers, E.NAT1_total)
# Déclin / dynamique démographique
I["croissance_pop_2008_2018"] = part(E.P18_POP_HIST - E.P08_POP, E.P08_POP)
I["croissance_pop_2013_2018"] = part(E.P18_POP_HIST - E.P13_POP, E.P13_POP)
I["taux_solde_migratoire_2013_2018"] = part((E.P18_POP_HIST - E.P13_POP) - (E.NAIS1318 - E.DECE1318), E.P13_POP)
I["taux_solde_naturel_2013_2018"] = part(E.NAIS1318 - E.DECE1318, E.P13_POP)
# Mobilité
I["part_travail_hors_commune"] = part(E.P18_ACTOCC15P_ILT2P, E.P18_ACTOCC15P)
I["part_voiture_travail"] = part(E.P18_ACTOCC15P_VOITURE, E.P18_ACTOCC15P)
# Contrôles
I["taux_chomage_rp"] = part(E.P18_CHOM1564, E.P18_ACT1564)
I["densite_hab_km2"] = part(E.P18_POP_HIST, E.SUPERF)
I["log_densite"] = np.log1p(I["densite_hab_km2"])
I["part_logements_vacants"] = part(E.P18_LOGVAC, E.P18_LOG)
I["part_residences_secondaires"] = part(E.P18_RSECOCC, E.P18_LOG)
# Drapeaux de fiabilité
I["petite_commune_moins_200hab"] = (I.pop_2018 < 200).astype(int)
I["dom"] = I.dep.str.len().eq(3).astype(int)

manquantes = sorted(set(corr.values()) - set(I.index))
I.reset_index().to_csv(OUT / "indicateurs_demographiques_rp2018_cog2022.csv", index=False, float_format="%.6g")
eff.reset_index()[["code_rp2018", "code_commune_2022"]].to_csv(OUT / "passage_rp2018_cog2022.csv", index=False)
print("Communes COG2022 :", len(com22), "| lignes produites :", len(I),
      "| communes 2022 sans RP2018 :", manquantes, "| codes RP non rattachés :", list(non_rattaches.index)) #34,829 communes = 34,846 - 17 in Mayotte (not in this census). Not matched: only the 45 arrondissements of Paris, Lyon and Marseille, left out on purpose
