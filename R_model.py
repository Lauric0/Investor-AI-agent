"""
Rapport investisseur one-pager : ratios financiers clés
Dépendances : pip install pandas numpy matplotlib
"""
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from matplotlib.patches import FancyBboxPatch

# ------------------------------------------------------------------
# 1. Données brutes (M€) : remplacez par celles de votre société
# ------------------------------------------------------------------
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

SOCIETE = "Société Exemple SA"
TAUX_IS = 0.25
SECTEUR = {"per": 18.1, "ev_ebitda": 10.3, "p_b": 2.6}   # moyennes sectorielles

# ------------------------------------------------------------------
# 2. Calcul des ratios
# ------------------------------------------------------------------
def calculer_ratios(d: pd.DataFrame) -> pd.DataFrame:
    r = pd.DataFrame(index=d.index)
    dette_nette = d.dette_financiere - d.tresorerie
    capi = d.cours * d.nb_actions
    ev = capi + dette_nette

    # Rentabilité
    r["roe"] = d.resultat_net / d.capitaux_propres
    r["roa"] = d.resultat_net / d.total_actif
    r["roic"] = d.ebit * (1 - TAUX_IS) / (d.capitaux_propres + dette_nette)
    r["marge_brute"] = (d.ca - d.cout_ventes) / d.ca
    r["marge_ebitda"] = d.ebitda / d.ca
    r["marge_nette"] = d.resultat_net / d.ca
    # Liquidité
    r["current_ratio"] = d.actif_courant / d.passif_courant
    r["quick_ratio"] = (d.actif_courant - d.stocks) / d.passif_courant
    r["cash_ratio"] = d.tresorerie / d.passif_courant
    # Solvabilité
    r["dette_fp"] = d.dette_financiere / d.capitaux_propres
    r["dn_ebitda"] = dette_nette / d.ebitda
    r["couv_interets"] = d.ebit / d.charges_interets
    r["autonomie"] = d.capitaux_propres / d.total_actif
    # Efficacité
    r["rotation_actifs"] = d.ca / d.total_actif
    r["dso"] = d.creances_clients / d.ca * 365
    r["dio"] = d.stocks / d.cout_ventes * 365
    r["dpo"] = d.dettes_fournisseurs / d.cout_ventes * 365
    # Valorisation
    r["per"] = capi / d.resultat_net
    r["ev_ebitda"] = ev / d.ebitda
    r["p_b"] = capi / d.capitaux_propres
    r["rdt_div"] = d.dividendes / capi
    r["fcf_yield"] = d.fcf / capi
    return r

ratios = calculer_ratios(data)

# ------------------------------------------------------------------
# 3. Définition des tuiles : (colonne, libellé, format, sens)
#    sens : +1 = plus haut c'est mieux, -1 = plus bas c'est mieux, 0 = neutre
# ------------------------------------------------------------------
fr  = lambda s: s.replace(".", ",")
pct = lambda v: fr(f"{v*100:.1f} %")
mx  = lambda v: fr(f"{v:.2f}x")
jr  = lambda v: f"{v:.0f} j"

SECTIONS = {
    "Rentabilité": [("roe", "ROE", pct, 1), ("roa", "ROA", pct, 1),
                    ("roic", "ROIC", pct, 1), ("marge_nette", "Marge nette", pct, 1)],
    "Liquidité":   [("current_ratio", "Current ratio", mx, 1),
                    ("quick_ratio", "Quick ratio", mx, 1),
                    ("cash_ratio", "Cash ratio", mx, 1)],
    "Solvabilité": [("dette_fp", "Dette / fonds propres", mx, -1),
                    ("dn_ebitda", "Dette nette / EBITDA", mx, -1),
                    ("couv_interets", "Couverture intérêts", mx, 1),
                    ("autonomie", "Autonomie financière", pct, 1)],
    "Efficacité":  [("rotation_actifs", "Rotation des actifs", mx, 1),
                    ("dso", "DSO clients", jr, -1), ("dio", "DIO stocks", jr, -1),
                    ("dpo", "DPO fournisseurs", jr, 0)],
    "Valorisation": [("per", "PER", mx, 0), ("ev_ebitda", "EV / EBITDA", mx, 0),
                     ("p_b", "P / B", mx, 0), ("rdt_div", "Rendement div.", pct, 0),
                     ("fcf_yield", "FCF yield", pct, 1)],
}

# Palette
BLEU, ORANGE, VERT = "#2a78d6", "#eb6834", "#1baf7a"
OK, KO, NEUTRE = "#0c8a0c", "#d03b3b", "#898781"
FOND, TEXTE, GRIS, GRILLE = "#f3f2ee", "#1a1a1a", "#5f5e5a", "#e1e0d9"

def fmt_delta(fmt, dv):
    if fmt is pct:
        return fr(f"{dv*100:+.1f} pt")
    if fmt is jr:
        return f"{dv:+.0f} j"
    return fr(f"{dv:+.2f}")

def dessiner_tuiles(ax, titre, items, r, n_max=5):
    ax.set_xlim(0, n_max); ax.set_ylim(0, 1); ax.axis("off")
    ax.text(0.02, 1.0, titre, fontsize=10, color=GRIS, va="bottom", weight="bold")
    an, prec = r.index[-1], r.index[-2]
    for i, (col, lib, fmt, sens) in enumerate(items):
        v = r.at[an, col]
        dv = v - r.at[prec, col]
        ax.add_patch(FancyBboxPatch((i + 0.04, 0.04), 0.92, 0.82,
                     boxstyle="round,pad=0,rounding_size=0.04",
                     fc=FOND, ec="none", mutation_aspect=0.2))
        ax.text(i + 0.12, 0.68, lib, fontsize=7.5, color=GRIS)
        ax.text(i + 0.12, 0.38, fmt(v), fontsize=14, color=TEXTE, weight="bold")
        if sens == 0 and col in SECTEUR:
            txt, coul = f"secteur {fmt(SECTEUR[col])}", NEUTRE
        else:
            s = sens * np.sign(round(dv, 6))
            coul = OK if s > 0 else KO if s < 0 else NEUTRE
            txt = f"{fmt_delta(fmt, dv)} vs {prec}"
        ax.text(i + 0.12, 0.14, txt, fontsize=7, color=coul)

def styliser(ax, titre):
    ax.set_title(titre, fontsize=9, color=GRIS, loc="left")
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRILLE)
    ax.grid(axis="y", color=GRILLE, lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors=GRIS, labelsize=8, length=0)

# ------------------------------------------------------------------
# 4. Mise en page A4
# ------------------------------------------------------------------
plt.rcParams["font.family"] = "DejaVu Sans"
fig = plt.figure(figsize=(8.27, 11.69))
gs = GridSpec(8, 2, figure=fig, height_ratios=[0.55, 1, 1, 1, 1, 1, 2.6, 0.25],
              hspace=0.55, wspace=0.25, left=0.06, right=0.96, top=0.96, bottom=0.03)

# En-tête
ax_h = fig.add_subplot(gs[0, :]); ax_h.axis("off")
an = data.index[-1]
ax_h.text(0, 0.65, SOCIETE, fontsize=17, weight="bold", color=TEXTE)
ax_h.text(0, 0.15, f"Rapport investisseur · exercice {an} · en M€", fontsize=9, color=GRIS)
ax_h.text(1, 0.65, fr(f"{data.cours.iloc[-1]:.2f} €"), fontsize=17, weight="bold",
          color=TEXTE, ha="right")
ax_h.text(1, 0.15, "Cours de clôture", fontsize=9, color=GRIS, ha="right")
ax_h.axhline(-0.1, color=GRILLE, lw=1)

# Tuiles de ratios
for k, (titre, items) in enumerate(SECTIONS.items(), start=1):
    dessiner_tuiles(fig.add_subplot(gs[k, :]), titre, items, ratios)

# Graphique 1 : CA et résultat net
x = np.arange(len(data))
ax1 = fig.add_subplot(gs[6, 0])
ax1.bar(x - 0.2, data.ca, 0.38, color=BLEU, label="Chiffre d'affaires")
ax1.bar(x + 0.2, data.resultat_net, 0.38, color=ORANGE, label="Résultat net")
ax1.set_xticks(x, data.index)
styliser(ax1, "Chiffre d'affaires et résultat net (M€)")
ax1.legend(fontsize=7, frameon=False, loc="upper left")

# Graphique 2 : évolution des marges
ax2 = fig.add_subplot(gs[6, 1])
for col, lib, c, ls in [("marge_brute", "Brute", BLEU, "-"),
                        ("marge_ebitda", "EBITDA", ORANGE, "--"),
                        ("marge_nette", "Nette", VERT, ":")]:
    ax2.plot(data.index, ratios[col] * 100, color=c, ls=ls, lw=2, marker="o", ms=4, label=lib)
ax2.set_xticks(data.index)
ax2.yaxis.set_major_formatter(lambda v, _: f"{v:.0f} %")
styliser(ax2, "Évolution des marges (%)")
ax2.legend(fontsize=7, frameon=False, loc="center right")

# Pied de page
ax_f = fig.add_subplot(gs[7, :]); ax_f.axis("off")
ax_f.text(0, 0.5, "Sources : comptes annuels publiés. Ratios calculés sur valeurs de fin "
          "d'exercice. Document non contractuel.", fontsize=7, color=NEUTRE)

fig.savefig("rapport_investisseur.pdf")
fig.savefig("rapport_investisseur.png", dpi=200)

# Export complémentaire : tableau de tous les ratios sur 5 ans
ratios.round(4).T.to_excel("ratios_5_ans.xlsx")   # nécessite openpyxl
print(ratios.T.round(3))