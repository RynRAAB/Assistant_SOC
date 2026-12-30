"""Compare les réponses du LLM aux bonnes réponses (étape A6).

    python 6_evaluer.py evaluation/dev_llm_only_v5.json

Affiche les mesures et les enregistre à côté, dans metriques_<nom>.json.
"""
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

RACINE = Path(__file__).parent
FAMILLES = ["normal", "scan", "deni_de_service", "force_brute", "botnet"]
# Réponses possibles en plus des familles. Les deux comptent comme des erreurs.
REPONSES = [*FAMILLES, "indetermine", "invalide"]

if len(sys.argv) != 2:
    sys.exit("Usage : python 6_evaluer.py evaluation/<fichier>.json")
fichier = Path(sys.argv[1])
donnees = json.loads(fichier.read_text(encoding="utf-8"))
resultats = donnees["resultats"]
nom_court = fichier.name.removeprefix("mock_")
jeu = "test" if nom_court.startswith("results") else nom_court.split("_")[0]
verites = {v["id"]: v for v in json.loads(
    (RACINE / f"data/echantillon/verite_{jeu}.json").read_text(encoding="utf-8"))}
if {r["id"] for r in resultats} != set(verites):
    sys.exit("Les alertes analysées ne correspondent pas au fichier de vérité.")

vrai = [verites[r["id"]]["famille"] for r in resultats]
predit = [r["analyse"]["incident_type"] if r["valide"] else "invalide" for r in resultats]

precision, rappel, f1, nombre = precision_recall_fscore_support(
    vrai, predit, labels=FAMILLES, average=None, zero_division=0)
matrice = confusion_matrix(vrai, predit, labels=REPONSES)[:len(FAMILLES)]
latences = [r["latence_s"] for r in resultats if "latence_s" in r]
tokens = [r["tokens"] for r in resultats if r.get("tokens")]

metriques = {
    "mode": donnees["mode"],
    "prompt_version": donnees["prompt_version"],
    "modele": donnees["parametres"]["model"],
    "alertes": len(resultats),
    "exactitude": float(np.mean([v == p for v, p in zip(vrai, predit)])),
    "macro_f1": float(f1.mean()),
    "taux_indetermine": predit.count("indetermine") / len(predit),
    "taux_invalide": predit.count("invalide") / len(predit),
    "latence_mediane_s": float(np.median(latences)) if latences else None,
    "latence_p95_s": float(np.percentile(latences, 95)) if latences else None,
    "tokens_moyens": float(np.mean(tokens)) if tokens else None,
    "par_famille": {
        f: {"precision": float(p), "rappel": float(r), "f1": float(s), "alertes": int(n)}
        for f, p, r, s, n in zip(FAMILLES, precision, rappel, f1, nombre)},
    "matrice_confusion": {"lignes_verite": FAMILLES, "colonnes_reponse": REPONSES,
                          "valeurs": matrice.tolist()},
}

for nom, valeur in metriques.items():
    if not isinstance(valeur, dict):
        print(f"{nom:<20} {valeur:.3f}" if isinstance(valeur, float) else f"{nom:<20} {valeur}")
print(f"\n{'famille':<17}{'précision':>10}{'rappel':>8}{'F1':>7}{'alertes':>9}")
for f, m in metriques["par_famille"].items():
    print(f"{f:<17}{m['precision']:>10.2f}{m['rappel']:>8.2f}{m['f1']:>7.2f}{m['alertes']:>9}")
print("\nMatrice de confusion (lignes : vérité, colonnes : réponse du LLM)")
print(" " * 17 + "".join(f"{c[:11]:>13}" for c in REPONSES))
for f, ligne in zip(FAMILLES, matrice):
    print(f"{f:<17}" + "".join(f"{n:>13}" for n in ligne))
print("\nErreurs :")
for r, v, p in zip(resultats, vrai, predit):
    if v != p:
        print(f"  {r['id']}  vérité : {v} ({verites[r['id']]['detail']})  réponse : {p}")

sortie = fichier.with_name(f"metriques_{fichier.name}")
sortie.write_text(json.dumps(metriques, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"\nMesures enregistrées : {sortie}")
