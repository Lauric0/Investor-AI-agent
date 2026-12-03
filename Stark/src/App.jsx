import { useEffect, useRef, useState } from "react";
import { IconMenu2, IconUpload } from "@tabler/icons-react";
import ChatMessage from "./components/ChatMessage.jsx";
import Composer from "./components/Composer.jsx";
import EmptyState from "./components/EmptyState.jsx";
import FilePreview from "./components/FilePreview.jsx";
import ProgressCard from "./components/ProgressCard.jsx";
import Sidebar from "./components/Sidebar.jsx";
import { fetchModelesIa, fetchStyles, libelleStyle, sendMessage } from "./lib/api.js";

const MAX_SIZE = 50 * 1024 * 1024; // 50 Mo, comme le serveur

// crypto.randomUUID n'existe qu'en HTTPS ou sur localhost : repli si besoin
const newId = () =>
  crypto.randomUUID?.() ?? Math.random().toString(36).slice(2) + Date.now().toString(36);

export default function App() {
  const [session, setSession] = useState(newId);
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const [file, setFile] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [startedAt, setStartedAt] = useState(null);
  const [editing, setEditing] = useState(null);
  const [preview, setPreview] = useState(null);
  const [dragging, setDragging] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [styles, setStyles] = useState([]);
  const [style, setStyle] = useState("");
  const [ia, setIa] = useState({ modeles: [], defaut: "", disponible: false, charge: false });
  const [modeleIa, setModeleIa] = useState("");
  const endRef = useRef(null);

  useEffect(() => {
    fetchStyles()
      .then((liste) => {
        setStyles(liste);
        setStyle((s) => s || liste[0]?.nom || "");
      })
      .catch(() => {});
    fetchModelesIa()
      .then((data) => {
        setIa({ ...data, charge: true });
        setModeleIa((m) => m || data.defaut || data.modeles?.[0]?.nom || "");
      })
      .catch(() => setIa((x) => ({ ...x, charge: true })));
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  const derniers = [...messages].reverse();
  const documentCourant = derniers.find((m) => m.role === "agent" && m.document)?.document ?? "";
  const documentNom =
    derniers.map((m) => m.meta?.document_nom || m.attachment?.name).find(Boolean) ?? "";

  function attachFile(f) {
    if (!f) return;
    if (!f.name.toLowerCase().endsWith(".pdf")) {
      setError("Seuls les rapports annuels au format PDF sont acceptés.");
      return;
    }
    if (f.size > MAX_SIZE) {
      setError("Ce PDF dépasse 50 Mo.");
      return;
    }
    setError("");
    setFile(f);
  }

  async function run({ text, file: f = null, document = "", relancer = false, cutAt = null }) {
    if (busy) return;
    const userMsg = {
      id: newId(),
      role: "user",
      text,
      attachment: f ? { name: f.name, size: f.size } : null,
      fileObj: f,
    };
    setMessages((prev) => {
      const i = cutAt ? prev.findIndex((m) => m.id === cutAt) : -1;
      return [...(i >= 0 ? prev.slice(0, i) : prev), userMsg];
    });
    setBusy(true);
    setStartedAt(Date.now());
    setSidebarOpen(false);

    try {
      const data = await sendMessage({
        message: text, file: f, style, modeleIa, session, relancer, document,
      });
      setMessages((prev) => [
        ...prev,
        {
          id: newId(),
          role: "agent",
          text: data.reply,
          files: data.files ?? [],
          error: Boolean(data.error),
          document: data.document || document,
          meta: data.meta ?? null,
          requestId: userMsg.id,
        },
      ]);
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          id: newId(),
          role: "agent",
          error: true,
          files: [],
          text: "Le serveur ne répond pas. Vérifiez que le service est démarré, puis cliquez sur « Régénérer ».",
          document,
          requestId: userMsg.id,
        },
      ]);
    } finally {
      setBusy(false);
      setStartedAt(null);
    }
  }

  function handleSend() {
    if (busy) return;
    const text = draft.trim();
    if (!text && !file) {
      setError("Rédigez une demande ou joignez un rapport PDF.");
      return;
    }
    if (editing) {
      const orig = messages.find((m) => m.id === editing);
      const reply = messages.find((m) => m.role === "agent" && m.requestId === editing);
      const doc = file ? "" : reply?.document || "";
      run({
        text,
        file: file ?? (doc ? null : orig?.fileObj ?? null),
        document: doc,
        relancer: Boolean(doc),
        cutAt: editing,
      });
      setEditing(null);
    } else {
      run({ text, file, document: file ? "" : documentCourant });
    }
    setDraft("");
    setFile(null);
    setError("");
  }

  function regenerate(agentMsg) {
    const user = messages.find((m) => m.id === agentMsg.requestId);
    if (!user || busy) return;
    run({
      text: user.text,
      file: agentMsg.document ? null : user.fileObj ?? null,
      document: agentMsg.document ?? "",
      relancer: Boolean(agentMsg.document),
      cutAt: user.id,
    });
  }

  const canRegenerate = (m) =>
    !busy &&
    m.role === "agent" &&
    Boolean(m.document || messages.find((u) => u.id === m.requestId)?.fileObj);

  function startEdit(m) {
    setEditing(m.id);
    setDraft(m.text);
    setFile(null);
    setError("");
  }

  function cancelEdit() {
    setEditing(null);
    setDraft("");
  }

  function newConversation() {
    if (busy) return;
    setMessages([]);
    setSession(newId());
    setDraft("");
    setFile(null);
    setEditing(null);
    setError("");
    setSidebarOpen(false);
  }

  const resume = [
    modeleIa || "modèle par défaut",
    style ? libelleStyle(style) : "",
  ].filter(Boolean).join(" · ");

  return (
    <div
      className="flex h-screen overflow-hidden bg-white font-sans text-slate-900"
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setDragging(false);
      }}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        attachFile(e.dataTransfer.files?.[0]);
      }}
    >
      <Sidebar
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        onNew={newConversation}
        ia={ia}
        modeleIa={modeleIa}
        onModeleIa={setModeleIa}
        styles={styles}
        style={style}
        onStyle={setStyle}
        documentNom={documentNom}
      />

      <div className="relative flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-3 border-b border-slate-200 px-4 md:px-6">
          <button
            type="button"
            onClick={() => setSidebarOpen(true)}
            aria-label="Ouvrir les réglages"
            className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 md:hidden"
          >
            <IconMenu2 size={20} />
          </button>
          <p className="min-w-0 flex-1 truncate text-sm font-semibold text-slate-900">
            {documentNom || "Nouvelle analyse"}
          </p>
          <span
            className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${
              busy
                ? "border-amber-200 bg-amber-50 text-amber-800"
                : "border-emerald-200 bg-emerald-50 text-emerald-800"
            }`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${busy ? "animate-pulse bg-amber-500" : "bg-emerald-500"}`}
            />
            {busy ? "Analyse en cours" : "Prêt"}
          </span>
        </header>

        <main className="flex-1 overflow-y-auto">
          {messages.length === 0 ? (
            <EmptyState onFile={attachFile} />
          ) : (
            <div className="mx-auto max-w-3xl space-y-8 px-4 py-8 md:px-6">
              {messages.map((m) => (
                <ChatMessage
                  key={m.id}
                  message={m}
                  busy={busy}
                  onPreview={setPreview}
                  onEdit={startEdit}
                  onRegenerate={regenerate}
                  canRegenerate={canRegenerate(m)}
                />
              ))}
              {busy && <ProgressCard startedAt={startedAt} modeleIa={modeleIa} />}
              <div ref={endRef} />
            </div>
          )}
        </main>

        <Composer
          text={draft}
          onText={setDraft}
          file={file}
          onAttach={attachFile}
          onRemove={() => setFile(null)}
          onSend={handleSend}
          busy={busy}
          error={error}
          editing={Boolean(editing)}
          onCancelEdit={cancelEdit}
          resume={resume}
        />

        {dragging && (
          <div className="pointer-events-none absolute inset-0 z-20 m-3 flex items-center justify-center rounded-xl border-2 border-dashed border-indigo-400 bg-indigo-50/90">
            <div className="flex flex-col items-center gap-2 text-indigo-900">
              <IconUpload size={32} stroke={1.5} />
              <p className="text-sm font-medium">Déposez le rapport annuel (PDF)</p>
            </div>
          </div>
        )}
      </div>

      {preview && <FilePreview file={preview} onClose={() => setPreview(null)} />}
    </div>
  );
}