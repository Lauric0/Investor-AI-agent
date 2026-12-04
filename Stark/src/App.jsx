import { useEffect, useRef, useState } from "react";
import { IconMenu2, IconUpload } from "@tabler/icons-react";
import ChatMessage from "./components/ChatMessage.jsx";
import Composer from "./components/Composer.jsx";
import EmptyState from "./components/EmptyState.jsx";
import FilePreview from "./components/FilePreview.jsx";
import ProgressCard from "./components/ProgressCard.jsx";
import Sidebar from "./components/Sidebar.jsx";
import GestionModeles from "./components/GestionModeles.jsx";
import { fetchModelesIa, fetchStyles, libelleStyle, sendMessage } from "./lib/api.js";
import { chargerConversations, enregistrerConversations, titreConversation } from "./lib/historique.js";
import { COULEURS_DEFAUT, couleursDe, couleursEnvoyees, identiteDe } from "./lib/couleurs.js";

const MAX_SIZE = 50 * 1024 * 1024; // 50 Mo, comme le serveur

const ORIGINE_COULEURS = {
  logo: "Couleurs du logo",
  pdf: "Couleurs du rapport",
  imposees: "Couleurs choisies",
};

// crypto.randomUUID n'existe qu'en HTTPS ou sur localhost : repli si besoin
const newId = () =>
  crypto.randomUUID?.() ?? Math.random().toString(36).slice(2) + Date.now().toString(36);

// Chaque discussion est indépendante : ses propres réglages, sa propre session (mémoire serveur)
const nouvelleConversation = () => ({
  id: newId(),
  session: newId(),
  messages: [],
  modeleIa: "",
  style: "",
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
  const [enCours, setEnCours] = useState({}); // id de discussion → { session, startedAt, modeleIa, fichier }
  const [editing, setEditing] = useState(null);
  const [preview, setPreview] = useState(null);
  const [dragging, setDragging] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [styles, setStyles] = useState([]);
  const [ia, setIa] = useState({ modeles: [], defaut: "", disponible: false, charge: false });
  const [gestionModeles, setGestionModeles] = useState(false);
  const endRef = useRef(null);

  const conv = conversations.find((c) => c.id === courante) ?? conversations[0];
  const messages = conv.messages;
  const analyse = enCours[conv.id];
  const busy = Boolean(analyse);
  const nbEnCours = Object.keys(enCours).length;

  // Réglages d'une discussion, avec repli sur les valeurs par défaut du serveur
  function reglagesDe(c) {
    const installes = ia.modeles.map((m) => m.nom);
    const modeleIa =
      c.modeleIa && (!installes.length || installes.includes(c.modeleIa))
        ? c.modeleIa
        : ia.defaut || installes[0] || "";
    const nomsStyles = [...styles.map((s) => s.nom), "tous"];
    const style =
      c.style && (!styles.length || nomsStyles.includes(c.style)) ? c.style : styles[0]?.nom || "";
    return { modeleIa, style };
  }
  const reglages = reglagesDe(conv);

  function chargerModeles() {
    return fetchModelesIa()
      .then((data) => setIa({ ...data, charge: true }))
      .catch(() => setIa((x) => ({ ...x, charge: true })));
  }

  useEffect(() => {
    fetchStyles().then(setStyles).catch(() => {});
    chargerModeles();
  }, []);

  // Premier lancement : aucun modèle installé, la gestion des modèles s'ouvre d'elle-même
  useEffect(() => {
    if (ia.charge && ia.disponible && ia.modeles.length === 0) setGestionModeles(true);
  }, [ia.charge, ia.disponible, ia.modeles.length]);

  useEffect(() => {
    enregistrerConversations(conversations);
  }, [conversations]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  const derniers = [...messages].reverse();
  const documentCourant = derniers.find((m) => m.role === "agent" && m.document)?.document ?? "";
  const derniereMarque = derniers.find((m) => m.meta?.couleurs_marque)?.meta.couleurs_marque ?? null;
  const apercuCouleurs = file ? null : derniereMarque; // nouveau fichier : couleurs encore inconnues
  const identite = identiteDe(conv, derniereMarque);   // couleurs de l'entreprise de cette discussion
  const logoEntreprise = derniereMarque?.logo || "";      // logo de la société, quelle que soit l'origine des couleurs
  const titre = messages.length ? titreConversation(conv) : "Nouvelle analyse";

  function majConversation(id, modif) {
    setConversations((liste) => liste.map((c) => (c.id === id ? { ...c, ...modif } : c)));
  }

  function majMessages(id, modifier) {
    setConversations((liste) =>
      liste.map((c) => (c.id === id ? { ...c, messages: modifier(c.messages), maj: Date.now() } : c))
    );
  }

  const choisirModele = (nom) => majConversation(conv.id, { modeleIa: nom });
  const choisirStyle = (nom) => majConversation(conv.id, { style: nom });
  const majCouleurs = (modif) =>
    majConversation(conv.id, { couleurs: { ...couleursDe(conv), ...modif } });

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
    majConversation(conv.id, { couleurs: { ...COULEURS_DEFAUT } }); // couleurs propres à ce fichier
  }

  async function run({ text, file: f = null, document = "", relancer = false, cutAt = null }) {
    const cible = conv; // la réponse reviendra dans cette discussion, même si l'on en change
    if (enCours[cible.id]) {
      setError("Une analyse est déjà en cours dans cette discussion. Pour en lancer une autre en parallèle, cliquez sur « Nouvelle analyse ».");
      return;
    }
    const { modeleIa, style } = reglagesDe(cible);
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
    setEnCours((e) => ({
      ...e,
      [cible.id]: { session: cible.session, startedAt: Date.now(), modeleIa, fichier: Boolean(f) || relancer },
    }));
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
          document: data.document || "",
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
          text: "Le serveur ne répond pas. Vérifiez que le service est démarré, puis réessayez.",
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
        document: doc || documentCourant,
        relancer: false,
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
    if (agentMsg.document) {
      run({ text: user.text, document: agentMsg.document, relancer: true, cutAt: user.id });
    } else {
      run({ text: user.text, file: user.fileObj ?? null, document: documentCourant, cutAt: user.id });
    }
  }

  const canRegenerate = (m) =>
    !busy && m.role === "agent" && Boolean(messages.find((u) => u.id === m.requestId));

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
      majConversation(vide.id, { modeleIa: "", style: "", couleurs: { ...COULEURS_DEFAUT } }); // repart des réglages par défaut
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

  const resume = [
    reglages.modeleIa || "modèle par défaut",
    reglages.style ? libelleStyle(reglages.style) : "",
  ]
    .filter(Boolean)
    .join(" · ");

  const statut = busy
    ? { texte: "En cours", style: "border-amber-200 bg-amber-50 text-amber-800", point: "animate-pulse bg-amber-500" }
    : nbEnCours > 0
      ? { texte: `${nbEnCours} traitement${nbEnCours > 1 ? "s" : ""} en cours ailleurs`, style: "border-slate-200 bg-slate-50 text-slate-700", point: "animate-pulse bg-slate-400" }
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
        modeleIa={reglages.modeleIa}
        onModeleIa={choisirModele}
        styles={styles}
        style={reglages.style}
        onStyle={choisirStyle}
        couleurs={couleursDe(conv)}
        onCouleurs={majCouleurs}
        apercuCouleurs={apercuCouleurs}
        onGererModeles={() => setGestionModeles(true)}
      />

      <div
        className="relative flex min-w-0 flex-1 flex-col"
        style={identite ? { "--marque": identite.principale, "--marque-2": identite.secondaire } : undefined}
      >
        <header className="relative flex h-14 shrink-0 items-center gap-3 border-b border-slate-200 px-4 md:px-6">
          {identite && (
            <div
              className="absolute inset-x-0 top-0 h-1"
              style={{ background: `linear-gradient(90deg, ${identite.principale}, ${identite.secondaire})` }}
              aria-hidden="true"
            />
          )}
          <button
            type="button"
            onClick={() => setSidebarOpen(true)}
            aria-label="Ouvrir le panneau"
            className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 md:hidden"
          >
            <IconMenu2 size={20} />
          </button>
          {logoEntreprise && (
            <img
              src={logoEntreprise}
              alt=""
              className="h-8 max-w-[96px] shrink-0 rounded bg-white object-contain p-0.5 ring-1 ring-slate-200"
              onError={(e) => {
                e.currentTarget.style.display = "none";
              }}
            />
          )}
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-semibold text-slate-900">{titre}</p>
            {identite && (
              <p className="flex items-center gap-1.5 text-[11px] text-slate-500">
                <span className="flex items-center gap-1">
                  {identite.couleurs.slice(0, 3).map((c) => (
                    <span
                      key={c}
                      title={c}
                      className="h-2.5 w-2.5 rounded-full ring-1 ring-slate-300"
                      style={{ background: c }}
                    />
                  ))}
                </span>
                {ORIGINE_COULEURS[identite.source] || ""}
              </p>
            )}
          </div>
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
                <ProgressCard
                  startedAt={analyse.startedAt}
                  modeleIa={analyse.modeleIa}
                  session={analyse.session}
                  fichier={analyse.fichier}
                />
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

      {gestionModeles && (
        <GestionModeles
          installes={ia.modeles}
          onClose={() => setGestionModeles(false)}
          onChange={chargerModeles}
        />
      )}
      {preview && <FilePreview file={preview} onClose={() => setPreview(null)} />}
    </div>
  );
}
