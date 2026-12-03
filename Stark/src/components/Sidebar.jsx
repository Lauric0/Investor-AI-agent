import { IconCheck, IconFileTypePdf, IconPlus, IconX } from "@tabler/icons-react";
import Logo from "./Logo.jsx";
import { formatSize, libelleStyle } from "../lib/api.js";

function Section({ titre, aide, children }) {
  return (
    <section>
      <h2 className="px-2.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">{titre}</h2>
      {aide && <p className="mt-1 px-2.5 text-xs leading-snug text-slate-500">{aide}</p>}
      <div className="mt-2 space-y-1">{children}</div>
    </section>
  );
}

function Option({ selected, onClick, label, detail }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={selected}
      className={`flex w-full items-start gap-2.5 rounded-lg px-2.5 py-2 text-left transition ${
        selected ? "bg-white shadow-sm ring-1 ring-slate-200" : "hover:bg-slate-100"
      }`}
    >
      <span
        className={`mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full border ${
          selected ? "border-indigo-600 bg-indigo-600 text-white" : "border-slate-300 bg-white"
        }`}
      >
        {selected && <IconCheck size={11} stroke={3} />}
      </span>
      <span className="min-w-0">
        <span className="block truncate text-sm font-medium text-slate-900">{label}</span>
        {detail && <span className="block truncate text-xs text-slate-500">{detail}</span>}
      </span>
    </button>
  );
}

export default function Sidebar({
  open, onClose, onNew, ia, modeleIa, onModeleIa, styles, style, onStyle, documentNom,
}) {
  return (
    <>
      {open && (
        <div className="fixed inset-0 z-30 bg-slate-900/40 md:hidden" onClick={onClose} aria-hidden="true" />
      )}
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
            aria-label="Fermer les réglages"
            className="ml-auto rounded-md p-1.5 text-slate-500 hover:bg-slate-200 md:hidden"
          >
            <IconX size={18} />
          </button>
        </div>

        <div className="p-3">
          <button
            type="button"
            onClick={onNew}
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 transition hover:bg-slate-100"
          >
            <IconPlus size={16} /> Nouvelle analyse
          </button>
        </div>

        <div className="flex-1 space-y-6 overflow-y-auto px-3 pb-4">
          <Section titre="Modèle d'IA" aide="Rédige les points clés et aide à lire les tableaux.">
            {!ia.charge && <p className="px-2.5 text-xs text-slate-500">Chargement…</p>}
            {ia.charge && ia.modeles.length === 0 && (
              <p className="px-2.5 text-xs text-slate-500">
                Aucun modèle trouvé. Vérifiez qu'Ollama est démarré.
              </p>
            )}
            {ia.modeles.map((m) => (
              <Option
                key={m.nom}
                selected={m.nom === modeleIa}
                onClick={() => onModeleIa(m.nom)}
                label={m.nom}
                detail={m.taille ? formatSize(m.taille) : ""}
              />
            ))}
          </Section>

          <Section titre="Style du rapport">
            {styles.map((s) => (
              <Option
                key={s.nom}
                selected={s.nom === style}
                onClick={() => onStyle(s.nom)}
                label={libelleStyle(s.nom)}
                detail={s.description}
              />
            ))}
            {styles.length > 1 && (
              <Option
                selected={style === "tous"}
                onClick={() => onStyle("tous")}
                label="Tous les styles"
                detail="Un rapport par style"
              />
            )}
          </Section>

          {documentNom && (
            <Section titre="Document">
              <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2">
                <IconFileTypePdf size={18} className="shrink-0 text-red-600" />
                <span className="truncate text-sm text-slate-800" title={documentNom}>
                  {documentNom}
                </span>
              </div>
            </Section>
          )}
        </div>

        <div className="flex items-center gap-2 border-t border-slate-200 px-4 py-3 text-xs text-slate-500">
          <span className={`h-2 w-2 rounded-full ${ia.disponible ? "bg-emerald-500" : "bg-red-500"}`} />
          {ia.disponible ? "Ollama connecté · traitement local" : "Ollama injoignable"}
        </div>
      </aside>
    </>
  );
}
