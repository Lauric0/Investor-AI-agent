"""
R_model.py : modèles graphiques du rapport investisseur one-pager
(Aurore, Nuit, Éditorial). Ce fichier ne contient que la présentation :
typographie, thèmes, pictogrammes et mise en page A4. Les données et les
ratios sont fournis par l'appelant (agent.py).

Règles de mise en page :
- une information indisponible n'apparaît jamais (aucun « n.d. ») : tuile, chiffre clé,
  famille de ratios ou graphique sans donnée sont retirés et la page se réorganise ;
- chaque texte est mesuré : s'il ne tient pas dans sa place, il est réduit puis abrégé « … » ;
- la page est calculée en pouces, bloc par bloc, avec un intervalle régulier entre les blocs :
  rien ne déborde ni ne chevauche un autre élément ;
- un bloc qui échoue est omis (message dans le journal), le reste du rapport est produit.

Utilisation depuis un autre script :
    import R_model
    R_model.generer_rapport("nuit", data, ratios, societe="…", unite="M€", devise="€",
                            cours=48.2, pied="…", puces=[…], periode="3e trimestre 2026",
                            libelle_ca="Produit net bancaire",
                            fichier_png="rapport.png", fichier_pdf="rapport.pdf")

Lancé seul, il génère les modèles sur des données d'exemple :
    python R_model.py               # les trois modèles
    python R_model.py nuit          # un seul modèle

Dépendances : pip install pandas numpy "matplotlib>=3.6"
Police conseillée (graisse Light) : Montserrat ou Poppins (Google Fonts)
"""
import sys
import textwrap


import matplotlib
matplotlib.use("Agg")                      # fichiers uniquement, pas d'écran nécessaire
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap, to_rgb
from matplotlib.gridspec import GridSpec
from matplotlib.patches import Circle, Ellipse, FancyBboxPatch, Polygon, Rectangle
from matplotlib.transforms import Affine2D

# ------------------------------------------------------------------
# 1. Typographie légère
# ------------------------------------------------------------------
POLICES_LEGERES = ["Montserrat", "Poppins", "Lato", "Open Sans", "Source Sans Pro", "Roboto"]
_dispo = {f.name for f in font_manager.fontManager.ttflist}
POLICE = next((p for p in POLICES_LEGERES if p in _dispo), "DejaVu Sans")
plt.rcParams["font.family"] = [POLICE, "DejaVu Sans"]   # DejaVu en repli pour ▲ ▼ ●
plt.rcParams["font.weight"] = "light"
plt.rcParams["axes.titleweight"] = "light"

# ------------------------------------------------------------------
# 2. Formats français
# ------------------------------------------------------------------
fr  = lambda s: s.replace(".", ",")
pct = lambda v: fr(f"{v*100:.1f} %")
mx  = lambda v: fr(f"{v:.2f}x")
jr  = lambda v: f"{v:.0f} j"


def nb(v, dec=0):
    """Nombre au format français : 1 180,5"""

    return f"{v:,.{dec}f}".replace(",", " ").replace(".", ",")

# ------------------------------------------------------------------
# 3. Thèmes
# ------------------------------------------------------------------
THEMES = {
    "aurore": dict(
        description="Pastel lumineux et aéré",
        fond="#fdfcfa", carte="#ffffff", texte="#2d3436", doux="#8a8f98", grille="#ecebe6",
        vert="#1f9d74", rouge="#e05656", neutre="#a0a5ab",
        couleurs=["#55c2a0", "#5aa9f0", "#9b8cf2", "#f59e85", "#f17fae"],
        barres=["#9b8cf2", "#f59e85"],
        panneau="clair", tuile="pastel", entete="bandeau",
        bandeau=["#d9d3fb", "#fbd5e5", "#ffe6d1"], bandeau_texte="#2d3436",
        chip_fc="white", chip_alpha=0.6, pastille_cours="white",
        bulles=[(0.92, 0.95, 0.16, "white", 0.35), (0.70, 0.02, 0.08, "white", 0.30),
                (0.03, 0.12, 0.06, "white", 0.35)],
    ),
    "nuit": dict(
        description="Sombre premium, accents néon",
        fond="#0e1526", carte="#18223a", texte="#eef1f7", doux="#8b95ab", grille="#26314d",
        vert="#34d399", rouge="#f87171", neutre="#7c869b",
        couleurs=["#2ee6a8", "#38bdf8", "#a78bfa", "#fb923c", "#f472b6"],
        barres=["#38bdf8", "#f472b6"],
        panneau="sombre", tuile="sombre", entete="bandeau",
        bandeau=["#141d33"], bandeau_texte="#ffffff",
        chip_fc="#22304f", chip_alpha=1.0, pastille_cours="#22304f",
        bulles=[(0.95, 0.90, 0.18, "#a78bfa", 0.25), (0.83, 0.15, 0.10, "#38bdf8", 0.22),
                (0.62, 1.00, 0.07, "#f472b6", 0.22), (0.02, 0.05, 0.05, "#2ee6a8", 0.20)],
    ),
    "editorial": dict(
        description="Magazine crème, jauges et blocs",

        fond="#f6f1e9", carte="#ffffff", texte="#1f2a36", doux="#7d7a73", grille="#e6dfd3",
        vert="#2a9d8f", rouge="#d1495b", neutre="#a39e93",
        couleurs=["#2a9d8f", "#264653", "#b5838d", "#e09f3e", "#c8553d"],
        barres=["#264653", "#e09f3e"],
        panneau="plein", tuile="contour", entete="editorial",
    ),
}

# ------------------------------------------------------------------
# 4. Familles de ratios : (titre, pictogramme, explication, tuiles)
#    tuile = (colonne du tableau de ratios, libellé, format, sens)
#    sens : +1 = plus haut c'est mieux, -1 = plus bas c'est mieux, 0 = neutre
# ------------------------------------------------------------------
SECTIONS = [
    ("Rentabilité", "croissance", "Ce que l'entreprise gagne\navec ses moyens",
     [("roe", "ROE", pct, 1), ("roa", "ROA", pct, 1),
      ("roic", "ROIC", pct, 1), ("marge_nette", "Marge nette", pct, 1)]),
    ("Liquidité", "goutte", "Capacité à payer ses\ndettes à court terme",
     [("current_ratio", "Current ratio", mx, 1), ("quick_ratio", "Quick ratio", mx, 1),
      ("cash_ratio", "Cash ratio", mx, 1)]),
    ("Solvabilité", "bouclier", "Poids de la dette et\ncapacité à la rembourser",
     [("dette_fp", "Dette / fonds propres", mx, -1), ("dn_ebitda", "Dette nette / EBITDA", mx, -1),
      ("couv_interets", "Couverture intérêts", mx, 1), ("autonomie", "Autonomie financière", pct, 1)]),
    ("Efficacité", "engrenage", "Vitesse du cycle\nd'exploitation",
     [("rotation_actifs", "Rotation des actifs", mx, 1), ("dso", "DSO clients", jr, -1),
      ("dio", "DIO stocks", jr, -1), ("dpo", "DPO fournisseurs", jr, 0)]),
    ("Valorisation", "etiquette", "Prix payé par le marché\npour l'entreprise",
     [("per", "PER", mx, 0), ("ev_ebitda", "EV / EBITDA", mx, 0), ("p_b", "P / B", mx, 0),
      ("rdt_div", "Rendement div.", pct, 0), ("fcf_yield", "FCF yield", pct, 1)]),
]

KPIS_ENTETE = [("Chiffre d'affaires", "ca"), ("Résultat net", "resultat_net"),

               ("Free cash-flow", "fcf"), ("Dividendes versés", "dividendes")]

# ------------------------------------------------------------------
# 4 bis. Gabarit de page (hauteurs en pouces)
# ------------------------------------------------------------------
FIG_L, FIG_H = 8.27, 11.69                 # A4
MARGE_HAUT, MARGE_BAS = 0.975, 0.015       # fractions de la hauteur de page
H_ENTETE = 1.30
H_SECTION, H_SECTION_MIN = 0.82, 0.70
H_GRAPHES, H_GRAPHES_MIN, H_GRAPHES_MAX = 2.0, 1.6, 4.2
ECART = 0.18                               # intervalle entre deux blocs
ESPACE_TUILES = 0.016                      # entre deux tuiles (fraction de la largeur)
CAR_POINTS, CAR_PIED = 125, 165            # caractères par ligne (points clés, pied)
MAX_LIGNES_POINTS, MAX_LIGNES_PIED = 7, 9

# ------------------------------------------------------------------
# 5. Outils de dessin
# ------------------------------------------------------------------
def eclaircir(c, f=0.88):
    return tuple(x + (1 - x) * f for x in to_rgb(c))


def assombrir(c, f=0.35):
    return tuple(x * (1 - f) for x in to_rgb(c))


def _securise(nom, fonction, *args, **kwargs):
    """Dessine un bloc ; en cas d'erreur, le bloc est omis et le reste du rapport est produit."""
    try:
        return fonction(*args, **kwargs)
    except Exception as e:                                   # noqa: BLE001
        print(f"⚠️  Bloc « {nom} » non dessiné : {e}", file=sys.stderr)

        return None


def _largeur(ax, texte, taille, **kw):
    """Largeur réelle d'un texte, en unités de l'axe (police et graisse comprises)."""
    t = ax.text(0, 0, texte, fontsize=taille, **kw)
    bb = t.get_window_extent(renderer=ax.figure.canvas.get_renderer())
    t.remove()
    (x0, _), (x1, _) = ax.transData.inverted().transform([(bb.x0, bb.y0), (bb.x1, bb.y1)])
    return abs(x1 - x0)


def texte_ajuste(ax, x, y, texte, largeur, taille, taille_min=6.0, **kw):
    """Écrit « texte » sans dépasser « largeur » (unités de l'axe) : la taille est réduite
    jusqu'à « taille_min », puis le texte est abrégé avec « … » si nécessaire."""
    texte = str(texte)
    if not texte or largeur <= 0:
        return None
    t = taille
    while t > taille_min and _largeur(ax, texte, t, **kw) > largeur:
        t = max(taille_min, t - 0.5)
    if _largeur(ax, texte, t, **kw) > largeur:
        while len(texte) > 1 and _largeur(ax, texte + "…", t, **kw) > largeur:
            texte = texte[:-1]
        texte = texte.rstrip() + "…"
    return ax.text(x, y, texte, fontsize=t, **kw)


def boite(ax, x, y, w, h, fc, r=0.10, alpha=1.0, z=1):
    """Rectangle arrondi au rayon constant r (pouces), quelle que soit l'échelle de l'axe."""
    fig = ax.figure
    bb = ax.get_position()

    x0, x1 = ax.get_xlim(); y0, y1 = ax.get_ylim()
    ux = abs(x1 - x0) / (bb.width * fig.get_figwidth())
    uy = abs(y1 - y0) / (bb.height * fig.get_figheight())
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r * ux}",
                 mutation_aspect=uy / ux, fc=fc, ec="none", alpha=alpha, zorder=z))


def carte_fig(fig, x, y, w, h, fc, r=0.15):
    """Carte arrondie en coordonnées figure, placée derrière les graphiques."""
    fw, fh = fig.get_size_inches()
    fig.patches.append(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r / fw}",
                       mutation_aspect=fw / fh, transform=fig.transFigure,
                       fc=fc, ec="none", zorder=-1))


def icone(ax, forme, couleur, disque="white", alpha=0.28, motif="white"):
    """Pictogramme vectoriel dans un disque."""
    ax.set_xlim(-1, 1); ax.set_ylim(-1, 1); ax.set_aspect("equal"); ax.axis("off")
    ax.add_patch(Circle((0, 0), 0.98, fc=disque, alpha=alpha, ec="none"))
    B = motif
    if forme == "croissance":
        for x, h in [(-0.5, 0.35), (-0.15, 0.6), (0.2, 0.85)]:
            ax.add_patch(Rectangle((x, -0.55), 0.24, h, fc=B, ec="none"))
        ax.annotate("", xy=(0.62, 0.55), xytext=(-0.62, 0.0),
                    arrowprops=dict(arrowstyle="-|>", color=B, lw=1.5, mutation_scale=7))
    elif forme == "goutte":
        ax.add_patch(Circle((0, -0.2), 0.42, fc=B, ec="none"))
        ax.add_patch(Polygon([(-0.37, 0.0), (0.37, 0.0), (0, 0.65)], fc=B, ec="none"))
    elif forme == "bouclier":
        ax.add_patch(Polygon([(-0.5, 0.45), (0, 0.65), (0.5, 0.45), (0.45, -0.1),
                              (0, -0.65), (-0.45, -0.1)], fc=B, ec="none"))
        ax.plot([-0.22, -0.05, 0.25], [0.02, -0.18, 0.25], color=couleur,

                lw=1.8, solid_capstyle="round", solid_joinstyle="round")
    elif forme == "engrenage":
        pts = []
        for k in range(8):
            a = 2 * np.pi * k / 8
            for da, rr in [(-0.30, 0.40), (-0.17, 0.60), (0.17, 0.60), (0.30, 0.40)]:
                pts.append((rr * np.cos(a + da), rr * np.sin(a + da)))
        ax.add_patch(Polygon(pts, fc=B, ec="none"))
        ax.add_patch(Circle((0, 0), 0.17, fc=couleur, ec="none"))
    elif forme == "etiquette":
        tr = Affine2D().rotate_deg(35) + ax.transData
        ax.add_patch(Polygon([(-0.55, 0.28), (0.2, 0.28), (0.58, 0), (0.2, -0.28),
                              (-0.55, -0.28)], fc=B, ec="none", transform=tr))
        ax.add_patch(Circle((0.22, 0), 0.09, fc=couleur, ec="none", transform=tr))


def sparkline(ax, serie, couleur):
    """Mini-courbe de tendance ; rien n'est tracé s'il y a moins de deux valeurs."""
    ax.axis("off")
    s = serie.dropna()
    if len(s) < 2:
        return
    x, y = s.index.values.astype(float), s.values.astype(float)
    marge = (y.max() - y.min()) * 0.2 or abs(y.mean()) * 0.05 or 1.0
    bas = y.min() - marge
    ax.fill_between(x, y, bas, color=couleur, alpha=0.18, lw=0)
    ax.plot(x, y, color=couleur, lw=1.3, solid_capstyle="round")
    ax.plot(x[-1], y[-1], "o", ms=3, color=couleur, clip_on=False)
    ax.set_ylim(bas, y.max() + marge)
    ax.set_xlim(x[0] - 0.1, x[-1] + 0.1)

# ------------------------------------------------------------------

# 6. Blocs de la page
# ------------------------------------------------------------------
def _disponible(serie) -> bool:
    """Une valeur existe-t-elle pour le dernier exercice ?"""
    return serie is not None and len(serie) > 0 and pd.notna(serie.iloc[-1])


def _evolution(s):
    """Variation relative entre les deux derniers exercices, ou None."""
    if len(s) < 2 or pd.isna(s.iloc[-1]) or pd.isna(s.iloc[-2]) or s.iloc[-2] == 0:
        return None
    return (s.iloc[-1] - s.iloc[-2]) / abs(s.iloc[-2])


def _delta(col, fmt, sens, v, vp, prec, T, secteur):
    """Texte et couleur de la pastille d'évolution ("" si rien à comparer)."""
    if sens == 0 and col in secteur:
        return f"secteur {fmt(secteur[col])}", T["neutre"]
    if pd.isna(v) or pd.isna(vp):
        return "", T["neutre"]
    dv = v - vp
    if fmt is pct:
        q, txt = round(dv * 100, 1), fr(f"{dv*100:+.1f} pt")
    elif fmt is jr:
        q, txt = round(dv), f"{dv:+.0f} j"
    else:
        q, txt = round(dv, 2), fr(f"{dv:+.2f}")
    if q == 0:
        return f"● stable vs {prec}", T["neutre"]
    coul = T["neutre"] if sens == 0 else (T["vert"] if sens * q > 0 else T["rouge"])
    return f"{'▲' if q > 0 else '▼'} {txt} vs {prec}", coul



def _entete_bandeau(fig, cellule, d, T, ctx):
    """En-tête pleine largeur (dégradé ou aplat) : modèles Aurore et Nuit."""
    pos = cellule.get_position(fig)
    y_bas = pos.y0 - 0.004
    ax = fig.add_axes([0, y_bas, 1, 1 - y_bas])
    couleurs = list(T["bandeau"]) * (2 if len(T["bandeau"]) == 1 else 1)
    ax.imshow(np.linspace(0, 1, 512)[None, :],
              cmap=LinearSegmentedColormap.from_list("bandeau", couleurs),
              extent=(0, 1, 0, 1), aspect="auto", zorder=0)
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    ratio = fig.get_figwidth() / ((1 - y_bas) * fig.get_figheight())
    for cx, cy, rr, col, a in T.get("bulles", []):
        ax.add_patch(Ellipse((cx, cy), 2 * rr, 2 * rr * ratio, fc=col, alpha=a,
                             ec="none", zorder=1))

    tc, an, nom = T["bandeau_texte"], d.index[-1], ctx["societe"]
    fin = 0.72 if ctx["cours"] else 0.95
    texte_ajuste(ax, 0.05, 0.80, nom, fin - 0.05, 20, 11, color=tc, va="center", zorder=3)
    periode = ctx.get("periode") or f"exercice {an}"
    texte_ajuste(ax, 0.05, 0.64, f"Rapport investisseur  ·  {periode}  ·  montants en {ctx['unite']}",
                 fin - 0.05, 8.5, 6.5, color=tc, alpha=0.8, va="center", zorder=3)

    if ctx["cours"]:                                 # pastille du cours, seulement s'il est connu
        boite(ax, 0.75, 0.58, 0.20, 0.32, fc=T["pastille_cours"], r=0.12, z=2)
        texte_ajuste(ax, 0.85, 0.78, f"{nb(ctx['cours'], 2)} {ctx['devise']}", 0.18, 15, 9,
                     color=T["texte"], ha="center", va="center", zorder=3)
        ax.text(0.85, 0.65, "Cours de bourse", fontsize=6.8, color=T["doux"],
                ha="center", va="center", zorder=3)

    kpis = [(ctx.get("libelle_ca", lib) if col == "ca" else lib, col)
            for lib, col in KPIS_ENTETE if col in d and _disponible(d[col])]

    if not kpis:
        return
    gap = 0.025
    w = (0.90 - gap * (len(kpis) - 1)) / len(kpis)
    for k, (lib, col) in enumerate(kpis):
        x, s = 0.05 + k * (w + gap), d[col]
        boite(ax, x, 0.10, w, 0.36, fc=T["chip_fc"], alpha=T["chip_alpha"], r=0.10, z=2)
        g = _evolution(s)
        largeur_g = 0.0
        if g is not None:
            txt_g = f"{'▲' if g >= 0 else '▼'} {fr(f'{g*100:+.1f} %')}"
            ax.text(x + w - 0.015, 0.37, txt_g, fontsize=7,
                    color=T["vert"] if g >= 0 else T["rouge"], ha="right", va="center", zorder=3)
            largeur_g = _largeur(ax, txt_g, 7) + 0.012
        texte_ajuste(ax, x + 0.015, 0.37, lib, w - 0.03 - largeur_g, 7.2, 5.5,
                     color=tc, alpha=0.75, va="center", zorder=3)
        texte_ajuste(ax, x + 0.015, 0.21, f"{nb(s.iloc[-1])} {ctx['unite']}", w - 0.03, 13, 8,
                     color=tc, va="center", zorder=3)


def _entete_editorial(fig, cellule, d, r, T, ctx):
    """En-tête magazine : titre, trait d'accent, jauges circulaires, cours."""
    ax = fig.add_subplot(cellule)
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    an, acc, nom = d.index[-1], T["couleurs"][-1], ctx["societe"]
    jauges = [(col, lib) for col, lib in [("roe", "ROE"), ("marge_ebitda", "Marge EBITDA"),
                                          ("autonomie", "Autonomie fin.")]
              if col in r and _disponible(r[col])]
    fin = 0.40 if jauges else (0.78 if ctx["cours"] else 0.98)
    periode = (ctx.get("periode") or f"exercice {an}").upper()
    texte_ajuste(ax, 0, 0.90, f"RAPPORT INVESTISSEUR  ·  {periode}", fin, 7.5, 6,
                 color=acc, va="center")

    texte_ajuste(ax, 0, 0.62, nom, fin, 22, 11, color=T["texte"], va="center")
    ax.add_patch(Rectangle((0, 0.36), 0.06, 0.035, fc=acc, ec="none"))
    texte_ajuste(ax, 0, 0.20, f"Montants en {ctx['unite']} · fin d'exercice", fin, 7.5, 6,
                 color=T["doux"], va="center")

    for j, (col, lib) in enumerate(jauges):
        x, c = 0.42 + j * 0.125, T["couleurs"][j % len(T["couleurs"])]
        v = float(r[col].iloc[-1])
        part = min(max(v, 0.0), 1.0)
        axj = ax.inset_axes([x, 0.28, 0.11, 0.68])
        axj.pie([part, 1 - part], colors=[c, eclaircir(c, 0.82)], startangle=90,
                counterclock=False, wedgeprops=dict(width=0.24, edgecolor="none"))
        axj.text(0, 0, pct(v), ha="center", va="center", fontsize=9, color=T["texte"])
        texte_ajuste(ax, x + 0.055, 0.12, lib, 0.115, 7, 5.5, ha="center", va="center",
                     color=T["doux"])

    if ctx["cours"]:
        texte_ajuste(ax, 1, 0.66, f"{nb(ctx['cours'], 2)} {ctx['devise']}", 0.19, 20, 10,
                     color=T["texte"], ha="right", va="center")
        ax.text(1, 0.42, "Cours de bourse", fontsize=7.5, color=T["doux"], ha="right", va="center")
    ax.plot([0, 1], [0, 0], color=T["grille"], lw=1, clip_on=False)


def _section(ax, k, titre, forme, desc, items, r, T, ctx):
    """Une famille de ratios : panneau-titre + tuiles (uniquement les ratios disponibles)."""
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    c = T["couleurs"][k % len(T["couleurs"])]
    an = r.index[-1]
    prec = r.index[-2] if len(r.index) > 1 else None

    style = T.get("panneau", "plein")
    if style == "plein":

        fc_p, c_titre, c_desc, disque, a_d, motif = c, "white", "white", "white", 0.28, "white"
    elif style == "clair":
        fc_p, c_titre, c_desc, disque, a_d, motif = (eclaircir(c, 0.80), assombrir(c),
                                                     T["texte"], c, 1.0, "white")
    else:
        fc_p, c_titre, c_desc, disque, a_d, motif = T["carte"], c, T["doux"], c, 1.0, T["carte"]
    LP = 0.205
    boite(ax, 0, 0, LP, 1, fc=fc_p, r=0.12)
    icone(ax.inset_axes([0.008, 0.56, 0.05, 0.38]), forme, c, disque, a_d, motif)
    texte_ajuste(ax, 0.064, 0.75, titre, LP - 0.074, 10, 7.5, color=c_titre, va="center")
    texte_ajuste(ax, 0.012, 0.44, desc, LP - 0.024, 6.8, 5.5, color=c_desc, va="top",
                 linespacing=1.35)

    n = len(items)
    x0 = LP + ESPACE_TUILES
    tw = (1 - x0 - ESPACE_TUILES * (n - 1)) / n
    tuile = T.get("tuile", "pastel")
    for i, (col, lib, fmt, sens) in enumerate(items):
        x = x0 + i * (tw + ESPACE_TUILES)
        serie = r[col]
        v = serie.get(an, np.nan)
        vp = serie.get(prec, np.nan) if prec is not None else np.nan
        dx = 0.012
        if tuile == "pastel":
            boite(ax, x, 0, tw, 1, fc=eclaircir(c, 0.90), r=0.12); pill = "white"
        elif tuile == "sombre":
            boite(ax, x, 0, tw, 1, fc=T["carte"], r=0.12); pill = T["fond"]
            ax.plot(x + 0.013, 0.80, "o", ms=3.5, color=c)
            dx = 0.022
        else:
            boite(ax, x, 0, tw, 1, fc=T["carte"], r=0.12); pill = eclaircir(c, 0.88)
            ax.add_patch(Rectangle((x + 0.012, 0.90), 0.035, 0.035, fc=c, ec="none"))

        texte_ajuste(ax, x + dx, 0.78, lib, tw - dx - 0.012, 7, 5.5, color=T["doux"], va="center")
        # la valeur s'arrête avant la mini-courbe (qui commence à 64 % de la tuile)
        texte_ajuste(ax, x + 0.012, 0.50, fmt(v), tw * 0.62 - 0.02, 12.5, 7,
                     color=T["texte"], va="center")
        _securise("mini-courbe", sparkline,
                  ax.inset_axes([x + tw * 0.64, 0.34, tw * 0.30, 0.32]), serie, c)
        txt, coul = _delta(col, fmt, sens, v, vp, prec, T, ctx["secteur"])
        if txt:
            texte_ajuste(ax, x + 0.012, 0.17, txt, tw - 0.034, 6.5, 5, color=coul, va="center",
                         bbox=dict(boxstyle="round,pad=0.35,rounding_size=0.7", fc=pill, ec="none"))


def _styliser(ax, T):
    ax.set_facecolor("none")
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(T["grille"])
    ax.grid(axis="y", color=T["grille"], lw=0.7)
    ax.set_axisbelow(True)
    ax.tick_params(colors=T["doux"], labelsize=7.5, length=0)


def _graphique_ca(ax, d, T, unite, libelle_ca):
    """Barres chiffre d'affaires (ou PNB) et résultat net, années disponibles uniquement."""
    donnees = d[["ca", "resultat_net"]].dropna(how="all")
    x = np.arange(len(donnees))
    series = [(donnees[c], lib, coul) for c, lib, coul in
              (("ca", libelle_ca, T["barres"][0]), ("resultat_net", "Résultat net", T["barres"][1]))
              if donnees[c].notna().any()]
    decalages = [-0.2, 0.2] if len(series) == 2 else [0]
    largeur = 0.38 if len(series) == 2 else 0.5
    taille = 6 if len(x) <= 5 else 5

    for (s, lib, coul), dx in zip(series, decalages):
        b = ax.bar(x + dx, s.fillna(0), largeur, color=coul, label=lib)
        ax.bar_label(b, labels=[nb(v) if pd.notna(v) else "" for v in s],
                     fontsize=taille, color=T["doux"], padding=2)
    vals = pd.concat([s for s, _, _ in series]).dropna()
    haut, bas = max(vals.max(), 0), min(vals.min(), 0)
    ax.set_ylim(bas * 1.3, (haut or 1) * 1.38)
    ax.set_xlim(-0.6, len(x) - 0.4)
    ax.yaxis.set_major_formatter(lambda v, _: nb(v))
    ax.set_xticks(x, [str(a) for a in donnees.index])
    ax.legend(fontsize=7, frameon=False, loc="upper left", ncol=2, labelcolor=T["texte"])
    _styliser(ax, T)
    return (f"{libelle_ca} et résultat net ({unite})" if len(series) == 2
            else f"{series[0][1]} ({unite})")


def _graphique_marges(ax, r, T):
    """Courbes des marges disponibles, étiquettes en bout de courbe sans chevauchement."""
    cols, vus, annees, etiquettes = T["couleurs"], [], set(), []
    for col, lib, c in [("marge_brute", "Brute", cols[2 % len(cols)]),
                        ("marge_ebitda", "EBITDA", cols[0]),
                        ("marge_nette", "Nette", cols[-1])]:
        if col not in r:
            continue
        y = (r[col] * 100).dropna()
        if y.empty:
            continue
        ax.fill_between(y.index, y, 0, color=c, alpha=0.08, lw=0)
        ax.plot(y.index, y, color=c, lw=2, marker="o", ms=4, mfc=T["carte"], mew=1.5)
        etiquettes.append([y.index[-1] + 0.2, float(y.iloc[-1]), f"{lib}\n{pct(y.iloc[-1] / 100)}", c])
        vus += list(y)
        annees |= set(y.index)

    annees = sorted(annees)
    ax.set_xticks(annees)
    ax.set_xlim(annees[0] - 0.3, annees[-1] + 1.3)
    ax.set_ylim(min(min(vus) * 1.15, 0), max(max(vus) * 1.25, 1))
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f} %")
    # écart minimal entre deux étiquettes : deux lignes de texte
    y0, y1 = ax.get_ylim()
    h_in = ax.get_position().height * ax.figure.get_figheight()
    ecart = (y1 - y0) * (7 * 2.6 / 72) / h_in
    etiquettes.sort(key=lambda e: e[1])
    for i in range(1, len(etiquettes)):
        etiquettes[i][1] = max(etiquettes[i][1], etiquettes[i - 1][1] + ecart)
    for x, yv, txt, c in etiquettes:
        ax.text(x, yv, txt, fontsize=7, color=c, va="center", linespacing=1.2, clip_on=False)
    _styliser(ax, T)
    return "Évolution des marges (%)"


def _dessiner_graphique(fig, cellule, genre, data, ratios, T, unite, libelle_ca):
    """Carte aux dimensions exactes de sa cellule, graphique et titre à l'intérieur."""
    p = cellule.get_position(fig)
    carte_fig(fig, p.x0, p.y0, p.width, p.height, fc=T["carte"])
    g, dr = 0.62 / FIG_L, 0.25 / FIG_L               # marges intérieures (axe des valeurs, droite)
    h, b = 0.50 / FIG_H, 0.32 / FIG_H                # marges intérieures (titre, années)
    ax = fig.add_axes([p.x0 + g, p.y0 + b, p.width - g - dr, p.height - b - h])
    titre = (_graphique_ca(ax, data, T, unite, libelle_ca) if genre == "ca"
             else _graphique_marges(ax, ratios, T))
    fig.text(p.x0 + 0.16 / FIG_L, p.y1 - 0.25 / FIG_H, titre, fontsize=9.5,
             color=T["texte"], va="center")


def _lignes_points(puces):

    lignes = []
    for p in puces:
        lignes += textwrap.wrap(p, CAR_POINTS, initial_indent="•  ", subsequent_indent="    ")
    return lignes[:MAX_LIGNES_POINTS]


def _points_cles(ax, puces, T):
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    boite(ax, 0, 0, 1, 1, fc=T["carte"], r=0.12)
    h_in = ax.get_position().height * ax.figure.get_figheight()
    depuis_haut = lambda pouces: 1 - pouces / h_in
    ax.text(0.02, depuis_haut(0.20), "Points clés", fontsize=10, color=T["couleurs"][0], va="center")
    ax.text(0.135, depuis_haut(0.20), "rédigés par l'IA, à vérifier", fontsize=7,
            color=T["doux"], va="center")
    for k, ligne in enumerate(_lignes_points(puces)):
        texte_ajuste(ax, 0.02, depuis_haut(0.44 + k * 0.17), ligne, 0.96, 7.5, 6.5,
                     color=T["texte"], va="center")


def _lignes_pied(texte):
    return textwrap.wrap(texte, CAR_PIED)[:MAX_LIGNES_PIED] or [""]


def _pied(ax, texte, T):
    """Pied de page aligné en bas : légende des couleurs, sources juste au-dessus."""
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    h_in = ax.get_position().height * ax.figure.get_figheight()
    for xx, txt, c in [(0, "▲▼ vert : amélioration", T["vert"]),
                       (0.18, "▲▼ rouge : dégradation", T["rouge"]),
                       (0.36, "● gris : stable ou neutre", T["neutre"])]:
        ax.text(xx, 0.0, txt, fontsize=6.3, color=c, va="bottom")
    ax.text(0, 0.20 / h_in, "\n".join(_lignes_pied(texte)), fontsize=6.3,

            color=T["neutre"], va="bottom", linespacing=1.3)


def _repartir(blocs):
    """Ajuste les hauteurs (pouces) pour remplir exactement la page, sans débordement."""
    disponible = FIG_H * (MARGE_HAUT - MARGE_BAS) - ECART * (len(blocs) - 1)
    reste = disponible - sum(h for _, h in blocs)
    noms = [b[0] for b in blocs]
    if reste > 0:
        if "graphes" in noms:                       # les graphiques profitent de la place libre
            i = noms.index("graphes")
            ajout = min(reste, H_GRAPHES_MAX - blocs[i][1])
            blocs[i][1] += ajout
            reste -= ajout
        blocs[-1][1] += reste                       # le reste au-dessus du pied (aligné en bas)
    elif reste < 0:                                 # manque de place : on resserre
        manque = -reste
        for nom, mini in (("graphes", H_GRAPHES_MIN), ("section", H_SECTION_MIN)):
            idx = [i for i, n in enumerate(noms) if n == nom]
            marge = sum(blocs[i][1] - mini for i in idx)
            if manque <= 0 or marge <= 0:
                continue
            part = min(1.0, manque / marge)
            for i in idx:
                blocs[i][1] -= (blocs[i][1] - mini) * part
            manque -= marge * part

# ------------------------------------------------------------------
# 7. Fonctions publiques
# ------------------------------------------------------------------
def lister_modeles() -> list:
    return list(THEMES)



def choisir_modeles(demande: str = "", interactif=None) -> list:
    """Modèle(s) demandé(s) (« nuit », « aurore,nuit », « tous ») ; sinon menu
    interactif dans un terminal ; sinon le premier modèle."""
    noms = lister_modeles()
    demande = (demande or "").strip().lower()
    if demande in ("tous", "all", "*"):
        return noms
    if demande:
        choix = [n.strip() for n in demande.split(",") if n.strip()]
        inconnus = [n for n in choix if n not in THEMES]
        if inconnus:
            print(f"⚠️  Modèle(s) inconnu(s) : {', '.join(inconnus)}. "
                  f"Disponibles : {', '.join(noms)}")
        choix = [n for n in choix if n in THEMES]
        if choix:
            return choix
    if interactif is None:
        interactif = sys.stdin.isatty()
    if interactif:
        print("\nModèles de rapport disponibles :")
        for i, n in enumerate(noms, 1):
            print(f"  {i}. {n:10s} {THEMES[n].get('description', '')}")
        print(f"  {len(noms) + 1}. tous")
        try:
            rep = input(f"Choix du modèle [1-{len(noms) + 1}, Entrée = 1] : ").strip().lower()
        except EOFError:
            rep = ""
        if rep.isdigit() and 1 <= int(rep) <= len(noms) + 1:
            return noms if int(rep) == len(noms) + 1 else [noms[int(rep) - 1]]
        if rep in ("tous", "all"):

            return noms
        if rep in THEMES:
            return [rep]
    return [noms[0]]


def generer_rapport(nom, data, ratios, *, societe, unite="M€", devise="€", cours=None,
                    pied="", puces=None, secteur=None, periode=None,
                    libelle_ca="Chiffre d'affaires",
                    fichier_png="rapport_investisseur.png",
                    fichier_pdf="rapport_investisseur.pdf", couleurs_marque=None):
    """Dessine le rapport one-pager dans le modèle « nom ».

    data       : DataFrame indexé par année (ca, resultat_net, fcf, dividendes…).
    ratios     : DataFrame indexé par année, colonnes utilisées dans SECTIONS et marges.
    periode    : libellé d'une période intermédiaire (« 3e trimestre 2026 ») ; sinon « exercice N ».
    libelle_ca : « Chiffre d'affaires », ou « Produit net bancaire » pour une banque.
    """
    if nom not in THEMES:
        raise ValueError(f"modèle inconnu « {nom} » (disponibles : {', '.join(THEMES)})")
    T = THEMES[nom]
    if nom == "entreprise" and couleurs_marque and theme_entreprise:
        T = _securise("couleurs entreprise", theme_entreprise, couleurs_marque) or T
    ctx = dict(societe=societe, unite=unite, devise=devise, cours=cours,
               secteur=secteur or {}, periode=periode, libelle_ca=libelle_ca)
    puces = [p for p in (puces or []) if p]
    pied = pied or ""

    # Contenu disponible : familles (tuiles disponibles seulement) et graphiques avec données
    sections = []
    for k, (titre, forme, desc, items) in enumerate(SECTIONS):
        dispo = [it for it in items if it[0] in ratios and _disponible(ratios[it[0]])]
        if dispo:
            sections.append((k, titre, forme, desc, dispo))

    graphes = []
    if any(c in data and data[c].notna().any() for c in ("ca", "resultat_net")):
        graphes.append("ca")
    if any(c in ratios and ratios[c].notna().any()
           for c in ("marge_brute", "marge_ebitda", "marge_nette")):
        graphes.append("marges")

    # Gabarit : hauteurs en pouces, séparées par un intervalle régulier
    blocs = [["entete", H_ENTETE]] + [["section", H_SECTION] for _ in sections]
    if graphes:
        blocs.append(["graphes", H_GRAPHES])
    if puces:
        blocs.append(["points", 0.45 + len(_lignes_points(puces)) * 0.17])
    blocs.append(["pied", 0.25 + len(_lignes_pied(pied)) * 0.115])
    _repartir(blocs)
    rapports = []
    for i, (_, h) in enumerate(blocs):
        if i:
            rapports.append(ECART)
        rapports.append(max(h, 0.05))

    fig = plt.figure(figsize=(FIG_L, FIG_H), facecolor=T["fond"])
    gs = GridSpec(len(rapports), 2, figure=fig, height_ratios=rapports, hspace=0, wspace=0.07,
                  left=0.05, right=0.95, top=MARGE_HAUT, bottom=MARGE_BAS)

    numero_section = 0
    for i, (bloc, _) in enumerate(blocs):
        ligne = 2 * i
        if bloc == "entete":
            if T.get("entete") == "editorial":
                _securise("en-tête", _entete_editorial, fig, gs[ligne, :], data, ratios, T, ctx)
            else:

                _securise("en-tête", _entete_bandeau, fig, gs[ligne, :], data, T, ctx)
        elif bloc == "section":
            k, titre, forme, desc, items = sections[numero_section]
            numero_section += 1
            _securise(f"famille {titre}", _section, fig.add_subplot(gs[ligne, :]),
                      k, titre, forme, desc, items, ratios, T, ctx)
        elif bloc == "graphes":
            cellules = [gs[ligne, 0], gs[ligne, 1]] if len(graphes) == 2 else [gs[ligne, :]]
            for genre, cellule in zip(graphes, cellules):
                _securise(f"graphique {genre}", _dessiner_graphique, fig, cellule, genre,
                          data, ratios, T, unite, libelle_ca)
        elif bloc == "points":
            _securise("points clés", _points_cles, fig.add_subplot(gs[ligne, :]), puces, T)
        elif bloc == "pied":
            _securise("pied de page", _pied, fig.add_subplot(gs[ligne, :]), pied, T)

    fig.savefig(fichier_pdf, facecolor=T["fond"])
    fig.savefig(fichier_png, dpi=200, facecolor=T["fond"])
    plt.close(fig)
    return fichier_png, fichier_pdf

# ------------------------------------------------------------------
# 8. Démonstration (uniquement quand R_model.py est lancé seul)
# ------------------------------------------------------------------
def _demo():
    data = pd.DataFrame({
        "ca":                  [820, 905, 1010, 1095, 1180],
        "cout_ventes":         [482, 527, 581, 623, 666],
        "ebitda":              [140, 158, 182, 199, 218],
        "ebit":                [105, 120, 140, 154, 170],
        "charges_interets":    [15, 16, 17, 17.7, 17.3],
        "resultat_net":        [62, 71, 84, 92, 103],

        "total_actif":         [1180, 1260, 1350, 1438, 1515],
        "capitaux_propres":    [520, 575, 630, 692, 725],
        "actif_courant":       [300, 318, 335, 352, 378],
        "stocks":              [92, 96, 101, 106, 117],
        "tresorerie":          [80, 85, 92, 99, 93],
        "creances_clients":    [128, 137, 142, 147, 168],
        "passif_courant":      [190, 196, 205, 214, 221],
        "dettes_fournisseurs": [80, 86, 92, 99, 106],
        "dette_financiere":    [430, 440, 445, 450, 420],
        "fcf":                 [55, 60, 70, 78, 86],
        "dividendes":          [30, 34, 39, 43, 47],
        "nb_actions":          [35, 35, 35, 35, 35],      # millions
        "cours":               [30.5, 33.0, 39.8, 44.0, 48.2],
    }, index=[2021, 2022, 2023, 2024, 2025])

    d, taux_is = data, 0.25
    r = pd.DataFrame(index=d.index)
    dette_nette = d.dette_financiere - d.tresorerie
    capi = d.cours * d.nb_actions
    r["roe"] = d.resultat_net / d.capitaux_propres
    r["roa"] = d.resultat_net / d.total_actif
    r["roic"] = d.ebit * (1 - taux_is) / (d.capitaux_propres + dette_nette)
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
    r["ev_ebitda"] = (capi + dette_nette) / d.ebitda
    r["p_b"] = capi / d.capitaux_propres
    r["rdt_div"] = d.dividendes / capi
    r["fcf_yield"] = d.fcf / capi

    puces = ["Rentabilité en progression régulière, portée par une marge nette en hausse continue sur cinq ans.",
             "Délai de paiement clients en allongement : à surveiller pour le besoin en fonds de roulement.",
             "Dividende en croissance et couvert par le free cash-flow, politique de distribution soutenable."]
    modeles = choisir_modeles(",".join(sys.argv[1:]) or "tous", interactif=False)
    for nom in modeles:
        png, pdf = generer_rapport(
            nom, data, r, societe="Société Exemple SA", unite="M€", devise="€",
            cours=float(data.cours.iloc[-1]), puces=puces,
            pied="Sources : comptes annuels publiés · ratios calculés sur valeurs de fin "
                 "d'exercice · document non contractuel.",
            secteur={"per": 18.1, "ev_ebitda": 10.3, "p_b": 2.6},
            fichier_png=f"rapport_{nom}.png", fichier_pdf=f"rapport_{nom}.pdf")
        print(f"✓ {png} / {pdf}")
    print(f"Police utilisée : {POLICE}")


# ------------------------------------------------------------------
# 9. Style « Couleurs de l'entreprise » (thème calculé à partir des couleurs de la marque)
# ------------------------------------------------------------------
try:
    from couleurs_marque import theme_entreprise
    THEMES["entreprise"] = theme_entreprise(["#1f4e79", "#2e86ab"])   # couleurs par défaut
except ImportError:
    theme_entreprise = None


if __name__ == "__main__":
    _demo()
