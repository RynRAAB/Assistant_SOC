"""Analyse les alertes CICIDS2017 et enregistre les réponses (étape A4).

    python 5_analyser.py dev baseline     alertes d'essai, LLM seul
    python 5_analyser.py dev rag          alertes d'essai, LLM + documents

    python 5_analyser.py reglage baseline alertes de réglage

    "test" à la place de "dev" : évaluation finale seulement (J5).

Ce script ne lit jamais les fichiers verite_*.json.
"""
import json
import sys
from pathlib import Path

from src.analyse import analyze
from src.contrats import Alert
from src.llm import PARAMETRES
from src.prompts import PROMPT_VERSION

RACINE = Path(__file__).parent
NOMS = {"baseline": "llm_only", "rag": "llm_rag"}

if (len(sys.argv) != 3 or sys.argv[1] not in ("dev", "reglage", "test")
        or sys.argv[2] not in NOMS):
    sys.exit("Usage : python 5_analyser.py dev|reglage|test baseline|rag")
jeu, mode = sys.argv[1:]

alertes = json.loads(
    (RACINE / f"data/echantillon/alertes_{jeu}.json").read_text(encoding="utf-8"))
resultats = []
for i, brut in enumerate(alertes, 1):
    alerte = Alert.model_validate(brut)
    ligne = {"id": alerte.id, "valide": True, "analyse": None, "erreur": None}
    mesures = {}
    try:
        ligne["analyse"] = analyze(alerte, mode, mesures).model_dump()
        analyse = ligne["analyse"]
        bilan = f"{analyse['incident_type']:<16} {analyse['severity']['level']:<8} {analyse['mitre_techniques']}"
    except ValueError as erreur:  # réponse refusée : comptée, pas corrigée
        ligne.update(valide=False, erreur=str(erreur))
        bilan = "RÉPONSE REFUSÉE"
    except RuntimeError as erreur:  # panne : on relance, le cache garde le reste
        sys.exit(f"{erreur}\nArrêt à {alerte.id}. Relance la même commande pour reprendre.")
    if not mesures:
        origine = "mock"
    else:
        origine = "cache" if mesures.pop("cache") else "API"
    ligne.update(mesures)
    resultats.append(ligne)
    print(f"[{i}/{len(alertes)}] {alerte.id} ({origine}) {bilan}", flush=True)

prefixe = "results" if jeu == "test" else jeu
if any("latence_s" not in r for r in resultats):
    prefixe = f"mock_{prefixe}"  # réponses fictives : jamais mélangées aux vraies
# Essais : un fichier par version du prompt, pour garder l'historique
suffixe = "" if jeu == "test" else f"_{PROMPT_VERSION}_reflexion"
sortie = RACINE / f"evaluation/{prefixe}_{NOMS[mode]}{suffixe}.json"
sortie.parent.mkdir(exist_ok=True)
sortie.write_text(json.dumps({
    "mode": mode,
    "prompt_version": PROMPT_VERSION,
    "parametres": PARAMETRES,
    "resultats": resultats,
}, ensure_ascii=False, indent=2), encoding="utf-8")
refusees = sum(not r["valide"] for r in resultats)
print(f"\n{len(resultats)} alertes, {refusees} réponse(s) refusée(s) -> {sortie}")
