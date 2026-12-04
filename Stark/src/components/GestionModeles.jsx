import { useEffect, useRef, useState } from "react";
import {
  IconChevronRight,
  IconCloud,
  IconExternalLink,
  IconLoader2,
  IconSearch,
  IconServer,
  IconTrash,
  IconX,
} from "@tabler/icons-react";
import {
  fetchBibliotheque,
  fetchRessources,
  fetchTelechargements,
  fetchVersions,
  formatSize,
  installerModele,
  supprimerModele,
} from "../lib/api.js";

const BOUTON =
  "shrink-0 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-slate-700 disabled:opacity-40";
const BADGE = "shrink-0 rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide";

const estCloud = (m) => Boolean(m?.cloud) || /cloud/i.test(m?.nom || "");

// ------------------------------------------------------------------
// Propositions automatiques : modèles de la bibliothèque, puis versions (« nom: »)
// ------------------------------------------------------------------
function useSuggestions(texte, avecVersions) {
  const [etat, setEtat] = useState({ charge: true, liste: [] });

  useEffect(() => {
    const t = (texte || "").trim().toLowerCase();
    if (t.length < 2) {
      setEtat({ charge: true, liste: [] });
      return undefined;
    }
    let actif = true;
    setEtat((e) => ({ ...e, charge: false }));
    const minuteur = setTimeout(async () => {
      try {
        if (avecVersions && t.includes(":")) {
          const [nom, tag = ""] = t.split(":");
          const d = await fetchVersions(nom);
          const liste = (d.versions || [])
            .filter((v) => (v.nom.split(":")[1] || "").startsWith(tag))
            .slice(0, 15)
            .map((v) => ({ type: "version", ...v }));
          if (actif) setEtat({ charge: true, liste });
        } else {
          const nom = t.split(":")[0];
          const d = await fetchBibliotheque("populaires", nom);
          const liste = (d.modeles || []).slice(0, 10).map((n) => ({ type: "modele", nom: n }));
          if (actif) setEtat({ charge: true, liste });
        }
      } catch {
        if (actif) setEtat({ charge: true, liste: [] });
      }
    }, 300);
    return () => {
      actif = false;
      clearTimeout(minuteur);
    };
  }, [texte, avecVersions]);

  return etat;
}

function ChampSuggestions({
  valeur,
  onValeur,
  onChoisir,
  onValider,
  placeholder,
  avecVersions = false,
  nomsInstalles = [],
  compact = false,
}) {
  const [ouvert, setOuvert] = useState(false);
  const [actif, setActif] = useState(-1);
  const { charge, liste } = useSuggestions(ouvert ? valeur : "", avecVersions);

  useEffect(() => setActif(-1), [liste]);

  function choisir(item) {
    onChoisir(item);
    // Un modèle choisi dans la barre d'installation : on enchaîne sur ses versions
    setOuvert(item.type === "modele" && avecVersions);
  }

  function touche(e) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setOuvert(true);
      setActif((i) => Math.min(i + 1, liste.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActif((i) => Math.max(i - 1, -1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (ouvert && actif >= 0 && liste[actif]) choisir(liste[actif]);
      else {
        setOuvert(false);
        onValider?.(valeur);
      }
    } else if (e.key === "Escape" && ouvert) {
      e.stopPropagation();
      setOuvert(false);
    }
  }

  const visible = ouvert && (valeur || "").trim().length >= 2;

  return (
    <div className="relative min-w-0 flex-1">
      <div
        className={`flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white focus-within:border-indigo-500 focus-within:ring-2 focus-within:ring-indigo-100 ${
          compact ? "px-2 py-1" : "px-3 py-1.5"
        }`}
      >
        <IconSearch size={14} className="shrink-0 text-slate-400" />
        <input
          type="text"
          value={valeur}
          onChange={(e) => {
            onValeur(e.target.value);
            setOuvert(true);
          }}
          onFocus={() => setOuvert(true)}
          onBlur={() => setOuvert(false)}
          onKeyDown={touche}
          placeholder={placeholder}
          autoComplete="off"
          spellCheck={false}
          role="combobox"
          aria-expanded={visible}
          aria-autocomplete="list"
          className={`min-w-0 flex-1 bg-transparent outline-none ${compact ? "text-xs" : "text-sm"}`}
        />
        {visible && !charge && <IconLoader2 size={14} className="shrink-0 animate-spin text-slate-400" />}
      </div>

      {visible && (charge ? liste.length > 0 : true) && (
        <ul
          role="listbox"
          className="absolute left-0 right-0 z-20 mt-1 max-h-72 overflow-y-auto rounded-lg border border-slate-200 bg-white py-1 shadow-lg"
        >
          {!charge && liste.length === 0 && <li className="px-3 py-2 text-xs text-slate-500">Recherche…</li>}
          {liste.map((item, i) => {
            const installe = nomsInstalles.includes(item.nom);
            return (
              <li
                key={`${item.type}-${item.nom}`}
                role="option"
                aria-selected={i === actif}
                onMouseDown={(e) => {
                  e.preventDefault(); // garde le focus dans le champ
                  choisir(item);
                }}
                onMouseEnter={() => setActif(i)}
                className={`flex cursor-pointer items-center gap-2 px-3 py-1.5 text-sm ${
                  i === actif ? "bg-indigo-50 text-indigo-900" : "text-slate-800"
                }`}
              >
                <span className="min-w-0 flex-1 truncate">{item.nom}</span>
                {item.type === "version" && estCloud(item) && (
                  <span className={`${BADGE} inline-flex items-center gap-1 bg-sky-50 text-sky-700`}>
                    <IconCloud size={11} /> Cloud
                  </span>
                )}
                {item.type === "version" && !estCloud(item) && item.taille > 0 && (
                  <span className="shrink-0 text-xs tabular-nums text-slate-500">{formatSize(item.taille)}</span>
                )}
                {installe && <span className="shrink-0 text-xs font-medium text-emerald-700">Installé</span>}
                {item.type === "modele" && avecVersions && (
                  <span className="inline-flex shrink-0 items-center text-[11px] text-slate-400">
                    versions <IconChevronRight size={12} />
                  </span>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

// ------------------------------------------------------------------
// Fenêtre « Modèles d'IA »
// ------------------------------------------------------------------
function Section({ titre, children, aide }) {
  return (
    <section className="space-y-2">
      <h3 className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{titre}</h3>
      {aide && <p className="text-xs leading-snug text-slate-500">{aide}</p>}
      {children}
    </section>
  );
}

function EnteteGroupe({ cloud, children }) {
  return (
    <div
      className={`flex items-center gap-1.5 border-b px-3 py-1.5 text-[11px] font-semibold ${
        cloud ? "border-sky-100 bg-sky-50 text-sky-800" : "border-slate-100 bg-slate-50 text-slate-700"
      }`}
    >
      {cloud ? <IconCloud size={13} /> : <IconServer size={13} />}
      {children}
    </div>
  );
}

export default function GestionModeles({ installes = [], onClose, onChange }) {
  const [tri, setTri] = useState("recents");
  const [recherche, setRecherche] = useState("");
  const [rechercheAppliquee, setRechercheAppliquee] = useState("");
  const [bibliotheque, setBibliotheque] = useState({ charge: false, modeles: [], erreur: "" });
  const [choisi, setChoisi] = useState("");
  const [versions, setVersions] = useState({ charge: false, liste: [], erreur: "" });
  const [saisie, setSaisie] = useState("");
  const [tailleSaisie, setTailleSaisie] = useState({ nom: "", taille: 0 });
  const [telechargements, setTelechargements] = useState([]);
  const [ressources, setRessources] = useState({ memoire: 0, disque: 0 });
  const [message, setMessage] = useState("");
  const rappel = useRef(onChange);
  const signales = useRef(new Set());
  rappel.current = onChange;

  const installesLocaux = installes.filter((m) => !estCloud(m));
  const installesCloud = installes.filter(estCloud);
  const nomsInstalles = installes.map((m) => m.nom);
  const enTelechargement = telechargements.filter((t) => !t.fini).map((t) => t.nom);
  const versionsLocales = versions.liste.filter((v) => !estCloud(v));
  const versionsCloud = versions.liste.filter(estCloud);

  useEffect(() => {
    const touche = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", touche);
    return () => window.removeEventListener("keydown", touche);
  }, [onClose]);

  // Mémoire et disque du serveur : utilisés pour les alertes, sans être affichés
  useEffect(() => {
    fetchRessources().then(setRessources).catch(() => {});
  }, [telechargements.length]);

  // Recherche dans la bibliothèque au fil de la frappe
  useEffect(() => {
    const t = setTimeout(() => setRechercheAppliquee(recherche.trim()), 350);
    return () => clearTimeout(t);
  }, [recherche]);

  useEffect(() => {
    let actif = true;
    setBibliotheque({ charge: false, modeles: [], erreur: "" });
    fetchBibliotheque(tri, rechercheAppliquee)
      .then((d) => actif && setBibliotheque({ charge: true, modeles: d.modeles || [], erreur: d.erreur || "" }))
      .catch(() => actif && setBibliotheque({ charge: true, modeles: [], erreur: "Le serveur ne répond pas." }));
    return () => {
      actif = false;
    };
  }, [tri, rechercheAppliquee]);

  useEffect(() => {
    if (!choisi) return undefined;
    let actif = true;
    setVersions({ charge: false, liste: [], erreur: "" });
    fetchVersions(choisi)
      .then((d) => actif && setVersions({ charge: true, liste: d.versions || [], erreur: d.erreur || "" }))
      .catch(() => actif && setVersions({ charge: true, liste: [], erreur: "Le serveur ne répond pas." }));
    return () => {
      actif = false;
    };
  }, [choisi]);

  useEffect(() => {
    let actif = true;
    const suivre = () =>
      fetchTelechargements()
        .then((d) => {
          if (!actif) return;
          const liste = d.telechargements || [];
          setTelechargements(liste);
          for (const t of liste) {
            const cle = `${t.nom}-${t.debut}`;
            if (t.fini && !t.erreur && !signales.current.has(cle)) {
              signales.current.add(cle);
              rappel.current?.();
            }
          }
        })
        .catch(() => {});
    suivre();
    const minuteur = setInterval(suivre, 1500);
    return () => {
      actif = false;
      clearInterval(minuteur);
    };
  }, []);

  function avertissement(nom, taille) {
    if (estCloud({ nom })) {
      return (
        "Modèle cloud : il s'exécute sur les serveurs d'ollama.com, et non sur votre serveur. Le contenu de " +
        "vos rapports et de vos questions leur sera envoyé. Un compte ollama.com connecté à Ollama est " +
        "nécessaire. Installer quand même ?"
      );
    }
    const alertes = [];
    if (taille && ressources.disque && taille > ressources.disque) {
      alertes.push(
        `il occupe ${formatSize(taille)} alors qu'il ne reste que ${formatSize(ressources.disque)} d'espace disque : le téléchargement échouera probablement`
      );
    }
    if (taille && ressources.memoire && taille > ressources.memoire * 0.8) {
      alertes.push(
        `il dépasse la mémoire de ce serveur (${formatSize(ressources.memoire)}) : il risque de ne pas se charger, ou d'être extrêmement lent`
      );
    }
    return alertes.length ? `Attention : ${alertes.join(" ; ")}. Installer quand même ?` : "";
  }

  async function installer(nom, taille = 0) {
    const n = (nom || "").trim();
    if (!n) return;
    const alerte = avertissement(n, taille);
    if (alerte && !window.confirm(alerte)) return;
    setMessage("");
    try {
      const r = await installerModele(n);
      if (!r.ok) setMessage(r.erreur || "Installation impossible.");
      else if (n === saisie.trim()) setSaisie("");
    } catch {
      setMessage("Le serveur ne répond pas.");
    }
  }

  async function supprimer(nom) {
    if (!window.confirm(`Supprimer le modèle ${nom} ? Il faudra l'installer de nouveau pour l'utiliser.`)) return;
    setMessage("");
    try {
      const r = await supprimerModele(nom);
      if (!r.ok) setMessage(r.erreur || "Suppression impossible.");
      rappel.current?.();
    } catch {
      setMessage("Le serveur ne répond pas.");
    }
  }

  const installerSaisie = () =>
    installer(saisie, tailleSaisie.nom === saisie.trim() ? tailleSaisie.taille : 0);

  function listeInstalles(liste, cloud) {
    return (
      <div className="overflow-hidden rounded-lg border border-slate-200">
        <EnteteGroupe cloud={cloud}>
          {cloud ? "Cloud · exécutés sur ollama.com" : "Sur ce serveur · traitement local"}
        </EnteteGroupe>
        {liste.length === 0 ? (
          <p className="px-3 py-2 text-xs text-slate-500">
            {cloud ? "Aucun modèle cloud installé." : "Aucun modèle local installé."}
          </p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {liste.map((m) => (
              <li key={m.nom} className="flex items-center gap-3 px-3 py-2">
                <span className="min-w-0 flex-1 truncate text-sm font-medium text-slate-900">{m.nom}</span>
                {!cloud && m.taille ? (
                  <span className="shrink-0 text-xs tabular-nums text-slate-500">{formatSize(m.taille)}</span>
                ) : null}
                <button
                  type="button"
                  onClick={() => supprimer(m.nom)}
                  aria-label={`Supprimer ${m.nom}`}
                  title="Supprimer"
                  className="shrink-0 rounded-md p-1 text-slate-400 transition hover:bg-slate-100 hover:text-red-600"
                >
                  <IconTrash size={15} />
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    );
  }

  function ligneVersion(v) {
    const installe = nomsInstalles.includes(v.nom);
    const encours = enTelechargement.includes(v.nom);
    const disque = !v.cloud && v.taille && ressources.disque && v.taille > ressources.disque;
    const memoire = !v.cloud && v.taille && ressources.memoire && v.taille > ressources.memoire * 0.8;
    return (
      <div key={v.nom} className="flex items-center gap-2 px-3 py-1.5">
        <span className="min-w-0 flex-1 truncate text-sm text-slate-800">{v.nom}</span>
        {disque ? (
          <span className={`${BADGE} bg-red-50 text-red-700`}>Disque insuffisant</span>
        ) : memoire ? (
          <span className={`${BADGE} bg-amber-50 text-amber-700`}>Mémoire insuffisante</span>
        ) : null}
        {!v.cloud && v.taille > 0 && (
          <span className="shrink-0 text-xs tabular-nums text-slate-500">{formatSize(v.taille)}</span>
        )}
        {installe ? (
          <span className="shrink-0 text-xs font-medium text-emerald-700">Installé</span>
        ) : (
          <button type="button" disabled={encours} onClick={() => installer(v.nom, v.taille)} className={BOUTON}>
            {encours ? "En cours…" : "Installer"}
          </button>
        )}
      </div>
    );
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Modèles d'IA"
        onClick={(e) => e.stopPropagation()}
        className="flex max-h-[90vh] w-full max-w-4xl flex-col overflow-hidden rounded-xl bg-white shadow-xl"
      >
        <div className="flex shrink-0 items-center gap-3 border-b border-slate-200 px-5 py-3.5">
          <h2 className="min-w-0 flex-1 text-sm font-semibold text-slate-900">Modèles d'IA</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fermer"
            className="rounded-md p-1.5 text-slate-500 transition hover:bg-slate-100"
          >
            <IconX size={18} />
          </button>
        </div>

        <div className="min-h-0 flex-1 space-y-6 overflow-y-auto px-5 py-4">
          {message && (
            <p className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">{message}</p>
          )}

          <Section titre="Modèles installés">
            {installes.length === 0 ? (
              <p className="text-xs text-slate-500">Aucun modèle installé. Choisissez-en un ci-dessous pour activer l'IA.</p>
            ) : (
              <div className="grid gap-3 sm:grid-cols-2">
                {listeInstalles(installesLocaux, false)}
                {listeInstalles(installesCloud, true)}
              </div>
            )}
          </Section>

          {telechargements.length > 0 && (
            <Section titre="Installations">
              <ul className="space-y-2">
                {telechargements.map((t) => (
                  <li key={`${t.nom}-${t.debut}`} className="rounded-lg border border-slate-200 px-3 py-2">
                    <div className="flex items-center gap-2 text-xs">
                      {!t.fini && <IconLoader2 size={14} className="shrink-0 animate-spin text-indigo-600" />}
                      <span className="min-w-0 flex-1 truncate font-medium text-slate-900">{t.nom}</span>
                      <span className={t.erreur ? "text-red-700" : t.fini ? "text-emerald-700" : "text-slate-500"}>
                        {t.statut}
                        {!t.fini && t.pourcent ? ` · ${t.pourcent} %` : ""}
                      </span>
                    </div>
                    {!t.fini && (
                      <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full rounded-full bg-indigo-600 transition-[width] duration-500"
                          style={{ width: `${Math.max(2, t.pourcent || 0)}%` }}
                        />
                      </div>
                    )}
                    {t.erreur && <p className="mt-1 text-xs text-red-700">{t.erreur}</p>}
                  </li>
                ))}
              </ul>
            </Section>
          )}

          <Section
            titre="Installer un modèle"
            aide="Les versions locales s'exécutent sur votre serveur : rien ne sort de la machine, mais les plus grandes demandent beaucoup de mémoire, d'espace disque et idéalement une carte graphique. Les versions cloud s'exécutent sur les serveurs d'ollama.com, quelle que soit leur taille : le contenu de vos rapports leur est envoyé."
          >
            {/* Installation par nom, avec propositions de modèles puis de versions */}
            <div className="flex gap-2">
              <ChampSuggestions
                valeur={saisie}
                onValeur={setSaisie}
                avecVersions
                nomsInstalles={nomsInstalles}
                placeholder="Installer par nom : tapez par exemple qwen, puis choisissez une version"
                onChoisir={(item) => {
                  if (item.type === "modele") {
                    setSaisie(`${item.nom}:`);
                  } else {
                    setSaisie(item.nom);
                    setTailleSaisie({ nom: item.nom, taille: item.taille || 0 });
                  }
                }}
                onValider={() => saisie.trim() && !saisie.trim().endsWith(":") && installerSaisie()}
              />
              <button
                type="button"
                disabled={!saisie.trim() || saisie.trim().endsWith(":")}
                onClick={installerSaisie}
                className={BOUTON}
              >
                Installer
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-2 pt-1">
              {[
                ["recents", "Les plus récents"],
                ["populaires", "Les plus populaires"],
              ].map(([cle, libelle]) => (
                <button
                  key={cle}
                  type="button"
                  onClick={() => {
                    setTri(cle);
                    setChoisi("");
                  }}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                    tri === cle ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100"
                  }`}
                >
                  {libelle}
                </button>
              ))}
              {/* Recherche dans la bibliothèque, au fil de la frappe */}
              <div className="ml-auto w-56">
                <ChampSuggestions
                  compact
                  valeur={recherche}
                  onValeur={setRecherche}
                  nomsInstalles={nomsInstalles}
                  placeholder="Rechercher un modèle"
                  onChoisir={(item) => {
                    setRecherche(item.nom);
                    setChoisi(item.nom);
                  }}
                  onValider={(texte) => setRechercheAppliquee((texte || "").trim())}
                />
              </div>
              <a
                href="https://ollama.com/search"
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-800"
              >
                ollama.com <IconExternalLink size={12} />
              </a>
            </div>

            <div className="grid gap-3 md:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
              <div className="max-h-80 overflow-y-auto rounded-lg border border-slate-200">
                {!bibliotheque.charge && (
                  <p className="flex items-center gap-2 px-3 py-2 text-xs text-slate-500">
                    <IconLoader2 size={14} className="animate-spin" /> Chargement de la bibliothèque…
                  </p>
                )}
                {bibliotheque.erreur && <p className="px-3 py-2 text-xs text-red-700">{bibliotheque.erreur}</p>}
                {bibliotheque.charge && !bibliotheque.erreur && bibliotheque.modeles.length === 0 && (
                  <p className="px-3 py-2 text-xs text-slate-500">Aucun modèle trouvé.</p>
                )}
                {bibliotheque.modeles.map((nom) => (
                  <button
                    key={nom}
                    type="button"
                    onClick={() => setChoisi(nom)}
                    className={`block w-full truncate px-3 py-1.5 text-left text-sm transition ${
                      choisi === nom ? "bg-indigo-50 font-medium text-indigo-800" : "text-slate-800 hover:bg-slate-50"
                    }`}
                  >
                    {nom}
                  </button>
                ))}
              </div>

              <div className="space-y-3">
                {!choisi && (
                  <p className="rounded-lg border border-slate-200 px-3 py-2 text-xs text-slate-500">
                    Choisissez un modèle pour voir ses versions locales et cloud.
                  </p>
                )}
                {choisi && !versions.charge && (
                  <p className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs text-slate-500">
                    <IconLoader2 size={14} className="animate-spin" /> Versions de {choisi}…
                  </p>
                )}
                {choisi && versions.erreur && (
                  <p className="rounded-lg border border-red-200 px-3 py-2 text-xs text-red-700">{versions.erreur}</p>
                )}
                {choisi && versions.charge && !versions.erreur && (
                  <div className="grid gap-3 lg:grid-cols-2">
                    <div className="max-h-80 overflow-y-auto rounded-lg border border-slate-200">
                      <EnteteGroupe cloud={false}>Sur votre serveur</EnteteGroupe>
                      {versionsLocales.length === 0 ? (
                        <p className="px-3 py-2 text-xs text-slate-500">Aucune version locale : ce modèle n'existe qu'en cloud.</p>
                      ) : (
                        versionsLocales.map(ligneVersion)
                      )}
                    </div>
                    <div className="max-h-80 overflow-y-auto rounded-lg border border-sky-200">
                      <EnteteGroupe cloud>Cloud · exécutées sur ollama.com</EnteteGroupe>
                      {versionsCloud.length === 0 ? (
                        <p className="px-3 py-2 text-xs text-slate-500">Aucune version cloud pour ce modèle.</p>
                      ) : (
                        <>
                          <p className="border-b border-sky-100 px-3 py-1.5 text-[11px] leading-snug text-sky-800">
                            Données envoyées à ollama.com · compte ollama.com requis
                          </p>
                          {versionsCloud.map(ligneVersion)}
                        </>
                      )}
                    </div>
                  </div>
                )}
              </div>
            </div>
          </Section>
        </div>
      </div>
    </div>
  );
}
