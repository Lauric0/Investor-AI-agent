from crewai import Agent, Task, Crew, Process, LLM
from pypdf import PdfReader
import os

OLLAMA_URL = os.getenv("OLLAMA_HOST", "http://localhost:11434")

def ollama_llm(modele: str, temperature: float = 0.2) -> LLM:
    return LLM(
        model=f"ollama/{modele}",
        base_url=OLLAMA_URL,
        temperature=temperature,
    )

llm_extraction = ollama_llm("qwen3.5:4b", temperature=0.0)
llm_calcul     = ollama_llm("phi4-mini",  temperature=0.0)
llm_conseil    = ollama_llm("qwen3.5:4b", temperature=0.3)
llm_relecture  = ollama_llm("qwen3.5:9b", temperature=0.0)
llm_redaction  = ollama_llm("gemma4:e4b", temperature=0.4)

def lire_pdf(chemin: str) -> str:
    reader = PdfReader(chemin)
    return "\n".join(page.extract_text() or "" for page in reader.pages)

etats_financiers = lire_pdf("etats_financiers.pdf")

# ---------- AGENTS ----------

extracteur = Agent(
    role="Comptable chargé de l'extraction",
    goal="Extraire fidèlement les chiffres des états financiers de {entreprise}",
    backstory=(
        "Expert-comptable rigoureux, vous lisez les états financiers et "
        "retranscrivez les chiffres sans jamais les modifier ni les inventer."
    ),
    llm=llm_extraction,
    verbose=True,
    allow_delegation=False,
)

analyste_ratios = Agent(
    role="Analyste quantitatif",
    goal="Calculer l    es ratios financiers clés à partir des chiffres extraits",
    backstory=(
        "Analyste spécialisé dans les ratios financiers. Vous montrez chaque "
        "formule et chaque calcul pour qu'ils puissent être vérifiés."
    ),
    llm=llm_calcul,
    verbose=True,
    allow_delegation=False,
)

conseiller = Agent(
    role="Conseiller en investissement",
    goal="Évaluer la santé financière de {entreprise} et l'évolution de ses dividendes",
    backstory=(
        "Gestionnaire de portefeuilles expérimenté, vous interprétez les ratios "
        "pour en tirer des conclusions claires et prudentes pour un investisseur."
    ),
    llm=llm_conseil,
    verbose=True,
    allow_delegation=False,
)

redacteur = Agent(
    role="Rédacteur de rapports financiers",
    goal="Produire un rapport d'une page professionnel et minimaliste",
    backstory=(
        "Spécialiste de la communication financière, vous synthétisez une "
        "analyse en tableaux clairs et en quelques phrases percutantes."
    ),
    llm=llm_redaction,
    verbose=True,
    allow_delegation=False,
)

relecteur = Agent(
    role="Contrôleur qualité financier",
    goal=(
        "Vérifier l'exactitude de chaque chiffre, calcul et conclusion "
        "concernant {entreprise}, et signaler toutes les erreurs"
    ),
    backstory=(
        "Auditeur exigeant, vous comparez systématiquement le travail de "
        "l'équipe au document source. Vous ne laissez passer aucun chiffre "
        "erroné, aucun calcul faux ni aucune conclusion non justifiée."
    ),
    llm=llm_relecture,
    verbose=True,
    allow_delegation=False,
)

# ---------- TÂCHES ----------

tache_extraction = Task(
    description=(
        "Voici les états financiers de {entreprise} :\n\n{etats_financiers}\n\n"
        "Extrais les chiffres clés des quatre états : bilan, compte de résultat, "
        "tableau des flux de trésorerie et variation des capitaux propres. "
        "Inclus aussi le dividende par action et le nombre d'actions s'ils "
        "figurent dans le document. N'utilise que les chiffres présents ; "
        "si une donnée manque, écris « non disponible »."
    ),
    expected_output=(
        "Quatre tableaux Markdown (un par état financier) avec les postes, "
        "les montants et l'exercice concerné, plus une ligne pour les dividendes."
    ),
    agent=extracteur,
)

tache_ratios = Task(
    description=(
        "À partir des chiffres extraits, calcule : marge nette, ROE, ROA, "
        "ratio d'endettement, liquidité générale, taux de distribution et "
        "évolution du dividende. Pour chaque ratio, indique la formule et le "
        "calcul. Si une donnée nécessaire manque, écris « non calculable »."
    ),
    expected_output="Un tableau Markdown : ratio, formule, calcul, résultat.",
    agent=analyste_ratios,
    context=[tache_extraction],
)

tache_evaluation = Task(
    description=(
        "En t'appuyant sur les chiffres et les ratios, évalue la santé "
        "financière de {entreprise} (rentabilité, solidité, liquidité) et "
        "l'évolution des dividendes. Signale les points forts et les risques."
    ),
    expected_output=(
        "Une évaluation courte : un verdict global, trois points forts, "
        "trois points de vigilance et un avis sur les dividendes."
    ),
    agent=conseiller,
    context=[tache_extraction, tache_ratios],
)

tache_relecture = Task(
    description=(
        "Voici le document source de {entreprise} :\n\n{etats_financiers}\n\n"
        "Relis le travail de l'équipe et vérifie :\n"
        "1. Que chaque chiffre extrait correspond exactement au document source.\n"
        "2. Que chaque ratio utilise la bonne formule et que le calcul est juste "
        "(refais chaque calcul).\n"
        "3. Que les conclusions sur la santé financière et les dividendes sont "
        "cohérentes avec les chiffres.\n"
        "4. Qu'aucune donnée n'a été inventée.\n"
        "Pour chaque erreur, donne la valeur erronée, la valeur correcte et la "
        "raison. Si tout est juste, écris « Aucune erreur détectée »."
    ),
    expected_output=(
        "Un tableau Markdown des erreurs (élément, valeur erronée, valeur "
        "correcte, explication), suivi de la liste des chiffres et ratios "
        "validés à utiliser dans le rapport final."
    ),
    agent=relecteur,
    context=[tache_extraction, tache_ratios, tache_evaluation],
)

tache_rapport = Task(
    description=(
        "Rédige le rapport final sur {entreprise} à partir des travaux "
        "précédents. Le texte doit tenir sur une page, avec très peu de prose."
    ),
    expected_output=(
        "Un rapport Markdown d'une page : titre, tableau des chiffres clés, "
        "tableau des ratios, puis trois à cinq puces de conclusion sur la "
        "santé financière et les dividendes."
    ),
    agent=redacteur,
    context=[tache_extraction, tache_ratios, tache_evaluation],
    output_file="rapport_financier.md",
)


# ---------- CREW ----------

crew = Crew(
    agents=[extracteur, analyste_ratios, conseiller, relecteur, redacteur],
    tasks=[tache_extraction, tache_ratios, tache_evaluation, tache_relecture, tache_rapport],
    process=Process.sequential,
    verbose=True,
)

result = crew.kickoff(inputs={
    "entreprise": "Nom de l'entreprise",
    "etats_financiers": etats_financiers,
})

print("\n--- RÉSULTAT FINAL ---")
print(result)   