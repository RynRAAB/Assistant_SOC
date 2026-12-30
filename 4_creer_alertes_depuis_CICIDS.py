"""Transforme les flux nettoyés en alertes SOC (étapes A2 et A3).

    python 4_creer_alertes_depuis_CICIDS.py             crée les alertes
    python 4_creer_alertes_depuis_CICIDS.py comparer    compte seulement les groupes possibles
                                          selon la durée de la fenêtre
    python 4_creer_alertes_depuis_CICIDS.py reglage     ajoute des alertes de réglage, sans
                                          toucher aux fichiers test et dev

Une alerte = toutes les connexions d'une source vers une destination, avec le
même protocole, pendant une fenêtre de FENETRE_S secondes.
Les bonnes réponses vont dans des fichiers verite_*.json, jamais dans les alertes.
"""
import json
import random
import sys
from pathlib import Path

import pandas as pd

from src.contrats import Alert

RACINE = Path(__file__).parent
FLUX = RACINE / "data/clean/flux.parquet"
SORTIE = RACINE / "data/echantillon"

GRAINE = 42             # même graine = même échantillon à chaque lancement
FENETRE_S = 60          # plus longue fenêtre testée donnant 14 groupes par famille
MIN_CONNEXIONS = 5      # en dessous, trop peu d'éléments pour une alerte
PURETE_MIN = 0.9        # part minimale de flux de la même famille d'attaque
NB_TEST = 12            # alertes par famille pour l'évaluation finale
NB_DEV = 2              # alertes par famille pour les essais
NB_REGLAGE = 8          # alertes par famille pour choisir la configuration

FAMILLES = {
    "BENIGN": "normal",
    "PortScan": "scan",
    "DoS Hulk": "deni_de_service",
    "DoS GoldenEye": "deni_de_service",
    "DoS slowloris": "deni_de_service",
    "DoS Slowhttptest": "deni_de_service",
    "DDoS": "deni_de_service",
    "FTP-Patator": "force_brute",
    "SSH-Patator": "force_brute",
    "Web Attack - Brute Force": "force_brute",
    "Bot": "botnet",
}  # toute autre étiquette est "ecarte"
ATTAQUES = ["scan", "deni_de_service", "force_brute", "botnet"]
PROTOCOLES = {6: "TCP", 17: "UDP"}
CLE = ["src_ip", "dst_ip", "protocole", "fenetre"]


def reorienter(flux: pd.DataFrame) -> pd.DataFrame:
    """Remet le client en source quand CICFlowMeter a pris le serveur pour
    la source (port de service à gauche, port temporaire à droite)."""
    def est_service(port):
        return (port < 1024) | port.isin([8080, 8443])

    a_inverser = est_service(flux["src_port"]) & ~est_service(flux["dst_port"])
    flux = flux.copy()
    for a, b in [("src_ip", "dst_ip"), ("src_port", "dst_port"),
                 ("paquets_aller", "paquets_retour"),
                 ("octets_aller", "octets_retour")]:
        flux[a], flux[b] = (flux[a].mask(a_inverser, flux[b]),
                            flux[b].mask(a_inverser, flux[a]))
    print(f"Flux réorientés : {a_inverser.sum():,}")
    return flux


def etiqueter(flux: pd.DataFrame, fenetre_s: int) -> pd.DataFrame:
    """Un groupe par ligne : nombre de connexions, famille et pureté."""
    flux["fenetre"] = flux["date"].dt.floor(f"{fenetre_s}s")
    flux["famille"] = flux["label"].map(FAMILLES).fillna("ecarte")
    parts = flux.groupby(CLE + ["famille"]).size().unstack(fill_value=0)
    parts = parts.reindex(columns=["normal", *ATTAQUES, "ecarte"], fill_value=0)
    connexions = parts.sum(axis=1)
    parts = parts[connexions >= MIN_CONNEXIONS]
    connexions = connexions[connexions >= MIN_CONNEXIONS]
    parts = parts.div(connexions, axis=0)

    # Normal : 100 % de flux normaux. Attaque : au moins 90 % d'une même famille.
    table = pd.DataFrame({"connexions": connexions, "purete": parts.max(axis=1)})
    table["famille"] = "ambigu"
    for famille in ATTAQUES:
        table.loc[parts[famille] >= PURETE_MIN, "famille"] = famille
    table.loc[parts["normal"] == 1, "famille"] = "normal"
    # Pour comprendre les ambigus : l'attaque la plus présente dans le groupe
    table["attaque_principale"] = parts[[*ATTAQUES, "ecarte"]].idxmax(axis=1)
    return table


def comparer(flux: pd.DataFrame) -> None:
    for fenetre_s in (60, 120, 300):
        table = etiqueter(flux, fenetre_s)
        print(f"\n=== Fenêtre de {fenetre_s} s")
        for famille in ["normal", *ATTAQUES]:
            ambigus = ((table["famille"] == "ambigu")
                       & (table["attaque_principale"] == famille)).sum()
            print(f"{famille:<16} {(table['famille'] == famille).sum():>7,} groupes"
                  f" | ambigus : {ambigus}")


def regrouper(flux: pd.DataFrame) -> pd.DataFrame:
    table = etiqueter(flux, FENETRE_S)
    flux["sans_reponse"] = flux["paquets_retour"] == 0
    mesures = flux.groupby(CLE).agg(
        ports_destination_distincts=("dst_port", "nunique"),
        duree_mediane_us=("duree_us", "median"),
        duree_max_us=("duree_us", "max"),
        paquets_aller=("paquets_aller", "sum"),
        paquets_retour=("paquets_retour", "sum"),
        octets_aller=("octets_aller", "sum"),
        octets_retour=("octets_retour", "sum"),
        part_sans_reponse=("sans_reponse", "mean"),
    )
    return table.join(mesures)


def choisir(table: pd.DataFrame, flux: pd.DataFrame) -> tuple[list, list, list]:
    """Renvoie les groupes de test, d'essai et de réglage : (clé, ligne, étiquette, flux)."""
    test, dev, reglage = [], [], []
    par_groupe = flux.groupby(CLE).indices
    for famille in ["normal", *ATTAQUES]:
        candidats = table[table["famille"] == famille].sample(frac=1, random_state=GRAINE)
        if famille == "normal":
            # Une moitié au hasard, une moitié parmi les 1 % les plus actifs :
            # du trafic normal qui peut ressembler à une attaque.
            actifs = candidats["connexions"] >= candidats["connexions"].quantile(0.99)
            strate = actifs.map({True: "actif", False: "courant"})
        else:
            strate = pd.Series(
                [flux["label"].to_numpy()[par_groupe[cle]] for cle in candidats.index],
                index=candidats.index,
            ).map(lambda x: pd.Series(x).mode()[0])
        # Tour à tour dans chaque strate, pour varier les types d'attaque
        ordre = strate.groupby(strate).cumcount().sort_values(kind="stable").index

        print(f"{famille:<16} {len(candidats):>7,} groupes possibles")
        if len(candidats) < NB_TEST + NB_DEV:
            print(f"  ATTENTION : moins de {NB_TEST + NB_DEV} groupes disponibles")
        # Les essais sont servis en premier : même une famille rare en a
        # Le réglage prend les suivants : jamais les mêmes groupes que le test
        for i, cle in enumerate(ordre[:NB_DEV + NB_TEST + NB_REGLAGE]):
            destination = (dev if i < NB_DEV
                           else test if i < NB_DEV + NB_TEST else reglage)
            destination.append((cle, table.loc[cle], strate[cle],
                                flux.iloc[par_groupe[cle]]))
    return test, dev, reglage


def verifier_echantillon(nom: str, groupes: list) -> None:
    """Arrête tout si l'échantillon déjà enregistré n'est pas celui recalculé :
    le réglage pourrait alors contenir des alertes de test."""
    verites = json.loads((SORTIE / f"verite_{nom}.json").read_text(encoding="utf-8"))
    enregistres = {(v["src_ip_reelle"], v["dst_ip_reelle"], v["debut_fenetre"])
                   for v in verites}
    if enregistres != {(cle[0], cle[1], str(cle[3])) for cle, *_ in groupes}:
        sys.exit(f"verite_{nom}.json ne correspond pas à ce script. Rien n'a été écrit.")


def creer_alerte(identifiant: str, cle, ligne, flux, hasard) -> Alert:
    # Adresses neutres, tirées au hasard pour chaque alerte : la vraie IP de
    # l'attaquant est presque toujours la même et trahirait la réponse.
    src = f"192.0.2.{hasard.randint(1, 254)}"
    dst = f"198.51.100.{hasard.randint(1, 254)}"
    protocole = PROTOCOLES[cle[2]]
    n = int(ligne["connexions"])
    nb_ports = int(ligne["ports_destination_distincts"])
    ports = flux["dst_port"].value_counts(normalize=True).head(3)
    return Alert(
        id=identifiant,
        description=(
            f"{n} connexions {protocole} de {src} vers {dst}, sur {nb_ports} "
            f"port(s) de destination, pendant une fenêtre de {FENETRE_S} secondes."
        ),
        indicateurs={"src_ip": src, "dst_ip": dst, "protocole": protocole},
        caracteristiques={
            "fenetre_observation_s": FENETRE_S,
            "connexions": n,
            "ports_destination_distincts": nb_ports,
            "ports_destination_principaux": ", ".join(
                f"{port} ({part:.0%})" for port, part in ports.items()),
            "duree_mediane_par_connexion_s": round(float(ligne["duree_mediane_us"]) / 1e6, 3),
            "duree_max_par_connexion_s": round(float(ligne["duree_max_us"]) / 1e6, 3),
            "paquets_moyens_source_vers_destination": round(float(ligne["paquets_aller"]) / n, 1),
            "paquets_moyens_destination_vers_source": round(float(ligne["paquets_retour"]) / n, 1),
            "octets_total_source_vers_destination": int(ligne["octets_aller"]),
            "octets_total_destination_vers_source": int(ligne["octets_retour"]),
            "part_connexions_sans_reponse": round(float(ligne["part_sans_reponse"]), 2),
        },
    )


def enregistrer(nom: str, prefixe: str, groupes: list, hasard) -> None:
    hasard.shuffle(groupes)  # l'ordre des alertes ne doit rien révéler
    alertes, verites = [], []
    for i, (cle, ligne, strate, flux) in enumerate(groupes, 1):
        identifiant = f"{prefixe}-{i:03d}"
        alertes.append(creer_alerte(identifiant, cle, ligne, flux, hasard).model_dump())
        verites.append({
            "id": identifiant,
            "famille": ligne["famille"],
            "detail": strate,
            "purete": round(float(ligne["purete"]), 3),
            "src_ip_reelle": cle[0],
            "dst_ip_reelle": cle[1],
            "debut_fenetre": str(cle[3]),
        })
    for debut, contenu in [("alertes", alertes), ("verite", verites)]:
        chemin = SORTIE / f"{debut}_{nom}.json"
        chemin.write_text(json.dumps(contenu, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{chemin.relative_to(RACINE)} : {len(contenu)} éléments")


def main():
    flux = pd.read_parquet(FLUX)
    flux = flux[flux["protocole"].isin(PROTOCOLES)]
    flux = reorienter(flux).reset_index(drop=True)
    if sys.argv[1:] == ["comparer"]:
        comparer(flux)
        return
    table = regrouper(flux)
    print(f"Groupes ambigus écartés : {(table['famille'] == 'ambigu').sum():,}")

    test, dev, reglage = choisir(table, flux)
    if sys.argv[1:] == ["reglage"]:
        verifier_echantillon("test", test)
        verifier_echantillon("dev", dev)
        enregistrer("reglage", "REGLAGE", reglage, random.Random(GRAINE + 1))
        return
    SORTIE.mkdir(parents=True, exist_ok=True)
    hasard = random.Random(GRAINE)
    enregistrer("test", "ALERTE", test, hasard)
    enregistrer("dev", "ESSAI", dev, hasard)


if __name__ == "__main__":
    main()
