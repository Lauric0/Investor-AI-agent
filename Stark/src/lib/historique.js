// Historique des discussions, conservé dans le navigateur (localStorage).
const CLE = "pilou.conversations.v1";
const MAX = 50;

export function chargerConversations() {
  try {
    const liste = JSON.parse(localStorage.getItem(CLE) || "[]");
    return Array.isArray(liste)
      ? liste.filter((c) => c && c.id && Array.isArray(c.messages) && c.messages.length > 0)
      : [];
  } catch {
    return [];
  }
}

export function enregistrerConversations(conversations) {
  try {
    const aGarder = conversations
      .filter((c) => c.messages.length > 0)
      .sort((a, b) => b.maj - a.maj)
      .slice(0, MAX)
      // eslint-disable-next-line no-unused-vars
      .map((c) => ({ ...c, messages: c.messages.map(({ fileObj, ...m }) => m) }));
    localStorage.setItem(CLE, JSON.stringify(aGarder));
  } catch {
    // stockage indisponible ou plein : l'historique reste en mémoire pour cette session
  }
}

export function titreConversation(c) {
  const reponse = c.messages.find((m) => m.role === "agent" && /^Synthèse prête pour /.test(m.text || ""));

  const societe = reponse?.text.match(/^Synthèse prête pour (.+?),/)?.[1];
  const pdf = c.messages.find((m) => m.attachment)?.attachment?.name;
  const doc = c.messages.find((m) => m.meta?.document_nom)?.meta?.document_nom;
  const texte = c.messages.find((m) => m.role === "user" && m.text)?.text;
  return (societe || pdf || doc || texte || "Nouvelle analyse").slice(0, 60);
}

export function dateConversation(ts) {
  const d = new Date(ts);
  const maintenant = new Date();
  const hier = new Date(maintenant);
  hier.setDate(hier.getDate() - 1);
  const heure = d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
  if (d.toDateString() === maintenant.toDateString()) return `Aujourd'hui, ${heure}`;
  if (d.toDateString() === hier.toDateString()) return `Hier, ${heure}`;
  return d.toLocaleDateString("fr-FR", {
    day: "numeric",
    month: "short",
    year: d.getFullYear() === maintenant.getFullYear() ? undefined : "numeric",
  });
}

// Logo de la société analysée dans une discussion (dernière analyse qui en a trouvé un)
export function logoDe(c) {
  for (let i = c.messages.length - 1; i >= 0; i--) {
    const logo = c.messages[i].meta?.couleurs_marque?.logo;
    if (logo) return logo;
  }
  return "";
}
