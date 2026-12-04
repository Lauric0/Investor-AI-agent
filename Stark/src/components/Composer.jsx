import { useEffect, useRef } from "react";
import { IconArrowUp, IconFileTypePdf, IconPaperclip, IconPencil, IconX } from "@tabler/icons-react";
import { formatSize } from "../lib/api.js";

export default function Composer({
  text, onText, file, onAttach, onRemove, onSend, busy, error, editing, onCancelEdit, resume,
}) {
  const fileInput = useRef(null);
  const zone = useRef(null);

  useEffect(() => {
    const el = zone.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
  }, [text]);

  useEffect(() => {
    if (editing) zone.current?.focus();
  }, [editing]);

  return (
    <div className="shrink-0 border-t border-slate-200 bg-white">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onSend();
        }}
        className="mx-auto max-w-3xl px-4 py-4 md:px-6"
      >
        {editing && (
          <div className="mb-2 flex items-center gap-2 rounded-lg bg-indigo-50 px-3 py-2 text-xs text-indigo-900">
            <IconPencil size={14} className="shrink-0" />
            <span className="flex-1">
              Modification de la demande : l'analyse sera relancée sur le même document.
            </span>
            <button type="button" onClick={onCancelEdit} className="font-medium hover:underline">
              Annuler
            </button>
          </div>
        )}

        <div className="rounded-xl border border-slate-300 bg-white shadow-sm transition focus-within:border-slate-400 focus-within:ring-4 focus-within:ring-slate-100">
          {file && (
            <div className="border-b border-slate-100 px-3 py-2">
              <span className="inline-flex max-w-full items-center gap-2 rounded-md bg-slate-100 px-2.5 py-1 text-sm text-slate-700">
                <IconFileTypePdf size={16} className="shrink-0 text-red-600" />
                <span className="truncate">{file.name}</span>
                <span className="shrink-0 text-xs text-slate-500">{formatSize(file.size)}</span>
                <button
                  type="button"
                  onClick={onRemove}
                  aria-label="Retirer le fichier"
                  className="ml-0.5 rounded p-0.5 text-slate-500 hover:bg-slate-200 hover:text-slate-900"
                >
                  <IconX size={14} />
                </button>
              </span>
            </div>
          )}

          <textarea
            ref={zone}
            rows={1}
            value={text}
            onChange={(e) => onText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                onSend();
              }
            }}
            placeholder={
              file
                ? "Précisions éventuelles (facultatif)"
                : "Posez une question, demandez une autre version ou joignez un rapport annuel"
            }
            aria-label="Demande"
            className="block max-h-[200px] w-full resize-none bg-transparent px-4 pb-1 pt-3 text-[15px] leading-6 text-slate-900 outline-none placeholder:text-slate-400"
          />

          <div className="flex items-center gap-2 px-2 pb-2">
            <button
              type="button"
              onClick={() => fileInput.current?.click()}
              className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-sm text-slate-600 transition hover:bg-slate-100 hover:text-slate-900"
            >
              <IconPaperclip size={16} /> Joindre un PDF
            </button>
            <input
              ref={fileInput}
              type="file"
              accept=".pdf,application/pdf"
              className="hidden"
              onChange={(e) => {
                onAttach(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
            <div className="ml-auto flex min-w-0 items-center gap-3">
              <span className="hidden truncate text-xs text-slate-500 sm:block">{resume}</span>
              <button
                type="submit"
                aria-label="Envoyer"
                className={`inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--marque,#0f172a)] text-white transition hover:opacity-90 ${
                  busy ? "cursor-wait opacity-50" : ""
                }`}
              >
                <IconArrowUp size={18} />
              </button>
            </div>
          </div>
        </div>

        <p className={`mt-2 text-xs ${error ? "text-red-600" : "text-slate-400"}`}>
          {error || "Entrée pour envoyer · Maj + Entrée pour un saut de ligne · chiffres extraits à vérifier"}
        </p>
      </form>
    </div>
  );
}