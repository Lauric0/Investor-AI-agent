"""
couleurs_marque.py : couleurs de l'entreprise.

- couleurs_entreprise(chemin, imposees="") : couleurs imposées (« #00915A,#1A1A1A ») ou, à défaut,
  couleurs vives dominantes des premières pages du PDF (logo, bandeaux, titres) ;
- theme_entreprise(couleurs) : thème de rapport pour R_model.py, construit à partir de ces
  couleurs, avec un contraste garanti pour le texte blanc.
"""
import colorsys
import re

import numpy as np
from matplotlib.colors import rgb_to_hsv, to_hex, to_rgb

HEX = re.compile(r"#[0-9a-fA-F]{6}")


def couleurs_entreprise(chemin: str, imposees: str = ""):
    """Jusqu'à trois couleurs de marque (codes hexadécimaux), ou None."""
    manuelles = HEX.findall(imposees or "")
    if manuelles:
        print(f"  Couleurs de l'entreprise imposées : {', '.join(manuelles[:3])}")
        return manuelles[:3]
    try:
        import pdfplumber
        pixels = []
        with pdfplumber.open(chemin) as pdf:
            for page in pdf.pages[:3]:
                image = page.to_image(resolution=40).original.convert("RGB")
                pixels.append(np.asarray(image, dtype=float).reshape(-1, 3) / 255)
        rgb = np.vstack(pixels)
        hsv = rgb_to_hsv(rgb)
        vives = (hsv[:, 1] >= 0.35) & (hsv[:, 2] >= 0.25) & (hsv[:, 2] <= 0.98)
        if vives.sum() < 200:
            print("  Couleurs de l'entreprise : aucune couleur marquante dans le PDF.")
            return None
        rgb, teinte = rgb[vives], hsv[vives, 0]
        cases = (teinte * 36).astype(int) % 36                 # tranches de 10°
        comptes = np.bincount(cases, minlength=36)
        retenues = []
        for case in np.argsort(comptes)[::-1]:
            if comptes[case] < max(200, 0.05 * comptes.max()):
                break
            if any(min(abs(case - c), 36 - abs(case - c)) < 3 for c in retenues):
                continue                                         # teinte trop proche (< 30°)
            retenues.append(case)
            if len(retenues) == 3:
                break
        couleurs = []
        for case in retenues:
            mediane = np.median(rgb[cases == case], axis=0)
            couleurs.append(to_hex(np.clip(mediane, 0, 1)))
        print(f"  Couleurs de l'entreprise détectées : {', '.join(couleurs) or 'aucune'}")
        return couleurs or None
    except Exception as e:                                       # noqa: BLE001
        print(f"  ⚠️  Couleurs de l'entreprise non détectées ({e}).")
        return None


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
        description="Détectées dans le PDF ou choisies",
        fond="#fbfbfa", carte="#ffffff", texte="#22262b", doux="#7b8088", grille="#e8e8e6",
        vert="#1a9a6c", rouge="#d64545", neutre="#9ba0a6",
        couleurs=palette, barres=[principale, secondaire],
        panneau="plein", tuile="pastel", entete="bandeau",
        bandeau=[_assombrir(principale, 0.30), principale, secondaire], bandeau_texte="#ffffff",
        chip_fc="white", chip_alpha=0.16, pastille_cours="white",
        bulles=[(0.93, 0.95, 0.16, "white", 0.10), (0.72, 0.03, 0.08, "white", 0.08),
                (0.03, 0.12, 0.06, "white", 0.08)],
    )
