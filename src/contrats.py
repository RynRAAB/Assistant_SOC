"""Contrats communs aux deux membres : la forme des données échangées.

À ne modifier qu'à deux. Si une donnée ne respecte pas le contrat,
Pydantic lève une erreur au lieu de laisser passer une valeur fausse.
"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Contrat(BaseModel):
    # Un champ non prévu est refusé. Une alerte contenant par exemple
    # "label": "PortScan" (la bonne réponse) est donc bloquée.
    model_config = ConfigDict(extra="forbid")


class Alert(Contrat):
    """Entrée : une alerte à analyser."""
    id: str
    description: str
    indicateurs: dict[str, str]
    caracteristiques: dict[str, int | float | str]


class Document(Contrat):
    """Corpus : un extrait de documentation (Membre 2)."""
    doc_id: str
    source: str
    texte: str
    doc_type: str
    version: str
    mitre_id: str | None = None

# Les 5 familles de l'échantillon CICIDS2017, plus "indetermine".
# Toute modification doit aussi être faite dans src/prompts.py.
IncidentType = Literal["normal", "scan", "deni_de_service", "force_brute",
                       "botnet", "indetermine"]

class Severity(Contrat):
    level: Literal["low", "medium", "high", "critical"]
    justification: str


class AnalysisResult(Contrat):
    """Sortie : l'analyse, au même format dans les deux modes."""
    summary: str
    incident_type: IncidentType
    severity: Severity
    indicators: list[str]
    mitre_techniques: list[str]
    next_checks: list[str]
    sources: list[str]  # doc_id des documents cités, toujours [] en baseline
    confidence: float = Field(ge=0, le=1)
