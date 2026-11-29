# agent.py — agent local avec SmolLM2-1.7B (GGUF) via Ollama
import json, re
import ollama

MODEL = "Phi3.4"

# ---------- Outils ----------
def get_weather(city: str) -> str:
    return f"Il fait 12 °C à {city}."   # à remplacer par une vraie API météo

FONCTIONS = {"get_weather": get_weather}

TOOLS = [{
    "name": "get_weather",
    "description": "Get the current weather for a city",
    "parameters": {"type": "object",
                   "properties": {"city": {"type": "string"}},
                   "required": ["city"]},
}]

SYSTEM = f"""You are a helpful assistant with access to these tools:
<tools>{json.dumps(TOOLS)}</tools>
If you need a tool, reply ONLY with:
<tool_call>[{{"name": "tool_name", "arguments": {{"arg": "value"}}}}]</tool_call>
Otherwise, answer the user directly and briefly, in French."""

# ---------- Génération ----------
def generer(messages, max_tokens=256) -> str:
    rep = ollama.chat(model=MODEL, messages=messages,
                      options={"temperature": 0, "num_predict": max_tokens})
    return rep.message.content.strip()


def extraire_appels(texte: str):
    """Renvoie la liste des appels d'outil, ou None s'il n'y en a pas."""
    m = re.search(r"<tool_call>(.*?)(?:</tool_call>|$)", texte, re.S)
    if not m:
        return None
    try:
        appels = json.loads(m.group(1).strip())
    except json.JSONDecodeError:
        return None
    return appels if isinstance(appels, list) else [appels]

# ---------- Boucle d'agent ----------
def run(question: str, max_tours: int = 3) -> str:
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": question}]
    for _ in range(max_tours):
        texte = generer(messages)
        appels = extraire_appels(texte)
        if not appels:                      # réponse finale
            return texte
        messages.append({"role": "assistant", "content": texte})
        resultats = []
        for appel in appels:
            nom = appel.get("name")
            args = appel.get("arguments", {})
            fn = FONCTIONS.get(nom)
            try:
                out = fn(**args) if fn else f"Outil inconnu : {nom}"
            except TypeError as e:
                out = f"Arguments invalides pour {nom} : {e}"
            resultats.append(f"Résultat de {nom} : {out}")
        messages.append({"role": "user",

                         "content": "\n".join(resultats) +
                         "\nRéponds maintenant à ma question en une phrase."})
    return "Nombre maximum de tours atteint."

if __name__ == "__main__":
    print(run("Quel temps fait-il à Lille ?"))