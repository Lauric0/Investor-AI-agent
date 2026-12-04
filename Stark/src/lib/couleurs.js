// Couleurs de l'entreprise, propres à chaque discussion (enregistrées avec elle).
export const COULEURS_DEFAUT = { auto: true, principale: "#1f4e79", secondaire: "#2e86ab" };

export function couleursDe(conversation) {
  return { ...COULEURS_DEFAUT, ...(conversation?.couleurs || {}) };
}

// Valeur envoyée au serveur : vide = recherche automatique (logo, puis PDF)
export function couleursEnvoyees(couleurs) {
  return couleurs.auto ? "" : `${couleurs.principale},${couleurs.secondaire}`;
}

// --- Lisibilité : une couleur trop claire est assombrie pour porter du blanc ---
const HEX = /^#[0-9a-fA-F]{6}$/;

function canaux(hex) {
  return [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
}

function luminance(hex) {
  const [r, g, b] = canaux(hex)
    .map((v) => v / 255)
    .map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function assombrir(hex, f) {
  return (
    "#" +
    canaux(hex)
      .map((v) => Math.round(v * (1 - f)).toString(16).padStart(2, "0"))
      .join("")
  );
}

export function lisible(hex, mini = 3) {
  if (!HEX.test(hex || "")) return null;
  let c = hex.toLowerCase();
  for (let i = 0; i < 40 && 1.05 / (luminance(c) + 0.05) < mini; i++) c = assombrir(c, 0.06);
  return c;
}

// Identité visuelle d'une discussion : couleurs choisies, sinon celles trouvées à l'analyse
export function identiteDe(conversation, apercu) {
  const c = couleursDe(conversation);
  if (!c.auto) {
    return {
      principale: lisible(c.principale),
      secondaire: lisible(c.secondaire),
      couleurs: [c.principale, c.secondaire],
      logo: apercu?.logo || "",
      source: "imposees",
    };
  }
  const liste = (apercu?.couleurs || []).filter((x) => HEX.test(x || ""));
  if (!apercu || apercu.source === "defaut" || liste.length === 0) return null;
  return {
    principale: lisible(liste[0]),
    secondaire: lisible(liste[1] || liste[0]),
    couleurs: liste,
    logo: apercu.logo || "",
    source: apercu.source,
  };
}
