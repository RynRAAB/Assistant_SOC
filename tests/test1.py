import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from src import analyse, llm
from src.contrats import Alert
from src.prompts import construire_messages
from src.recherche import rechercher

ALERTES = json.loads(
    (Path(__file__).parent.parent / "data/fixtures/alertes.json").read_text(encoding="utf-8")
)
ALERTE = Alert.model_validate(ALERTES[0])


def simuler(monkeypatch, texte):
    monkeypatch.setattr(analyse, "appeler_llm", lambda messages: texte)


def reponse(**changements):
    return json.dumps({**json.loads(llm.REPONSE_MOCK), **changements})


def test_toutes_les_alertes_respectent_le_contrat():
    assert len([Alert.model_validate(a) for a in ALERTES]) == 5


def test_une_alerte_avec_label_est_refusee():
    with pytest.raises(ValidationError):
        Alert.model_validate({**ALERTES[0], "label": "PortScan"})


def test_seuls_les_documents_changent_entre_les_modes():
    base = construire_messages(ALERTE, [])
    rag = construire_messages(ALERTE, rechercher(ALERTE))
    assert base[0] == rag[0]
    avant = [m[1]["content"].split("DOCUMENTS :")[0] for m in (base, rag)]
    assert avant[0] == avant[1]
    assert "FIXTURE-T1046" in rag[1]["content"]
    assert "FIXTURE-T1046" not in base[1]["content"]


def test_json_entoure_de_texte_accepte(monkeypatch):
    simuler(monkeypatch, f"Voici :\n```json\n{reponse()}\n```")
    assert analyse.analyze(ALERTE).sources == []


@pytest.mark.parametrize("texte", [
    "pas de json",
    '{"summary": "coupé',
    '{"indicators": ["port": 443]}',
    reponse(confidence=3),
    reponse(severity={"level": "grave", "justification": "x"}),
])
def test_reponse_invalide_refusee(monkeypatch, texte):
    simuler(monkeypatch, texte)
    with pytest.raises(ValueError) as erreur:
        analyse.analyze(ALERTE)
    assert texte in str(erreur.value)


def test_source_acceptee_en_rag_mais_refusee_en_baseline(monkeypatch):
    simuler(monkeypatch, reponse(sources=["FIXTURE-T1046"]))
    assert analyse.analyze(ALERTE, "rag").sources == ["FIXTURE-T1046"]
    with pytest.raises(ValueError):
        analyse.analyze(ALERTE, "baseline")
