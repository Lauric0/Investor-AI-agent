async function lireJson(res) {
  if (!res.ok) throw new Error(`Erreur serveur (${res.status})`);
  return res.json();
}

export async function sendMessage({ message, file, style, modeleIa, session, relancer = false, document = "", couleurs = "" }) {
  const form = new FormData();
  form.append("message", message ?? "");
  form.append("modele", style ?? "");
  form.append("modele_ia", modeleIa ?? "");
  form.append("session", session ?? "");
  form.append("relancer", relancer ? "1" : "0");
  form.append("document", document ?? "");
  form.append("couleurs", couleurs ?? "");
  if (file) form.append("file", file);
  return lireJson(await fetch("/chat", { method: "POST", body: form }));
  // { reply, files: [{ name, type, url }], error, document, meta }
}

export async function fetchProgression(session) {
  return lireJson(await fetch(`/progression/${encodeURIComponent(session)}`));
  // { actif, etape, pourcent, cible, ecoule }
}

export async function fetchStyles() {
  const data = await lireJson(await fetch("/modeles"));
  return data.modeles ?? []; // [{ nom, description }]
}

export async function fetchModelesIa() {
  return lireJson(await fetch("/modeles-ia")); // { modeles: [{ nom, taille }], defaut, disponible }
}

export function downloadUrl(url) {
  return `${url}${url.includes("?") ? "&" : "?"}download=true`;
}

export function formatSize(bytes) {
  if (bytes == null) return "";
  const unites = [["Go", 1024 ** 3], ["Mo", 1024 ** 2], ["Ko", 1024]];
  for (const [nom, valeur] of unites) {
    if (bytes >= valeur) {
      return `${(bytes / valeur).toFixed(nom === "Ko" ? 0 : 1).replace(".", ",")} ${nom}`;
    }
  }
  return `${bytes} o`;
}

export function formatDuree(secondes) {
  const s = Math.max(0, Math.round(secondes));
  if (s < 60) return `${s} s`;
  return `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s`;
}

export function libelleStyle(nom) {
  if (!nom) return "";
  if (nom === "tous") return "Tous les styles";
  if (nom === "editorial") return "Éditorial";
  if (nom === "entreprise") return "Couleurs de l’entreprise";
  return nom.charAt(0).toUpperCase() + nom.slice(1);
}

// --- Modèles d'IA : bibliothèque Ollama, installation, suppression ---
export async function fetchBibliotheque(tri, recherche = "") {
  return lireJson(await fetch(`/modeles-ia/bibliotheque?tri=${encodeURIComponent(tri)}&q=${encodeURIComponent(recherche)}`));
}

export async function fetchVersions(nom) {
  return lireJson(await fetch(`/modeles-ia/versions/${encodeURIComponent(nom)}`));
}

export async function installerModele(nom) {
  const form = new FormData();
  form.append("nom", nom);
  return lireJson(await fetch("/modeles-ia/installer", { method: "POST", body: form }));
}

export async function fetchTelechargements() {
  return lireJson(await fetch("/modeles-ia/telechargements"));
}

export async function supprimerModele(nom) {
  return lireJson(await fetch(`/modeles-ia/${encodeURIComponent(nom)}`, { method: "DELETE" }));
}

export async function fetchRessources() {
  return lireJson(await fetch("/modeles-ia/ressources"));
}
