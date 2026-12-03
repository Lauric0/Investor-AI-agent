import { useEffect } from "react";
import { IconDownload, IconFileTypePdf, IconPhoto, IconX } from "@tabler/icons-react";
import { downloadUrl } from "../lib/api.js";

export default function FilePreview({ file, onClose }) {
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [onClose]);

  const Icon = file.type === "pdf" ? IconFileTypePdf : IconPhoto;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/70 p-4 backdrop-blur-sm"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label={`Aperçu de ${file.name}`}
    >
      <div
        className="flex max-h-full w-full max-w-5xl animate-fade-in flex-col overflow-hidden rounded-xl bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2.5 border-b border-slate-200 px-4 py-3">
          <Icon size={18} className="text-slate-500" />
          <p className="flex-1 truncate text-sm font-medium text-slate-900">{file.name}</p>

          <a
            href={downloadUrl(file.url)}
            download={file.name}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-medium text-white transition hover:bg-slate-700"
          >
            <IconDownload size={16} /> Télécharger
          </a>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fermer l'aperçu"
            className="rounded-lg p-1.5 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900"
          >
            <IconX size={18} />
          </button>
        </div>

        <div className="flex-1 overflow-auto bg-slate-100 p-4">
          {file.type === "image" ? (
            <img src={file.url} alt={file.name} className="mx-auto max-h-[80vh] rounded-md bg-white shadow" />
          ) : (
            <iframe src={file.url} title={file.name} className="h-[80vh] w-full rounded-md bg-white" />
          )}
        </div>
      </div>
    </div>
  );
}