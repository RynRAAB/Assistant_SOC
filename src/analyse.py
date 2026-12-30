"""Point d'entrée commun : analyze(alerte, mode) -> AnalysisResult."""
from typing import Literal

from src.contrats import Alert, AnalysisResult
from src.llm import appeler_llm
from src.prompts import construire_messages
from src.recherche import rechercher


def extraire_json(texte: str) -> str:
    """Garde le JSON, même si le LLM l'entoure de texte ou de ```json."""
    debut, fin = texte.find("{"), texte.rfind("}")
    if debut == -1 or fin < debut:
        raise ValueError(f"Aucun JSON dans la réponse du LLM : {texte!r}")
    return texte[debut:fin + 1]


def analyze(
    alert: Alert,
    mode: Literal["baseline", "rag"] = "baseline",
    mesures: dict | None = None,  # facultatif : reçoit latence et tokens
) -> AnalysisResult:
    if mode not in ("baseline", "rag"):
        raise ValueError(f"Mode inconnu : {mode}")

    # Seule différence entre les deux modes : les documents fournis
    documents = rechercher(alert) if mode == "rag" else []

    texte = appeler_llm(construire_messages(alert, documents), mesures)
    try:
        resultat = AnalysisResult.model_validate_json(extraire_json(texte))
    except ValueError as erreur:
        # On montre la réponse complète pour comprendre ce qui ne va pas
        raise ValueError(f"{erreur}\n--- Réponse brute du LLM ---\n{texte}") from erreur

    inventees = set(resultat.sources) - {d.doc_id for d in documents}
    if inventees:
        raise ValueError(f"Sources inventées par le LLM : {sorted(inventees)}")
    return resultat
