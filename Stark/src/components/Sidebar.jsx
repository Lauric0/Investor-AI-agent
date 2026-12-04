import { useState } from "react";
import {
  IconAdjustmentsHorizontal,
  IconChevronDown,
  IconMessage,
  IconPlus,
  IconTrash,
  IconX,
} from "@tabler/icons-react";
import Logo from "./Logo.jsx";
import { formatSize, libelleStyle } from "../lib/api.js";
import { dateConversation, logoDe, titreConversation } from "../lib/historique.js";

const CHAMP =
  "w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-800 outline-none transition " +
  "focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 disabled:bg-slate-100 disabled:text-slate-400";

const ORIGINES = {
  logo: "Logo officiel (Wikidata)",
  pdf: "Couleurs lues dans le PDF",
  imposees: "Couleurs choisies",
  defaut: "Aucune couleur trouvée : couleurs par défaut",
};

function Reglage({ libelle, aide, children }) {
  return (
    <label className="block">
      <span className="mb-1 block text-[11px] font-medium text-slate-500">{libelle}</span>
      {children}
      {aide && <span className="mt-1 block truncate text-[11px] text-slate-500">{aide}</span>}
    </label>

  );
}

function Pastilles({ couleurs = [] }) {
  return (
    <span className="flex items-center gap-1">
      {couleurs.map((c) => (
        <span key={c} title={c} className="h-4 w-4 rounded-full ring-1 ring-slate-300" style={{ background: c }} />
      ))}
    </span>
  );
}

function CouleursEntreprise({ couleurs, onCouleurs, apercu }) {
  return (
    <div className="space-y-2 rounded-lg border border-slate-200 bg-white px-2.5 py-2">
      <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-700">
        <input
          type="checkbox"
          checked={couleurs.auto}
          onChange={(e) => onCouleurs({ auto: e.target.checked })}
          className="h-3.5 w-3.5 accent-indigo-600"
        />
        Couleurs du logo (recherché en ligne)
      </label>

      {couleurs.auto ? (
        apercu ? (
          <div className="flex items-center gap-2.5">
            {apercu.logo && (
              <img
                src={apercu.logo}

                alt="Logo de l'entreprise"
                title={apercu.fichier || ""}
                className="h-8 max-w-[76px] shrink-0 rounded bg-white object-contain p-0.5 ring-1 ring-slate-200"
                onError={(e) => {
                  e.currentTarget.style.display = "none";
                }}
              />
            )}
            <div className="min-w-0 flex-1">
              <Pastilles couleurs={apercu.couleurs} />
              <p className="mt-0.5 truncate text-[11px] text-slate-500">{ORIGINES[apercu.source] || ""}</p>
            </div>
            {apercu.couleurs?.length > 0 && apercu.source !== "defaut" && (
              <button
                type="button"
                onClick={() =>
                  onCouleurs({
                    auto: false,
                    principale: apercu.couleurs[0],
                    secondaire: apercu.couleurs[1] || apercu.couleurs[0],
                  })
                }
                className="shrink-0 rounded-md px-1.5 py-0.5 text-[11px] font-medium text-indigo-700 transition hover:bg-indigo-50"
              >
                Ajuster
              </button>
            )}
          </div>
        ) : (
          <p className="text-[11px] leading-snug text-slate-500">Le logo sera recherché au lancement de l'analyse.</p>
        )
      ) : (

        <div className="flex items-center gap-4">
          {[["principale", "Principale"], ["secondaire", "Secondaire"]].map(([cle, libelle]) => (
            <label key={cle} className="flex cursor-pointer items-center gap-1.5 text-xs text-slate-600">
              <input
                type="color"
                value={couleurs[cle]}
                onChange={(e) => onCouleurs({ [cle]: e.target.value })}
                aria-label={`Couleur ${libelle.toLowerCase()}`}
                className="h-5 w-7 cursor-pointer rounded border border-slate-300 bg-white p-0"
              />
              {libelle}
            </label>
          ))}
        </div>
      )}
    </div>
  );
}

function Discussion({ conversation, active, enCours, onOpen, onDelete }) {
  const logo = logoDe(conversation);
  return (
    <div
      className={`group flex items-center gap-1 rounded-lg transition ${
        active ? "bg-white shadow-sm ring-1 ring-slate-200" : "hover:bg-slate-100"
      }`}
    >
      <button
        type="button"
        onClick={() => onOpen(conversation.id)}
        aria-current={active ? "page" : undefined}
        className="flex min-w-0 flex-1 items-start gap-2.5 px-2.5 py-2 text-left"

      >
        {logo ? (
          <img
            src={logo}
            alt=""
            className="mt-0.5 h-5 w-7 shrink-0 rounded bg-white object-contain ring-1 ring-slate-200"
            onError={(e) => {
              e.currentTarget.style.display = "none";
            }}
          />
        ) : (
          <IconMessage size={15} className="mt-0.5 shrink-0 text-slate-400" />
        )}
        <span className="min-w-0">
          <span className="block truncate text-sm font-medium text-slate-900">{titreConversation(conversation)}</span>
          <span className={`block text-xs ${enCours ? "text-amber-700" : "text-slate-500"}`}>
            {enCours ? "En cours…" : dateConversation(conversation.maj)}
          </span>
        </span>
      </button>
      <button
        type="button"
        onClick={() => onDelete(conversation.id)}
        aria-label="Supprimer la discussion"
        title="Supprimer"
        className="mr-1.5 shrink-0 rounded-md p-1 text-slate-400 transition hover:bg-slate-200 hover:text-red-600 md:opacity-0 md:group-hover:opacity-100 md:focus:opacity-100"
      >
        <IconTrash size={14} />
      </button>
    </div>
  );
}


export default function Sidebar({
  open, onClose, onNew, historique, courante, enCoursIds = [], onOpen, onDelete,
  ia, modeleIa, onModeleIa, styles, style, onStyle, couleurs, onCouleurs, apercuCouleurs = null,
  onGererModeles = () => {},
}) {
  const [reglagesOuverts, setReglagesOuverts] = useState(false);
  const descriptionStyle =
    style === "tous" ? "Un rapport par style" : styles.find((s) => s.nom === style)?.description;
  const avecCouleurs =
    (style === "entreprise" || style === "tous") && styles.some((s) => s.nom === "entreprise");
  const resumeReglages = [modeleIa || "aucun modèle", libelleStyle(style)].filter(Boolean).join(" · ");

  return (
    <>
      {open && <div className="fixed inset-0 z-30 bg-slate-900/40 md:hidden" onClick={onClose} aria-hidden="true" />}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-72 shrink-0 flex-col border-r border-slate-200 bg-slate-50 transition-transform md:static md:translate-x-0 ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-14 shrink-0 items-center gap-2.5 border-b border-slate-200 px-4">
          <Logo />
          <div className="min-w-0">
            <p className="text-sm font-semibold text-slate-900">Pilou</p>
            <p className="text-xs text-slate-500">Analyse financière</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fermer le panneau"
            className="ml-auto rounded-md p-1.5 text-slate-500 hover:bg-slate-200 md:hidden"

          >
            <IconX size={18} />
          </button>
        </div>

        <div className="shrink-0 p-3">
          <button
            type="button"
            onClick={onNew}
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 transition hover:bg-slate-100"
          >
            <IconPlus size={16} /> Nouvelle analyse
          </button>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto px-3 pb-3">
          <h2 className="px-2.5 pb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500">Historique</h2>
          {historique.length === 0 ? (
            <p className="px-2.5 text-xs text-slate-500">Vos analyses apparaîtront ici.</p>
          ) : (
            <div className="space-y-1">
              {historique.map((c) => (
                <Discussion
                  key={c.id}
                  conversation={c}
                  active={c.id === courante}
                  enCours={enCoursIds.includes(c.id)}
                  onOpen={onOpen}
                  onDelete={onDelete}
                />
              ))}
            </div>

          )}
        </div>

        <div className="shrink-0 border-t border-slate-200 bg-slate-50">
          <button
            type="button"
            onClick={() => setReglagesOuverts((o) => !o)}
            aria-expanded={reglagesOuverts}
            className="flex w-full items-center gap-2.5 px-4 py-2.5 text-left transition hover:bg-slate-100"
          >
            <IconAdjustmentsHorizontal size={16} className="shrink-0 text-slate-500" />
            <span className="min-w-0 flex-1">
              <span className="block text-xs font-semibold text-slate-700">Réglages de la discussion</span>
              <span className="block truncate text-[11px] text-slate-500">{resumeReglages}</span>
            </span>
            <IconChevronDown
              size={16}
              className={`shrink-0 text-slate-400 transition-transform ${reglagesOuverts ? "rotate-180" : ""}`}
            />
          </button>

          {reglagesOuverts && (
            <div className="space-y-2.5 px-4 pb-3">
              <Reglage
                libelle="Modèle d'IA"
                aide={/cloud/i.test(modeleIa || "") ? "Modèle cloud : traitement sur les serveurs d'ollama.com" : ""}
              >
                <select
                  value={modeleIa}
                  onChange={(e) => onModeleIa(e.target.value)}
                  disabled={ia.modeles.length === 0}
                  className={CHAMP}
                >
                  {ia.modeles.length === 0 && (
                    <option value="">{ia.charge ? "Aucun modèle installé" : "Chargement…"}</option>

                  )}
                  {ia.modeles.map((m) => (
                    <option key={m.nom} value={m.nom}>
                      {m.nom}
                      {m.taille ? ` (${formatSize(m.taille)})` : ""}
                    </option>
                  ))}
                </select>
              </Reglage>
              <button
                type="button"
                onClick={onGererModeles}
                className="-mt-1 text-xs font-medium text-indigo-700 transition hover:text-indigo-900 hover:underline"
              >
                Gérer les modèles d'IA…
              </button>
              <Reglage libelle="Style du rapport" aide={descriptionStyle}>
                <select
                  value={style}
                  onChange={(e) => onStyle(e.target.value)}
                  disabled={styles.length === 0}
                  className={CHAMP}
                >
                  {styles.length === 0 && <option value="">Chargement…</option>}
                  {styles.map((s) => (
                    <option key={s.nom} value={s.nom}>
                      {libelleStyle(s.nom)}
                    </option>
                  ))}
                  {styles.length > 1 && <option value="tous">Tous les styles</option>}
                </select>
              </Reglage>

              {avecCouleurs && couleurs && (
                <CouleursEntreprise couleurs={couleurs} onCouleurs={onCouleurs} apercu={apercuCouleurs} />
              )}
            </div>
          )}
        </div>

        <div className="flex shrink-0 items-center gap-2 border-t border-slate-200 px-4 py-2.5 text-xs text-slate-500">
          <span
            className={`h-2 w-2 shrink-0 rounded-full ${
              !ia.disponible ? "bg-red-500" : ia.modeles.length ? "bg-emerald-500" : "bg-amber-500"
            }`}
          />
          {!ia.disponible ? (
            "Ollama injoignable"
          ) : ia.modeles.length ? (
            "Ollama connecté · traitement local"
          ) : (
            <button type="button" onClick={onGererModeles} className="font-medium text-amber-700 hover:underline">
              Aucun modèle installé · en installer un
            </button>
          )}
        </div>
      </aside>
    </>
  );
}
