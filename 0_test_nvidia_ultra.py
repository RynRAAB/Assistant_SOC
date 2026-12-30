"""Premier échange avec un modèle qui rédige du texte (LLM génératif).

C'est ce type de modèle qu'il faut pour le chatbot et les analyses du projet.
"""
import os
import sys

import requests
from dotenv import load_dotenv

URL = "https://integrate.api.nvidia.com/v1/chat/completions"
MODELE = "nvidia/nemotron-3.5-lightning-30b-a3b"

load_dotenv()
cle = os.getenv("NVIDIA_API_KEY")
if not cle:
    sys.exit("Clé absente : copie .env.example en .env et mets-y ta clé.")

demande = {
    "model": MODELE,
    "messages": [
        # system = les consignes générales ; user = la question
        {
            "role": "system",
            "content": "Tu es un assistant SOC défensif. Réponds en français, "
                       "brièvement, et n'invente aucun fait.",
        },
        {
            "role": "user",
            "content": "Explique cette alerte : 192.0.2.15 a contacté 500 ports "
                       "différents de 198.51.100.10 en 60 secondes.",
        },
    ],
    "temperature": 0.2,  # basse = réponses plus stables
    "max_tokens": 2000,
    "seed": 42,  # aide à obtenir la même réponse d'un essai à l'autre
    # Pas de réflexion interne : plus rapide et moins de tokens
    "chat_template_kwargs": {"enable_thinking": False},
}

reponse = requests.post(
    URL,
    headers={"Authorization": f"Bearer {cle}"},
    json=demande,
    timeout=120,
)
if not reponse.ok:
    sys.exit(f"Erreur HTTP {reponse.status_code} : {reponse.text}")

print(reponse.json()["choices"][0]["message"]["content"])
