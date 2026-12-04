import { useEffect, useRef, useState } from "react";
import { IconExternalLink, IconLoader2, IconTrash, IconX } from "@tabler/icons-react";
import {
  fetchBibliotheque,
  fetchTelechargements,
  fetchVersions,
  formatSize,
  installerModele,
  supprimerModele,
} from "../lib/api.js";

const BOUTON =
  "shrink-0 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-slate-700 disabled:opacity-40";

function Section({ titre, children, aide }) {
  return (
    <section className="space-y-2">
      <h3 className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{titre}</h3>
      {aide && <p className="text-xs leading-snug text-slate-500">{aide}</p>}
      {children}
    </section>
  );
}

export default function GestionModeles({ installes = [], onClose, onChange }) {
  const [tri, setTri] = useState("recents");
  const [bibliotheque, setBibliotheque] = useState({ charge: false, modeles: [], erreur: "" });
  const [choisi, setChoisi] = useState("");
  const [versions, setVersions] = useState({ charge: false, liste: [], erreur: "" });
  const [saisie, setSaisie] = useState("");
  const [telechargements, setTelechargements] = useState([]);

  const [message, setMessage] = useState("");
  const rappel = useRef(onChange);
  const signales = useRef(new Set());
  rappel.current = onChange;

  const nomsInstalles = installes.map((m) => m.nom);
  const enTelechargement = telechargements.filter((t) => !t.fini).map((t) => t.nom);

  // Fermeture avec Échap
  useEffect(() => {
    const touche = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", touche);
    return () => window.removeEventListener("keydown", touche);
  }, [onClose]);

  // Bibliothèque Ollama (plus récents / plus populaires)
  useEffect(() => {
    let actif = true;
    setBibliotheque({ charge: false, modeles: [], erreur: "" });
    fetchBibliotheque(tri)
      .then((d) => actif && setBibliotheque({ charge: true, modeles: d.modeles || [], erreur: d.erreur || "" }))
      .catch(() => actif && setBibliotheque({ charge: true, modeles: [], erreur: "Le serveur ne répond pas." }));
    return () => {
      actif = false;
    };
  }, [tri]);

  // Versions (tailles) du modèle choisi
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

  // Suivi des téléchargements ; la liste des modèles installés est rafraîchie à chaque fin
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

  async function installer(nom) {
    const n = (nom || "").trim();
    if (!n) return;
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
    if (!window.confirm(`Supprimer le modèle ${nom} ? Il faudra le télécharger de nouveau pour l'utiliser.`)) return;
    setMessage("");
    try {
      const r = await supprimerModele(nom);
      if (!r.ok) setMessage(r.erreur || "Suppression impossible.");
      rappel.current?.();
    } catch {
      setMessage("Le serveur ne répond pas.");
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"

        aria-label="Modèles d'IA"
        onClick={(e) => e.stopPropagation()}
        className="flex max-h-[88vh] w-full max-w-2xl flex-col overflow-hidden rounded-xl bg-white shadow-xl"
      >
        <div className="flex shrink-0 items-center gap-3 border-b border-slate-200 px-5 py-3.5">
          <div className="min-w-0 flex-1">
            <h2 className="text-sm font-semibold text-slate-900">Modèles d'IA</h2>
            <p className="text-xs text-slate-500">Installés sur votre serveur, exécutés localement.</p>
          </div>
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
              <p className="text-xs text-slate-500">
                Aucun modèle installé. Choisissez-en un ci-dessous pour activer l'IA.
              </p>
            ) : (
              <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                {installes.map((m) => (

                  <li key={m.nom} className="flex items-center gap-3 px-3 py-2">
                    <span className="min-w-0 flex-1 truncate text-sm font-medium text-slate-900">{m.nom}</span>
                    {m.taille ? <span className="shrink-0 text-xs text-slate-500">{formatSize(m.taille)}</span> : null}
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
            aide="Avec 16 Go de mémoire, préférez les versions jusqu'à environ 9 milliards de paramètres (4b, 8b, 9b…). Les versions plus grandes sont plus performantes mais demandent davantage de mémoire et sont plus lentes."
          >
            <form
              className="flex gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                installer(saisie);
              }}
            >
              <input
                type="text"
                value={saisie}
                onChange={(e) => setSaisie(e.target.value)}
                placeholder="Nom du modèle, par exemple qwen3.5:9b"
                className="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
              />

              <button type="submit" disabled={!saisie.trim()} className={BOUTON}>
                Installer
              </button>
            </form>

            <div className="flex items-center gap-1 pt-1">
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
              <a
                href="https://ollama.com/search"
                target="_blank"
                rel="noreferrer"
                className="ml-auto inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-800"
              >
                ollama.com <IconExternalLink size={12} />
              </a>

            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="max-h-64 overflow-y-auto rounded-lg border border-slate-200">
                {!bibliotheque.charge && (
                  <p className="flex items-center gap-2 px-3 py-2 text-xs text-slate-500">
                    <IconLoader2 size={14} className="animate-spin" /> Chargement de la bibliothèque…
                  </p>
                )}
                {bibliotheque.erreur && <p className="px-3 py-2 text-xs text-red-700">{bibliotheque.erreur}</p>}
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

              <div className="max-h-64 overflow-y-auto rounded-lg border border-slate-200">
                {!choisi && <p className="px-3 py-2 text-xs text-slate-500">Choisissez un modèle pour voir ses versions.</p>}
                {choisi && !versions.charge && (
                  <p className="flex items-center gap-2 px-3 py-2 text-xs text-slate-500">
                    <IconLoader2 size={14} className="animate-spin" /> Versions de {choisi}…
                  </p>
                )}
                {choisi && versions.erreur && <p className="px-3 py-2 text-xs text-red-700">{versions.erreur}</p>}

                {choisi && versions.charge && !versions.erreur && versions.liste.length === 0 && (
                  <p className="px-3 py-2 text-xs text-slate-500">Aucune version locale disponible.</p>
                )}
                {versions.liste.map((v) => {
                  const installe = nomsInstalles.includes(v);
                  const encours = enTelechargement.includes(v);
                  return (
                    <div key={v} className="flex items-center gap-2 px-3 py-1.5">
                      <span className="min-w-0 flex-1 truncate text-sm text-slate-800">{v}</span>
                      {installe ? (
                        <span className="shrink-0 text-xs font-medium text-emerald-700">Installé</span>
                      ) : (
                        <button type="button" disabled={encours} onClick={() => installer(v)} className={BOUTON}>
                          {encours ? "En cours…" : "Installer"}
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          </Section>
        </div>
      </div>
    </div>
  );
}
