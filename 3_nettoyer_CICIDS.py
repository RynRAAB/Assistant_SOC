import sys
from collections import Counter
from pathlib import Path

import pandas as pd

RACINE = Path(__file__).parent
SORTIE = RACINE / "data/clean/flux.parquet"
RAPPORT = RACINE / "data/rapport_nettoyage.txt"

# Colonne d'origine -> nom simple. Les débits (Flow Bytes/s, Flow Packets/s)
# ne sont pas gardés : ce sont les seules colonnes avec NaN et Infinity, et on
# pourra les recalculer. On ne supprime donc aucune ligne à cause d'eux.
COLONNES = {
    "Source IP": "src_ip",
    "Source Port": "src_port",
    "Destination IP": "dst_ip",
    "Destination Port": "dst_port",
    "Protocol": "protocole",
    "Timestamp": "date",
    "Flow Duration": "duree_us",
    "Total Fwd Packets": "paquets_aller",
    "Total Backward Packets": "paquets_retour",
    "Total Length of Fwd Packets": "octets_aller",
    "Total Length of Bwd Packets": "octets_retour",
    "Label": "label",
}
TEXTES = ["src_ip", "dst_ip", "date", "label"]


def corriger_dates(dates: pd.Series) -> pd.Series:
    """Jour en premier. Les heures 1 à 7 sont en réalité 13 h à 19 h :
    les captures ont eu lieu en journée, sans indication AM/PM."""
    dates = pd.to_datetime(dates, dayfirst=True, format="mixed", errors="coerce")
    return dates + pd.to_timedelta(dates.dt.hour.between(1, 7) * 12, unit="h")


def nettoyer(df: pd.DataFrame, compte: Counter) -> pd.DataFrame:
    df.columns = df.columns.str.strip()
    compte["lues"] += len(df)

    avant = len(df)
    df = df.dropna(how="all")
    compte["vides"] += avant - len(df)

    # Doublons cherchés sur toutes les colonnes, avant d'en retirer
    avant = len(df)
    df = df.drop_duplicates()
    compte["doublons"] += avant - len(df)

    df = df[list(COLONNES)].rename(columns=COLONNES)
    for colonne in df.columns.difference(TEXTES):
        df[colonne] = pd.to_numeric(df[colonne], errors="coerce")
    df["date"] = corriger_dates(df["date"])
    df["label"] = (df["label"].str.strip()
                   .str.replace(r"[^\x20-\x7e]+", "-", regex=True))

    avant = len(df)
    df = df.dropna()
    compte["valeur essentielle illisible"] += avant - len(df)

    avant = len(df)
    df = df[df["duree_us"] >= 0]
    compte["durée négative"] += avant - len(df)

    compte["gardées"] += len(df)
    entiers = df.columns.difference(TEXTES)
    return df.astype({c: "int64" for c in entiers})


def main():
    fichiers = sorted((RACINE / "data/raw").rglob("*.csv"))
    if not fichiers:
        sys.exit("Aucun CSV trouvé dans data/raw/")

    compte, morceaux = Counter(), []
    for fichier in fichiers:
        print(f"Lecture de {fichier.name}...", flush=True)
        df = pd.read_csv(fichier, encoding="latin-1", low_memory=False)
        morceaux.append(nettoyer(df, compte))

    flux = pd.concat(morceaux, ignore_index=True).sort_values("date", kind="stable")
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    flux.to_parquet(SORTIE, index=False)

    lignes = [f"{nom:<30} {n:>10,}" for nom, n in compte.items()]
    lignes += ["", "Par étiquette : nombre de flux, première et dernière heure"]
    for nom, g in sorted(flux.groupby("label")["date"], key=lambda x: -len(x[1])):
        lignes.append(f"{nom:<30} {len(g):>10,}  {g.min():%d/%m %H:%M} -> {g.max():%d/%m %H:%M}")
    texte = "\n".join(lignes)
    RAPPORT.write_text(texte, encoding="utf-8")
    print(f"\n{texte}\n\nDonnées propres : {SORTIE}")


if __name__ == "__main__":
    main()
