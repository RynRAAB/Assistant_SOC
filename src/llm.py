"""Appel au LLM. Les deux modes passent par ici, avec les mêmes paramètres.

Chaque réponse est enregistrée dans evaluation/cache/. Une demande strictement
identique (modèle, paramètres, prompt, alerte, documents) est relue sur le
disque au lieu d'être renvoyée à l'API.
"""
import hashlib
import json
import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

URL = "https://integrate.api.nvidia.com/v1/chat/completions"
CACHE = Path(__file__).parent.parent / "evaluation/cache"
# Configuration figée après l'essai sur le jeu de réglage : la réflexion fait
# passer le Macro-F1 de 0,49 à 0,64. Ne plus modifier avant la fin de l'évaluation.
PARAMETRES = {
    "model": "nvidia/nemotron-3-ultra-550b-a55b",
    "temperature": 0.2,
    "seed": 42,
    "max_tokens": 8000,  # la réflexion compte dans ce plafond
    "chat_template_kwargs": {"enable_thinking": True, "medium_effort": True},
}

# Réponse fictive du mode mock : elle sert à travailler sans clé ni réseau,
# jamais à mesurer des résultats.
REPONSE_MOCK = json.dumps({
    "summary": "[MOCK] Réponse fictive, sans appel au LLM.",
    "incident_type": "indetermine",
    "severity": {"level": "low", "justification": "[MOCK]"},
    "indicators": [],
    "mitre_techniques": [],
    "next_checks": [],
    "sources": [],
    "confidence": 0.0,
})


def interroger_api(demande: dict) -> dict:
    cle = os.getenv("NVIDIA_API_KEY")
    if not cle:
        raise RuntimeError("NVIDIA_API_KEY absente : vérifie ton fichier .env.")

    for essai in range(4):
        debut = time.perf_counter()
        try:
            reponse = requests.post(
                URL,
                headers={"Authorization": f"Bearer {cle}"},
                json=demande,
                timeout=120,
            )
        except requests.RequestException as erreur:
            raise RuntimeError(f"API injoignable : {erreur}") from erreur
        latence = time.perf_counter() - debut  # sans les attentes entre essais
        # 429 = trop de requêtes, 5xx = serveur indisponible :
        # on attend 5, 10 puis 20 s avant de réessayer
        passager = reponse.status_code == 429 or reponse.status_code >= 500
        if not passager or essai == 3:
            break
        time.sleep(5 * 2**essai)

    if not reponse.ok:
        raise RuntimeError(f"Erreur HTTP {reponse.status_code} : {reponse.text}")
    contenu = reponse.json()
    return {
        # Si la réflexion est renvoyée avec la réponse, on ne garde que la suite
        "texte": (contenu["choices"][0]["message"]["content"] or "").split("</think>")[-1],
        "latence_s": round(latence, 2),
        "tokens": contenu.get("usage", {}).get("total_tokens"),
    }


def appeler_llm(messages: list[dict], mesures: dict | None = None) -> str:
    """Renvoie le texte du LLM. Si `mesures` est fourni, y ajoute la latence,
    les tokens et `cache` (True si la réponse vient du disque)."""
    load_dotenv()
    if os.getenv("LLM_MOCK") == "1":
        return REPONSE_MOCK

    demande = {**PARAMETRES, "messages": messages}
    empreinte = hashlib.sha256(
        json.dumps(demande, sort_keys=True).encode()).hexdigest()
    fichier = CACHE / f"{empreinte}.json"

    en_cache = fichier.exists()
    if en_cache:
        reponse = json.loads(fichier.read_text(encoding="utf-8"))
    else:
        reponse = interroger_api(demande)
        CACHE.mkdir(parents=True, exist_ok=True)
        fichier.write_text(json.dumps(reponse, ensure_ascii=False), encoding="utf-8")

    if mesures is not None:
        mesures.update(latence_s=reponse["latence_s"], tokens=reponse["tokens"],
                       cache=en_cache)
    return reponse["texte"]
