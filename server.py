"""
server.py : passerelle entre l'interface Pilou (React, dossier Stark/) et l'agent d'analyse financière.

    navigateur ──► POST /chat       (message, PDF, style, modèle d'IA, session, relance, document, couleurs)
               ◄── { reply, files, error, document, meta }
               ──► POST /reglages   (réglages modifiés pendant le traitement : pris en compte aussitôt)
               ──► GET /progression/<session>
               ──► GET /files/<travail>/<fichier>[?download=true]
               ──► GET /modeles, GET /modeles-ia

Chaque discussion (session) est indépendante : sa mémoire (échanges et analyses), ses libellés
appris et ses réglages lui sont propres (travaux/memoires/). À chaque message, le modèle d'IA lit
la mémoire, comprend la demande et choisit : répondre à partir des chiffres déjà calculés,
relancer une analyse ou poser une question.

Pendant une analyse, le fichier reglages.json du dossier de travail reflète les derniers
réglages de la discussion ; l'agent le relit avant chaque appel à l'IA et avant la mise en page.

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

from risque_credit import (ajouter_feuille_excel, ce_qu_il_faut_savoir, evaluer_risque_credit,
                           generer_note_credit)

# ------------------------------------------------------------------
# Configuration (variables d'environnement facultatives)
# ------------------------------------------------------------------
DOSSIER = Path(__file__).resolve().parent
AGENT = Path(os.getenv("AGENT_PY", str(DOSSIER / "agent.py")))
R_MODEL = Path(os.getenv("FICHIER_MODELES", str(DOSSIER / "R_model.py")))
LIBELLES = Path(os.getenv("FICHIER_LIBELLES", str(DOSSIER / "libelles_appris.json")))
TRAVAUX = Path(os.getenv("DOSSIER_TRAVAUX", str(DOSSIER / "travaux")))
MEMOIRES = TRAVAUX / "memoires"
FRONTEND = Path(os.getenv("DOSSIER_FRONTEND", str(DOSSIER / "Stark" / "dist")))
TAILLE_MAX = int(os.getenv("TAILLE_MAX_MO", "50")) * 1024 * 1024
DUREE_MAX = int(os.getenv("DUREE_MAX_S", "1800"))            # 30 min par analyse
DUREE_IA = int(os.getenv("DUREE_IA_S", "300"))               # 5 min par réponse de l'IA
CONSERVATION_H = float(os.getenv("CONSERVATION_HEURES", "48"))
MAX_ANALYSES = max(1, int(os.getenv("MAX_ANALYSES", "2")))   # analyses simultanées
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
if not OLLAMA_HOST.startswith("http"):
    OLLAMA_HOST = "http://" + OLLAMA_HOST
MODELE_DEFAUT = os.getenv("MODELE", "qwen3.5:4b")
RESUME = "resume_agent.json"
REGLAGES = "reglages.json"
TYPES = {".png": "image", ".jpg": "image", ".jpeg": "image", ".pdf": "pdf", ".xlsx": "excel"}
ORDRE = {"image": 0, "pdf": 1, "excel": 2}
RELANCE = re.compile(r"refai|relanc|regener|recommence|autre (?:modele|style)|encore")
MAX_MESSAGES_MEMOIRE = 40           # échanges conservés par discussion
MAX_ANALYSES_MEMOIRE = 5            # analyses conservées par discussion
NB_MESSAGES_CONTEXTE = 12           # échanges relus par l'IA à chaque message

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
MEMOIRES.mkdir(parents=True, exist_ok=True)
app = FastAPI(title="Pilou · analyse financière")
analyses = asyncio.Semaphore(MAX_ANALYSES)
dernier_pdf: dict[str, Path] = {}          # session -> dernier PDF analysé
progressions: dict[str, "Suivi"] = {}      # session -> avancement en cours
reglages_actifs: dict[str, dict] = {}      # session -> réglages du traitement en cours
dossiers_actifs: dict[str, Path] = {}      # session -> dossier de l'analyse en cours
_cache_themes = {"mtime": None, "themes": {}}


class Suivi:
    """Avancement d'une demande : réflexion de l'IA, puis éventuellement analyse."""

    def __init__(self, type_: str = "analyse"):
        self.type = type_
        self.libelle = ("Préparation de l'analyse" if type_ == "analyse"
                        else "Pilou réfléchit à votre demande")
        self.pourcent, self.depuis = 0, time.time()

    def analyse(self):
        if self.type != "analyse":
            self.type, self.libelle, self.pourcent, self.depuis = (
                "analyse", "Préparation de l'analyse", 0, time.time())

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
        return {"actif": True, "type": self.type, "etape": self.libelle,
                "pourcent": self.pourcent, "cible": cible,
                "ecoule": round(time.time() - self.depuis, 1)}

# ------------------------------------------------------------------
# Outils
# ------------------------------------------------------------------
def normaliser(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", texte or "")
    return "".join(c for c in texte if not unicodedata.combining(c)).lower()


def nettoyer_session(session: str) -> str:
    return re.sub(r"[^\w-]", "", session or "")[:64] or "defaut"


def normaliser_couleurs(couleurs: str) -> str:
    return ",".join(re.findall(r"#[0-9a-fA-F]{6}", couleurs or ""))[:40]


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
        return [{"nom": m["name"], "taille": m.get("size", 0), "cloud": "cloud" in m["name"]}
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
            "financiers, calcule les ratios clés et produit une synthèse investisseur d'une page. "
            "Vous pourrez ensuite poser vos questions sur les résultats, ou demander une autre "
            f"version du rapport.\n\nStyles disponibles : {', '.join(themes)}.")


def reponse(texte: str, fichiers=None, erreur=False, document="", meta=None) -> dict:
    return {"reply": texte, "files": fichiers or [], "error": erreur,
            "document": document, "meta": meta}


def nettoyer_anciens():
    limite = time.time() - CONSERVATION_H * 3600
    for d in TRAVAUX.iterdir():
        if d.is_dir() and d != MEMOIRES and d.stat().st_mtime < limite:
            shutil.rmtree(d, ignore_errors=True)
    for f in MEMOIRES.glob("*.json"):
        if f.stat().st_mtime < limite:
            f.unlink(missing_ok=True)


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


def ecrire_reglages(session: str):
    """Réglages en cours de la discussion, relus par l'agent pendant l'analyse."""
    dossier = dossiers_actifs.get(session)
    if not dossier:
        return
    chemin = dossier / REGLAGES
    temporaire = chemin.with_suffix(".tmp")
    try:
        temporaire.write_text(json.dumps(reglages_actifs.get(session, {}), ensure_ascii=False),
                              encoding="utf-8")
        os.replace(temporaire, chemin)
    except OSError as e:
        print(f"⚠️  Réglages non transmis à l'agent ({e})")


async def lancer_agent(pdf: Path, styles: list, modele_ia: str, dossier: Path, suivi: Suivi,
                       couleurs: str = "", parametres: dict | None = None, libelles: str = ""):
    """Lance agent.py et lit son journal en direct. Renvoie (code retour, journal)."""
    env = {**os.environ,
           "MODELE": modele_ia,
           "NB_THREADS": os.getenv("NB_THREADS") or str(max(1, (os.cpu_count() or 2) // MAX_ANALYSES)),
           "COULEURS_ENTREPRISE": normaliser_couleurs(couleurs),
           "FICHIER_MODELES": str(R_MODEL), "FICHIER_LIBELLES": libelles or str(LIBELLES),
           "FICHIER_RESUME": RESUME, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
    for cle in ("MODELE_RAPPORT", "COURS", "NB_ACTIONS", "ANNEE", "ENTREPRISE"):
        env.pop(cle, None)                           # seuls les paramètres de la demande comptent
    env.update(parametres or {})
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
         and p.name not in ("journal.txt", RESUME, REGLAGES)]
    fichiers = []
    for nom in dict.fromkeys(noms):
        p = dossier / nom
        if p.is_file():
            type_ = TYPES.get(p.suffix.lower(), "fichier")
            fichiers.append({"name": nom, "type": type_,
                             "url": f"/files/{travail}/{quote(nom)}"})
    return sorted(fichiers, key=lambda f: ORDRE.get(f["type"], 9))


def texte_reponse(r: dict) -> str:
    """Message affiché dans l'interface à partir du résumé écrit par l'agent."""
    unite = r.get("unite") or ""
    periode = r.get("periode") or f"exercice {r.get('exercice', '?')}"
    l = [f"Synthèse prête pour {r.get('societe') or 'la société'}, {periode} "
         f"(montants en {unite or '?'})."]
    if r.get("verification") and "vérifié sur" in r["verification"]:
        l.append(r["verification"])
    ch = r.get("chiffres") or {}
    libelle_ca = "produit net bancaire" if r.get("banque") else "chiffre d'affaires"
    morceaux = [f"{lib} : {nb(ch[c])} {unite}"
                for c, lib in (("ca", libelle_ca), ("resultat_net", "résultat net"))
                if ch.get(c) is not None]
    if morceaux:
        l.append(" · ".join(morceaux).capitalize() + ".")
    if r.get("cours"):
        l.append(f"Cours retenu : {nb(r['cours'], 2)} {r.get('devise', '')} "
                 f"({r.get('source_cours') or 'source non précisée'}).")
    else:
        l.append("Cours de bourse non trouvé : la valorisation n'est pas présentée.")
    if r.get("controle"):
        l.append(r["controle"])
    if r.get("postes_manquants"):
        l.append("Postes non trouvés dans le PDF : " + ", ".join(r["postes_manquants"]) + ".")
    if r.get("avertissements"):
        l.append("")
        l += [f"⚠ {a}" for a in r["avertissements"]]
    sv = r.get("savoir_banque") or {}
    if sv.get("lecture"):
        l.append("\nCe qu'il faut savoir pour une banque :")
        l += [f"• {x}" for x in sv["lecture"][:6]]
        if sv.get("a_verifier"):
            courts = [x.split(",")[0].split(" et ")[0].lower() for x in sv["a_verifier"][:4]]
            l.append("À obtenir avant toute décision : " + ", ".join(courts) + "…")
    rc = r.get("risque_credit") or {}
    if rc.get("evaluable"):
        l.append(f"\nRisque de crédit pour un prêteur : {rc['niveau'].lower()} "
                 f"(score {rc['score']}/100, équivalent indicatif {rc['equivalent']}).")
        l += [f"• {x}" for x in (rc.get("risques") or rc.get("points_forts", [])[:2])[:4]]
        l.append("Détail dans la note de crédit (PDF) et dans la feuille « Note de crédit » du fichier Excel.")
    if r.get("puces"):
        l.append("\nPoints clés (rédigés par l'IA, à vérifier) :")
        l += [f"• {p}" for p in r["puces"]]
    return "\n".join(l)


def fin_journal(journal: str, n: int = 12) -> str:
    lignes = [l for l in journal.splitlines() if l.strip()]
    return "\n".join(lignes[-n:]) or "(journal vide)"

# ------------------------------------------------------------------
# Mémoire de chaque discussion (travaux/memoires/<session>.json)
# ------------------------------------------------------------------
CLES_RESUME = ("societe", "periode", "exercice", "unite", "devise", "cours", "source_cours",
               "banque", "chiffres", "series", "ratios", "ratios_annuels", "puces",
               "avertissements", "postes_manquants", "controle", "risque_credit", "savoir_banque")


def _sans_vides(v):
    if isinstance(v, dict):
        v = {k: _sans_vides(x) for k, x in v.items()}
        return {k: x for k, x in v.items() if x not in (None, "", [], {})}
    return v


def resume_court(r: dict) -> dict:
    court = _sans_vides({k: r.get(k) for k in CLES_RESUME})
    rc = court.get("risque_credit")
    if isinstance(rc, dict):                         # version compacte pour la mémoire de l'IA
        court["risque_credit"] = {k: rc[k] for k in ("niveau", "score", "equivalent", "risques",
                                                     "points_forts", "remarques", "message") if k in rc}
        court["risque_credit"]["indicateurs"] = {
            i["nom"]: f"{i['texte']} ({i['appreciation']})" for i in rc.get("indicateurs", [])}
    sv = court.get("savoir_banque")
    if isinstance(sv, dict):                         # version compacte pour la mémoire de l'IA
        court["savoir_banque"] = {k: sv[k] for k in ("lecture", "qualite", "a_verifier") if k in sv}
    return court


def lire_memoire(session: str) -> dict:
    try:
        m = json.loads((MEMOIRES / f"{session}.json").read_text(encoding="utf-8"))
        if isinstance(m, dict):
            m.setdefault("messages", [])
            m.setdefault("analyses", [])
            return m
    except (OSError, json.JSONDecodeError):
        pass
    return {"messages": [], "analyses": []}


def ecrire_memoire(session: str, memoire: dict):
    memoire["messages"] = memoire.get("messages", [])[-MAX_MESSAGES_MEMOIRE:]
    memoire["analyses"] = memoire.get("analyses", [])[-MAX_ANALYSES_MEMOIRE:]
    chemin = MEMOIRES / f"{session}.json"
    temporaire = chemin.with_suffix(".tmp")
    try:
        temporaire.write_text(json.dumps(memoire, ensure_ascii=False), encoding="utf-8")
        os.replace(temporaire, chemin)
    except OSError as e:
        print(f"⚠️  Mémoire non enregistrée ({e})")


def memoriser_echange(session: str, memoire: dict, question: str, texte: str):
    maintenant = time.time()
    memoire.setdefault("messages", []).extend([
        {"role": "user", "contenu": (question or "")[:2000], "date": maintenant},
        {"role": "assistant", "contenu": (texte or "")[:2000], "date": maintenant},
    ])
    ecrire_memoire(session, memoire)


def document_de_memoire(memoire: dict):
    for a in reversed(memoire.get("analyses", [])):
        p = pdf_du_document(a.get("document", ""))
        if p:
            return p
    return None

# ------------------------------------------------------------------
# Dialogue avec le modèle d'IA
# ------------------------------------------------------------------
SYSTEME = (
    "Tu es Pilou, assistant d'analyse financière. Tu réponds en français, au vouvoiement, "
    "de façon claire, concise et professionnelle.\n"
    "Tu disposes d'un outil d'analyse : il lit le rapport annuel PDF d'une société, extrait ses "
    "états financiers, calcule ses ratios et produit un rapport investisseur d'une page (PNG, PDF "
    "et tableau Excel) dans un style au choix.\n"
    "Pour toute question chiffrée, appuie-toi uniquement sur les données des analyses fournies "
    "ci-dessous. N'invente jamais de chiffre. Si une donnée manque, dis-le simplement. "
    "Les ratios sont des fractions (0,142 = 14,2 %) ; les montants sont dans l'unité indiquée. "
    "Tu ne donnes pas de conseil d'investissement personnalisé. Pour une question sur le risque de "
    "prêter à la société, présente d'abord ce qu'il faut savoir (« savoir_banque »), puis appuie-toi sur l'évaluation « risque_credit » (niveau, score, indicateurs, "
    "risques) et rappelle qu'elle est indicative et fondée sur les seuls comptes publiés."
)

CONSIGNE_DECISION = (
    "Pour le dernier message de l'utilisateur, choisis une action :\n"
    "- \"repondre\" : question, explication, comparaison ou commentaire sur les analyses déjà "
    "faites, ou question générale ;\n"
    "- \"analyser\" : l'utilisateur demande une nouvelle analyse ou une nouvelle version du rapport "
    "du document de la discussion (autre style, autre cours de bourse, autre nombre d'actions, "
    "autre exercice, autre nom de société) ;\n"
    "- \"clarifier\" : la demande est ambiguë ; pose une seule question précise.\n"
    "Réponds uniquement avec un objet JSON :\n"
    '{"action": "repondre", "reponse": "texte pour l\'utilisateur", "parametres": '
    '{"styles": [], "cours": null, "nb_actions": null, "annee": null, "entreprise": null}}\n'
    "Pour \"analyser\", « reponse » annonce en une phrase ce que tu vas faire. Ne renseigne un "
    "paramètre que si l'utilisateur le demande explicitement ; laisse les autres à null."
)


def contexte_memoire(memoire: dict, themes: dict, document: str) -> str:
    lignes = [f"Styles de rapport disponibles : {', '.join(themes)}."]
    lignes.append(f"Document de la discussion : {document}." if document
                  else "Aucun rapport n'a encore été joint à cette discussion.")
    liste = memoire.get("analyses", [])
    if not liste:
        lignes.append("Aucune analyse n'a encore été réalisée dans cette discussion.")
        return "\n".join(lignes)
    derniere = liste[-1]
    lignes.append("Dernière analyse réalisée (document courant, données exactes, en JSON) :")
    lignes.append(json.dumps({"pdf": derniere.get("pdf"), "styles": derniere.get("styles"),
                              "parametres": derniere.get("parametres"),
                              **derniere.get("resume", {})}, ensure_ascii=False))
    if len(liste) > 1:
        lignes.append("Analyses antérieures de cette discussion (autres fichiers) : ne t’en sers "
                      "que si l’utilisateur y fait explicitement référence ; sinon, réponds sur "
                      "le document courant.")
    for a in liste[:-1]:
        r = a.get("resume", {})
        lignes.append(f"Analyse antérieure : {a.get('pdf')} · {r.get('societe')} · "
                      f"{r.get('periode') or r.get('exercice')} · chiffres "
                      f"{json.dumps(r.get('chiffres', {}), ensure_ascii=False)}")
    return "\n".join(lignes)


def historique_ia(memoire: dict) -> list:
    return [{"role": m["role"], "content": m["contenu"][:1500]}
            for m in memoire.get("messages", [])[-NB_MESSAGES_CONTEXTE:]
            if m.get("role") in ("user", "assistant") and m.get("contenu")]


def appeler_ia(messages: list, modele: str, json_mode=False, num_predict=600) -> str:
    charge = {"model": modele, "messages": messages, "stream": False, "think": False,
              "keep_alive": "15m",
              "options": {"temperature": 0.2, "num_ctx": 8192, "num_predict": num_predict}}
    if json_mode:
        charge["format"] = "json"
    rep = requests.post(f"{OLLAMA_HOST}/api/chat", json=charge, timeout=(10, DUREE_IA))
    if rep.status_code == 400 and "think" in rep.text.lower():
        charge.pop("think")
        rep = requests.post(f"{OLLAMA_HOST}/api/chat", json=charge, timeout=(10, DUREE_IA))
    rep.raise_for_status()
    texte = rep.json().get("message", {}).get("content", "")
    return re.sub(r"<think>.*?</think>", "", texte, flags=re.S).strip()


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


def valider_parametres(p: dict, themes: dict) -> dict:
    """Paramètres d'analyse demandés par l'utilisateur, vérifiés avant d'être transmis à l'agent."""
    params = {}
    styles = [s for s in (p.get("styles") or []) if isinstance(s, str) and s in themes]
    if styles:
        params["styles"] = styles
    for cle, env, conv in (("cours", "COURS", float), ("nb_actions", "NB_ACTIONS", float),
                           ("annee", "ANNEE", int)):
        v = p.get(cle)
        try:
            v = conv(float(str(v).replace(",", ".").replace(" ", ""))) \
                if v not in (None, "", "null") else None
        except ValueError:
            v = None
        if v and v > 0 and (cle != "annee" or 1990 <= v <= 2100):
            params[env] = str(v)
    e = p.get("entreprise")
    if isinstance(e, str) and 2 <= len(e.strip()) <= 100:
        params["ENTREPRISE"] = e.strip()
    return params


def decider(message: str, memoire: dict, themes: dict, ia: str, document: str):
    """L'IA comprend la demande : (action, texte, paramètres), ou None si elle est indisponible."""
    messages = [{"role": "system",
                 "content": f"{SYSTEME}\n\n{contexte_memoire(memoire, themes, document)}\n\n"
                            f"{CONSIGNE_DECISION}"}]
    messages += historique_ia(memoire)
    messages.append({"role": "user", "content": message})
    try:
        brut = appeler_ia(messages, ia, json_mode=True, num_predict=700)
    except (requests.RequestException, ValueError, KeyError) as e:
        print(f"⚠️  IA indisponible pour le dialogue ({e})")
        return None
    d = lire_json(brut)
    if not isinstance(d, dict):
        return ("repondre", brut.strip(), {}) if brut.strip() else None
    action = d.get("action") if d.get("action") in ("repondre", "analyser", "clarifier") else "repondre"
    texte = str(d.get("reponse") or "").strip()
    params = valider_parametres(d.get("parametres") if isinstance(d.get("parametres"), dict)
                                else {}, themes)
    if not texte:
        texte = "Je relance l'analyse." if action == "analyser" else ""
    return (action, texte, params) if texte else None


def commenter(question: str, memoire: dict, themes: dict, ia: str) -> str:
    """Réponse de l'IA à la demande qui accompagnait le PDF, d'après l'analyse de ce seul fichier."""
    derniere = {"analyses": memoire.get("analyses", [])[-1:]}
    messages = [
        {"role": "system", "content": f"{SYSTEME}\n\n{contexte_memoire(derniere, themes, 'rapport analysé')}"},
        {"role": "user", "content": (
            f"Je viens de joindre le rapport avec cette demande : « {question} ». Réponds à ma "
            "demande en t'appuyant uniquement sur l'analyse qui vient d'être réalisée, en 2 à 5 "
            "phrases. Si ma demande se limite à analyser le rapport, donne une synthèse en deux "
            "phrases.")},
    ]
    try:
        return appeler_ia(messages, ia, num_predict=400)
    except (requests.RequestException, ValueError, KeyError) as e:
        print(f"⚠️  IA indisponible pour le commentaire ({e})")
        return ""

# ------------------------------------------------------------------
# Analyse d'un PDF (agent.py), mémorisée dans la discussion
# ------------------------------------------------------------------
async def analyser(session, memoire, themes, question, travail, dossier, pdf, styles, ia,
                   couleurs, params, suivi, annonce="", commentaire=False):
    # Réglages modifiés pendant la réflexion de l'IA : ils l'emportent
    actifs = reglages_actifs.setdefault(session, {})
    ia = actifs.get("modele_ia", ia)
    styles = actifs.get("styles", styles)
    couleurs = actifs.get("couleurs", normaliser_couleurs(couleurs))
    actifs.update({"modele_ia": ia, "styles": styles, "couleurs": couleurs})
    dossiers_actifs[session] = dossier
    ecrire_reglages(session)

    dernier_pdf[session] = pdf
    env_sup = {k: v for k, v in params.items() if k != "styles"}
    suivi.analyse()
    if analyses.locked():
        suivi.fixer("En attente de la fin d'une autre analyse", 0)
    async with analyses:
        suivi.fixer("Démarrage de l'analyse", 2)
        print(f"→ Analyse {travail} : {pdf.name} · {ia} · {', '.join(styles)} · {env_sup or ''}")
        debut = time.monotonic()
        code, journal = await lancer_agent(pdf, styles, ia, dossier, suivi, couleurs, env_sup,
                                           str(MEMOIRES / f"{session}.libelles.json"))
        duree = round(time.monotonic() - debut)

    # Réglages finalement appliqués (éventuellement modifiés pendant l'analyse)
    finaux = reglages_actifs.get(session, {})
    ia, styles = finaux.get("modele_ia", ia), finaux.get("styles", styles)
    meta = {"modele_ia": ia, "styles": styles, "document_nom": pdf.name, "duree": duree}

    question = question or f"[Rapport joint : {pdf.name}]"
    fichiers, erreur = [], True
    if code is None:
        texte = (f"L'analyse a dépassé {DUREE_MAX // 60} minutes et a été arrêtée. Le PDF est "
                 "peut-être très long ou scanné : régénérez avec un modèle d'IA plus léger, ou "
                 "augmentez DUREE_MAX_S sur le serveur.")
    else:
        resume = lire_resume(dossier)
        fichiers = lister_fichiers(travail, dossier, resume)
        if resume and resume.get("erreur"):
            texte = resume["erreur"]
        elif code != 0 or not resume or not any(f["type"] in ("image", "pdf") for f in fichiers):
            texte = ("L'analyse n'a pas abouti. Dernières lignes du journal de l'agent :\n\n"
                     + fin_journal(journal))
        else:
            erreur = False
            try:
                resume["savoir_banque"] = ce_qu_il_faut_savoir(resume, pdf.name)
                resume["risque_credit"] = evaluer_risque_credit(resume)
                for f in fichiers:
                    if f["type"] == "excel":
                        ajouter_feuille_excel(dossier / f["name"], resume["risque_credit"],
                                              resume["savoir_banque"])
                note = generer_note_credit(dossier, resume)
                if note:
                    fichiers.append({"name": note, "type": "pdf", "url": f"/files/{travail}/{quote(note)}"})
            except Exception as e:                       # noqa: BLE001
                print(f"⚠️  Note de crédit non établie ({e})")
            memoire.setdefault("analyses", []).append({
                "document": travail, "pdf": pdf.name, "date": time.time(), "styles": styles,
                "parametres": env_sup, "resume": resume_court(resume)})
            texte = texte_reponse(resume)
            meta["couleurs_marque"] = resume.get("couleurs_marque")
            meta["risque_credit"] = resume.get("risque_credit")
            if commentaire and not question.startswith("[Rapport joint"):
                suivi.fixer("Réponse à votre demande", 99)
                com = await asyncio.to_thread(commenter, question, memoire, themes,
                                              reglages_actifs.get(session, {}).get("modele_ia", ia))
                if com:
                    texte = f"{com}\n\n{texte}"
            if annonce:
                texte = f"{annonce}\n\n{texte}"
    memoriser_echange(session, memoire, question, texte)
    return reponse(texte, fichiers, erreur=erreur, document=travail, meta=meta)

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
    return {"modeles": liste, "defaut": defaut, "disponible": bool(liste) or ollama_joignable()}


@app.get("/progression/{session}")
def progression(session: str):
    suivi = progressions.get(nettoyer_session(session))
    return suivi.etat() if suivi else {"actif": False}


@app.post("/reglages")
async def changer_reglages(session: str = Form(""), modele_ia: str = Form(""),
                           modele: str = Form(""), couleurs: str = Form("")):
    """Réglages modifiés dans l'interface pendant un traitement : appliqués aussitôt."""
    session = nettoyer_session(session)
    if session not in reglages_actifs:
        return {"ok": True, "applique": False}          # aucun traitement en cours
    actifs = reglages_actifs[session]
    ia = modele_ia.strip()
    if ia and re.fullmatch(r"[\w.:\-/]{1,100}", ia):
        installes = [m["nom"] for m in await asyncio.to_thread(modeles_ia)]
        if not installes or ia in installes:
            actifs["modele_ia"] = ia
    themes = charger_themes()
    if modele and (modele in themes or modele == "tous"):
        actifs["styles"] = choix_interface(modele, themes)
    actifs["couleurs"] = normaliser_couleurs(couleurs)
    ecrire_reglages(session)
    print(f"↻ Réglages modifiés en cours de traitement : {actifs}")
    return {"ok": True, "applique": True}


@app.post("/chat")
async def chat(message: str = Form(""), modele: str = Form(""), modele_ia: str = Form(""),
               session: str = Form(""), relancer: str = Form("0"), document: str = Form(""),
               couleurs: str = Form(""), file: UploadFile | None = File(None)):
    nettoyer_anciens()
    themes = charger_themes()
    if not themes:
        return reponse("Aucun style de rapport n'est disponible dans R_model.py. "
                       "Vérifiez ce fichier sur le serveur.", erreur=True)

    # Modèle d'IA de la discussion : doit être installé dans Ollama (si Ollama répond)
    installes = [m["nom"] for m in await asyncio.to_thread(modeles_ia)]
    if not installes and await asyncio.to_thread(ollama_joignable):
        return reponse("Aucun modèle d'IA n'est installé. Ouvrez « Réglages de la discussion », "
                       "puis « Gérer les modèles d'IA » pour en installer un.", erreur=True)
    ia = modele_ia.strip() or modele_ia_par_defaut(installes)
    if not re.fullmatch(r"[\w.:\-/]{1,100}", ia) or (installes and ia not in installes):
        return reponse(f"Le modèle d'IA « {ia} » n'est pas installé dans Ollama.", erreur=True)

    session = nettoyer_session(session)
    memoire = lire_memoire(session)
    message = message.strip()
    styles_ui = choix_interface(modele, themes)
    cites = modeles_cites(message, themes)
    avec_pdf = file is not None and bool(file.filename)

    suivi = Suivi("analyse" if avec_pdf or relancer == "1" else "reflexion")
    progressions[session] = suivi
    reglages_actifs[session] = {}                    # changements faits pendant ce traitement
    try:
        # 1. Nouveau rapport joint : analyse, puis réponse de l'IA à la demande éventuelle
        if avec_pdf:
            travail = uuid.uuid4().hex
            dossier = TRAVAUX / travail
            try:
                pdf = await enregistrer_pdf(file, dossier / "entree")
            except ValueError as e:
                shutil.rmtree(dossier, ignore_errors=True)
                return reponse(str(e), erreur=True)
            return await analyser(session, memoire, themes, message, travail, dossier, pdf,
                                  cites or styles_ui, ia, couleurs, {}, suivi,
                                  commentaire=bool(message))

        source = pdf_du_document(document) or document_de_memoire(memoire) or dernier_pdf.get(session)
        if source is not None and not source.exists():
            source = None

        # 2. « Régénérer » : relance directe avec les réglages de la discussion
        if relancer == "1":
            if not source:
                return reponse(f"Le document de cette discussion n'est plus disponible "
                               f"(conservation {int(CONSERVATION_H)} h). Joignez de nouveau le PDF.",
                               erreur=True)
            travail = uuid.uuid4().hex
            dossier = TRAVAUX / travail
            pdf = copier_pdf(source, dossier / "entree")
            return await analyser(session, memoire, themes, message, travail, dossier, pdf,
                                  cites or styles_ui, ia, couleurs, {}, suivi)

        if not message:
            return reponse(aide(themes))

        # 3. Message : l'IA comprend la demande à l'aide de la mémoire de la discussion
        decision = await asyncio.to_thread(decider, message, memoire, themes, ia,
                                           source.name if source else "")
        if decision is None:                         # IA indisponible : mots-clés
            if source and (cites or RELANCE.search(normaliser(message))):
                decision = ("analyser", "", {})
            else:
                texte = aide(themes)
                memoriser_echange(session, memoire, message, texte)
                return reponse(texte, meta={"modele_ia": ia})
        action, texte, params = decision

        if action == "analyser":
            if not source:
                texte = ("Pour lancer une analyse, joignez d'abord le rapport annuel de la société "
                         "au format PDF.")
                memoriser_echange(session, memoire, message, texte)
                return reponse(texte, meta={"modele_ia": ia})
            travail = uuid.uuid4().hex
            dossier = TRAVAUX / travail
            pdf = copier_pdf(source, dossier / "entree")
            styles_demandes = params.get("styles") or cites or styles_ui
            return await analyser(session, memoire, themes, message, travail, dossier, pdf,
                                  styles_demandes, ia, couleurs, params, suivi, annonce=texte)

        memoriser_echange(session, memoire, message, texte)
        return reponse(texte, meta={"modele_ia": ia})
    finally:
        progressions.pop(session, None)
        reglages_actifs.pop(session, None)
        dossiers_actifs.pop(session, None)


# ------------------------------------------------------------------
# Modèles d'IA : installés et supprimés par l'utilisateur depuis l'interface
# ------------------------------------------------------------------
NOM_MODELE = re.compile(r"[a-z0-9][a-z0-9._\-/]{0,80}(:[\w.\-]{1,40})?")
OLLAMA_SITE = "https://ollama.com"
ENTETES_WEB = {"User-Agent": "Pilou/1.0 (analyse financiere)"}
telechargements: dict[str, dict] = {}       # modèle -> avancement du téléchargement
_cache_bibliotheque: dict[str, tuple] = {}  # clé -> (date, données)


def ollama_joignable() -> bool:
    try:
        return requests.get(f"{OLLAMA_HOST}/api/version", timeout=3).ok
    except requests.RequestException:
        return False


def _en_cache(cle: str, duree: int, calcul):
    date, valeur = _cache_bibliotheque.get(cle, (0, None))
    if valeur is None or time.time() - date > duree:
        valeur = calcul()
        _cache_bibliotheque[cle] = (time.time(), valeur)
    return valeur


def bibliotheque_ollama(tri: str, recherche: str = "") -> list:
    """Modèles de la bibliothèque Ollama (plusieurs pages), triés ou recherchés par nom (cache 1 h)."""
    def calcul():
        noms = []
        for page in range(1, 6):
            params = {"page": page}
            if tri == "recents":
                params["o"] = "newest"
            if recherche:
                params["q"] = recherche
            rep = requests.get(f"{OLLAMA_SITE}/search", params=params, headers=ENTETES_WEB, timeout=15)
            if rep.status_code == 404:
                break
            rep.raise_for_status()
            trouves = re.findall(r'href="/library/([a-z0-9][a-z0-9._\-]*)"', rep.text)
            nouveaux = [n for n in dict.fromkeys(trouves) if n not in noms]
            if not nouveaux:
                break
            noms += nouveaux
        return noms
    return _en_cache(f"bibliotheque:{tri}:{recherche}", 3600, calcul)


def taille_version(nom: str, tag: str) -> int:
    """Taille de téléchargement d'une version, lue sur le registre d'Ollama (0 si inconnue)."""
    try:
        rep = requests.get(f"https://registry.ollama.ai/v2/library/{nom}/manifests/{tag}",
                           headers={**ENTETES_WEB,
                                    "Accept": "application/vnd.docker.distribution.manifest.v2+json"},
                           timeout=10)
        if not rep.ok:
            return 0
        m = rep.json()
        return sum(c.get("size", 0) for c in m.get("layers", [])) + m.get("config", {}).get("size", 0)
    except (requests.RequestException, ValueError):
        return 0


def versions_ollama(nom: str) -> list:
    """Toutes les versions d'un modèle, locales et « cloud », avec leur taille."""
    from concurrent.futures import ThreadPoolExecutor

    def calcul():
        rep = requests.get(f"{OLLAMA_SITE}/library/{nom}/tags", headers=ENTETES_WEB, timeout=15)
        rep.raise_for_status()
        tags = list(dict.fromkeys(re.findall(rf'href="/library/{re.escape(nom)}:([\w.\-]+)"', rep.text)))[:60]
        locales = [t for t in tags if "cloud" not in t]
        with ThreadPoolExecutor(max_workers=8) as pool:
            tailles = dict(zip(locales, pool.map(lambda t: taille_version(nom, t), locales)))
        return [{"nom": f"{nom}:{t}", "cloud": "cloud" in t, "taille": tailles.get(t, 0)} for t in tags]
    return _en_cache(f"versions:{nom}", 3600, calcul)


def ressources_serveur() -> dict:
    """Mémoire totale et espace disque libre du serveur, pour prévenir avant une installation."""
    memoire = 0
    try:
        with open("/proc/meminfo", encoding="utf-8") as f:
            for ligne in f:
                if ligne.startswith("MemTotal:"):
                    memoire = int(ligne.split()[1]) * 1024
                    break
    except OSError:
        pass
    return {"memoire": memoire, "disque": shutil.disk_usage(TRAVAUX).free}


def _statut_pull(statut: str) -> str:
    s = (statut or "").lower()
    if s.startswith("pulling manifest"):
        return "Préparation"
    if s.startswith(("pulling", "downloading")):
        return "Téléchargement"
    if s.startswith("verifying"):
        return "Vérification"
    if s.startswith(("writing", "removing")):
        return "Finalisation"
    if s == "success":
        return "Installé"
    return statut or "En cours"


def telecharger(nom: str):
    """Téléchargement d'un modèle par Ollama, avec suivi de l'avancement (fil séparé)."""
    etat = telechargements[nom]
    try:
        with requests.post(f"{OLLAMA_HOST}/api/pull", json={"model": nom, "name": nom, "stream": True},
                           stream=True, timeout=(10, 3600)) as rep:
            rep.raise_for_status()
            for ligne in rep.iter_lines():
                if not ligne:
                    continue
                d = json.loads(ligne)
                if d.get("error"):
                    raise RuntimeError(d["error"])
                etat["statut"] = _statut_pull(d.get("status", ""))
                if d.get("total"):
                    etat["pourcent"] = round(100 * d.get("completed", 0) / d["total"])
        etat.update(statut="Installé", pourcent=100, fini=True, fin=time.time())
        print(f"✓ Modèle installé : {nom}")
    except Exception as e:                                   # noqa: BLE001
        message = str(e)
        if "file does not exist" in message or "not found" in message.lower():
            message = "Ce modèle n'existe pas dans la bibliothèque Ollama. Vérifiez son nom et sa version."
        elif "unauthorized" in message.lower() or "401" in message:
            message = ("Modèle cloud : connectez d'abord Ollama à un compte ollama.com "
                       "(docker compose exec ollama ollama signin).")
        elif "no space left" in message.lower():
            message = "Espace disque insuffisant pour ce modèle. Libérez de la place ou agrandissez le disque."
        etat.update(statut="Échec", erreur=message[:300], fini=True, fin=time.time())
        print(f"✗ Installation de {nom} impossible : {message}")


@app.get("/modeles-ia/bibliotheque")
async def bibliotheque(tri: str = "recents", q: str = ""):
    recherche = re.sub(r"[^\w.\- ]", "", q)[:60].strip()
    try:
        return {"modeles": await asyncio.to_thread(bibliotheque_ollama,
                                                   "recents" if tri == "recents" else "populaires",
                                                   recherche),
                "erreur": ""}
    except (requests.RequestException, ValueError):
        return {"modeles": [], "erreur": "La bibliothèque Ollama est injoignable depuis le serveur."}


@app.get("/modeles-ia/ressources")
def ressources():
    return ressources_serveur()


@app.get("/modeles-ia/versions/{nom}")
async def versions(nom: str):
    if not re.fullmatch(r"[a-z0-9][a-z0-9._\-]{0,80}", nom):
        raise HTTPException(400, "Nom de modèle invalide")
    try:
        return {"versions": await asyncio.to_thread(versions_ollama, nom), "erreur": ""}
    except (requests.RequestException, ValueError):
        return {"versions": [], "erreur": "Versions indisponibles pour ce modèle."}


@app.post("/modeles-ia/installer")
async def installer_modele(nom: str = Form("")):
    nom = re.sub(r"^ollama\s+(pull|run)\s+", "", nom.strip().lower())
    if not NOM_MODELE.fullmatch(nom):
        return {"ok": False, "erreur": "Nom de modèle invalide (exemple : qwen3.5:9b)."}
    if nom in telechargements and not telechargements[nom]["fini"]:
        return {"ok": True}
    telechargements[nom] = {"statut": "Démarrage", "pourcent": 0, "erreur": "",
                            "fini": False, "debut": time.time(), "fin": None}
    asyncio.get_running_loop().run_in_executor(None, telecharger, nom)
    print(f"→ Installation demandée : {nom}")
    return {"ok": True}


@app.get("/modeles-ia/telechargements")
def liste_telechargements():
    limite = time.time() - 600                    # terminés depuis plus de 10 min : oubliés
    for nom in [n for n, e in telechargements.items() if e["fini"] and (e["fin"] or 0) < limite]:
        telechargements.pop(nom, None)
    return {"telechargements": [{"nom": n, **e} for n, e in telechargements.items()]}


@app.delete("/modeles-ia/{nom:path}")
async def supprimer_modele(nom: str):
    if not NOM_MODELE.fullmatch(nom):
        raise HTTPException(400, "Nom de modèle invalide")
    try:
        rep = await asyncio.to_thread(lambda: requests.delete(
            f"{OLLAMA_HOST}/api/delete", json={"model": nom, "name": nom}, timeout=30))
    except requests.RequestException:
        return {"ok": False, "erreur": "Ollama est injoignable."}
    if rep.status_code == 404:
        return {"ok": False, "erreur": "Modèle introuvable."}
    print(f"✓ Modèle supprimé : {nom}" if rep.ok else f"✗ Suppression de {nom} : {rep.text[:200]}")
    return {"ok": rep.ok, "erreur": "" if rep.ok else rep.text[:200]}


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
