import { useEffect, useState } from "react";
import { IconCheck, IconLoader2 } from "@tabler/icons-react";
import Logo from "./Logo.jsx";
import { fetchProgression, formatDuree } from "../lib/api.js";

// Jalons affichés sous la barre : (nom, pourcentage à partir duquel le jalon commence)
const JALONS = [
  ["Lecture", 5],
  ["Société", 20],
  ["États financiers", 35],
  ["Ratios", 60],
  ["Points clés", 68],
  ["Mise en page", 88],
];

export default function ProgressCard({ startedAt, modeleIa, session, fichier = false }) {
  const [now, setNow] = useState(Date.now());
  const [prog, setProg] = useState(null); // { type, etape, pourcent, cible, ecoule, recuLe }

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    let actif = true;
    const interroger = () =>
      fetchProgression(session)
        .then((p) => {
          if (actif && p.actif) setProg({ ...p, recuLe: Date.now() });
        })
        .catch(() => {});
    interroger();
    const t = setInterval(interroger, 1500);
    return () => {
      actif = false;
      clearInterval(t);
    };
  }, [session]);

  const total = startedAt ? (now - startedAt) / 1000 : 0;

  // Réflexion de l'IA (question, demande à interpréter) : carte simple, sans étapes
  if (prog?.type === "reflexion" || (!prog && !fichier)) {
    return (
      <div className="flex animate-fade-in gap-3">
        <Logo size="sm" />
        <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm shadow-sm">
          <IconLoader2 size={16} className="shrink-0 animate-spin text-[var(--marque,#4f46e5)]" />
          <span className="font-medium text-slate-900">
            {prog?.etape || "Pilou réfléchit à votre demande"}
          </span>
          <span className="tabular-nums text-slate-500">· {formatDuree(total)}</span>
        </div>
      </div>
    );
  }

  const base = prog?.pourcent ?? 0;
  let pourcent;
  if (prog) {
    const t = prog.ecoule + (now - prog.recuLe) / 1000;
    pourcent = base + (prog.cible - base) * 0.9 * (1 - Math.exp(-t / 40));
  } else {
    pourcent = Math.min(1.5, total / 10);
  }
  const etape = !prog
    ? "Envoi du document"
    : prog.etape === "Rédaction des points clés" && modeleIa
      ? `Rédaction des points clés avec ${modeleIa}`
      : prog.etape;
  const courant = JALONS.reduce((i, [, p], k) => (base >= p ? k : i), -1);
  const affiche = Math.floor(pourcent);

  return (
    <div className="flex animate-fade-in gap-3">
      <Logo size="sm" />
      <div className="min-w-0 flex-1 rounded-xl border border-slate-200 bg-white px-4 py-3.5 shadow-sm">
        <div className="flex items-center gap-2 text-sm">
          <IconLoader2 size={16} className="shrink-0 animate-spin text-[var(--marque,#4f46e5)]" />
          <span className="min-w-0 flex-1 truncate font-medium text-slate-900">{etape}</span>
          <span className="shrink-0 tabular-nums text-slate-500">
            {affiche} % · {formatDuree(total)}
          </span>
        </div>
        <div
          className="mt-3 h-1.5 overflow-hidden rounded-full bg-slate-100"
          role="progressbar"
          aria-label="Avancement de l'analyse"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={affiche}
        >
          <div
            className="h-full rounded-full bg-[var(--marque,#4f46e5)] transition-[width] duration-700 ease-out"
            style={{ width: `${Math.max(2, pourcent)}%` }}
          />
        </div>
        <ol className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5">
          {JALONS.map(([nom], k) => {
            const fait = k < courant;
            const enCours = k === courant;
            return (
              <li
                key={nom}
                className={`flex items-center gap-1.5 text-xs ${
                  fait ? "text-slate-700" : enCours ? "font-medium text-indigo-700" : "text-slate-400"
                }`}
              >
                <span
                  className={`flex h-4 w-4 items-center justify-center rounded-full ${
                    fait ? "bg-emerald-500 text-white" : enCours ? "bg-indigo-50 ring-1 ring-indigo-300" : "bg-slate-100"
                  }`}
                >
                  {fait && <IconCheck size={10} stroke={3} />}
                  {enCours && <span className="h-1.5 w-1.5 rounded-full bg-indigo-600" />}
                </span>
                {nom}
              </li>
            );
          })}
        </ol>
      </div>
    </div>
  );
}
