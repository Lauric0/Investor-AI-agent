// Couleurs de l'entreprise, propres à chaque discussion (enregistrées avec elle).
export const COULEURS_DEFAUT = { auto: true, principale: "#1f4e79", secondaire: "#2e86ab" };

export function couleursDe(conversation) {
  return { ...COULEURS_DEFAUT, ...(conversation?.couleurs || {}) };
}

// Valeur envoyée au serveur : vide = détection automatique dans le PDF
export function couleursEnvoyees(couleurs) {
  return couleurs.auto ? "" : `${couleurs.principale},${couleurs.secondaire}`;
}
