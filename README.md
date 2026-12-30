# Assistant SOC : analyse d'alertes réseau par LLM

Projet étudiant réalisé à deux. L'assistant reçoit une alerte réseau et renvoie une
analyse structurée : résumé, type d'incident, gravité justifiée, indicateurs,
techniques MITRE ATT&CK possibles et vérifications à effectuer.

**Question étudiée :** fournir des documents de référence au LLM (RAG) améliore-t-il
ses analyses par rapport au LLM seul ?

Usage strictement défensif : l'assistant aide l'analyste, il ne décide pas à sa place.

## État d'avancement

| Partie | État |
|---|---|
| Format commun des données et prompt SOC | Fait |
| Exploration et nettoyage de CICIDS2017 | Fait |
| Création des alertes à partir des flux | Fait |
| Analyse par le LLM seul et réglage | Fait |
| Annotation de la gravité des alertes de test | En cours |
| Interface Streamlit | À faire |
| Évaluation finale sur les 60 alertes de test | À faire |
| RAG sur MITRE ATT&CK (second membre) | À intégrer |

Le mode `rag` existe déjà dans le code, mais il utilise pour l'instant trois documents
fictifs. Il sert seulement à vérifier que les deux parties s'assemblent.

## Fonctionnement

```
CICIDS2017 → nettoyage → alertes → prompt → LLM → contrôle du format → évaluation
```

- **Modèle** : `nvidia/nemotron-3-ultra-550b-a55b`, par l'API NVIDIA. Aucun entraînement.
- **Contrôle du format** : chaque réponse est vérifiée avec Pydantic. Une réponse
  incorrecte ou qui cite une source inexistante est refusée et comptée comme telle.
- **Cache** : une demande déjà faite est relue sur le disque, sans nouvel appel.

## Installation

```bash
python -m pip install -r requirements.txt
```

Copier `.env.example` en `.env`, puis y mettre sa clé API NVIDIA
(à créer sur [build.nvidia.com](https://build.nvidia.com)).
Le fichier `.env` ne doit jamais être publié.

Vérifier l'installation, sans utiliser l'API :

```bash
python -m pytest
```

## Données

Télécharger `GeneratedLabelledFlows.zip` sur le
[site de l'UNB](https://www.unb.ca/cic/datasets/ids-2017.html) et le décompresser dans
`data/raw/`. Ces fichiers sont trop volumineux pour le dépôt.

## Utilisation

| Commande | Rôle |
|---|---|
| `python analyse.py` | Analyser 5 alertes fictives, pour un premier essai |
| `python 4_explorer.py` | Décrire les fichiers CICIDS2017 |
| `python 5_nettoyer.py` | Nettoyer les flux |
| `python 4_creer_alertes.py` | Créer les alertes de test et d'essai |
| `python 4_creer_alertes.py reglage` | Créer les alertes de réglage |
| `python 5_analyser.py reglage baseline` | Analyser un jeu d'alertes avec le LLM seul |
| `python 6_evaluer.py evaluation/<fichier>.json` | Calculer les scores |
| `python 7_annoter.py creer` | Préparer l'annotation de la gravité |

## Préparation des données

**Nettoyage** : sur 3 119 345 lignes lues, 2 830 425 flux sont gardés.

| Retiré | Lignes |
|---|---|
| Lignes vides | 288 602 |
| Doublons exacts | 203 |
| Durées négatives | 115 |

Les heures, enregistrées sans AM/PM, sont aussi corrigées.

**Alertes** : une alerte regroupe les connexions d'une source vers une destination, avec
le même protocole, pendant 1 minute. C'est la plus longue fenêtre testée qui donne assez
d'alertes dans chaque famille.

| Famille | Étiquettes CICIDS2017 |
|---|---|
| Normal | BENIGN |
| Scan | PortScan |
| Déni de service | DoS Hulk, GoldenEye, slowloris, Slowhttptest, DDoS |
| Force brute | FTP-Patator, SSH-Patator, Web Attack - Brute Force |
| Botnet | Bot |

Heartbleed, Infiltration et SQL Injection sont écartés car trop rares, XSS car invisible
sans le contenu des échanges.

**Contre les fuites de réponse** : les étiquettes sont gardées dans des fichiers séparés,
les adresses IP sont remplacées, les dates retirées et l'ordre des alertes mélangé.

**Trois jeux distincts** : essai (10 alertes), réglage (35) et test (60). Le jeu de test
est réservé à l'évaluation finale.

## Premiers résultats

LLM seul, sur les 35 alertes de **réglage**. Ce ne sont pas les résultats finaux.

| | Sans réflexion | Avec réflexion |
|---|---|---|
| Bonnes réponses | 51 % | 69 % |
| Macro-F1 | 0,49 | 0,64 |
| Réponses au format invalide | 0 % | 0 % |
| Temps de réponse médian | 3,4 s | 5,3 s |

La réflexion interne du modèle a donc été retenue, selon un seuil fixé avant l'essai
(gain d'au moins 0,10 de Macro-F1).

## Limites connues

- Aucun des 8 botnets n'est reconnu avec la réflexion : tous sont classés « normal ».
- Les techniques MITRE proposées par le LLM seul sont parfois imprécises ou hors sujet.
- CICIDS2017 est un trafic de laboratoire de 2017, et les alertes sont construites à
  partir de ses flux : ce ne sont pas de vraies alertes d'entreprise.
- L'échantillon est équilibré entre les familles, contrairement à un réseau réel où le
  trafic normal domine.
- Le réglage repose sur peu d'alertes, dont 3 scans seulement.

## Organisation du dépôt

```
src/             format des données, prompt, appel au LLM, analyse, recherche (RAG)
data/fixtures/   alertes et documents fictifs
data/echantillon/  alertes, bonnes réponses et annotations
evaluation/      réponses du LLM, scores et cache
tests/           tests automatiques
```
