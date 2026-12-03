import { useCallback, useEffect, useRef, useState } from "react";
import {
  IconArrowsMaximize,
  IconArrowsMinimize,
  IconDownload,
  IconFileTypePdf,
  IconMinus,
  IconPhoto,
  IconPlus,
  IconX,
} from "@tabler/icons-react";
import { downloadUrl } from "../lib/api.js";

const ZOOM_MIN = 1;   // 1 = image ajustée à la fenêtre
const ZOOM_MAX = 8;
const VUE_INITIALE = { s: 1, x: 0, y: 0 };
const borner = (s) => Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, s));

function Bouton({ label, onClick, children }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={label}
      className="rounded-md p-1.5 text-slate-600 transition hover:bg-slate-100 hover:text-slate-900"
    >
      {children}
    </button>
  );
}

export default function FilePreview({ file, onClose }) {
  const panneau = useRef(null);
  const zone = useRef(null);
  const image = useRef(null);
  const glisse = useRef(null);
  const [vue, setVue] = useState(VUE_INITIALE);
  const [enGlisse, setEnGlisse] = useState(false);
  const [pleinEcran, setPleinEcran] = useState(false);
  const estImage = file.type === "image";
  const Icon = file.type === "pdf" ? IconFileTypePdf : IconPhoto;

  // Garde l'image dans le cadre : on ne peut pas la faire sortir en la déplaçant
  const contraindre = useCallback((v) => {
    const z = zone.current;
    const i = image.current;
    if (!z || !i || v.s <= 1) return VUE_INITIALE;
    const mx = Math.max(0, (v.s * i.offsetWidth - z.clientWidth) / 2);
    const my = Math.max(0, (v.s * i.offsetHeight - z.clientHeight) / 2);
    return { s: v.s, x: Math.min(mx, Math.max(-mx, v.x)), y: Math.min(my, Math.max(-my, v.y)) };
  }, []);

  // Zoom centré sur un point (cx, cy), exprimé par rapport au centre du cadre
  const zoomer = useCallback(
    (facteur, cx = 0, cy = 0) => {
      setVue((v) => {
        const s = borner(v.s * facteur);
        return contraindre({ s, x: cx - (s * (cx - v.x)) / v.s, y: cy - (s * (cy - v.y)) / v.s });
      });
    },
    [contraindre]
  );

  const reinitialiser = () => setVue(VUE_INITIALE);

  const tailleReelle = () => {
    const i = image.current;
    if (!i?.naturalWidth || !i.offsetWidth) return;
    setVue(contraindre({ s: borner(i.naturalWidth / i.offsetWidth), x: 0, y: 0 }));
  };

  const pointRelatif = (e) => {
    const r = zone.current.getBoundingClientRect();
    return [e.clientX - r.left - r.width / 2, e.clientY - r.top - r.height / 2];
  };

  const basculerPleinEcran = () => {
    if (document.fullscreenElement) document.exitFullscreen?.();
    else panneau.current?.requestFullscreen?.();
  };

  // Clavier : Échap ferme, + / - zooment, 0 réajuste
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "Escape") onClose();
      if (!estImage) return;
      if (e.key === "+" || e.key === "=") zoomer(1.25);
      if (e.key === "-") zoomer(0.8);
      if (e.key === "0") setVue(VUE_INITIALE);
    };
    window.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [onClose, estImage, zoomer]);

  // Molette : zoom vers le pointeur (écouteur natif pour pouvoir bloquer le défilement)
  useEffect(() => {
    const z = zone.current;
    if (!z || !estImage) return;
    const surMolette = (e) => {
      e.preventDefault();
      const r = z.getBoundingClientRect();
      zoomer(e.deltaY < 0 ? 1.15 : 1 / 1.15, e.clientX - r.left - r.width / 2, e.clientY - r.top - r.height / 2);
    };
    z.addEventListener("wheel", surMolette, { passive: false });
    return () => z.removeEventListener("wheel", surMolette);
  }, [estImage, zoomer]);

  // Plein écran : suivi de l'état, et sortie automatique à la fermeture
  useEffect(() => {
    const maj = () => {
      setPleinEcran(document.fullscreenElement === panneau.current);
      setVue(VUE_INITIALE);
    };
    document.addEventListener("fullscreenchange", maj);
    return () => {
      document.removeEventListener("fullscreenchange", maj);
      if (document.fullscreenElement) document.exitFullscreen?.().catch(() => {});
    };
  }, []);

  const curseur = !estImage ? "" : vue.s > 1 ? (enGlisse ? "cursor-grabbing" : "cursor-grab") : "cursor-zoom-in";

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/70 p-4 backdrop-blur-sm"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label={`Aperçu de ${file.name}`}
    >
      <div
        ref={panneau}
        className={`flex w-full animate-fade-in flex-col overflow-hidden bg-white shadow-2xl ${
          pleinEcran ? "h-full max-w-none rounded-none" : "h-[90vh] max-w-6xl rounded-xl"
        }`}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2 border-b border-slate-200 px-4 py-2.5">
          <Icon size={18} className="shrink-0 text-slate-500" />
          <p className="min-w-0 flex-1 truncate text-sm font-medium text-slate-900">{file.name}</p>

          {estImage && (
            <div className="hidden items-center gap-0.5 rounded-lg border border-slate-200 p-0.5 sm:flex">
              <Bouton label="Réduire (−)" onClick={() => zoomer(0.8)}>
                <IconMinus size={16} />
              </Bouton>
              <button
                type="button"
                onClick={reinitialiser}
                title="Ajuster à la fenêtre (0)"
                className="min-w-14 rounded-md px-2 py-1 text-xs font-medium tabular-nums text-slate-700 transition hover:bg-slate-100"
              >
                {Math.round(vue.s * 100)} %
              </button>
              <Bouton label="Agrandir (+)" onClick={() => zoomer(1.25)}>
                <IconPlus size={16} />
              </Bouton>
              <span className="mx-0.5 h-5 w-px bg-slate-200" />
              <button
                type="button"
                onClick={tailleReelle}
                title="Taille réelle (pixel pour pixel)"
                className="rounded-md px-2 py-1 text-xs font-medium text-slate-700 transition hover:bg-slate-100"
              >
                1:1
              </button>
            </div>
          )}

          <Bouton label={pleinEcran ? "Quitter le plein écran" : "Plein écran"} onClick={basculerPleinEcran}>
            {pleinEcran ? <IconArrowsMinimize size={18} /> : <IconArrowsMaximize size={18} />}
          </Bouton>
          <a
            href={downloadUrl(file.url)}
            download={file.name}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-medium text-white transition hover:bg-slate-700"
          >
            <IconDownload size={16} /> <span className="hidden sm:inline">Télécharger</span>
          </a>
          <Bouton label="Fermer l'aperçu" onClick={onClose}>
            <IconX size={18} />
          </Bouton>
        </div>

        {estImage ? (
          <div
            ref={zone}
            className={`relative flex min-h-0 flex-1 touch-none select-none items-center justify-center overflow-hidden bg-slate-100 p-4 ${curseur}`}
            onPointerDown={(e) => {
              if (vue.s <= 1) return;
              e.currentTarget.setPointerCapture(e.pointerId);
              glisse.current = { px: e.clientX, py: e.clientY, x: vue.x, y: vue.y };
              setEnGlisse(true);
            }}
            onPointerMove={(e) => {
              const g = glisse.current;
              if (!g) return;
              setVue((v) => contraindre({ ...v, x: g.x + e.clientX - g.px, y: g.y + e.clientY - g.py }));
            }}
            onPointerUp={() => {
              glisse.current = null;
              setEnGlisse(false);
            }}
            onPointerCancel={() => {
              glisse.current = null;
              setEnGlisse(false);
            }}
            onDoubleClick={(e) => {
              if (vue.s > 1) reinitialiser();
              else zoomer(2.5, ...pointRelatif(e));
            }}
          >
            <img
              ref={image}
              src={file.url}
              alt={file.name}
              draggable={false}
              className="max-h-full max-w-full rounded-sm bg-white shadow-lg"
              style={{
                transform: `translate(${vue.x}px, ${vue.y}px) scale(${vue.s})`,
                transition: enGlisse ? "none" : "transform 120ms ease-out",
              }}
            />
            {vue.s === 1 && (
              <span className="pointer-events-none absolute bottom-3 left-1/2 -translate-x-1/2 rounded-full bg-slate-900/75 px-3 py-1 text-xs text-white">
                Molette ou double-clic pour zoomer · glisser pour se déplacer
              </span>
            )}
          </div>
        ) : (
          <div className="min-h-0 flex-1 bg-slate-100 p-4">
            <iframe src={file.url} title={file.name} className="h-full w-full rounded-md bg-white" />
          </div>
        )}
      </div>
    </div>
  );
}
