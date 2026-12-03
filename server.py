"""
server.py : passerelle entre l'interface Pilou (React, dossier Stark/) et l'agent d'analyse financière.

    navigateur ──► POST /chat   (message, PDF, style, modèle d'IA, session, relance, document)
               ◄── { reply, files, error, document, meta }
               ──► GET /progression/<session>   (étape et pourcentage de l'analyse en cours)
               ──► GET /files/<travail>/<fichier>[?download=true]
               ──► GET /modeles      (styles de rapport définis dans R_model.py)
               ──► GET /modeles-ia   (modèles d'IA installés dans Ollama)

Chaque demande s'exécute dans son propre dossier (travaux/<identifiant>/), une seule à la
fois pour ménager la VM. L'agent est lancé tel quel, en sous-processus ; son journal est lu
en direct pour suivre l'avancement.

Lancement   : uvicorn server:app --host 0.0.0.0 --port 8000
Dépendances : fastapi, uvicorn[standard], python-multipart, requests
"""
import asyncio
import importlib.util
import json
import os
import re
import shutil
import sys
import time
import unicodedata
import uuid
from pathlib import Path
from urllib.parse import quote

import requests
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

# ------------------------------------------------------------------
# Configuration (variables d'environnement facultatives)
# ------------------------------------------------------------------
DOSSIER = Path(__file__).resolve().parent
AGENT = Path(os.getenv("AGENT_PY", str(DOSSIER / "agent.py")))
R_MODEL = Path(os.getenv("FICHIER_MODELES", str(DOSSIER / "R_model.py")))
LIBELLES = Path(os.getenv("FICHIER_LIBELLES", str(DOSSIER / "libelles_appris.json")))
TRAVAUX = Path(os.getenv("DOSSIER_TRAVAUX", str(DOSSIER / "travaux")))
FRONTEND = Path(os.getenv("DOSSIER_FRONTEND", str(DOSSIER / "Stark" / "dist")))
TAILLE_MAX = int(os.getenv("TAILLE_MAX_MO", "50")) * 1024 * 1024
DUREE_MAX = int(os.getenv("DUREE_MAX_S", "1800"))            # 30 min par analyse
CONSERVATION_H = float(os.getenv("CONSERVATION_HEURES", "48"))
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
if not OLLAMA_HOST.startswith("http"):
    OLLAMA_HOST = "http://" + OLLAMA_HOST
MODELE_DEFAUT = os.getenv("MODELE", "qwen3.5:4b")
RESUME = "resume_agent.json"
TYPES = {".png": "image", ".jpg": "image", ".jpeg": "image", ".pdf": "pdf", ".xlsx": "excel"}
ORDRE = {"image": 0, "pdf": 1, "excel": 2}
RELANCE = re.compile(r"refai|relanc|regener|recommence|autre (?:modele|style)|encore")

# Étapes repérées dans le journal de l'agent : (texte affiché par l'agent, libellé, % atteint)
ETAPES = [
    ("Lecture de ", "Lecture du PDF", 5),
    ("OCR en cours", "Reconnaissance du texte (OCR)", 10),
    ("IA : identification", "Identification de la société", 20),
    ("Format des nombres", "Repérage des états financiers", 35),
    ("IA : recherche de", "Lecture des postes manquants", 42),
    ("Recherche du cours", "Recherche du cours de bourse", 52),
    ("Cours saisi manuellement", "Calcul des ratios et contrôles", 60),
    ("Chiffres extraits", "Calcul des ratios et contrôles", 60),
    ("Rédaction des points clés", "Rédaction des points clés", 68),
    ("rédigé en", "Mise en page du rapport", 88),
    ("Modèle indisponible", "Mise en page du rapport", 88),
    ("Modèle « ", "Mise en page du rapport", 92),
    ("Rapport :", "Finalisation", 98),
]
PALIERS = sorted({0, 2} | {p for *_, p in ETAPES})

TRAVAUX.mkdir(parents=True, exist_ok=True)
app = FastAPI(title="Pilou · analyse financière")
un_a_la_fois = asyncio.Semaphore(1)
dernier_pdf: dict[str, Path] = {}          # session -> dernier PDF analysé
progressions: dict[str, "Suivi"] = {}      # session -> avancement de l'analyse en cours
_cache_themes = {"mtime": None, "themes": {}}


class Suivi:
    """Avancement d'une analyse, déduit en direct du journal de l'agent."""

    def __init__(self):
        self.libelle, self.pourcent, self.depuis = "Préparation de l'analyse", 0, time.time()

    def fixer(self, libelle: str, pourcent: int):
        if pourcent < self.pourcent or (pourcent == self.pourcent and libelle == self.libelle):
            return                                   # l'avancement ne recule jamais
        self.libelle, self.pourcent, self.depuis = libelle, pourcent, time.time()

    def lire(self, ligne: str):
        for motif, libelle, pourcent in ETAPES:
            if motif in ligne:
                self.fixer(libelle, pourcent)
                return

    def etat(self) -> dict:
        cible = next((p for p in PALIERS if p > self.pourcent), 99)
        return {"actif": True, "etape": self.libelle, "pourcent": self.pourcent,
                "cible": cible, "ecoule": round(time.time() - self.depuis, 1)}

# ------------------------------------------------------------------
# Outils
# ------------------------------------------------------------------
def normaliser(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", texte or "")
    return "".join(c for c in texte if not unicodedata.combining(c)).lower()


def nettoyer_session(session: str) -> str:
    return re.sub(r"[^\w-]", "", session or "")[:64] or "defaut"


def nb(v, dec=0) -> str:
    return f"{v:,.{dec}f}".replace(",", " ").replace(".", ",")


def charger_themes() -> dict:
    """Noms et descriptions des styles de R_model.py (relus si le fichier change)."""
    try:
        mtime = R_MODEL.stat().st_mtime
    except OSError:
        return {}
    if _cache_themes["mtime"] != mtime:
        try:
            spec = importlib.util.spec_from_file_location("R_model_serveur", R_MODEL)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            _cache_themes.update(mtime=mtime, themes={
                n: t.get("description", "") for n, t in module.THEMES.items()})
        except Exception as e:
            print(f"⚠️  {R_MODEL.name} illisible : {e}")
            return {}
    return _cache_themes["themes"]


def modeles_ia() -> list:
    """Modèles d'IA installés dans Ollama : [{nom, taille}]."""
    try:
        rep = requests.get(f"{OLLAMA_HOST}/api/tags", timeout=5)
        rep.raise_for_status()
        return [{"nom": m["name"], "taille": m.get("size", 0)}
                for m in rep.json().get("models", []) if m.get("name")]
    except (requests.RequestException, ValueError):
        return []


def modele_ia_par_defaut(installes: list) -> str:
    if not installes or MODELE_DEFAUT in installes:
        return MODELE_DEFAUT
    return installes[0]


def modeles_cites(message: str, themes: dict) -> list:
    """Styles nommés dans le message (« refais en nuit », « tous les styles »)."""
    t = normaliser(message)
    if re.search(r"\btous\b|\btoutes\b", t) and re.search(r"modele|style|theme|version", t):
        return list(themes)
    return [n for n in themes if re.search(rf"\b{re.escape(normaliser(n))}\b", t)]


def choix_interface(modele: str, themes: dict) -> list:
    if modele == "tous":
        return list(themes)
    if modele in themes:
        return [modele]
    return list(themes)[:1]


def aide(themes: dict) -> str:
    return ("Joignez le rapport annuel d'une société cotée au format PDF (10-K, document "
            "d'enregistrement universel, Geschäftsbericht…). Pilou en extrait les états "
            "financiers, calcule les ratios clés et produit une synthèse investisseur d'une page.\n\n"
            f"Styles disponibles : {', '.join(themes)}. Pour relancer l'analyse du document en "
            "cours avec d'autres réglages, choisissez-les dans le panneau de gauche, puis "
            "cliquez sur « Régénérer » sous la réponse.")


def reponse(texte: str, fichiers=None, erreur=False, document="", meta=None) -> dict:
    return {"reply": texte, "files": fichiers or [], "error": erreur,
            "document": document, "meta": meta}


def nettoyer_anciens():
    limite = time.time() - CONSERVATION_H * 3600
    for d in TRAVAUX.iterdir():
        if d.is_dir() and d.stat().st_mtime < limite:
            shutil.rmtree(d, ignore_errors=True)


async def enregistrer_pdf(upload: UploadFile, dossier: Path) -> Path:
    nom = Path(upload.filename or "").name
    if not nom.lower().endswith(".pdf"):
        raise ValueError("Pilou analyse les rapports annuels au format PDF. Joignez un fichier .pdf.")
    nom = re.sub(r"[^\w.\- ]", "_", nom).strip() or "rapport.pdf"
    dossier.mkdir(parents=True, exist_ok=True)
    chemin, taille = dossier / nom, 0
    with open(chemin, "wb") as f:
        while bloc := await upload.read(1024 * 1024):
            taille += len(bloc)
            if taille > TAILLE_MAX:
                raise ValueError(f"Ce PDF dépasse {TAILLE_MAX // (1024 * 1024)} Mo.")
            f.write(bloc)
    with open(chemin, "rb") as f:
        if f.read(5) != b"%PDF-":
            raise ValueError("Ce fichier n'est pas un PDF valide.")
    return chemin


def pdf_du_document(document: str):
    """PDF d'une analyse précédente, désignée par son identifiant."""
    if not re.fullmatch(r"[0-9a-f]{32}", document or ""):
        return None
    entree = TRAVAUX / document / "entree"
    if not entree.is_dir():
        return None
    pdfs = [p for p in entree.glob("*.pdf") if not p.name.endswith("_ocr.pdf")]
    return pdfs[0] if pdfs else None


def copier_pdf(ancien: Path, dossier: Path) -> Path:
    """Réutilise un PDF (et sa version OCR, ce qui évite de refaire l'OCR)."""
    dossier.mkdir(parents=True, exist_ok=True)
    nouveau = dossier / ancien.name
    shutil.copy2(ancien, nouveau)
    ocr = ancien.with_name(ancien.stem + "_ocr.pdf")
    if ocr.exists():
        shutil.copy2(ocr, dossier / ocr.name)
    return nouveau


async def lancer_agent(pdf: Path, styles: list, modele_ia: str, dossier: Path, suivi: Suivi):
    """Lance agent.py et lit son journal en direct. Renvoie (code retour, journal)."""
    env = {**os.environ,
           "MODELE": modele_ia,
           "FICHIER_MODELES": str(R_MODEL), "FICHIER_LIBELLES": str(LIBELLES),
           "FICHIER_RESUME": RESUME, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
    env.pop("MODELE_RAPPORT", None)                  # le choix vient de l'interface
    proc = await asyncio.create_subprocess_exec(
        sys.executable, str(AGENT), str(pdf), "--modele", ",".join(styles),
        cwd=dossier, env=env, stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        limit=1024 * 1024)
    lignes = []

    async def lire_sortie():
        async for brut in proc.stdout:
            ligne = brut.decode("utf-8", "replace").rstrip()
            lignes.append(ligne)
            suivi.lire(ligne)
        await proc.wait()

    try:
        await asyncio.wait_for(lire_sortie(), timeout=DUREE_MAX)
        code = proc.returncode
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        code = None
    journal = "\n".join(lignes)
    (dossier / "journal.txt").write_text(journal, encoding="utf-8")
    return code, journal


def lire_resume(dossier: Path):
    try:
        return json.loads((dossier / RESUME).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def lister_fichiers(travail: str, dossier: Path, resume) -> list:
    noms = (resume or {}).get("fichiers") or \
        [p.name for p in dossier.iterdir() if p.is_file() and p.suffix.lower() in TYPES
         and p.name not in ("journal.txt", RESUME)]
    fichiers = []
    for nom in dict.fromkeys(noms):
        p = dossier / nom
        if p.is_file():
            type_ = TYPES.get(p.suffix.lower(), "fichier")
            fichiers.append({"name": nom, "type": type_,
                             "url": f"/files/{travail}/{quote(nom)}"})
    return sorted(fichiers, key=lambda f: ORDRE.get(f["type"], 9))


def texte_reponse(r: dict) -> str:
    unite = r.get("unite") or ""
    l = [f"Synthèse prête pour {r.get('societe') or 'la société'}, exercice "
         f"{r.get('exercice', '?')} (montants en {unite or '?'})."]
    ch = r.get("chiffres") or {}
    morceaux = [f"{lib} : {nb(ch[c])} {unite}" for c, lib in
                (("ca", "chiffre d'affaires"), ("resultat_net", "résultat net"))
                if ch.get(c) is not None]
    if morceaux:
        l.append(" · ".join(morceaux).capitalize() + ".")
    if r.get("cours"):
        l.append(f"Cours retenu : {nb(r['cours'], 2)} {r.get('devise', '')} "
                 f"({r.get('source_cours') or 'source non précisée'}).")
    else:
        l.append("Cours de bourse non trouvé : la valorisation est affichée « n.d. ».")
    if r.get("controle"):
        l.append(r["controle"])
    if r.get("postes_manquants"):
        l.append("Postes non trouvés dans le PDF : " + ", ".join(r["postes_manquants"]) + ".")
    if r.get("puces"):
        l.append("\nPoints clés (rédigés par l'IA, à vérifier) :")
        l += [f"• {p}" for p in r["puces"]]
    return "\n".join(l)


def fin_journal(journal: str, n: int = 12) -> str:
    lignes = [l for l in journal.splitlines() if l.strip()]
    return "\n".join(lignes[-n:]) or "(journal vide)"

# ------------------------------------------------------------------
# Routes
# ------------------------------------------------------------------
@app.get("/modeles")
def styles():
    return {"modeles": [{"nom": n, "description": d} for n, d in charger_themes().items()]}


@app.get("/modeles-ia")
def liste_modeles_ia():
    liste = sorted(modeles_ia(), key=lambda m: m["taille"])
    defaut = modele_ia_par_defaut([m["nom"] for m in liste])
    return {"modeles": liste, "defaut": defaut, "disponible": bool(liste)}


@app.get("/progression/{session}")
def progression(session: str):
    suivi = progressions.get(nettoyer_session(session))
    return suivi.etat() if suivi else {"actif": False}


@app.post("/chat")
async def chat(message: str = Form(""), modele: str = Form(""), modele_ia: str = Form(""),
               session: str = Form(""), relancer: str = Form("0"), document: str = Form(""),
               file: UploadFile | None = File(None)):
    nettoyer_anciens()
    themes = charger_themes()
    if not themes:
        return reponse("Aucun style de rapport n'est disponible dans R_model.py. "
                       "Vérifiez ce fichier sur le serveur.", erreur=True)

    # Modèle d'IA : doit être installé dans Ollama (si Ollama répond)
    installes = [m["nom"] for m in await asyncio.to_thread(modeles_ia)]
    ia = modele_ia.strip() or modele_ia_par_defaut(installes)
    if not re.fullmatch(r"[\w.:\-/]{1,100}", ia) or (installes and ia not in installes):
        return reponse(f"Le modèle d'IA « {ia} » n'est pas installé dans Ollama.", erreur=True)

    session = nettoyer_session(session)
    travail = uuid.uuid4().hex
    dossier = TRAVAUX / travail
    cites = modeles_cites(message, themes)

    if file is not None and file.filename:
        try:
            pdf = await enregistrer_pdf(file, dossier / "entree")
        except ValueError as e:
            shutil.rmtree(dossier, ignore_errors=True)
            return reponse(str(e), erreur=True)
    else:
        veut_relancer = relancer == "1" or cites or RELANCE.search(normaliser(message))
        if not veut_relancer:
            return reponse(aide(themes))
        source = pdf_du_document(document) or dernier_pdf.get(session)
        if not source or not source.exists():
            return reponse(f"Le document précédent n'est plus disponible (conservation "
                           f"{int(CONSERVATION_H)} h). Joignez de nouveau le PDF.", erreur=True)
        pdf = copier_pdf(source, dossier / "entree")
    dernier_pdf[session] = pdf
    choisis = cites or choix_interface(modele, themes)
    meta = {"modele_ia": ia, "styles": choisis, "document_nom": pdf.name}

    suivi = Suivi()
    progressions[session] = suivi
    try:
        if un_a_la_fois.locked():
            suivi.fixer("En attente de la fin d'une autre analyse", 0)
        async with un_a_la_fois:
            suivi.fixer("Démarrage de l'analyse", 2)
            print(f"→ Analyse {travail} : {pdf.name} · {ia} · {', '.join(choisis)}")
            debut = time.monotonic()
            code, journal = await lancer_agent(pdf, choisis, ia, dossier, suivi)
            meta["duree"] = round(time.monotonic() - debut)
    finally:
        progressions.pop(session, None)

    if code is None:
        return reponse(f"L'analyse a dépassé {DUREE_MAX // 60} minutes et a été arrêtée. "
                       "Le PDF est peut-être très long ou scanné : régénérez avec un modèle "
                       "d'IA plus léger, ou augmentez DUREE_MAX_S sur le serveur.",
                       erreur=True, document=travail, meta=meta)
    resume = lire_resume(dossier)
    fichiers = lister_fichiers(travail, dossier, resume)
    if resume and resume.get("erreur"):
        return reponse(resume["erreur"], fichiers, erreur=True, document=travail, meta=meta)
    if code != 0 or not resume or not any(f["type"] in ("image", "pdf") for f in fichiers):
        return reponse("L'analyse n'a pas abouti. Dernières lignes du journal de l'agent :\n\n"
                       + fin_journal(journal), fichiers, erreur=True, document=travail, meta=meta)
    return reponse(texte_reponse(resume), fichiers, document=travail, meta=meta)


@app.get("/files/{travail}/{nom}")
def fichier(travail: str, nom: str, download: bool = False):
    if not re.fullmatch(r"[0-9a-f]{32}", travail) or Path(nom).name != nom:
        raise HTTPException(404, "Fichier introuvable")
    chemin = TRAVAUX / travail / nom
    if not chemin.is_file():
        raise HTTPException(404, "Fichier introuvable ou expiré")
    return FileResponse(chemin, filename=nom,
                        content_disposition_type="attachment" if download else "inline")


# Interface compilée (npm run build) servie sur le même port, si elle existe
if FRONTEND.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
