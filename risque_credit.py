"""
risque_credit.py : note de crédit d'une société, du point de vue d'une banque prêteuse.

1. ce_qu_il_faut_savoir(resume, source) : ce qu'une banque doit savoir sur l'emprunteur avant
   d'évaluer le risque (profil, chiffres clés, lecture, qualité de l'information, points à vérifier) ;
2. evaluer_risque_credit(resume) : niveau de risque, score sur 100, équivalent de notation indicatif,
   indicateurs, principaux risques, points forts ;
3. generer_note_credit(dossier, resume) : note de crédit A4 en PDF (partie 1 puis partie 2) ;
   ajouter_feuille_excel(chemin, evaluation, savoir) : feuille « Note de crédit » du classeur.

Document indicatif, fondé uniquement sur les comptes publiés : il ne remplace ni une notation
d'agence ni une analyse crédit complète.
"""
import datetime
import re
import unicodedata

APPRECIATIONS = ("Solide", "Correct", "Fragile", "Critique")
COULEURS_APPRECIATION = {"Solide": "#1a9a6c", "Correct": "#5b6b7a", "Fragile": "#c77700", "Critique": "#d64545"}
NIVEAUX = ((20, "Faible", "A ou mieux"), (40, "Modéré", "BBB"),
           (60, "Élevé", "BB"), (101, "Très élevé", "B ou moins"))
COULEURS_NIVEAU = {"Faible": "#1a9a6c", "Modéré": "#3d5a80", "Élevé": "#c77700", "Très élevé": "#d64545"}

# Noms possibles de chaque poste dans les séries de l'agent, puis motif de repli
CANDIDATS = {
    "ca": ["ca", "chiffre_affaires", "pnb", "produit_net_bancaire"],
    "resultat_net": ["resultat_net", "rnpg", "resultat_net_part_groupe"],
    "ebit": ["ebit", "resultat_operationnel", "resultat_exploitation"],
    "ebitda": ["ebitda", "ebe", "excedent_brut_exploitation"],
    "amortissements": ["amortissements", "dotations_amortissements", "depreciation_amortissement", "da"],
    "charges_financieres": ["charges_financieres", "charges_interets", "interets", "cout_endettement",
                            "frais_financiers", "interets_payes"],
    "dette": ["dette_financiere", "dettes_financieres", "dette_totale", "dette_financiere_totale",
              "endettement", "emprunts", "dette"],
    "tresorerie": ["tresorerie", "disponibilites", "cash", "liquidites", "tresorerie_equivalents"],
    "actif_courant": ["actif_courant", "actifs_courants", "actif_circulant"],
    "passif_courant": ["passif_courant", "passifs_courants", "dettes_court_terme", "passif_circulant"],
    "capitaux_propres": ["capitaux_propres", "fonds_propres", "capitaux_propres_totaux"],
    "total_actif": ["total_actif", "total_bilan", "actif_total"],
    "fcf": ["fcf", "flux_tresorerie_disponible", "free_cash_flow"],
    "flux_operationnels": ["cfo", "flux_operationnels", "flux_exploitation", "flux_activites_operationnelles"],
    "capex": ["capex", "investissements", "investissements_corporels"],
    "dividendes": ["dividendes", "dividendes_verses"],
    "charges_exploitation": ["charges_exploitation", "frais_generaux", "charges_generales"],
    "cout_du_risque": ["cout_du_risque", "cout_risque"],
}
MOTIFS = {
    "dette": r"dette.*financ|emprunt",
    "tresorerie": r"tresor|dispon",
    "charges_financieres": r"interet|charges?_financ|frais_financ",
    "actif_courant": r"actif.*(courant|circulant)",
    "passif_courant": r"passif.*(courant|circulant)",
    "amortissements": r"amortis",
}

A_VERIFIER = [
    "Échéancier de la dette et lignes de crédit confirmées non tirées",
    "Covenants financiers existants et marges de respect",
    "Sûretés, garanties et rang de la dette (senior ou subordonnée)",
    "Engagements hors bilan, contrats de location et litiges en cours",
    "Opinion des commissaires aux comptes et événements postérieurs à la clôture",
    "Concentration des clients et fournisseurs, expositions sectorielle, géographique et de change",
    "Notation externe existante et historique de paiement (incidents, retards)",
    "Connaissance client réglementaire : bénéficiaires effectifs, sanctions, lutte contre le blanchiment",
]
A_VERIFIER_BANQUE = [
    "Ratios prudentiels publiés (CET1, ratio de levier, LCR, NSFR) dans le rapport pilier 3",
    "Qualité des actifs : encours de prêts non performants et taux de couverture",
]

METHODE = ("Score sur 100 pondérant les indicateurs, chacun noté de 0 (solide) à 3 (critique) d'après les "
           "comptes publiés ; la capacité de remboursement et la couverture des intérêts pèsent le plus. "
           "Équivalent de notation purement indicatif : il ne remplace ni une notation d'agence ni une "
           "analyse crédit complète.")


def _nb(v, dec=1):
    return f"{v:,.{dec}f}".replace(",", " ").replace(".", ",")


def _fois(v):
    return f"{_nb(v)}x"


def _pct(v):
    return f"{_nb(100 * v)} %"


def _risque(valeur, seuils, plus_haut_meilleur):
    a, b, c = seuils
    if plus_haut_meilleur:
        return 0 if valeur >= a else 1 if valeur >= b else 2 if valeur >= c else 3
    return 0 if valeur <= a else 1 if valeur <= b else 2 if valeur <= c else 3


# ------------------------------------------------------------------
# Accès aux données du résumé
# ------------------------------------------------------------------
def _donnees(resume: dict):
    series = {k: v for k, v in (resume.get("series") or {}).items() if isinstance(v, dict)}
    annees = sorted({a for s in series.values() for a, v in s.items() if isinstance(v, (int, float))})
    if not annees:
        return None
    exercice = str(resume.get("exercice") or "")
    an = exercice if exercice in annees else annees[-1]
    precedentes = [a for a in annees if a < an]
    utilises = {}

    def serie(concept):
        for nom in CANDIDATS.get(concept, []):
            if series.get(nom):
                return nom, series[nom]
        motif = MOTIFS.get(concept)
        if motif:
            for nom, s in series.items():
                if s and re.search(motif, nom):
                    return nom, s
        return None, {}

    def val(concept, annee=an):
        nom, s = serie(concept)
        v = s.get(annee) if annee else None
        if isinstance(v, (int, float)):
            utilises[concept] = nom
            return float(v)
        return None

    return {"an": an, "annees": annees, "prec": precedentes[-1] if precedentes else None,
            "val": val, "utilises": utilises, "banque": bool(resume.get("banque"))}


def _derives(val):
    """EBITDA (ou EBIT à défaut), dette nette et flux de trésorerie disponible."""
    ebit, ebitda, amort = val("ebit"), val("ebitda"), val("amortissements")
    libelle = "EBITDA"
    if ebitda is None and ebit is not None:
        if amort is not None:
            ebitda = ebit + abs(amort)
        else:
            ebitda, libelle = ebit, "EBIT"
    dette, treso = val("dette"), val("tresorerie")
    fcf = val("fcf")
    if fcf is None:
        cfo, capex = val("flux_operationnels"), val("capex")
        if cfo is not None and capex is not None:
            fcf = cfo - abs(capex)
    return {"ebitda": ebitda, "libelle": libelle, "dette": dette, "tresorerie": treso,
            "dette_nette": None if dette is None else dette - (treso or 0), "fcf": fcf}


# ------------------------------------------------------------------
# 1. Ce qu'il faut savoir pour une banque
# ------------------------------------------------------------------
def ce_qu_il_faut_savoir(resume: dict, source: str = "") -> dict:
    unite = resume.get("unite") or ""
    devise = resume.get("devise") or ""
    societe = resume.get("societe") or "la société"
    periode = resume.get("periode") or (f"exercice {resume['exercice']}" if resume.get("exercice") else "")
    banque = bool(resume.get("banque"))

    profil = [("Société", societe)]
    if "vérifié" in str(resume.get("verification") or ""):
        profil.append(("Identification", "Nom vérifié sur Wikidata"))
    if resume.get("isin"):
        profil.append(("ISIN", resume["isin"]))
    profil.append(("Nature", "Banque : lecture spécifique du bilan" if banque else "Société non financière"))
    if periode:
        profil.append(("Période analysée", periode))
    if unite:
        profil.append(("Unité des montants", f"{unite} ({devise})" if devise and devise not in unite else unite))
    if resume.get("cours"):
        cours = f"{_nb(resume['cours'], 2)} {devise}".strip()
        profil.append(("Cours de bourse", cours + (f" · {resume['source_cours']}" if resume.get("source_cours") else "")))
    if source:
        profil.append(("Document source", source))

    qualite = []
    if source:
        qualite.append(f"Chiffres extraits automatiquement de « {source} » : à rapprocher des comptes audités.")
    else:
        qualite.append("Chiffres extraits automatiquement du rapport : à rapprocher des comptes audités.")
    if resume.get("controle"):
        qualite.append(str(resume["controle"]))
    if resume.get("postes_manquants"):
        qualite.append("Postes non trouvés dans le rapport : " + ", ".join(resume["postes_manquants"]) + ".")
    qualite += [str(a) for a in resume.get("avertissements") or []]
    if re.search(r"trimestre|semestre|\bT\d|\bS\d", str(periode), re.I):
        qualite.append("Document infra-annuel : flux annualisés, à confirmer sur les comptes annuels.")
    qualite.append("L'opinion des commissaires aux comptes n'est pas analysée.")

    a_verifier = list(A_VERIFIER) + (A_VERIFIER_BANQUE if banque else [])
    d = _donnees(resume)
    base = {"societe": societe, "periode": periode, "unite": unite, "profil": profil,
            "chiffres": [], "lecture": [], "qualite": qualite, "a_verifier": a_verifier}
    if d is None:
        return base

    val, an, prec = d["val"], d["an"], d["prec"]
    der = _derives(val)

    def montant(v):
        return f"{_nb(v, 0)} {unite}".strip()

    def evolution(concept):
        if not prec:
            return ""
        v1, v0 = val(concept), val(concept, prec)
        if v1 is None or v0 is None or v0 == 0:
            return ""
        p = (v1 - v0) / abs(v0)
        return f"{'+' if p >= 0 else ''}{_nb(100 * p)} % vs {prec}"

    if banque:
        lignes = [("Produit net bancaire", "ca"), ("Charges d'exploitation", "charges_exploitation"),
                  ("Coût du risque", "cout_du_risque"), ("Résultat net", "resultat_net"),
                  ("Capitaux propres", "capitaux_propres"), ("Total du bilan", "total_actif")]
    else:
        lignes = [("Chiffre d'affaires", "ca"), ("EBITDA", "ebitda"), ("Résultat opérationnel (EBIT)", "ebit"),
                  ("Résultat net", "resultat_net"), ("Charges financières", "charges_financieres"),
                  ("Dette financière", "dette"), ("Trésorerie", "tresorerie"), ("Dette nette", "_dette_nette"),
                  ("Capitaux propres", "capitaux_propres"), ("Total du bilan", "total_actif"),
                  ("Actif courant", "actif_courant"), ("Passif courant", "passif_courant"),
                  ("Flux opérationnels", "flux_operationnels"), ("Investissements", "capex"),
                  ("Flux de trésorerie disponible", "fcf"), ("Dividendes versés", "dividendes")]
    chiffres = []
    for libelle, concept in lignes:
        if concept == "_dette_nette":
            if der["dette_nette"] is not None and der["tresorerie"] is not None:
                chiffres.append((libelle, montant(der["dette_nette"]), ""))
            continue
        v = val(concept)
        if v is None and concept == "ebitda" and der["libelle"] == "EBITDA" and der["ebitda"] is not None:
            v, libelle = der["ebitda"], "EBITDA (EBIT + amortissements)"
        if v is None and concept == "fcf" and der["fcf"] is not None:
            v, libelle = der["fcf"], "Flux de trésorerie disponible (calculé)"
        if v is not None:
            chiffres.append((libelle, montant(v), evolution(concept)))

    lecture = []
    ca, ta, rn, cp = val("ca"), val("total_actif"), val("resultat_net"), val("capitaux_propres")
    if banque:
        if ca is not None and ta is not None:
            lecture.append(f"Taille : {montant(ca)} de produit net bancaire pour un bilan de {montant(ta)}.")
        if cp is not None and ta:
            lecture.append(f"Fonds propres comptables : {montant(cp)}, soit {_pct(cp / ta)} du bilan.")
        if rn is not None:
            lecture.append(f"Résultat net : {montant(rn)} sur la période.")
        cout = val("cout_du_risque")
        if cout is not None and ca:
            lecture.append(f"Coût du risque : {montant(abs(cout))}, soit {_pct(abs(cout) / ca)} du produit net bancaire.")
        lecture.append("Pour une banque, la solidité s'apprécie d'abord par ses ratios prudentiels publiés "
                       "(pilier 3), qui ne sont pas extraits ici.")
    else:
        if ca is not None and ta is not None:
            lecture.append(f"Taille : {montant(ca)} de chiffre d'affaires pour un bilan de {montant(ta)}.")
        dette, treso, nette = der["dette"], der["tresorerie"], der["dette_nette"]
        if dette is None:
            lecture.append("Endettement : la dette financière n'a pas été trouvée dans le rapport ; "
                           "elle doit être obtenue avant toute décision.")
            a_verifier.insert(0, "Montant de la dette financière, non trouvé dans le rapport")
        elif treso is None:
            lecture.append(f"Endettement : {montant(dette)} de dette financière (trésorerie non trouvée dans le rapport).")
        elif nette <= 0:
            lecture.append(f"Endettement : {montant(dette)} de dette financière, entièrement couverte par "
                           f"{montant(treso)} de trésorerie.")
        else:
            lecture.append(f"Endettement : {montant(dette)} de dette financière et {montant(treso)} de trésorerie, "
                           f"soit {montant(nette)} de dette nette.")
        if der["ebitda"] is not None and rn is not None:
            lecture.append(f"Capacité bénéficiaire : {montant(der['ebitda'])} d'{der['libelle']} et "
                           f"{montant(rn)} de résultat net sur la période.")
        cfo, capex = val("flux_operationnels"), val("capex")
        flux = []
        if cfo is not None:
            flux.append(f"{montant(cfo)} générés par l'activité")
        if capex is not None:
            flux.append(f"{montant(abs(capex))} investis")
        if der["fcf"] is not None:
            flux.append(f"{montant(der['fcf'])} de flux disponible")
        if flux:
            lecture.append("Flux de trésorerie : " + " ; ".join(flux) + ".")
        div = val("dividendes")
        if div:
            lecture.append(f"Dividendes : {montant(abs(div))} versés aux actionnaires, autant de trésorerie qui ne "
                           "sert pas au remboursement des prêteurs.")
    tendances = [t for t in (("chiffre d'affaires" if not banque else "produit net bancaire", evolution("ca")),
                             ("résultat net", evolution("resultat_net"))) if t[1]]
    if tendances:
        lecture.append("Tendance : " + ", ".join(f"{n} {e}" for n, e in tendances) + ".")

    base.update(chiffres=chiffres, lecture=lecture, a_verifier=a_verifier, exercice=an)
    return base


# ------------------------------------------------------------------
# 2. Risque de crédit
# ------------------------------------------------------------------
class _Collecte:
    def __init__(self):
        self.indicateurs = []

    def ajouter(self, nom, valeur, texte, risque, poids, si_risque, si_solide):
        commentaire = (si_risque if risque >= 2 else si_solide if risque == 0
                       else "Niveau acceptable, à surveiller.")
        self.indicateurs.append({
            "nom": nom, "valeur": None if valeur is None else round(float(valeur), 4),
            "texte": texte, "risque": risque, "appreciation": APPRECIATIONS[risque],
            "poids": poids, "commentaire": commentaire})


def _indicateurs_entreprise(c, val):
    der = _derives(val)
    ebit, ebitda, libelle = val("ebit"), der["ebitda"], der["libelle"]
    dette, nette = der["dette"], der["dette_nette"]
    cp, ta, ca, rn = val("capitaux_propres"), val("total_actif"), val("ca"), val("resultat_net")

    if dette is not None and ebitda is not None:
        nom = f"Dette nette / {libelle}"
        if nette <= 0:
            c.ajouter(nom, None, "Trésorerie nette positive", 0, 3, "",
                      "Trésorerie supérieure à la dette financière : aucune dette nette à rembourser.")
        elif ebitda <= 0:
            c.ajouter(nom, None, f"{libelle} négatif", 3, 3,
                      f"{libelle} négatif : la société ne dégage pas de résultat d'exploitation pour servir sa dette.", "")
        else:
            v = nette / ebitda
            c.ajouter(nom, v, _fois(v), _risque(v, (1.5, 3.0, 4.5), False), 3,
                      f"Endettement élevé au regard de la capacité bénéficiaire (dette nette = {_fois(v)} l'{libelle}) : "
                      "plusieurs années de résultats seraient nécessaires pour rembourser, avec une forte sensibilité "
                      "à une baisse d'activité.",
                      f"Endettement net modéré ({_fois(v)} l'{libelle}) : capacité de remboursement confortable.")

    charges = val("charges_financieres")
    if ebit is not None and charges is not None:
        nom = "Couverture des intérêts (EBIT / charges financières)"
        if abs(charges) < 1e-9:
            c.ajouter(nom, None, "Charges financières négligeables", 0, 3, "",
                      "Charges financières négligeables : le service de la dette pèse peu.")
        else:
            v = ebit / abs(charges)
            c.ajouter(nom, v, _fois(v), _risque(v, (8, 4, 2), True), 3,
                      (f"Couverture des intérêts faible ({_fois(v)}) : un recul du résultat opérationnel mettrait "
                       "rapidement le paiement des intérêts sous tension.") if v > 0 else
                      "Résultat opérationnel insuffisant pour payer les intérêts de la dette.",
                      f"Intérêts largement couverts par le résultat opérationnel ({_fois(v)}).")

    if dette is not None and cp is not None:
        nom = "Dette financière / capitaux propres"
        if cp <= 0:
            c.ajouter(nom, None, "Capitaux propres négatifs", 3, 2,
                      "Capitaux propres négatifs : les pertes accumulées dépassent les apports des actionnaires ; "
                      "aucun coussin ne protège les prêteurs.", "")
        else:
            v = dette / cp
            c.ajouter(nom, v, _fois(v), _risque(v, (0.5, 1.0, 2.0), False), 2,
                      f"Dette financière importante par rapport aux fonds propres ({_fois(v)}) : faible coussin pour "
                      "absorber des pertes avant que les prêteurs ne soient touchés.",
                      f"Fonds propres abondants par rapport à la dette ({_fois(v)}).")

    ac, pc = val("actif_courant"), val("passif_courant")
    if ac is not None and pc and pc > 0:
        v = ac / pc
        c.ajouter("Liquidité générale (actif courant / passif courant)", v, _fois(v),
                  _risque(v, (1.5, 1.2, 1.0), True), 2,
                  f"Liquidité à court terme tendue (actif courant = {_fois(v)} le passif courant) : risque de tension "
                  "de trésorerie et de besoin de refinancement à court terme.",
                  f"Liquidité à court terme confortable ({_fois(v)}).")

    fcf = der["fcf"]
    if fcf is not None and dette and dette > 0:
        v = fcf / dette
        c.ajouter("Flux de trésorerie disponible / dette", v, _pct(v),
                  3 if fcf <= 0 else _risque(v, (0.25, 0.10, 0.0), True), 2,
                  "Flux de trésorerie disponible négatif : le remboursement dépendrait de nouveaux financements ou de "
                  "cessions d'actifs." if fcf <= 0 else
                  f"Flux de trésorerie disponible faible au regard de la dette ({_pct(v)} par an) : remboursement lent.",
                  f"Flux de trésorerie disponible élevé ({_pct(v)} de la dette par an).")

    if cp is not None and cp > 0 and ta and ta > 0:
        v = cp / ta
        c.ajouter("Capitaux propres / total du bilan", v, _pct(v), _risque(v, (0.40, 0.25, 0.10), True), 1.5,
                  f"Autonomie financière faible (capitaux propres = {_pct(v)} du bilan).",
                  f"Autonomie financière solide ({_pct(v)} du bilan financé par les capitaux propres).")

    if rn is not None and ca and ca > 0:
        v = rn / ca
        c.ajouter("Marge nette", v, _pct(v), 3 if rn < 0 else _risque(v, (0.10, 0.05, 0.0), True), 1.5,
                  f"Rentabilité nette faible ou négative ({_pct(v)}) : peu de ressources dégagées pour rembourser.",
                  f"Rentabilité nette élevée ({_pct(v)}).")


def _indicateurs_banque(c, val):
    cp, ta, rn, pnb = val("capitaux_propres"), val("total_actif"), val("resultat_net"), val("ca")
    if cp is not None and ta and ta > 0:
        v = cp / ta
        c.ajouter("Levier comptable (capitaux propres / total du bilan)", v, _pct(v),
                  _risque(v, (0.07, 0.05, 0.04), True), 3,
                  f"Fonds propres minces au regard du bilan ({_pct(v)}) : peu de marge pour absorber des pertes sur crédits.",
                  f"Fonds propres confortables au regard du bilan ({_pct(v)}).")
    if rn is not None and ta and ta > 0:
        v = rn / ta
        c.ajouter("Rentabilité des actifs (résultat net / total du bilan)", v, _pct(v),
                  3 if rn < 0 else _risque(v, (0.008, 0.005, 0.0), True), 2,
                  f"Rentabilité des actifs faible ({_pct(v)}) : capacité limitée à reconstituer les fonds propres.",
                  f"Rentabilité des actifs satisfaisante ({_pct(v)}).")
    charges = val("charges_exploitation")
    if charges is not None and pnb and pnb > 0:
        v = abs(charges) / pnb
        c.ajouter("Coefficient d'exploitation", v, _pct(v), _risque(v, (0.55, 0.65, 0.75), False), 1.5,
                  f"Coefficient d'exploitation élevé ({_pct(v)}) : rentabilité opérationnelle sous pression.",
                  f"Coefficient d'exploitation maîtrisé ({_pct(v)}).")
    cout = val("cout_du_risque")
    if cout is not None and pnb and pnb > 0:
        v = abs(cout) / pnb
        c.ajouter("Coût du risque / produit net bancaire", v, _pct(v), _risque(v, (0.10, 0.20, 0.30), False), 1.5,
                  f"Coût du risque élevé ({_pct(v)} du PNB) : qualité du portefeuille de crédits à surveiller.",
                  f"Coût du risque contenu ({_pct(v)} du PNB).")


def _tendances(c, val, annees, an, banque):
    precedentes = [a for a in annees if a < an][-2:]
    if precedentes:
        debut = precedentes[0]
        ca0, ca1 = val("ca", debut), val("ca", an)
        if ca0 and ca1 is not None and ca0 > 0 and ca1 > 0:
            n = (int(an[:4]) - int(debut[:4])) if an[:4].isdigit() and debut[:4].isdigit() else len(precedentes)
            taux = (ca1 / ca0) ** (1 / max(1, n)) - 1
            nom = "Évolution du produit net bancaire" if banque else "Évolution du chiffre d'affaires"
            c.ajouter(f"{nom} (par an)", taux, _pct(taux), _risque(taux, (0.03, 0.0, -0.05), True), 1,
                      f"Activité en recul ({_pct(taux)} par an en moyenne) : moindre capacité future à générer des ressources.",
                      f"Activité en croissance ({_pct(taux)} par an en moyenne).")
    resultats = [r for r in (val("resultat_net", a) for a in precedentes + [an]) if r is not None]
    if len(resultats) >= 2:
        pertes = sum(1 for r in resultats if r < 0)
        c.ajouter("Exercices en perte", pertes, f"{pertes} sur {len(resultats)}",
                  0 if pertes == 0 else 2 if pertes == 1 else 3, 1.5,
                  f"Pertes sur {pertes} des {len(resultats)} derniers exercices : fragilité de la rentabilité.",
                  "Aucune perte sur les derniers exercices.")


def evaluer_risque_credit(resume: dict) -> dict:
    """Évaluation du risque de crédit à partir du résumé écrit par l'agent."""
    d = _donnees(resume)
    if d is None:
        return {"evaluable": False, "message": "Données insuffisantes pour évaluer le risque de crédit."}
    c = _Collecte()
    (_indicateurs_banque if d["banque"] else _indicateurs_entreprise)(c, d["val"])
    _tendances(c, d["val"], d["annees"], d["an"], d["banque"])

    if len(c.indicateurs) < 3:
        return {"evaluable": False, "postes_utilises": d["utilises"],
                "message": "Données insuffisantes pour évaluer le risque de crédit : trop peu de postes "
                           "de dette, de liquidité ou de résultat ont été extraits du rapport."}

    poids = sum(i["poids"] for i in c.indicateurs)
    score = round(100 * sum(i["poids"] * i["risque"] for i in c.indicateurs) / (3 * poids))
    if any(i["risque"] == 3 and i["poids"] >= 3 for i in c.indicateurs):
        score = max(score, 45)            # point critique sur la capacité de remboursement
    niveau, equivalent = next((n, e) for seuil, n, e in NIVEAUX if score < seuil)

    tries = sorted(c.indicateurs, key=lambda i: (-i["risque"], -i["poids"]))
    remarques = []
    if d["banque"]:
        remarques.append("Analyse bancaire simplifiée : les ratios réglementaires (CET1, LCR, NSFR) et la qualité "
                         "des actifs ne sont pas extraits du rapport.")
    if re.search(r"trimestre|semestre|\bT\d|\bS\d", str(resume.get("periode") or ""), re.I):
        remarques.append("Document infra-annuel : flux annualisés, à confirmer sur les comptes annuels.")

    return {
        "evaluable": True, "niveau": niveau, "score": score, "equivalent": equivalent, "exercice": d["an"],
        "indicateurs": [{k: v for k, v in i.items() if k != "poids"} for i in c.indicateurs],
        "risques": [i["commentaire"] for i in tries if i["risque"] >= 2],
        "points_forts": [i["commentaire"] for i in c.indicateurs if i["risque"] == 0],
        "remarques": remarques, "methode": METHODE, "postes_utilises": d["utilises"],
    }


# ------------------------------------------------------------------
# 3. Note de crédit en PDF (A4)
# ------------------------------------------------------------------
class _Page:
    L, H, M = 8.27, 11.69, 0.7

    def __init__(self, pdf, police, couleur, entete):
        self.pdf, self.police, self.couleur, self.entete = pdf, police, couleur, entete
        self.fig, self.numero = None, 0
        self.nouvelle()

    def nouvelle(self):
        import matplotlib.pyplot as plt
        if self.fig is not None:
            self.fermer()
        self.fig = plt.figure(figsize=(self.L, self.H))
        self.numero += 1
        self.y = self.H - self.M
        self.texte(self.M, self.H - 0.42, self.entete, 7.5, couleur="#7b8088")

    def fermer(self):
        import matplotlib.pyplot as plt
        self.texte(self.L - self.M, 0.45, f"Page {self.numero}", 7.5, couleur="#7b8088", ha="right")
        self.pdf.savefig(self.fig)
        plt.close(self.fig)
        self.fig = None

    def texte(self, x, y, s, taille, gras=False, couleur="#22262b", ha="left", italique=False):
        self.fig.text(x / self.L, y / self.H, s, fontsize=taille, fontweight="bold" if gras else "normal",
                      fontstyle="italic" if italique else "normal", color=couleur, ha=ha, va="top",
                      family=self.police)

    def reserver(self, h):
        if self.y - h < self.M + 0.3:
            self.nouvelle()

    def trait(self, y, couleur, epaisseur=0.6):
        from matplotlib.lines import Line2D
        self.fig.add_artist(Line2D([self.M / self.L, (self.L - self.M) / self.L], [y / self.H] * 2,
                                   color=couleur, lw=epaisseur, transform=self.fig.transFigure))

    def titre(self, s):
        self.reserver(0.5)
        self.texte(self.M, self.y, s, 17, gras=True, couleur=self.couleur)
        self.y -= 0.42

    def section(self, s):
        self.reserver(1.0)
        self.y -= 0.18
        self.texte(self.M, self.y, s, 12, gras=True, couleur=self.couleur)
        self.y -= 0.26
        self.trait(self.y, self.couleur, 0.8)
        self.y -= 0.14

    def sous_section(self, s):
        self.reserver(0.6)
        self.y -= 0.04
        self.texte(self.M, self.y, s, 9.5, gras=True)
        self.y -= 0.23

    def paragraphe(self, s, taille=9, couleur="#22262b", puce=False, italique=False):
        import textwrap
        retrait = 0.18 if puce else 0
        largeur = int((self.L - 2 * self.M - retrait) * 72 / (taille * 0.52))
        lignes = textwrap.wrap(str(s), largeur) or [""]
        pas = taille * 1.45 / 72
        self.reserver(pas * min(len(lignes), 3))
        for i, ligne in enumerate(lignes):
            self.reserver(pas)
            if puce and i == 0:
                self.texte(self.M, self.y, "•", taille, couleur=self.couleur)
            self.texte(self.M + retrait, self.y, ligne, taille, couleur=couleur, italique=italique)
            self.y -= pas
        self.y -= 0.05

    def puces(self, liste, taille=9):
        for x in liste:
            self.paragraphe(x, taille, puce=True)

    def tableau(self, lignes, xs, entetes=None, couleurs_derniere=None, taille=8.8):
        pas = 0.22
        bords = list(xs[1:]) + [self.L - self.M]

        def couper(s, i):
            s = str(s)
            maxi = max(4, int((bords[i] - xs[i]) * 72 / (taille * 0.53)) - 1)
            return s if len(s) <= maxi else s[:maxi - 1] + "…"

        if entetes:
            self.reserver(pas * 2)
            for i, e in enumerate(entetes):
                if e:
                    self.texte(xs[i], self.y, couper(e, i), taille - 0.5, gras=True, couleur="#7b8088")
            self.y -= pas
            self.trait(self.y + 0.05, "#d9dde2", 0.5)
        for ligne in lignes:
            self.reserver(pas)
            for i, cellule in enumerate(ligne):
                couleur, gras = "#22262b", False
                if i == 0 and len(ligne) > 1:
                    couleur = "#4a5260"
                if couleurs_derniere and i == len(ligne) - 1:
                    couleur, gras = couleurs_derniere.get(cellule, couleur), True
                self.texte(xs[i], self.y, couper(cellule, i), taille, gras=gras, couleur=couleur)
            self.y -= pas
            self.trait(self.y + 0.05, "#eef0f2", 0.4)
        self.y -= 0.08

    def encadre(self, s, couleur_texte):
        from matplotlib.patches import Rectangle
        h = 0.38
        self.reserver(h + 0.1)
        self.fig.add_artist(Rectangle((self.M / self.L, (self.y - h) / self.H), (self.L - 2 * self.M) / self.L,
                                      h / self.H, transform=self.fig.transFigure, facecolor=self.couleur,
                                      alpha=0.08, edgecolor="none"))
        self.texte(self.M + 0.14, self.y - 0.11, s, 10.5, gras=True, couleur=couleur_texte)
        self.y -= h + 0.14

    def fin(self):
        self.fermer()


def _nom_fichier(societe: str) -> str:
    s = unicodedata.normalize("NFKD", societe or "").encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")[:40] or "societe"
    return f"note_credit_{s}.pdf"


def generer_note_credit(dossier, resume: dict) -> str:
    """Écrit la note de crédit (PDF A4) dans le dossier ; renvoie le nom du fichier."""
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import font_manager
    from matplotlib.backends.backend_pdf import PdfPages

    sv = resume.get("savoir_banque") or ce_qu_il_faut_savoir(resume)
    ev = resume.get("risque_credit") or evaluer_risque_credit(resume)
    societe = resume.get("societe") or "Société"
    try:
        font_manager.findfont("Lato", fallback_to_default=False)
        police = "Lato"
    except ValueError:
        police = "DejaVu Sans"
    couleur = "#1f3a5f"
    marque = resume.get("couleurs_marque") or {}
    if marque.get("source") in ("logo", "pdf", "imposees") and marque.get("couleurs"):
        try:
            from couleurs_marque import _lisible
            couleur = _lisible(marque["couleurs"][0], 7.0)
        except Exception:                                    # noqa: BLE001
            pass

    nom = _nom_fichier(societe)
    gris = "#7b8088"
    with PdfPages(str(dossier / nom) if hasattr(dossier, "__truediv__") else f"{dossier}/{nom}") as pdf:
        p = _Page(pdf, police, couleur, f"Note de crédit · {societe}")
        p.titre(f"Note de crédit · {societe}")
        p.paragraphe(" · ".join(x for x in (sv.get("periode"), f"montants en {sv['unite']}" if sv.get("unite") else "",
                                            f"établie le {datetime.date.today().strftime('%d/%m/%Y')}") if x),
                     8.5, couleur=gris)
        p.paragraphe("Document d'aide à la décision établi automatiquement à partir du rapport publié. Il présente "
                     "d'abord ce qu'une banque doit savoir sur l'emprunteur, puis l'évaluation du risque de crédit.",
                     8.5, couleur="#5b6b7a", italique=True)

        p.section("1. Ce qu'il faut savoir avant d'évaluer le risque")
        p.sous_section("Profil de l'emprunteur")
        p.tableau(sv["profil"], (p.M, 3.0))
        if sv.get("chiffres"):
            p.sous_section("Chiffres clés")
            p.tableau(sv["chiffres"], (p.M, 4.3, 6.0),
                      entetes=("", f"Exercice {sv.get('exercice', '')}".strip(), "Évolution"))
        if sv.get("lecture"):
            p.sous_section("Lecture pour le banquier")
            p.puces(sv["lecture"])
        p.sous_section("Qualité de l'information")
        p.puces(sv["qualite"], 8.8)
        p.sous_section("À obtenir et vérifier avant toute décision de crédit")
        p.puces(sv["a_verifier"], 8.8)

        p.section("2. Risque de crédit")
        if ev.get("evaluable"):
            p.encadre(f"Risque {ev['niveau'].lower()} · score {ev['score']}/100 · équivalent indicatif "
                      f"{ev['equivalent']}", COULEURS_NIVEAU.get(ev["niveau"], couleur))
            p.tableau([(i["nom"], i["texte"], i["appreciation"]) for i in ev["indicateurs"]], (p.M, 5.0, 6.4),
                      entetes=("Indicateur", "Valeur", "Appréciation"), couleurs_derniere=COULEURS_APPRECIATION)
            if ev.get("risques"):
                p.sous_section("Principaux risques pour le prêteur")
                p.puces(ev["risques"])
            if ev.get("points_forts"):
                p.sous_section("Points forts")
                p.puces(ev["points_forts"])
            if ev.get("remarques"):
                p.sous_section("Remarques")
                p.puces(ev["remarques"], 8.8)
            p.paragraphe(ev["methode"], 7.8, couleur=gris, italique=True)
        else:
            p.paragraphe(ev.get("message") or "Données insuffisantes pour évaluer le risque de crédit.")
        p.paragraphe("Cette note ne constitue ni une notation de crédit ni une recommandation de prêt.", 7.8,
                     couleur=gris, italique=True)
        p.fin()
    return nom


# ------------------------------------------------------------------
# Feuille Excel « Note de crédit »
# ------------------------------------------------------------------
def ajouter_feuille_excel(chemin, ev: dict, savoir: dict | None = None):
    """Ajoute (ou remplace) la feuille « Note de crédit » : ce qu'il faut savoir, puis le risque."""
    from openpyxl import load_workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = load_workbook(chemin)
    for ancien in ("Risque de crédit", "Note de crédit"):
        if ancien in wb.sheetnames:
            del wb[ancien]
    ws = wb.create_sheet("Note de crédit")
    gras = Font(bold=True)
    entete = PatternFill("solid", fgColor="E8EEF5")

    def texte(t, police=None):
        ws.append([t])
        r = ws.max_row
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
        if police:
            ws.cell(r, 1).font = police

    def bloc(titre, lignes):
        if lignes:
            ws.append([])
            texte(titre, gras)
            for l in lignes:
                texte(f"• {l}")

    texte("Note de crédit, du point de vue d'une banque prêteuse", Font(bold=True, size=13))
    savoir = savoir or {}
    ws.append([])
    texte("1. Ce qu'il faut savoir avant d'évaluer le risque", Font(bold=True, size=12))
    for libelle, valeur in savoir.get("profil", []):
        ws.append([libelle, valeur])
        ws.cell(ws.max_row, 1).font = gras
    if savoir.get("chiffres"):
        ws.append([])
        ws.append(["Chiffres clés", f"Exercice {savoir.get('exercice', '')}".strip(), "Évolution"])
        for cellule in ws[ws.max_row][:3]:
            cellule.font, cellule.fill = gras, entete
        for ligne in savoir["chiffres"]:
            ws.append(list(ligne))
    bloc("Lecture pour le banquier", savoir.get("lecture"))
    bloc("Qualité de l'information", savoir.get("qualite"))
    bloc("À obtenir et vérifier avant toute décision de crédit", savoir.get("a_verifier"))

    ws.append([])
    texte("2. Risque de crédit", Font(bold=True, size=12))
    if ev and ev.get("evaluable"):
        texte(f"Niveau : {ev['niveau']} · score {ev['score']}/100 · équivalent indicatif {ev['equivalent']} · "
              f"exercice {ev['exercice']}", gras)
        ws.append(["Indicateur", "Valeur", "Appréciation", "Commentaire"])
        for cellule in ws[ws.max_row]:
            cellule.font, cellule.fill = gras, entete
        for i in ev["indicateurs"]:
            ws.append([i["nom"], i["texte"], i["appreciation"], i["commentaire"]])
            ws.cell(ws.max_row, 3).font = Font(bold=True, color=COULEURS_APPRECIATION.get(i["appreciation"], "#000000")[1:])
        bloc("Principaux risques pour le prêteur", ev.get("risques"))
        bloc("Points forts", ev.get("points_forts"))
        bloc("Remarques", ev.get("remarques"))
        ws.append([])
        texte(ev["methode"], Font(italic=True, color="5B6B7A"))
    else:
        texte((ev or {}).get("message") or "Données insuffisantes pour évaluer le risque de crédit.")
    for col, largeur in zip("ABCD", (46, 26, 18, 90)):
        ws.column_dimensions[col].width = largeur
    for rangee in ws.iter_rows():
        for cellule in rangee:
            cellule.alignment = Alignment(wrap_text=True, vertical="top")
    wb.save(chemin)


if __name__ == "__main__":
    import json
    from pathlib import Path
    exemple = {
        "societe": "Exemple SA", "exercice": 2025, "periode": "exercice 2025", "unite": "M€", "devise": "EUR",
        "banque": False, "postes_manquants": ["dividendes"],
        "series": {
            "ca": {"2023": 1000, "2024": 960, "2025": 930},
            "resultat_net": {"2023": 40, "2024": -10, "2025": 12},
            "ebit": {"2024": 55, "2025": 60},
            "amortissements": {"2025": 45},
            "charges_financieres": {"2025": -28},
            "dettes_financieres": {"2024": 500, "2025": 520},
            "tresorerie": {"2025": 60},
            "actif_courant": {"2025": 380},
            "passif_courant": {"2025": 350},
            "capitaux_propres": {"2025": 300},
            "total_actif": {"2025": 1400},
            "fcf": {"2025": 15},
        },
    }
    exemple["savoir_banque"] = ce_qu_il_faut_savoir(exemple, "exemple.pdf")
    exemple["risque_credit"] = evaluer_risque_credit(exemple)
    print("\n".join(exemple["savoir_banque"]["lecture"]))
    print(json.dumps({k: exemple["risque_credit"][k] for k in ("niveau", "score", "equivalent")}, ensure_ascii=False))
    print("Note écrite :", generer_note_credit(Path("."), exemple))
