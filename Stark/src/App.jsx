import { useEffect, useRef, useState } from "react";
import { IconMenu2, IconUpload } from "@tabler/icons-react";
import ChatMessage from "./components/ChatMessage.jsx";
import Composer from "./components/Composer.jsx";
import EmptyState from "./components/EmptyState.jsx";
import FilePreview from "./components/FilePreview.jsx";
import ProgressCard from "./components/ProgressCard.jsx";
import Sidebar from "./components/Sidebar.jsx";
import { fetchModelesIa, fetchStyles, libelleStyle, sendMessage } from "./lib/api.js";
import { chargerConversations, enregistrerConversations } from "./lib/historique.js";
import { COULEURS_DEFAUT, couleursDe, couleursEnvoyees } from "./lib/couleurs.js";

const MAX_SIZE = 50 * 1024 * 1024; // 50 Mo, comme le serveur

// crypto.randomUUID n'existe qu'en HTTPS ou sur localhost : repli si besoin
const newId = () =>
  crypto.randomUUID?.() ?? Math.random().toString(36).slice(2) + Date.now().toString(36);

const nouvelleConversation = () => ({
  id: newId(),
  session: newId(),
  messages: [],
  couleurs: { ...COULEURS_DEFAUT },
  cree: Date.now(),
  maj: Date.now(),
});

export default function App() {
  const [conversations, setConversations] = useState(() => [
    nouvelleConversation(),
    ...chargerConversations(),
  ]);
  const [courante, setCourante] = useState(null);
  const [draft, setDraft] = useState("");
  const [file, setFile] = useState(null);
  const [error, setError] = useState("");
  const [enCours, setEnCours] = useState({}); // id de discussion → { session, startedAt }
  const [editing, setEditing] = useState(null);
  const [preview, setPreview] = useState(null);
  const [dragging, setDragging] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [styles, setStyles] = useState([]);
  const [style, setStyle] = useState("");
  const [ia, setIa] = useState({ modeles: [], defaut: "", disponible: false, charge: false });
  const [modeleIa, setModeleIa] = useState("");
  const endRef = useRef(null);

  const conv = conversations.find((c) => c.id === courante) ?? conversations[0];
  const messages = conv.messages;
  const analyse = enCours[conv.id];          // analyse en cours dans cette discussion
  const busy = Boolean(analyse);
  const nbEnCours = Object.keys(enCours).length;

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
    enregistrerConversations(conversations);
  }, [conversations]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  const derniers = [...messages].reverse();
  const documentCourant = derniers.find((m) => m.role === "agent" && m.document)?.document ?? "";
  const documentNom =
    derniers.map((m) => m.meta?.document_nom || m.attachment?.name).find(Boolean) ?? "";

  function majCouleurs(modif) {
    setConversations((liste) =>
      liste.map((c) => (c.id === conv.id ? { ...c, couleurs: { ...couleursDe(c), ...modif } } : c))
    );
  }

  function majMessages(id, modifier) {
    setConversations((liste) =>
      liste.map((c) => (c.id === id ? { ...c, messages: modifier(c.messages), maj: Date.now() } : c))
    );
  }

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
    const cible = conv; // la réponse reviendra dans cette discussion, même si l'on en change
    if (enCours[cible.id]) {
      setError("Une analyse est déjà en cours dans cette discussion. Pour en lancer une autre en parallèle, cliquez sur « Nouvelle analyse ».");
      return;
    }
    const userMsg = {
      id: newId(),
      role: "user",
      text,
      attachment: f ? { name: f.name, size: f.size } : null,
      fileObj: f,
    };
    majMessages(cible.id, (msgs) => {
      const i = cutAt ? msgs.findIndex((m) => m.id === cutAt) : -1;
      return [...(i >= 0 ? msgs.slice(0, i) : msgs), userMsg];
    });
    setEnCours((e) => ({ ...e, [cible.id]: { session: cible.session, startedAt: Date.now() } }));
    setSidebarOpen(false);

    try {
      const data = await sendMessage({
        message: text, file: f, style, modeleIa, session: cible.session, relancer, document,
        couleurs: couleursEnvoyees(couleursDe(cible)),
      });
      majMessages(cible.id, (msgs) => [
        ...msgs,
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
      majMessages(cible.id, (msgs) => [
        ...msgs,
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
      setEnCours((e) => {
        const suite = { ...e };
        delete suite[cible.id];
        return suite;
      });
    }
  }

  function handleSend() {
    const text = draft.trim();
    if (!text && !file) {
      setError("Rédigez une demande ou joignez un rapport PDF.");
      return;
    }
    if (busy) {
      setError("Une analyse est déjà en cours dans cette discussion. Pour en lancer une autre en parallèle, cliquez sur « Nouvelle analyse ».");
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

  function reinitialiserSaisie() {
    setEditing(null);
    setDraft("");
    setFile(null);
    setError("");
    setSidebarOpen(false);
  }

  function nouvelleAnalyse() {
    reinitialiserSaisie();
    if (conv.messages.length === 0) return; // déjà sur une discussion vierge
    const vide = conversations.find((c) => c.messages.length === 0);
    if (vide) {
      setCourante(vide.id);
      return;
    }
    const c = nouvelleConversation();
    setConversations((liste) => [c, ...liste]);
    setCourante(c.id);
  }

  function ouvrir(id) {
    reinitialiserSaisie();
    setCourante(id);
  }

  function supprimer(id) {
    const msg = enCours[id]
      ? "Une analyse est en cours dans cette discussion. La supprimer quand même ?"
      : "Supprimer cette discussion de l'historique ?";
    if (!window.confirm(msg)) return;
    const reste = conversations.filter((c) => c.id !== id);
    let vide = reste.find((c) => c.messages.length === 0);
    const liste = vide ? reste : [(vide = nouvelleConversation()), ...reste];
    setConversations(liste);
    if (id === conv.id) setCourante(vide.id);
  }

  const historique = conversations
    .filter((c) => c.messages.length > 0)
    .sort((a, b) => b.maj - a.maj);

  const resume = [modeleIa || "modèle par défaut", style ? libelleStyle(style) : ""]
    .filter(Boolean)
    .join(" · ");

  const statut = busy
    ? { texte: "Analyse en cours", style: "border-amber-200 bg-amber-50 text-amber-800", point: "animate-pulse bg-amber-500" }
    : nbEnCours > 0
      ? { texte: `${nbEnCours} analyse${nbEnCours > 1 ? "s" : ""} en cours ailleurs`, style: "border-slate-200 bg-slate-50 text-slate-700", point: "animate-pulse bg-slate-400" }
      : { texte: "Prêt", style: "border-emerald-200 bg-emerald-50 text-emerald-800", point: "bg-emerald-500" };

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
        onNew={nouvelleAnalyse}
        historique={historique}
        courante={conv.id}
        enCoursIds={Object.keys(enCours)}
        onOpen={ouvrir}
        onDelete={supprimer}
        ia={ia}
        modeleIa={modeleIa}
        onModeleIa={setModeleIa}
        styles={styles}
        style={style}
        onStyle={setStyle}
        couleurs={couleursDe(conv)}
        onCouleurs={majCouleurs}
      />

      <div className="relative flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-3 border-b border-slate-200 px-4 md:px-6">
          <button
            type="button"
            onClick={() => setSidebarOpen(true)}
            aria-label="Ouvrir le panneau"
            className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 md:hidden"
          >
            <IconMenu2 size={20} />
          </button>
          <p className="min-w-0 flex-1 truncate text-sm font-semibold text-slate-900">
            {documentNom || "Nouvelle analyse"}
          </p>
          <span className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${statut.style}`}>
            <span className={`h-1.5 w-1.5 rounded-full ${statut.point}`} />
            {statut.texte}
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
              {analyse && (
                <ProgressCard startedAt={analyse.startedAt} modeleIa={modeleIa} session={analyse.session} fichier={analyse.fichier} />
              )}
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
