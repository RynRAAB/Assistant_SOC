"""Recherche de documents pour le mode RAG (Membre 2).

PROVISOIRE : renvoie toujours les documents fictifs, sans vraie recherche.
Le Membre 2 remplacera le contenu de la fonction par FAISS, en gardant
la même signature : le reste du code n'aura pas à changer.
"""
from pathlib import Path

from src.contrats import Alert, Document

FICHIER = Path(__file__).parent.parent / "data/fixtures/documents.jsonl"


def rechercher(alerte: Alert, top_k: int = 3) -> list[Document]:
    lignes = FICHIER.read_text(encoding="utf-8").splitlines()
    return [Document.model_validate_json(ligne) for ligne in lignes][:top_k]
