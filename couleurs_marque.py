"""
couleurs_marque.py : logo et couleurs de l'entreprise.

- couleurs_entreprise_detail(chemin, imposees="", qid="") : (couleurs, informations) ;
  le logo officiel (Wikidata / Wikimedia Commons) est toujours recherché quand la société est
  identifiée ; les couleurs sont, par ordre de priorité : imposées, celles du logo, celles du PDF ;
- couleurs_entreprise(...) : les couleurs seules ;
- theme_entreprise(couleurs) : thème de rapport pour R_model.py, avec un contraste garanti
  pour le texte blanc.
"""
import colorsys
import io
import re
from urllib.parse import quote

import numpy as np
from matplotlib.colors import rgb_to_hsv, to_hex, to_rgb

HEX = re.compile(r"#[0-9a-fA-F]{6}")
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
COMMONS_FICHIER = "https://commons.wikimedia.org/wiki/Special:FilePath/"
ENTETES = {"User-Agent": "AgentAnalyseFinanciere/1.0 (analyse de rapports financiers)"}


def couleurs_dominantes(rgb, mini_pixels: int = 200) -> list:
    """Jusqu'à trois teintes vives dominantes, nettement différentes (rgb : tableau n×3 entre 0 et 1)."""
    if len(rgb) == 0:
        return []
    hsv = rgb_to_hsv(rgb)
    vives = (hsv[:, 1] >= 0.35) & (hsv[:, 2] >= 0.25) & (hsv[:, 2] <= 0.98)
    if vives.sum() < mini_pixels:
        return []
    rgb, teinte = rgb[vives], hsv[vives, 0]
    cases = (teinte * 36).astype(int) % 36                     # tranches de 10°
    comptes = np.bincount(cases, minlength=36)
    retenues = []
    for case in np.argsort(comptes)[::-1]:
        if comptes[case] < max(mini_pixels, 0.05 * comptes.max()):
            break
        if any(min(abs(case - c), 36 - abs(case - c)) < 3 for c in retenues):
            continue                                             # teinte trop proche (< 30°)
        retenues.append(case)
        if len(retenues) == 3:
            break
    return [to_hex(np.clip(np.median(rgb[cases == c], axis=0), 0, 1)) for c in retenues]


def couleurs_du_logo(qid: str):
    """Logo officiel de l'entreprise (propriété P154 de sa fiche Wikidata).
    Renvoie (couleurs ou None, adresse d'aperçu du logo, nom du fichier)."""
    import requests
    from PIL import Image

    rep = requests.get(WIKIDATA_API, params={"action": "wbgetentities", "ids": qid,
                                             "props": "claims", "format": "json"},
                       headers=ENTETES, timeout=15)
    rep.raise_for_status()
    claims = rep.json().get("entities", {}).get(qid, {}).get("claims", {})
    fichiers = [c.get("mainsnak", {}).get("datavalue", {}).get("value")
                for c in claims.get("P154", [])]
    fichiers = [f for f in fichiers if isinstance(f, str)]
    if not fichiers:
        print(f"  Aucun logo référencé sur Wikidata ({qid}).")
        return None, "", ""
    nom = quote(fichiers[0].replace(" ", "_"))
    apercu = f"{COMMONS_FICHIER}{nom}?width=160"
    try:
        image = requests.get(f"{COMMONS_FICHIER}{nom}?width=400", headers=ENTETES, timeout=20)
        image.raise_for_status()
        pixels = np.asarray(Image.open(io.BytesIO(image.content)).convert("RGBA"),
                            dtype=float).reshape(-1, 4) / 255
    except Exception as e:                                     # noqa: BLE001
        print(f"  Logo trouvé ({fichiers[0]}) mais image illisible ({e}).")
        return None, apercu, fichiers[0]
    pixels = pixels[pixels[:, 3] > 0.8][:, :3]                 # pixels opaques uniquement
    couleurs = couleurs_dominantes(pixels, mini_pixels=30)
    if not couleurs:                                           # logo monochrome (noir, gris…)
        fonces = pixels[rgb_to_hsv(pixels)[:, 2] < 0.85] if len(pixels) else pixels
        if len(fonces) >= 30:
            couleurs = [to_hex(np.clip(np.median(fonces, axis=0), 0, 1))]
    print(f"  Logo : {fichiers[0]} → {', '.join(couleurs) or 'aucune couleur exploitable'}")
    return couleurs or None, apercu, fichiers[0]


def couleurs_du_pdf(chemin: str):
    """Couleurs vives dominantes des trois premières pages du PDF (logo, bandeaux, titres)."""
    import pdfplumber

    pixels = []
    with pdfplumber.open(chemin) as pdf:
        for page in pdf.pages[:3]:
            image = page.to_image(resolution=40).original.convert("RGB")
            pixels.append(np.asarray(image, dtype=float).reshape(-1, 3) / 255)
    couleurs = couleurs_dominantes(np.vstack(pixels)) if pixels else []
    print(f"  Couleurs détectées dans le PDF : {', '.join(couleurs) or 'aucune'}")
    return couleurs or None


def couleurs_entreprise_detail(chemin: str, imposees: str = "", qid: str = ""):
    """(couleurs ou None, informations pour l'interface : origine des couleurs et logo)."""
    logo, apercu, fichier = None, "", ""
    if qid:
        try:
            logo, apercu, fichier = couleurs_du_logo(qid)
        except Exception as e:                                 # noqa: BLE001
            print(f"  ⚠️  Logo indisponible ({e}).")
    infos_logo = {"logo": apercu, "fichier": fichier, "wikidata": qid} if apercu else {}

    manuelles = HEX.findall(imposees or "")
    if manuelles:
        print(f"  Couleurs de l'entreprise imposées : {', '.join(manuelles[:3])}")
        return manuelles[:3], {"source": "imposees", "couleurs": manuelles[:3], **infos_logo}
    if logo:
        print(f"  Couleurs du logo ({qid}) : {', '.join(logo[:3])}")
        return logo[:3], {"source": "logo", "couleurs": logo[:3], **infos_logo}
    try:
        pdf = couleurs_du_pdf(chemin)
    except Exception as e:                                     # noqa: BLE001
        print(f"  ⚠️  Couleurs non détectées dans le PDF ({e}).")
        pdf = None
    if pdf:
        return pdf, {"source": "pdf", "couleurs": pdf, **infos_logo}
    return None, {"source": "defaut", "couleurs": ["#1f4e79", "#2e86ab"], **infos_logo}


def couleurs_entreprise(chemin: str, imposees: str = "", qid: str = ""):
    """Jusqu'à trois couleurs de marque (codes hexadécimaux), ou None."""
    return couleurs_entreprise_detail(chemin, imposees, qid)[0]


def _luminance(c):
    def canal(x):
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    r, g, b = to_rgb(c)
    return 0.2126 * canal(r) + 0.7152 * canal(g) + 0.0722 * canal(b)


def _contraste(c1, c2):
    l1, l2 = sorted((_luminance(c1), _luminance(c2)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def _assombrir(c, f):
    return to_hex(tuple(x * (1 - f) for x in to_rgb(c)))


def _lisible(c, mini=4.0):
    """Assombrit la couleur juste assez pour que du texte blanc reste lisible dessus."""
    c = to_hex(to_rgb(c))
    for _ in range(40):
        if _contraste(c, "#ffffff") >= mini:
            break
        c = _assombrir(c, 0.06)
    return c


def _teinte(c, decalage, lum=None):
    h, l, s = colorsys.rgb_to_hls(*to_rgb(c))
    return to_hex(colorsys.hls_to_rgb((h + decalage) % 1.0, l if lum is None else lum, s))


def _melange(a, b):
    return to_hex(tuple((x + y) / 2 for x, y in zip(to_rgb(a), to_rgb(b))))


def theme_entreprise(couleurs):
    """Thème de rapport aux couleurs de l'entreprise (1 à 3 couleurs hexadécimales)."""
    base = [_lisible(c) for c in (couleurs or []) if isinstance(c, str) and HEX.fullmatch(c)]
    principale = base[0] if base else "#1f4e79"
    secondaire = base[1] if len(base) > 1 else _lisible(_teinte(principale, 0.09))
    tertiaire = base[2] if len(base) > 2 else _lisible(_teinte(principale, -0.09))
    palette = [principale, secondaire, tertiaire,
               _lisible(_teinte(principale, 0.0, lum=0.28)),
               _lisible(_melange(principale, secondaire))]
    return dict(
        description="Couleurs du logo, à défaut celles du PDF",
        fond="#fbfbfa", carte="#ffffff", texte="#22262b", doux="#7b8088", grille="#e8e8e6",
        vert="#1a9a6c", rouge="#d64545", neutre="#9ba0a6",
        couleurs=palette, barres=[principale, secondaire],
        panneau="plein", tuile="pastel", entete="bandeau",
        bandeau=[_assombrir(principale, 0.30), principale, secondaire], bandeau_texte="#ffffff",
        chip_fc="white", chip_alpha=0.16, pastille_cours="white",
        bulles=[(0.93, 0.95, 0.16, "white", 0.10), (0.72, 0.03, 0.08, "white", 0.08),
                (0.03, 0.12, 0.06, "white", 0.08)],
    )
