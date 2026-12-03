import { useRef } from "react";
import { IconFileUpload } from "@tabler/icons-react";
import Logo from "./Logo.jsx";

const ETAPES = [
  ["Extraction", "Compte de résultat, bilan et flux de trésorerie"],
  ["Ratios", "Rentabilité, liquidité, solvabilité et valorisation"],
  ["Livrables", "Synthèse PDF, aperçu PNG et tableau Excel"],
];

export default function EmptyState({ onFile }) {
  const input = useRef(null);

  return (
    <div className="mx-auto flex max-w-xl animate-fade-in flex-col items-center px-6 pb-10 pt-[10vh] text-center">
      <Logo size="lg" />
      <h1 className="mt-5 text-2xl font-semibold tracking-tight text-slate-900">
        Analyse d'un rapport annuel
      </h1>
      <p className="mt-2 text-[15px] leading-relaxed text-slate-600">
        Déposez le rapport annuel d'une société cotée. Pilou extrait les états financiers,
        calcule les ratios clés et produit une synthèse investisseur d'une page.
      </p>

      <button
        type="button"
        onClick={() => input.current?.click()}
        className="mt-8 flex w-full flex-col items-center gap-2 rounded-xl border border-dashed border-slate-300 bg-slate-50 px-6 py-8 transition hover:border-slate-400 hover:bg-slate-100"
      >
        <IconFileUpload size={28} stroke={1.5} className="text-slate-500" />
        <span className="text-sm font-medium text-slate-900">
          Déposez un PDF ou parcourez vos fichiers
        </span>
        <span className="text-xs text-slate-500">
          10-K · Document d'enregistrement universel · Geschäftsbericht · 50 Mo max.
        </span>
      </button>
      <input
        ref={input}
        type="file"
        accept=".pdf,application/pdf"
        className="hidden"
        onChange={(e) => {
          onFile(e.target.files?.[0]);
          e.target.value = "";
        }}
      />

      <div className="mt-8 grid w-full gap-3 text-left sm:grid-cols-3">
        {ETAPES.map(([titre, detail]) => (
          <div key={titre} className="rounded-lg border border-slate-200 p-3">
            <p className="text-xs font-semibold text-slate-900">{titre}</p>
            <p className="mt-1 text-xs leading-snug text-slate-500">{detail}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
