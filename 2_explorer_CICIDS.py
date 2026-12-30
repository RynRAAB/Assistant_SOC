import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

RACINE = Path(__file__).parent
SORTIE = RACINE / "data/rapport_exploration.txt"
ATTENDUES = {"Source IP", "Destination IP", "Destination Port", "Timestamp",
             "Flow Duration", "Label"}

fichiers = sorted((RACINE / "data/raw").rglob("*.csv"))
if not fichiers:
    sys.exit("Aucun CSV trouvé dans data/raw/")

rapport = []


def ecrire(texte=""):
    print(texte, flush=True)
    rapport.append(texte)


labels_total = Counter()
sources_attaques = Counter()

for fichier in fichiers:
    compte = Counter()
    labels, heures = Counter(), Counter()
    nan_par_colonne, inf_par_colonne = Counter(), Counter()
    empreintes = []
    exemple_date = None

    # Lecture par morceaux de 200 000 lignes pour ménager la mémoire.
    # latin-1 : certains labels contiennent un caractère non UTF-8.
    for df in pd.read_csv(fichier, encoding="latin-1", chunksize=200_000,
                          low_memory=False):
        df.columns = df.columns.str.strip()  # " Source IP" -> "Source IP"
        manquantes = ATTENDUES - set(df.columns)
        if manquantes:
            sys.exit(f"{fichier.name} : colonnes absentes {sorted(manquantes)}")

        compte["lignes"] += len(df)
        vides = df.isna().all(axis=1)
        compte["vides"] += int(vides.sum())
        df = df[~vides]
        if df.empty:
            continue

        # Remplace le tiret mal encodé de "Web Attack - ..."
        label = (df["Label"].astype(str).str.strip()
                 .str.replace(r"[^\x20-\x7e]+", "-", regex=True))
        labels.update(label)
        attaques = label != "BENIGN"
        sources_attaques.update(zip(label[attaques], df["Source IP"][attaques]))

        nan_par_colonne.update(df.isna().sum().to_dict())
        nombres = df.select_dtypes("number")
        inf_par_colonne.update(np.isinf(nombres).sum().to_dict())

        duree = pd.to_numeric(df["Flow Duration"], errors="coerce")
        compte["duree_nulle"] += int((duree == 0).sum())
        compte["duree_negative"] += int((duree < 0).sum())

        dates = df["Timestamp"].astype(str)
        exemple_date = exemple_date or dates.iloc[0]
        heures.update(dates.str.extract(r"\s(\d{1,2}):")[0].dropna().astype(int))

        # Une empreinte par ligne : deux lignes identiques ont la même
        empreintes.append(pd.util.hash_pandas_object(df, index=False).to_numpy())

    if empreintes:
        toutes = np.concatenate(empreintes)
        compte["doublons"] = len(toutes) - len(np.unique(toutes))
    labels_total.update(labels)

    ecrire(f"\n=== {fichier.name}")
    ecrire(f"Lignes : {compte['lignes']:,} | vides : {compte['vides']:,} | "
           f"doublons exacts : {compte['doublons']:,}")
    ecrire(f"Durée nulle : {compte['duree_nulle']:,} | "
           f"négative : {compte['duree_negative']:,}")
    ecrire(f"NaN      : { {c: int(n) for c, n in nan_par_colonne.items() if n} }")
    ecrire(f"Infinity : { {c: int(n) for c, n in inf_par_colonne.items() if n} }")
    ecrire(f"Date (exemple) : {exemple_date} | heures présentes : {sorted(heures)}")
    for nom, n in labels.most_common():
        ecrire(f"  {nom:<30} {n:>10,}")

total = sum(labels_total.values())
ecrire(f"\n=== TOTAL : {total:,} flux non vides, {len(fichiers)} fichiers")
for nom, n in labels_total.most_common():
    ecrire(f"  {nom:<30} {n:>10,}  {n / total:8.3%}")

ecrire("\n=== IP source la plus fréquente par attaque")
deja_vus = set()
for (nom, ip), n in sources_attaques.most_common():
    if nom not in deja_vus:
        deja_vus.add(nom)
        ecrire(f"  {nom:<30} {ip:<16} {n / labels_total[nom]:.0%} des flux")

SORTIE.write_text("\n".join(rapport), encoding="utf-8")
print(f"\nRapport enregistré : {SORTIE}")
