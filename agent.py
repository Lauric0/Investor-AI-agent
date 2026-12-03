"""
Agent d'analyse financière générique :
PDF d'états financiers (10-K américain, rapport annuel IFRS, comptes français,
Geschäftsbericht…) -> données et ratios -> rapport investisseur one-pager (PNG + PDF).

La présentation (thèmes, mise en page) est entièrement dans R_model.py ;
ce fichier ne s'occupe que des données.

Utilisation :
    python agent.py                              # PDF le plus récent du dossier, menu de choix du modèle
    python agent.py rapport.pdf                  # un PDF précis
    python agent.py rapport.pdf --modele nuit    # un modèle précis de R_model.py
    python agent.py --modele aurore,editorial    # plusieurs modèles
    MODELE_RAPPORT=tous python agent.py          # tous les modèles, sans menu

Chaîne de traitement (pensée pour une petite VM sans GPU) :
1. lecture rapide du PDF, OCR automatique s'il est scanné ;
2. identification de la société (nom, bourse, symbole, ISIN) : règles puis IA,
   chaque réponse de l'IA étant vérifiée dans le PDF ;
3. repérage des pages d'états financiers par leur contenu ;
4. extraction par règles multilingues (anglais, français, allemand), avec détection
   du format des nombres, de l'unité et de la devise ;
5. postes introuvables : le modèle local indique le libellé de la ligne, Python relit
   le montant dans le PDF (aucun chiffre inventé) et mémorise le libellé ;
6. cours de bourse depuis la source officielle de la place de cotation
   (Nasdaq.com, Euronext), conversion de devise au taux de la BCE ;
7. ratios et contrôles en Python ; un appel court au modèle pour les points clés ;
8. mise en page par R_model.py dans le(s) modèle(s) choisi(s).

Dépendances : pip install pandas numpy "matplotlib>=3.6" pdfplumber pypdf requests openpyxl
OCR (facultatif) : sudo apt install ocrmypdf tesseract-ocr-fra tesseract-ocr-eng
"""

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata

import numpy as np
import pandas as pd
import pdfplumber
import requests
from pypdf import PdfReader

# ------------------------------------------------------------------
# 0. Configuration (variables d'environnement, toutes facultatives)
# ------------------------------------------------------------------
OLLAMA_URL = os.getenv("OLLAMA_HOST", "http://localhost:11434")
if not OLLAMA_URL.startswith("http"):
    OLLAMA_URL = "http://" + OLLAMA_URL
OLLAMA_URL = OLLAMA_URL.rstrip("/")

CHEMIN_PDF = ""                                   # déterminé au lancement (trouver_pdf)
ENTREPRISE = ""                                   # lu dans le PDF (identifier_societe)
ENTREPRISE_ENV = os.getenv("ENTREPRISE", "").strip()   # pour forcer un nom, si besoin
MODELE = os.getenv("MODELE", "qwen3.5:4b")              # modèle d'IA (Ollama)
NB_THREADS = int(os.getenv("NB_THREADS", str(os.cpu_count() or 2)))
SANS_LLM = os.getenv("SANS_LLM", "0") == "1"              # aucun appel au modèle
IA_EXTRACTION = os.getenv("IA_EXTRACTION", "1") == "1"    # aide de l'IA pour les postes manquants
COURS = float(os.getenv("COURS").replace(",", ".")) if os.getenv("COURS") else None

NB_ACTIONS = float(os.getenv("NB_ACTIONS").replace(",", ".")) if os.getenv("NB_ACTIONS") else None
TICKER = os.getenv("TICKER", "").strip().upper()
ISIN = os.getenv("ISIN", "").strip().upper()
SOURCE_COURS = "saisi manuellement" if COURS else ""
TAUX_IS = float(os.getenv("TAUX_IS", "0.25"))
ANNEE_ENV = os.getenv("ANNEE")
FORMAT_NOMBRES = os.getenv("FORMAT_NOMBRES", "").lower()   # us, fr, de ou vide (auto)
OCR_LANGUES = os.getenv("OCR_LANGUES", "fra+eng")
FICHIER_LIBELLES = os.getenv("FICHIER_LIBELLES", "libelles_appris.json")
FICHIER_RESUME = os.getenv("FICHIER_RESUME", "")   # résumé JSON pour l'interface web (server.py)

# Modèles graphiques (mise en page du rapport, dans R_model.py)
FICHIER_MODELES = os.getenv("FICHIER_MODELES", "R_model.py")
MODELE_RAPPORT = os.getenv("MODELE_RAPPORT", "").strip().lower()   # ex. nuit, aurore,nuit ou tous

FICHIER_PNG = os.getenv("FICHIER_IMAGE", "rapport_investisseur.png")
FICHIER_PDF = "rapport_investisseur.pdf"
FICHIER_XLSX = "ratios.xlsx"

ISO_PAR_SYMBOLE = {"€": "EUR", "$": "USD", "£": "GBP", "CHF": "CHF"}
SYMBOLE_PAR_ISO = {v: k for k, v in ISO_PAR_SYMBOLE.items()}

# Moyennes sectorielles facultatives, ex. {"per": 18.1, "ev_ebitda": 10.3, "p_b": 2.6}
SECTEUR = {}

PAGES_PAR_ETAT = 3
ECHELLES = {"Md": 1e9, "M": 1e6, "k": 1e3, "": 1.0}

# ------------------------------------------------------------------
# 1. Vocabulaire multilingue (minuscules, sans accents)
# ------------------------------------------------------------------
TITRES = {
    "resultat": ["statements of income", "statement of income", "statements of operations",

                 "income statement", "statement of profit or loss", "profit and loss",
                 "compte de resultat", "etat du resultat", "gewinn- und verlustrechnung"],
    "bilan": ["balance sheet", "statement of financial position", "bilan",
              "etat de la situation financiere", "konzernbilanz"],
    "flux": ["statements of cash flows", "statement of cash flows", "cash flow statement",
             "tableau des flux de tresorerie", "flux de tresorerie", "kapitalflussrechnung"],
}

# (clé, état, débuts de ligne possibles, occurrence à retenir)
POSTES = [
    # Compte de résultat
    ("ca", "resultat", ["total revenues", "total revenue", "total net revenue", "net revenues",
                        "net revenue", "revenues", "revenue",
                        "revenue from contracts with customers", "total net sales",
                        "net sales", "sales", "turnover", "chiffre d'affaires net",
                        "chiffre d'affaires", "produits des activites ordinaires",
                        "ventes nettes", "umsatzerlose", "umsatz"], "premier"),
    ("cout_ventes", "resultat", ["cost of revenues", "cost of revenue", "cost of sales",
                                 "cost of goods sold", "cout des ventes",
                                 "cout des biens vendus", "achats consommes",
                                 "umsatzkosten", "herstellungskosten"], "premier"),
    ("ebit", "resultat", ["operating income", "operating profit", "income from operations",
                          "profit from operations", "resultat operationnel courant",
                          "resultat operationnel", "resultat d'exploitation",
                          "betriebsergebnis", "ebit"], "premier"),
    ("charges_interets", "resultat", ["interest expense", "finance costs", "finance expense",
                                      "financial expenses",
                                      "cout de l'endettement financier brut",
                                      "cout de l'endettement financier net",
                                      "charges d'interets", "charges financieres",
                                      "zinsaufwendungen", "zinsaufwand"], "premier"),
    ("resultat_net", "resultat", ["net income (loss)", "net income", "net earnings", "net loss",

                                  "profit for the year", "profit for the period", "net profit",
                                  "resultat net de l'ensemble consolide",
                                  "resultat net consolide", "resultat net de l'exercice",
                                  "resultat net de la periode", "resultat net",
                                  "benefice net", "konzernergebnis",
                                  "jahresuberschuss"], "premier"),
    ("nb_actions", "resultat", ["diluted", "nombre moyen pondere d'actions dilue",
                                "nombre moyen pondere d'actions diluees",
                                "nombre moyen d'actions dilue",
                                "weighted average number of shares diluted",
                                "weighted average shares outstanding diluted"], "dernier"),
    # Bilan
    ("tresorerie", "bilan", ["cash and cash equivalents", "cash and equivalents",
                             "tresorerie et equivalents de tresorerie", "disponibilites",
                             "zahlungsmittel und zahlungsmittelaquivalente",
                             "flussige mittel"], "premier"),
    ("creances_clients", "bilan", ["accounts receivable, net", "accounts receivable",
                                   "trade receivables", "trade and other receivables",
                                   "clients et comptes rattaches",
                                   "creances clients et comptes rattaches", "creances clients",
                                   "forderungen aus lieferungen und leistungen"], "premier"),
    ("stocks", "bilan", ["inventories", "inventory", "stocks et en-cours", "stocks et encours",
                         "stocks", "vorrate"], "premier"),
    ("actif_courant", "bilan", ["total current assets", "current assets",
                                "total actifs courants", "total de l'actif courant",
                                "total actif courant", "actifs courants",
                                "total actif circulant", "actif circulant",
                                "summe kurzfristige vermogenswerte",
                                "kurzfristige vermogenswerte", "umlaufvermogen"], "premier"),
    ("total_actif", "bilan", ["total assets", "total de l'actif", "total des actifs",
                              "total actifs", "total actif", "bilanzsumme",
                              "summe der aktiva", "summe aktiva"], "premier"),

    ("dettes_fournisseurs", "bilan", ["accounts payable", "trade payables",
                                      "trade and other payables",
                                      "fournisseurs et comptes rattaches",
                                      "dettes fournisseurs et comptes rattaches",
                                      "dettes fournisseurs", "fournisseurs",
                                      "verbindlichkeiten aus lieferungen und leistungen"],
     "premier"),
    ("dette_ct", "bilan", ["short-term debt", "short-term borrowings",
                           "current portion of long-term debt", "current borrowings",
                           "emprunts et dettes financieres a court terme",
                           "dettes financieres courantes", "emprunts a court terme",
                           "part a moins d'un an des dettes financieres",
                           "kurzfristige finanzverbindlichkeiten"], "premier"),
    ("passif_courant", "bilan", ["total current liabilities", "current liabilities",
                                 "total passifs courants", "total du passif courant",
                                 "total passif courant", "passifs courants",
                                 "dettes a court terme",
                                 "summe kurzfristige verbindlichkeiten",
                                 "kurzfristige verbindlichkeiten"], "premier"),
    ("dette_lt", "bilan", ["long-term debt", "long-term borrowings", "non-current borrowings",
                           "emprunts et dettes financieres a long terme",
                           "dettes financieres non courantes",
                           "emprunts et dettes financieres",
                           "langfristige finanzverbindlichkeiten"], "premier"),
    ("total_dettes", "bilan", ["total liabilities", "total des passifs", "total passifs",
                               "total des dettes", "total dettes"], "premier"),
    ("capitaux_propres", "bilan", ["total shareholders' equity", "total stockholders' equity",
                                   "total equity", "total capitaux propres",
                                   "capitaux propres totaux",
                                   "capitaux propres de l'ensemble consolide",
                                   "capitaux propres", "summe eigenkapital",
                                   "total eigenkapital", "eigenkapital"], "premier"),

    # Flux de trésorerie
    ("amortissements", "flux", ["depreciation and amortization",
                                "depreciation, amortization", "depreciation and amortisation",
                                "depreciation, amortisation and impairment",
                                "dotations aux amortissements et provisions",
                                "dotations nettes aux amortissements et provisions",
                                "dotations aux amortissements",
                                "amortissements et provisions", "abschreibungen"], "premier"),
    ("flux_operationnel", "flux", ["net cash provided by operating activities",
                                   "net cash provided by (used in) operating activities",
                                   "net cash from operating activities",
                                   "net cash generated from operating activities",
                                   "cash generated from operations",
                                   "flux net de tresorerie genere par l'activite",
                                   "flux net de tresorerie lie aux activites operationnelles",
                                   "flux nets de tresorerie lies aux activites operationnelles",
                                   "flux de tresorerie lies aux activites operationnelles",
                                   "flux de tresorerie provenant des activites operationnelles",
                                   "cashflow aus laufender geschaftstatigkeit",
                                   "mittelzufluss aus laufender geschaftstatigkeit"], "premier"),
    ("capex", "flux", ["purchases related to property and equipment and intangible assets",
                       "purchases of property and equipment",
                       "purchases of property, plant and equipment",
                       "purchase of property, plant and equipment",
                       "capital expenditures", "capital expenditure",
                       "decaissements lies aux acquisitions d'immobilisations corporelles et incorporelles",
                       "acquisitions d'immobilisations corporelles et incorporelles",
                       "acquisitions d'immobilisations",
                       "investissements corporels et incorporels",
                       "auszahlungen fur investitionen in sachanlagen"], "premier"),
    ("dividendes", "flux", ["cash dividends paid", "dividends paid",
                            "dividends paid to shareholders",

                            "dividends paid to equity holders of the parent",
                            "dividendes verses aux actionnaires de la societe mere",
                            "dividendes verses", "dividendes payes",
                            "dividendes mis en paiement", "gezahlte dividenden",
                            "dividendenzahlungen"], "premier"),
]

VARIANTES = {cle: var for cle, _, var, _ in POSTES}

DESCRIPTIONS = {
    "ca": "chiffre d'affaires total (revenue, net sales, produits des activités ordinaires)",
    "cout_ventes": "coût des ventes (cost of revenue, cost of sales)",
    "ebit": "résultat opérationnel (operating income, operating profit)",
    "charges_interets": "charges d'intérêts ou coût de l'endettement (interest expense, finance costs)",
    "resultat_net": "résultat net total de l'exercice (net income, profit for the year)",
    "nb_actions": "nombre moyen pondéré d'actions dilué (diluted weighted average shares)",
    "tresorerie": "trésorerie et équivalents (cash and cash equivalents)",
    "creances_clients": "créances clients (trade receivables, accounts receivable)",
    "stocks": "stocks (inventories)",
    "actif_courant": "total de l'actif courant (total current assets)",
    "total_actif": "total de l'actif (total assets)",
    "dettes_fournisseurs": "dettes fournisseurs (trade payables, accounts payable)",
    "dette_ct": "dettes financières à court terme (short-term debt, current borrowings)",
    "passif_courant": "total du passif courant (total current liabilities)",
    "dette_lt": "dettes financières à long terme (long-term debt, non-current borrowings)",
    "total_dettes": "total des passifs hors capitaux propres (total liabilities)",
    "capitaux_propres": "total des capitaux propres (total equity)",
    "amortissements": "dotations aux amortissements (depreciation and amortization)",
    "flux_operationnel": "flux net de trésorerie des activités opérationnelles (net cash from operating activities)",
    "capex": "acquisitions d'immobilisations (capital expenditures)",
    "dividendes": "dividendes versés aux actionnaires (dividends paid)",
}


# ------------------------------------------------------------------
# 2. Choix et lecture du PDF
# ------------------------------------------------------------------
def trouver_pdf(chemin_arg: str = "", exclus=()) -> str:
    """PDF passé en argument, sinon le PDF le plus récemment ajouté dans le dossier
    (les rapports générés par l'agent et par R_model.py sont ignorés)."""
    if chemin_arg:
        chemin = chemin_arg
    elif os.getenv("CHEMIN_PDF"):
        chemin = os.getenv("CHEMIN_PDF")
    else:
        prefixe = os.path.splitext(FICHIER_PDF)[0]
        candidats = [f for f in os.listdir(".")
                     if f.lower().endswith(".pdf") and not f.startswith(prefixe)
                     and f not in exclus and not f.lower().endswith("_ocr.pdf")]
        if not candidats:
            sys.exit("Aucun PDF trouvé dans le dossier : ajoute le rapport annuel "
                     "puis relance « python agent.py ».")
        chemin = max(candidats, key=os.path.getmtime)
        if len(candidats) > 1:
            print(f"{len(candidats)} PDF dans le dossier : le plus récent est utilisé.")
    if not os.path.isfile(chemin):
        sys.exit(f"Fichier introuvable : {chemin}")
    return chemin


def normaliser(texte: str) -> str:
    """Minuscules, sans accents ni ligatures, apostrophes et espaces unifiés."""
    texte = texte.replace("\u2019", "'").replace("\u2018", "'")
    texte = unicodedata.normalize("NFKD", texte)
    return "".join(c for c in texte if not unicodedata.combining(c)).lower()



def lire_textes_bruts(chemin: str) -> list:
    return [p.extract_text() or "" for p in PdfReader(chemin).pages]


def preparer_pdf(chemin: str):
    """Renvoie (chemin à utiliser, textes bruts). Lance l'OCR si le PDF est scanné."""
    textes = lire_textes_bruts(chemin)
    moyenne = sum(len(t.strip()) for t in textes) / max(len(textes), 1)
    if moyenne >= 200:
        return chemin, textes
    print("Le PDF semble scanné (très peu de texte lisible).")
    if not shutil.which("ocrmypdf"):
        print("⚠️  OCR impossible : sudo apt install ocrmypdf tesseract-ocr-fra tesseract-ocr-eng")
        return chemin, textes
    sortie = os.path.splitext(chemin)[0] + "_ocr.pdf"
    if not os.path.exists(sortie):
        print("OCR en cours (plusieurs minutes sur une petite VM)…")
        try:
            subprocess.run(["ocrmypdf", "-l", OCR_LANGUES, "--skip-text",
                            "--jobs", str(NB_THREADS), chemin, sortie], check=True)
        except subprocess.CalledProcessError as e:
            print(f"⚠️  Échec de l'OCR ({e}).")
            return chemin, textes
    return sortie, lire_textes_bruts(sortie)


def score_page(texte: str, etat: str) -> int:
    """Nombre de postes de l'état reconnus sur la page (+2 si le titre est en haut)."""
    lignes = [" ".join(l.split()) for l in texte.splitlines()]
    lignes_chiffrees = [l for l in lignes if re.search(r"\d", l)]

    trouves = sum(
        1 for cle, e, _, _ in POSTES if e == etat
        and any(l.startswith(v) for l in lignes_chiffrees for v in VARIANTES[cle])
    )
    debut = "\n".join(lignes[:12])
    return trouves + (2 if any(t in debut for t in TITRES[etat]) else 0)


def choisir_pages(textes: list) -> dict:
    pages = {}
    for etat in TITRES:
        notes = sorted(((score_page(t, etat), i) for i, t in enumerate(textes)),
                       key=lambda x: (-x[0], x[1]))
        pages[etat] = [i for s, i in notes if s >= 2][:PAGES_PAR_ETAT]
    return pages


def lire_pages_detaillees(chemin: str, indices: list) -> dict:
    """Mise en page conservée : les colonnes restent séparées par plusieurs espaces."""
    with pdfplumber.open(chemin) as pdf:
        return {i: normaliser(pdf.pages[i].extract_text(layout=True) or "") for i in indices}


# ------------------------------------------------------------------
# 3. Nombres, unités, années
# ------------------------------------------------------------------
SIGNE = "[-\u2212\u2013]?"
TIRET_SEUL = r"(?<![\w\d])[\u2014\u2013\-](?![\w\d])"


def _motif_jetons(milliers: str, decimale: str):
    m, d = re.escape(milliers), re.escape(decimale)

    grand = SIGNE + r"\d{1,3}(?:" + m + r"\d{3})+(?:" + d + r"\d+)?"
    simple = SIGNE + r"\d+(?:" + d + r"\d+)?"
    return re.compile(r"\(?(?:" + grand + "|" + simple + r")\)?|" + TIRET_SEUL)


JETONS = {"us": _motif_jetons(",", "."), "fr": _motif_jetons(" ", ","),
          "de": _motif_jetons(".", ",")}
NOTE = re.compile(r"\d{1,2}(?:[.,]\d{1,2})?(?:\s*[,;/&-]\s*\d{1,2}(?:[.,]\d{1,2})?)*")
ANNEE = re.compile(r"\b(20\d{2})\b")
_MOTIFS = {}


def motif(libelle: str):
    if libelle not in _MOTIFS:
        _MOTIFS[libelle] = re.compile(
            r"\s*" + r"\s+".join(re.escape(x) for x in libelle.split()))
    return _MOTIFS[libelle]


def detecter_format(texte: str) -> str:
    scores = {"us": len(re.findall(r"\d,\d{3}(?![\d,])", texte)),
              "de": len(re.findall(r"\d\.\d{3}(?![\d.])", texte)),
              "fr": len(re.findall(r"\d \d{3}(?!\d)", texte))}
    return max(scores, key=scores.get) if max(scores.values()) else "us"


def detecter_unite(texte: str):
    comptes = {"€": len(re.findall(r"€|\beuros?\b|\beur\b", texte)),
               "$": len(re.findall(r"\$|\bdollars?\b|\busd\b", texte)),
               "£": len(re.findall(r"£|\bgbp\b|\bpounds?\b", texte)),
               "CHF": len(re.findall(r"\bchf\b", texte))}
    devise = max(comptes, key=comptes.get) if max(comptes.values()) else ""

    if re.search(r"in millions|en millions|millions d|\bm€|€m\b|\$m\b|£m\b|\bmio\b|\bmeur\b", texte):
        echelle = "M"
    elif re.search(r"in thousands|en milliers|milliers d|\bk€|€k\b|\bteur\b|\bkeur\b|in tausend|\$000|€000|£000", texte):
        echelle = "k"
    elif re.search(r"in billions|en milliards|milliards d|\bmd€|\bbn\b", texte):
        echelle = "Md"
    else:
        echelle = ""
    return echelle, devise


def annees_de_page(texte: str) -> list:
    for ligne in texte.splitlines():
        annees = list(dict.fromkeys(int(a) for a in ANNEE.findall(ligne)))
        if len(annees) >= 2:
            return annees
    return []


def en_nombre(jeton: str, fmt: str):
    j = jeton.strip()
    if re.fullmatch(r"[\u2014\u2013\-]", j):
        return 0.0
    negatif = j.startswith("(") and j.endswith(")")
    j = j.strip("()")
    if j[:1] in "-\u2212\u2013":
        negatif, j = True, j[1:]
    if fmt == "us":
        j = j.replace(",", "")
    elif fmt == "de":
        j = j.replace(".", "").replace(",", ".")
    else:

        j = j.replace(" ", "").replace(",", ".")
    try:
        v = float(j)
    except ValueError:
        return None
    return -v if negatif else v


def valeurs_de_reste(reste: str, fmt: str, n_annees: int):
    reste = re.sub(r"\.{2,}", "  ", reste)                     # points de conduite
    for s in ("$", "€", "£"):
        reste = reste.replace(s, " ")
    reste = re.sub(r"\b(?:notes?|eur|usd|gbp|chf)\b", " ", reste)
    if re.search(r"[a-z]{2,}", reste):                         # encore du texte : autre poste
        return None
    morceaux = [m.strip() for m in re.split(r"\s{2,}", reste.strip()) if m.strip()]
    if n_annees and len(morceaux) > n_annees and NOTE.fullmatch(morceaux[0]):
        morceaux = morceaux[1:]                                # colonne « Notes »
    valeurs = []
    for m in morceaux:
        for j in JETONS[fmt].findall(m):
            v = en_nombre(j, fmt)
            if v is not None:
                valeurs.append(v)
    if n_annees:
        valeurs = valeurs[:n_annees]
    return valeurs or None


def valeurs_si_poste(ligne: str, variantes: list, fmt: str, n_annees: int):
    for v in sorted(variantes, key=len, reverse=True):
        m = motif(v).match(ligne)

        if not m:
            continue
        reste = ligne[m.end():]
        if reste[:1].isalnum():                                # « revenue » dans « revenues »
            continue
        reste = re.sub(r"^ ?\(\d\)(?=\s)", " ", reste)          # renvoi de note « (1) »
        valeurs = valeurs_de_reste(reste, fmt, n_annees)
        if valeurs:
            return valeurs
    return None


# ------------------------------------------------------------------
# 4. Extraction : règles, puis IA pour les postes manquants
# ------------------------------------------------------------------
def extraire_postes(pages: dict, textes: dict, fmt: str) -> dict:
    extraits = {}
    for cle, etat, _, choix in POSTES:
        for i in pages[etat]:
            texte = textes[i]
            n = len(annees_de_page(texte))
            trouvees = [v for v in (valeurs_si_poste(l, VARIANTES[cle], fmt, n)
                                    for l in texte.splitlines()) if v]
            if trouvees:
                extraits[cle] = {"valeurs": trouvees[-1] if choix == "dernier" else trouvees[0],
                                 "annees": annees_de_page(texte), "page": i + 1,
                                 "source": "règles"}
                break
    return extraits


def charger_libelles_appris() -> dict:

    try:
        with open(FICHIER_LIBELLES, encoding="utf-8") as f:
            d = json.load(f)
        return {k: [normaliser(x) for x in v] for k, v in d.items() if isinstance(v, list)}
    except FileNotFoundError:
        return {}
    except (json.JSONDecodeError, OSError) as e:
        print(f"⚠️  {FICHIER_LIBELLES} illisible ({e}) : ignoré.")
        return {}


def sauver_libelles_appris(appris: dict):
    try:
        with open(FICHIER_LIBELLES, "w", encoding="utf-8") as f:
            json.dump(appris, f, ensure_ascii=False, indent=2)
    except OSError as e:
        print(f"⚠️  Libellés non mémorisés ({e}). "
              "Corrige avec : sudo chown -R azureuser:azureuser ~/\"Agent IA\"")


def lire_json(texte: str):
    try:
        return json.loads(texte)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", texte, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
    return None



def completer_avec_ia(par_etat: dict, pages: dict, textes: dict, fmt: str,
                      extraits: dict, appris: dict):
    """L'IA désigne la ligne ; Python lit le montant. Un libellé absent de la page est rejeté."""
    for etat, cles in par_etat.items():
        if not cles or not pages[etat]:
            continue
        i = pages[etat][0]
        texte = textes[i]
        lignes = [re.sub(r" {2,}", " | ", l.strip()) for l in texte.splitlines() if l.strip()]
        page_txt = "\n".join(lignes)[:6000]
        demande = "\n".join(f'- "{c}" : {DESCRIPTIONS[c]}' for c in cles)
        prompt = (
            "Tu analyses une page d'états financiers (texte extrait d'un PDF, colonnes "
            "séparées par « | »).\nPour chaque poste ci-dessous, recopie à l'identique le "
            "libellé de la ligne qui contient ce poste, sans les montants. Si le poste "
            "n'apparaît pas sur la page, mets null.\n\n"
            f"Postes :\n{demande}\n\n"
            f"Réponds uniquement avec un objet JSON dont les clés sont exactement : "
            f"{', '.join(cles)}.\n\nPage :\n{page_txt}"
        )
        print(f"  IA : recherche de {len(cles)} poste(s) manquant(s) "
              f"({etat}, page {i + 1})…")
        try:
            reponse = lire_json(appeler_llm(prompt, json_mode=True, num_predict=400,
                                            afficher=False))
        except (requests.exceptions.RequestException, RuntimeError) as e:
            print(f"  ⚠️  IA indisponible ({e}).")
            return
        if not isinstance(reponse, dict):
            print("  ⚠️  Réponse de l'IA inexploitable.")
            continue

        n = len(annees_de_page(texte))
        for cle in cles:
            lib = reponse.get(cle)
            if not isinstance(lib, str) or not lib.strip():
                continue
            lib_n = " ".join(normaliser(lib).replace("|", " ").split())
            lib_n = re.sub(r"[\d\s,.()$€£%\-]+$", "", lib_n).strip(" :")
            if len(lib_n) < 3:
                continue
            for ligne in texte.splitlines():
                m = motif(lib_n).search(ligne)
                if not m:
                    continue
                valeurs = valeurs_si_poste(ligne[m.start():], [lib_n], fmt, n)
                if valeurs:
                    extraits[cle] = {"valeurs": valeurs, "annees": annees_de_page(texte),
                                     "page": i + 1, "source": "IA (libellé vérifié)"}
                    if lib_n not in appris.setdefault(cle, []):
                        appris[cle].append(lib_n)
                    print(f"    ✓ {cle} ← « {lib_n} »")
                    break
            else:
                print(f"    ✗ {cle} : libellé « {lib_n} » introuvable dans la page, rejeté")


def construire_tableau(extraits: dict, annee_ref: int, facteur: float) -> pd.DataFrame:
    colonnes = {}
    for cle, e in extraits.items():
        annees = e["annees"][:len(e["valeurs"])] or \
            [annee_ref - k for k in range(len(e["valeurs"]))]
        colonnes[cle] = dict(zip(annees, e["valeurs"]))
    d = pd.DataFrame(colonnes).sort_index()

    for cle, *_ in POSTES:
        if cle not in d:
            d[cle] = np.nan

    for c in ("charges_interets", "capex", "dividendes", "amortissements"):
        d[c] = d[c].abs()
    if d["nb_actions"].max(skipna=True) < 50:     # c'était un BPA, pas un nombre d'actions
        d["nb_actions"] = np.nan
    # Nombre d'actions en unités : grand nombre = déjà en unités, sinon même échelle que les montants
    d["actions"] = d["nb_actions"].map(
        lambda v: np.nan if pd.isna(v) else (v if v >= 1e6 else v * facteur))
    if NB_ACTIONS is not None:
        d["actions"] = NB_ACTIONS
    d["dette_financiere"] = d[["dette_ct", "dette_lt"]].sum(axis=1, min_count=1)
    d["ebitda"] = d["ebit"] + d["amortissements"]
    d["fcf"] = d["flux_operationnel"] - d["capex"]
    d["cours"] = np.nan
    if COURS is not None and len(d):
        d.loc[d.index[-1], "cours"] = COURS
    d["capi"] = d["cours"] * d["actions"] / facteur   # dans l'unité des montants
    return d


# ------------------------------------------------------------------
# 5. Ratios
# ------------------------------------------------------------------
def calculer_ratios(d: pd.DataFrame) -> pd.DataFrame:
    r = pd.DataFrame(index=d.index)
    dette_nette = d.dette_financiere - d.tresorerie
    capi = d.capi
    ev = capi + dette_nette


    r["roe"] = d.resultat_net / d.capitaux_propres
    r["roa"] = d.resultat_net / d.total_actif
    r["roic"] = d.ebit * (1 - TAUX_IS) / (d.capitaux_propres + dette_nette)
    r["marge_brute"] = (d.ca - d.cout_ventes) / d.ca
    r["marge_ebitda"] = d.ebitda / d.ca
    r["marge_nette"] = d.resultat_net / d.ca
    r["current_ratio"] = d.actif_courant / d.passif_courant
    r["quick_ratio"] = (d.actif_courant - d.stocks) / d.passif_courant
    r["cash_ratio"] = d.tresorerie / d.passif_courant
    r["dette_fp"] = d.dette_financiere / d.capitaux_propres
    r["dn_ebitda"] = dette_nette / d.ebitda
    r["couv_interets"] = d.ebit / d.charges_interets
    r["autonomie"] = d.capitaux_propres / d.total_actif
    r["rotation_actifs"] = d.ca / d.total_actif
    r["dso"] = d.creances_clients / d.ca * 365
    r["dio"] = d.stocks / d.cout_ventes * 365
    r["dpo"] = d.dettes_fournisseurs / d.cout_ventes * 365
    r["per"] = capi / d.resultat_net
    r["ev_ebitda"] = ev / d.ebitda
    r["p_b"] = capi / d.capitaux_propres
    r["rdt_div"] = d.dividendes / capi
    r["fcf_yield"] = d.fcf / capi
    return r.replace([np.inf, -np.inf], np.nan)


# ------------------------------------------------------------------
# 6. Modèle local (Ollama)
# ------------------------------------------------------------------
def appeler_llm(prompt: str, json_mode=False, num_predict=300, afficher=True) -> str:
    url = f"{OLLAMA_URL}/api/chat"
    charge = {
        "model": MODELE,

        "messages": [{"role": "user", "content": prompt}],
        "stream": True,
        "think": False,
        "keep_alive": "15m",
        "options": {"temperature": 0.0 if json_mode else 0.3, "num_ctx": 4096,
                    "num_predict": num_predict, "num_thread": NB_THREADS},
    }
    if json_mode:
        charge["format"] = "json"
    rep = requests.post(url, json=charge, stream=True, timeout=(10, 1800))
    if rep.status_code == 400 and "think" in rep.text.lower():
        charge.pop("think")
        rep = requests.post(url, json=charge, stream=True, timeout=(10, 1800))
    rep.raise_for_status()
    morceaux = []
    for ligne in rep.iter_lines():
        if not ligne:
            continue
        data = json.loads(ligne)
        if "error" in data:
            raise RuntimeError(data["error"])
        bout = data.get("message", {}).get("content", "")
        if afficher:
            print(bout, end="", flush=True)
        morceaux.append(bout)
        if data.get("done"):
            break
    if afficher:
        print()
    return re.sub(r"<think>.*?</think>", "", "".join(morceaux), flags=re.S).strip()



def resume_pour_llm(d: pd.DataFrame, r: pd.DataFrame, unite: str, sections: list) -> str:
    """Résumé chiffré pour l'IA ; libellés et formats repris des familles de R_model.py."""
    an = r.index[-1]
    prec = r.index[-2] if len(r.index) > 1 else None
    lignes = []
    for col, lib in (("ca", "Chiffre d'affaires"), ("resultat_net", "Résultat net"),
                     ("dividendes", "Dividendes versés")):
        if pd.notna(d.at[an, col]):
            txt = f"- {lib} : {d.at[an, col]:,.0f} {unite} ({an})"
            if prec is not None and pd.notna(d.at[prec, col]):
                txt += f", {d.at[prec, col]:,.0f} {unite} ({prec})"
            lignes.append(txt)
    for titre, _, _, items in sections:
        for col, lib, fmt, _ in items:
            if col not in r:
                continue
            v = r.at[an, col]
            if pd.isna(v):
                continue
            txt = f"- [{titre}] {lib} : {fmt(v)} ({an})"
            if prec is not None and pd.notna(r.at[prec, col]):
                txt += f", {fmt(r.at[prec, col])} ({prec})"
            lignes.append(txt)
    return "\n".join(lignes)


def extraire_puces(texte: str) -> list:
    puces = []
    for ligne in texte.splitlines():
        l = ligne.strip()
        if re.match(r"^([-*•]|\d+[.)])\s+", l):
            l = re.sub(r"^([-*•]|\d+[.)])\s+", "", l)

            puces.append(l.replace("**", "").replace("*", ""))
    if not puces and texte.strip():
        puces = [texte.strip().replace("\n", " ")]
    return puces[:4]


# ------------------------------------------------------------------
# 7. Identification de la société et cours de bourse officiel
# ------------------------------------------------------------------
NAVIGATEUR = {
    "User-Agent": ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/138.0 Safari/537.36"),
    "Accept": "application/json, text/html, application/xml, */*",
}
MIC_PAR_PAYS = {"FR": "XPAR", "NL": "XAMS", "BE": "XBRU", "PT": "XLIS",
                "IT": "MTAA", "IE": "XMSM", "NO": "XOSL"}

# code : (nom, source automatique, MIC Euronext, site officiel)
BOURSES = {
    "NASDAQ": ("Nasdaq", "nasdaq", None, "https://www.nasdaq.com"),
    "NYSE": ("New York Stock Exchange", "nasdaq", None, "https://www.nyse.com"),
    "XPAR": ("Euronext Paris", "euronext", "XPAR", "https://live.euronext.com"),
    "XAMS": ("Euronext Amsterdam", "euronext", "XAMS", "https://live.euronext.com"),
    "XBRU": ("Euronext Bruxelles", "euronext", "XBRU", "https://live.euronext.com"),
    "XLIS": ("Euronext Lisbonne", "euronext", "XLIS", "https://live.euronext.com"),
    "MTAA": ("Euronext Milan", "euronext", "MTAA", "https://live.euronext.com"),
    "XMSM": ("Euronext Dublin", "euronext", "XMSM", "https://live.euronext.com"),
    "XOSL": ("Euronext Oslo", "euronext", "XOSL", "https://live.euronext.com"),
    "LSE": ("London Stock Exchange", None, None, "https://www.londonstockexchange.com"),
    "XETRA": ("Deutsche Börse (Xetra / Francfort)", None, None, "https://www.boerse-frankfurt.de"),
    "SIX": ("SIX Swiss Exchange", None, None, "https://www.six-group.com"),
    "NORDIC": ("Nasdaq Nordic", None, None, "https://www.nasdaqomxnordic.com"),

    "TSE": ("Japan Exchange Group (Tokyo)", None, None, "https://www.jpx.co.jp"),
    "TSX": ("Toronto Stock Exchange", None, None, "https://www.tsx.com"),
    "HKEX": ("Hong Kong Exchanges", None, None, "https://www.hkex.com.hk"),
    "BME": ("Bolsa de Madrid", None, None, "https://www.bolsamadrid.es"),
}

# Reconnaissance des noms de bourses (texte en minuscules, sans accents), dans cet ordre
ALIAS_BOURSES = [
    ("NORDIC", r"nasdaq\s+(?:stockholm|copenhagen|helsinki|iceland|nordic|riga|tallinn|vilnius)"),
    ("NASDAQ", r"nasdaq"),
    ("NYSE", r"new\s+york\s+stock\s+exchange|\bnyse\b"),
    ("XPAR", r"euronext\s+paris|bourse\s+de\s+paris"),
    ("XAMS", r"euronext\s+amsterdam"),
    ("XBRU", r"euronext\s+(?:brussels|bruxelles)"),
    ("XLIS", r"euronext\s+(?:lisbon|lisbonne|lisboa)"),
    ("MTAA", r"euronext\s+mil|borsa\s+italiana"),
    ("XMSM", r"euronext\s+dublin|irish\s+stock\s+exchange"),
    ("XOSL", r"euronext\s+oslo|oslo\s+b(?:o|ø)rs"),
    ("EURONEXT", r"euronext"),
    ("LSE", r"london\s+stock\s+exchange"),
    ("XETRA", r"xetra|frankfurter?\s+(?:wertpapier)?borse|frankfurt\s+stock\s+exchange|deutsche\s+borse"),
    ("SIX", r"six\s+swiss\s+exchange|six\s+exchange"),
    ("TSE", r"tokyo\s+stock\s+exchange|japan\s+exchange"),
    ("TSX", r"toronto\s+stock\s+exchange|\btsx\b"),
    ("HKEX", r"hong\s+kong\s+(?:stock\s+)?exchange|\bhkex\b"),
    ("BME", r"bolsa\s+de\s+madrid|bolsas\s+y\s+mercados"),
]
MOTIFS_BOURSES = {code: re.compile(m) for code, m in ALIAS_BOURSES}

# Passages où une société déclare sa cotation (prioritaires), puis mentions générales
MOTIF_FORT = re.compile(
    r"trading\s+symbol|under\s+the\s+(?:ticker\s+)?symbol|(?:listed|traded|quoted)\s+on\s+the|"

    r"admises?\s+aux\s+n[ée]gociations|cot[ée]e?s?\s+sur|place\s+de\s+cotation|"
    r"code\s+isin|isin\s+code|code\s+mn[ée]monique", re.I)
MOTIF_FAIBLE = re.compile(r"stock\s+exchange|euronext|nasdaq|\bnyse\b|\bisin\b", re.I)


def nettoyer_nom(nom: str) -> str:
    nom = " ".join(nom.split()).strip(" .,;:-–«»\"“”")
    return nom if 2 <= len(nom) <= 100 else ""


def nom_depuis_pdf(bruts: list) -> str:
    """Nom légal de la société, lu dans les mentions réglementaires du rapport."""
    texte = "\n".join(bruts)
    # 10-K / 20-F : nom juste avant « (Exact name of registrant as specified in its charter) »
    m = re.search(r"([^\n(]{2,100}?)\s*\n?\s*\(\s*exact\s+name\s+of\s+registrant", texte, re.I)
    if m and nettoyer_nom(m.group(1)):
        return nettoyer_nom(m.group(1))
    # Rapports français : « Dénomination sociale : … »
    m = re.search(r"d[ée]nomination\s+sociale\s*(?:de\s+la\s+soci[ée]t[ée]\s*)?(?:est\s*|:\s*)"
                  r"[«\"“]?\s*([^\n»\"”;(]{2,80})", texte, re.I)
    if m and nettoyer_nom(m.group(1)):
        return nettoyer_nom(m.group(1))
    return ""


def isin_valide(code: str) -> bool:
    """Vérifie la clé de contrôle (algorithme de Luhn) d'un code ISIN."""
    if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}\d", code):
        return False
    chiffres = "".join(str(int(c, 36)) for c in code[:-1])
    total = 0
    for i, ch in enumerate(reversed(chiffres)):

        n = int(ch)
        if i % 2 == 0:
            n = n * 2 - 9 if n * 2 > 9 else n * 2
        total += n
    return (10 - total % 10) % 10 == int(code[-1])


def isin_depuis_pdf(bruts: list) -> str:
    comptes = {}
    for t in bruts:
        for c in re.findall(r"\b([A-Z]{2}[A-Z0-9]{9}\d)\b", t):
            if isin_valide(c):
                comptes[c] = comptes.get(c, 0) + 1
    return max(comptes, key=comptes.get) if comptes else ""


def ticker_depuis_pdf(bruts: list) -> str:
    """Symbole boursier lu sur la page de garde d'un 10-K (« Trading Symbol(s) »)."""
    for t in bruts:
        if re.search(r"trading\s+symbol", t, re.I):
            m = re.search(r"\b([A-Z]{1,5}(?:\.[A-Z])?)\s+(?:The\s+)?"
                          r"(?:Nasdaq|New\s+York\s+Stock\s+Exchange|NYSE)", t)
            if m:
                return m.group(1)
    return ""


def code_bourse(nom: str):
    n = normaliser(nom)
    for code, _ in ALIAS_BOURSES:
        if MOTIFS_BOURSES[code].search(n):
            return code

    return None


def passages_cotation(bruts: list, max_car: int = 3500) -> list:
    """Extraits du rapport où la société parle de sa cotation."""
    extraits, vus, total = [], set(), 0
    for motif_c in (MOTIF_FORT, MOTIF_FAIBLE):
        for p, t in enumerate(bruts):
            for m in motif_c.finditer(t):
                cle = (p, m.start() // 400)
                if cle in vus:
                    continue
                vus.add(cle)
                extrait = " ".join(t[max(0, m.start() - 200): m.end() + 200].split())
                extraits.append(f"[p.{p + 1}] {extrait}")
                total += len(extrait)
                if total >= max_car:
                    return extraits
    return extraits


def identifier_societe(bruts: list, chemin: str) -> dict:
    """Nom, bourses, symbole et ISIN. Règles d'abord, IA ensuite ; tout est vérifié dans le PDF."""
    texte_complet = "\n".join(bruts)
    texte_plat = " ".join(texte_complet.split()).lower()
    texte_sans_espaces = re.sub(r"\s", "", texte_complet)

    nom = ENTREPRISE_ENV or nom_depuis_pdf(bruts)
    source_nom = "variable ENTREPRISE" if ENTREPRISE_ENV else ("mentions légales du rapport" if nom else "")
    symbole = TICKER or ticker_depuis_pdf(bruts)
    isin = ISIN or isin_depuis_pdf(bruts)
    codes = []


    if not SANS_LLM:
        extraits = passages_cotation(bruts)
        couverture = " ".join((bruts[0] if bruts else "").split())[:1200]
        prompt = (
            "Voici la page de couverture et des extraits du rapport annuel d'une société.\n"
            "À partir de ces textes uniquement, indique :\n"
            "- le nom de la société, recopié tel qu'il est écrit dans le document ;\n"
            "- les bourses où sont cotées ses actions ordinaires, la principale en premier ;\n"
            "- son symbole boursier et son code ISIN.\n"
            'Réponds uniquement avec un objet JSON : {"nom": "…", "bourses": ["…"], '
            '"symbole": "…", "isin": "…"}. Mets null pour toute information absente. '
            "N'invente rien.\n\n"
            f"Couverture :\n{couverture}\n\nExtraits :\n" + "\n".join(extraits)
        )
        print("IA : identification de la société et de sa place de cotation…")
        try:
            rep = lire_json(appeler_llm(prompt, json_mode=True, num_predict=250, afficher=False))
        except (requests.exceptions.RequestException, RuntimeError) as e:
            print(f"  ⚠️  IA indisponible ({e}) : identification par règles.")
            rep = None
        if isinstance(rep, dict):
            n = rep.get("nom")
            if not nom and isinstance(n, str):
                n = nettoyer_nom(n)
                if n and n.lower() in texte_plat:          # le nom doit figurer dans le PDF
                    nom, source_nom = n, "IA, vérifié dans le PDF"
            passages = normaliser(" ".join(extraits))
            for b in rep.get("bourses") or []:
                code = code_bourse(b) if isinstance(b, str) else None
                if code and MOTIFS_BOURSES[code].search(passages) and code not in codes:
                    codes.append(code)

            s = rep.get("symbole")
            if not TICKER and isinstance(s, str):
                s = s.strip().upper().lstrip("$")
                if re.fullmatch(r"[A-Z0-9][A-Z0-9.\-]{0,9}", s) and \
                        re.search(rf"\b{re.escape(s)}\b", texte_complet):
                    symbole = s
            i = rep.get("isin")
            if not ISIN and isinstance(i, str):
                i = re.sub(r"\s", "", i).upper()
                if isin_valide(i) and i in texte_sans_espaces:
                    isin = i

    if not nom:                                     # dernier recours : nom du fichier
        nom = os.path.splitext(os.path.basename(chemin))[0].replace("_", " ").strip()
        source_nom = "nom du fichier"
    if not codes:                                   # repli : déduction par règles
        if (isin and isin.startswith("US")) or (symbole and not isin):
            codes = ["NASDAQ"]
        elif isin and isin[:2] in MIC_PAR_PAYS:
            codes = [MIC_PAR_PAYS[isin[:2]]]
    # « Euronext » sans précision : place déduite du pays de l'ISIN
    codes = [(MIC_PAR_PAYS.get(isin[:2], "XPAR") if isin else "XPAR") if c == "EURONEXT" else c
             for c in codes]
    codes = list(dict.fromkeys(codes))

    print(f"  Société : {nom} ({source_nom})")
    print(f"  Cotation : {[BOURSES[c][0] for c in codes] or 'inconnue'} · "
          f"symbole {symbole or '?'} · ISIN {isin or '?'}")
    return {"nom": nom, "codes": codes, "symbole": symbole, "isin": isin}


def cours_nasdaq(ticker: str):

    """Dernier cours publié par Nasdaq.com (opérateur de bourse américain)."""
    url = f"https://api.nasdaq.com/api/quote/{ticker}/info?assetclass=stocks"
    entetes = dict(NAVIGATEUR, Origin="https://www.nasdaq.com", Referer="https://www.nasdaq.com/")
    try:
        rep = requests.get(url, headers=entetes, timeout=15)
        rep.raise_for_status()
        data = (rep.json() or {}).get("data") or {}
    except (requests.exceptions.RequestException, ValueError) as e:
        print(f"  Nasdaq.com : pas de réponse ({e}).")
        return None
    for bloc in ("primaryData", "secondaryData"):
        d = data.get(bloc) or {}
        brut = (d.get("lastSalePrice") or "").replace("$", "").replace(",", "").strip()
        try:
            prix = float(brut)
        except ValueError:
            continue
        quand = (d.get("lastTradeTimestamp") or "").strip()
        return prix, "USD", "Nasdaq.com" + (f" · {quand}" if quand else "")
    print(f"  Nasdaq.com : aucun cours pour « {ticker} ».")
    return None


def cours_euronext(isin: str, mics=None):
    """Cours publié sur le site public d'Euronext (live.euronext.com)."""
    mics = mics or list(dict.fromkeys([MIC_PAR_PAYS.get(isin[:2], "XPAR"), "XPAR", "XAMS", "XBRU"]))
    for mic in mics:
        url = f"https://live.euronext.com/en/ajax/getDetailedQuote/{isin}-{mic}"
        try:
            rep = requests.post(url, data={"theme_name": "euronext_live"},
                                headers=NAVIGATEUR, timeout=15)
        except requests.exceptions.RequestException:

            continue
        if rep.status_code != 200:
            continue
        m = re.search(r'id="header-instrument-price"[^>]*>\s*([^<]+?)\s*<', rep.text)
        if not m:
            continue
        brut = m.group(1).replace("\xa0", "").replace(" ", "").replace(",", "")
        try:
            prix = float(brut)
        except ValueError:
            continue
        dev = re.search(r'id="header-instrument-currency"[^>]*>\s*([A-Z]{3})', rep.text)
        quand = re.search(r"(\d{2}/\d{2}/\d{4}\s*-\s*\d{2}:\d{2})", rep.text)
        source = BOURSES.get(mic, (f"Euronext {mic}",))[0] + (f" · {quand.group(1)}" if quand else "")
        return prix, (dev.group(1) if dev else ("NOK" if mic == "XOSL" else "EUR")), source
    print(f"  Euronext : aucun cours trouvé pour l'ISIN {isin} sur {', '.join(mics)} "
          "(titre non coté sur cette place, ou site modifié).")
    return None


def taux_bce(de: str, vers: str):
    """Taux de change de référence de la Banque centrale européenne (publiés vers 16h)."""
    try:
        rep = requests.get("https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml",
                           headers=NAVIGATEUR, timeout=15)
        rep.raise_for_status()
    except requests.exceptions.RequestException as e:
        print(f"  BCE : pas de réponse ({e}).")
        return None
    taux = {c: float(r) for c, r in re.findall(
        r"currency=['\"]([A-Z]{3})['\"]\s+rate=['\"]([\d.]+)['\"]", rep.text)}
    taux["EUR"] = 1.0                    # les taux BCE sont exprimés pour 1 euro

    if de not in taux or vers not in taux:
        return None
    date = re.search(r"time=['\"](\d{4}-\d{2}-\d{2})['\"]", rep.text)
    return taux[vers] / taux[de], (date.group(1) if date else "")


def rechercher_cours(infos: dict, devise_comptes: str):
    """Renvoie (cours, symbole de devise, source) ou None. Sources officielles uniquement."""
    codes, symbole, isin = infos["codes"], infos["symbole"], infos["isin"]
    if not codes:
        print("⚠️  Place de cotation non identifiée : valorisation en « n.d. ».")
        return None

    print("Recherche du cours sur le site officiel de la place de cotation…")
    resultat = None
    for code in codes:
        nom, type_source, mic, site = BOURSES[code]
        if type_source == "nasdaq":
            if code == "NYSE":
                print("  Titre coté au NYSE : cours lu sur Nasdaq.com, qui publie "
                      "les cours de toutes les actions américaines.")
            resultat = cours_nasdaq(symbole) if symbole else None
            if not symbole:
                print(f"  {nom} : symbole boursier introuvable dans le rapport.")
        elif type_source == "euronext":
            resultat = cours_euronext(isin, [mic]) if isin else None
            if not isin:
                print(f"  {nom} : code ISIN introuvable dans le rapport.")
        else:
            print(f"  {nom} : pas d'accès public gratuit à ses cours ; "
                  f"cours consultable sur {site}")
        if resultat:

            break
    if resultat is None:
        print("⚠️  Aucun cours officiel récupéré : valorisation en « n.d. ».")
        return None

    prix, iso, source = resultat
    iso_comptes = ISO_PAR_SYMBOLE.get(devise_comptes)
    if iso_comptes and iso and iso != iso_comptes:
        change = taux_bce(iso, iso_comptes)
        if change:
            taux, date = change
            print(f"  Conversion {iso} → {iso_comptes} au taux BCE du {date} : {taux:.4f}")
            prix, iso, source = prix * taux, iso_comptes, source + " · converti (BCE)"
        else:
            print(f"⚠️  Taux BCE {iso}/{iso_comptes} indisponible : "
                  f"cours en {iso}, comptes en {iso_comptes}.")
    return prix, SYMBOLE_PAR_ISO.get(iso, iso), source


# ------------------------------------------------------------------
# 8. Lien avec les modèles graphiques (R_model.py)
# ------------------------------------------------------------------
def lire_arguments():
    """python agent.py [rapport.pdf] [--modele nom | nom1,nom2 | tous]"""
    pdf, modele, args, i = "", MODELE_RAPPORT, sys.argv[1:], 0
    while i < len(args):
        a = args[i]
        if a.startswith("--modele"):
            if "=" in a:
                modele = a.split("=", 1)[1]
            elif i + 1 < len(args):
                i += 1

                modele = args[i]
        elif not pdf:
            pdf = a
        i += 1
    return pdf, modele.strip().lower()


def charger_modeles():
    """Importe R_model.py (à côté d'agent.py, ou chemin donné par FICHIER_MODELES)."""
    if os.path.isabs(FICHIER_MODELES):
        candidats = [FICHIER_MODELES]
    else:
        candidats = [os.path.join(os.path.dirname(os.path.abspath(__file__)), FICHIER_MODELES),
                     os.path.join(os.getcwd(), FICHIER_MODELES)]
    chemin = next((c for c in candidats if os.path.isfile(c)), "")
    if not chemin:
        sys.exit(f"{FICHIER_MODELES} introuvable : place-le à côté d'agent.py "
                 "ou indique son chemin avec FICHIER_MODELES=/chemin/R_model.py")
    spec = importlib.util.spec_from_file_location("R_model", chemin)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as e:
        sys.exit(f"{FICHIER_MODELES} illisible : {e}")
    for nom in ("THEMES", "SECTIONS", "choisir_modeles", "generer_rapport"):
        if not hasattr(module, nom):
            sys.exit(f"{FICHIER_MODELES} incomplet : « {nom} » manquant.")
    return module


def noms_fichiers(nom: str, plusieurs: bool):
    """Un seul modèle : noms habituels ; plusieurs : nom du modèle ajouté."""

    if not plusieurs:
        return FICHIER_PNG, FICHIER_PDF
    b_png, e_png = os.path.splitext(FICHIER_PNG)
    b_pdf, e_pdf = os.path.splitext(FICHIER_PDF)
    return f"{b_png}_{nom}{e_png}", f"{b_pdf}_{nom}{e_pdf}"


def texte_pied(note_controle: str) -> str:
    return (f"Source : {os.path.basename(CHEMIN_PDF)}, extraction automatique à vérifier. "
            "Ratios calculés sur valeurs de fin d'exercice"
            + (f", valorisation au cours {SOURCE_COURS}. " if COURS else ". ")
            + note_controle
            + "Document non contractuel, ne constitue pas un conseil en investissement.")

def _nombre(v):
    """Valeur numérique pour le JSON (None si absente)."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return None if np.isnan(v) or np.isinf(v) else round(v, 6)


def ecrire_resume(**infos):
    """Résumé JSON lu par server.py. Rien n'est écrit si FICHIER_RESUME est vide."""
    if not FICHIER_RESUME:
        return
    try:
        with open(FICHIER_RESUME, "w", encoding="utf-8") as f:
            json.dump(infos, f, ensure_ascii=False, indent=2, default=str)
    except OSError as e:
        print(f"⚠️  Résumé non écrit ({e}).")

# ------------------------------------------------------------------
# 9. Programme principal
# ------------------------------------------------------------------
def main():
    global COURS, SOURCE_COURS, VARIANTES, CHEMIN_PDF, ENTREPRISE
    t0 = time.perf_counter()

    # Modèle(s) de R_model.py : choisi(s) avant le long traitement du PDF
    pdf_arg, demande = lire_arguments()
    rm = charger_modeles()
    modeles = rm.choisir_modeles(demande)
    print(f"Modèle(s) de rapport : {', '.join(modeles)}")
    exclus = {f"rapport_{n}.pdf" for n in rm.THEMES}      # rapports de démo de R_model.py
    CHEMIN_PDF = trouver_pdf(pdf_arg, exclus)

    appris = charger_libelles_appris()
    VARIANTES = {cle: list(dict.fromkeys(var + appris.get(cle, [])))
                 for cle, _, var, _ in POSTES}

    print(f"Lecture de {CHEMIN_PDF}…")
    chemin, bruts = preparer_pdf(CHEMIN_PDF)

    # Société : nom, bourse, symbole, ISIN (lus dans le PDF)
    infos = identifier_societe(bruts, CHEMIN_PDF)
    ENTREPRISE = infos["nom"]

    rapides = [normaliser(t) for t in bruts]
    pages = choisir_pages(rapides)
    for etat, liste in pages.items():
        print(f"  {etat:9s}: pages {[i + 1 for i in liste] or 'aucune trouvée'}")
    indices = sorted({i for l in pages.values() for i in l})
    if not indices:
        print("Aucun état financier repéré dans ce PDF.")
        ecrire_resume(societe=ENTREPRISE, erreur=(
            f"Je n'ai repéré aucun état financier (compte de résultat, bilan, flux de "
            f"trésorerie) dans ce PDF. Vérifie qu'il s'agit bien du rapport annuel "
            f"complet de {ENTREPRISE}."))
        return

    textes = lire_pages_detaillees(chemin, indices)
    tout = "\n".join(textes.values())
    fmt = FORMAT_NOMBRES if FORMAT_NOMBRES in JETONS else detecter_format(tout)
    echelle, devise = detecter_unite(tout)
    unite = f"{echelle}{devise}" or "unités"
    print(f"  Format des nombres : {fmt} · unité : {unite}")

    extraits = extraire_postes(pages, textes, fmt)
    manquants = [cle for cle, *_ in POSTES if cle not in extraits]
    if manquants and IA_EXTRACTION and not SANS_LLM:
        par_etat = {}
        for cle, etat, *_ in POSTES:
            if cle in manquants:
                par_etat.setdefault(etat, []).append(cle)
        avant = len(extraits)
        completer_avec_ia(par_etat, pages, textes, fmt, extraits, appris)
        if len(extraits) > avant:
            sauver_libelles_appris(appris)
            print(f"  Libellés mémorisés dans {FICHIER_LIBELLES}")
    if not extraits:
        print("Aucun chiffre trouvé : vérifie le PDF.")
        ecrire_resume(societe=ENTREPRISE, erreur=(
            "J'ai trouvé les pages d'états financiers, mais aucun montant lisible. "
            "Le PDF est peut-être scanné en basse qualité, ou ses tableaux sont des images."))
        return

    # Cours de bourse depuis la source officielle de la place de cotation
    devise_cours = devise or "€"
    if COURS is not None:
        print(f"Cours saisi manuellement : {COURS}")
    else:
        resultat = rechercher_cours(infos, devise)
        if resultat:
            COURS, devise_cours, SOURCE_COURS = resultat
            print(f"  Cours retenu : {COURS:,.2f} {devise_cours} ({SOURCE_COURS})")

    annees_vues = [a for e in extraits.values() for a in e["annees"]]
    annee_ref = int(ANNEE_ENV) if ANNEE_ENV else \
        (max(annees_vues) if annees_vues else time.localtime().tm_year)
    facteur = ECHELLES[echelle]
    data = construire_tableau(extraits, annee_ref, facteur)
    ratios = calculer_ratios(data)

    # Contrôles affichés dans le terminal
    print(f"\nChiffres extraits ({unite}) :")
    print(data.drop(columns=["cours", "capi", "actions"]).T.round(2).to_string())
    print("\nSources :", {k: f"p.{e['page']} ({e['source']})" for k, e in extraits.items()})
    manquants = [cle for cle, *_ in POSTES if cle not in extraits]
    if manquants:
        print("⚠️  Postes non trouvés :", ", ".join(manquants))
    if pd.notna(data["actions"].iloc[-1]):
        print(f"Nombre d'actions retenu : {data['actions'].iloc[-1]:,.0f} "
              "(à vérifier ; sinon NB_ACTIONS=<nombre total d'actions>)")
    else:
        print("ℹ️  Nombre d'actions non trouvé dans le PDF : valorisation en « n.d. ».")

    note_controle = ""
    a, dt, cp = (data[c].iloc[-1] for c in ("total_actif", "total_dettes", "capitaux_propres"))
    if pd.notna(a) and pd.notna(dt) and pd.notna(cp):
        if abs(a - (dt + cp)) <= max(1, abs(a) * 0.001):
            print("✅ Bilan équilibré (actif = dettes + capitaux propres).")
            note_controle = "Bilan contrôlé : équilibré. "
        else:
            print(f"⚠️  Bilan non équilibré : {a:,.0f} vs {dt + cp:,.0f}. Vérifier l'extraction.")
            note_controle = "Attention : bilan extrait non équilibré, chiffres à vérifier. "
    print(f"\nExtraction et calculs : {time.perf_counter() - t0:.1f} s")

    puces = []
    if not SANS_LLM:
        prompt = (
            f"Tu es un analyste financier prudent. Voici les données de {ENTREPRISE} "
            f"(montants en {unite}), déjà calculées. N'invente aucun chiffre et ne "
            f"recalcule rien.\n\n{resume_pour_llm(data, ratios, unite, rm.SECTIONS)}\n\n"
            "Écris exactement 3 puces en français, 25 mots maximum chacune, "
            "commençant par « - » :\n"
            "- le principal point fort ;\n"
            "- le principal point de vigilance ;\n"
            "- un avis prudent sur les dividendes.\n"
            "Aucune autre phrase."
        )
        print(f"\nRédaction des points clés avec {MODELE}…\n")
        t1 = time.perf_counter()
        try:
            puces = extraire_puces(appeler_llm(prompt))
            print(f"(rédigé en {time.perf_counter() - t1:.0f} s)")
        except (requests.exceptions.RequestException, RuntimeError) as e:
            print(f"⚠️  Modèle indisponible ({e}) : rapport généré sans points clés.")

    # Mise en page : entièrement déléguée à R_model.py
    fichiers = []
    for nom in modeles:
        png, pdf = noms_fichiers(nom, len(modeles) > 1)
        try:
            rm.generer_rapport(nom, data, ratios, societe=ENTREPRISE, unite=unite,
                               devise=devise_cours, cours=COURS,
                               pied=texte_pied(note_controle), puces=puces,
                               secteur=SECTEUR, fichier_png=png, fichier_pdf=pdf)
            fichiers += [png, pdf]
            print(f"  Modèle « {nom} » : {png}, {pdf}")
        except Exception as e:
            print(f"⚠️  Modèle « {nom} » impossible à dessiner ({e}).")

    ratios.round(4).T.to_excel(FICHIER_XLSX)

    # Résumé pour l'interface web (server.py)
    an = data.index[-1]
    ecrire_resume(
        societe=ENTREPRISE, exercice=int(an), unite=unite, devise=devise_cours,
        cours=_nombre(COURS), source_cours=SOURCE_COURS, modeles=modeles,
        fichiers=fichiers + [FICHIER_XLSX], puces=puces, postes_manquants=manquants,
        controle=note_controle.strip(),
        chiffres={c: _nombre(data.at[an, c]) for c in ("ca", "resultat_net", "fcf", "dividendes")},
        ratios={c: _nombre(ratios.at[an, c]) for c in ratios.columns})

    if fichiers:
        print(f"\nRapport : {', '.join(fichiers)} et {FICHIER_XLSX} "
              f"(durée totale : {time.perf_counter() - t0:.0f} s)")
    else:
        print(f"\n⚠️  Aucun rapport dessiné ; ratios enregistrés dans {FICHIER_XLSX}.")


if __name__ == "__main__":
    main()