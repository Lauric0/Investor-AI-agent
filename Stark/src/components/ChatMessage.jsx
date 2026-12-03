import { useState } from "react";
import {
  IconAlertTriangle,
  IconCheck,
  IconCopy,
  IconFileTypePdf,
  IconPencil,
  IconRefresh,
} from "@tabler/icons-react";
import FileCard from "./FileCard.jsx";
import Logo from "./Logo.jsx";
import { formatDuree, formatSize, libelleStyle } from "../lib/api.js";

function Action({ icon: Icon, label, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-xs font-medium text-slate-500 transition hover:bg-slate-100 hover:text-slate-900"
    >
      <Icon size={14} /> {label}
    </button>
  );
}

function useCopie(texte) {
  const [copie, setCopie] = useState(false);
  const copier = () =>
    navigator.clipboard?.writeText(texte ?? "").then(() => {
      setCopie(true);
      setTimeout(() => setCopie(false), 1500);
    });

  return [copie, copier];
}

export default function ChatMessage({ message, busy, onPreview, onEdit, onRegenerate, canRegenerate }) {
  const [copie, copier] = useCopie(message.text);

  if (message.role === "user") {
    return (
      <div className="group flex animate-fade-in flex-col items-end gap-1.5">
        {message.attachment && (
          <span className="inline-flex max-w-[80%] items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700">
            <IconFileTypePdf size={16} className="shrink-0 text-red-600" />
            <span className="truncate">{message.attachment.name}</span>
            <span className="shrink-0 text-xs text-slate-400">{formatSize(message.attachment.size)}</span>
          </span>
        )}
        {message.text && (
          <div className="max-w-[80%] whitespace-pre-wrap rounded-2xl bg-slate-100 px-4 py-2.5 text-[15px] leading-relaxed text-slate-900">
            {message.text}
          </div>
        )}
        {!busy && (
          <div className="flex gap-1 opacity-100 transition md:opacity-0 md:group-hover:opacity-100 md:focus-within:opacity-100">
            <Action icon={IconPencil} label="Modifier" onClick={() => onEdit(message)} />
            {message.text && (
              <Action icon={copie ? IconCheck : IconCopy} label={copie ? "Copié" : "Copier"} onClick={copier} />
            )}
          </div>
        )}
      </div>
    );
  }


  const meta = message.meta;
  const details = meta
    ? [
        meta.modele_ia,
        meta.styles?.map(libelleStyle).join(", "),
        meta.duree != null ? formatDuree(meta.duree) : "",
      ].filter(Boolean).join(" · ")
    : "";

  return (
    <div className="flex animate-fade-in gap-3">
      <Logo size="sm" />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-x-2">
          <span className="text-sm font-semibold text-slate-900">Pilou</span>
          {details && <span className="text-xs text-slate-500">{details}</span>}
        </div>

        {message.error ? (
          <div className="mt-2 flex gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm leading-relaxed text-red-800">
            <IconAlertTriangle size={18} className="mt-0.5 shrink-0" />
            <p className="whitespace-pre-wrap">{message.text}</p>
          </div>
        ) : (
          <p className="mt-1.5 whitespace-pre-wrap text-[15px] leading-relaxed text-slate-700">
            {message.text}
          </p>
        )}

        {message.files.length > 0 && (
          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3">

            {message.files.map((f) => (
              <FileCard key={f.url} file={f} onPreview={onPreview} />
            ))}
          </div>
        )}

        <div className="mt-3 flex gap-1">
          {canRegenerate && (
            <Action icon={IconRefresh} label="Régénérer" onClick={() => onRegenerate(message)} />
          )}
          <Action icon={copie ? IconCheck : IconCopy} label={copie ? "Copié" : "Copier"} onClick={copier} />
        </div>
      </div>
    </div>
  );
}