import {
  IconDownload,
  IconEye,
  IconFile,
  IconFileSpreadsheet,
  IconFileTypePdf,
  IconPhoto,
} from "@tabler/icons-react";
import { downloadUrl } from "../lib/api.js";

const TYPES = {
  image: { Icon: IconPhoto, label: "Aperçu PNG", color: "text-indigo-600" },
  pdf: { Icon: IconFileTypePdf, label: "Rapport PDF", color: "text-red-600" },
  excel: { Icon: IconFileSpreadsheet, label: "Ratios Excel", color: "text-emerald-600" },
};
const PREVIEWABLE = new Set(["image", "pdf"]);

export default function FileCard({ file, onPreview }) {
  const { Icon, label, color } =
    TYPES[file.type] ?? { Icon: IconFile, label: "Fichier", color: "text-slate-500" };
  const canPreview = PREVIEWABLE.has(file.type);

  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-white transition hover:border-slate-300 hover:shadow-sm">
      <button
        type="button"
        onClick={() => canPreview && onPreview(file)}
        aria-label={`Aperçu de ${file.name}`}
        className={`block aspect-[3/4] w-full overflow-hidden border-b border-slate-100 bg-slate-50 ${
          canPreview ? "cursor-zoom-in" : "cursor-default"
        }`}
      >
        {file.type === "image" ? (
          <img src={file.url} alt="" className="h-full w-full object-cover object-top" />
        ) : (
          <div className="flex h-full items-center justify-center">
            <Icon size={40} stroke={1.25} className={color} />
          </div>
        )}
      </button>

      <div className="flex items-center gap-1 px-3 py-2.5">
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium text-slate-900" title={file.name}>
            {file.name}
          </p>
          <p className="text-xs text-slate-500">{label}</p>
        </div>
        {canPreview && (
          <button
            type="button"
            onClick={() => onPreview(file)}
            aria-label={`Aperçu de ${file.name}`}
            title="Aperçu"
            className="rounded-md p-1.5 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900"
          >
            <IconEye size={16} />
          </button>
        )}
        <a
          href={downloadUrl(file.url)}
          download={file.name}
          aria-label={`Télécharger ${file.name}`}
          title="Télécharger"
          className="rounded-md p-1.5 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900"
        >
          <IconDownload size={16} />
        </a>
      </div>
    </div>
  );
}