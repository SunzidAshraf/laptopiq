import { ArrowUp, Info, RotateCcw, X } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { EMPTY, send, usesAi, type ChatState, type Reply } from "../api";
import { Comparison } from "../components/Comparison";
import { Header } from "../components/Header";
import { LaptopCard } from "../components/LaptopCard";
import { bold, isEmpty, tags } from "../format";

type Entry = { from: "user"; text: string } | { from: "error"; text: string }
  | { from: "bot"; reply: Reply };

const STORE = "laptopiq-chat";
const STARTERS = ["Gaming laptop under $1000", "Light laptop for university under 80000 taka",
  "Quiet laptop for programming with 16GB RAM"];

function saved(): { entries: Entry[]; state: ChatState } {
  try {
    const found = JSON.parse(sessionStorage.getItem(STORE) ?? "");
    if (Array.isArray(found.entries) && found.state) return found;
  } catch { /* nothing saved */ }
  return { entries: [], state: EMPTY };
}

function BotMessage({ reply }: { reply: Reply }) {
  return (
    <div className="rise space-y-3">
      <p className="leading-relaxed">
        {bold(reply.text).map(({ part, strong }, i) =>
          strong ? <strong key={i} className="font-semibold">{part}</strong> : part)}
      </p>
      {reply.kind === "comparison" && <Comparison laptops={reply.laptops} />}
      {reply.kind !== "comparison" && reply.laptops.map((laptop, i) => (
        <LaptopCard key={laptop.id} laptop={laptop} startOpen={reply.kind === "details"}
          place={reply.kind === "results" ? i + 1 : undefined} />
      ))}
      {reply.notes.length > 0 && (
        <ul className="space-y-1 text-xs text-stone-500 dark:text-stone-400">
          {reply.notes.map((note) => (
            <li key={note} className="flex gap-1.5">
              <Info className="mt-px size-3.5 shrink-0" aria-hidden />{note}
            </li>
          ))}
        </ul>
      )}
      {reply.written_by === "ai" && (
        <p className="text-xs text-stone-500">Worded by AI. The laptops and scores are not.</p>
      )}
    </div>
  );
}

/** `about` is a laptop chosen on another page, to ask about here. */
export function Chat({ shown, about, onAsked }: {
  shown: boolean;
  about: { id: number; model: string } | null;
  onAsked: () => void;
}) {
  const [{ entries, state }, setChat] = useState(saved);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [ai, setAi] = useState(false);
  const input = useRef<HTMLTextAreaElement>(null);
  const latest = useRef<HTMLDivElement>(null);
  const session = useRef(0);

  useEffect(() => { void usesAi().then(setAi); }, []);

  useEffect(() => {
    try {
      sessionStorage.setItem(STORE, JSON.stringify({ entries: entries.slice(-40), state }));
    } catch { /* storage is full or off; the chat still works */ }
    // Show the start of the newest answer, not its end.
    if (entries.length) latest.current?.scrollIntoView({ block: "start" });
  }, [entries, state]);

  useEffect(() => {
    if (!about || busy) return;
    onAsked();
    void ask("tell me about it", `Tell me about the ${about.model}`,
      { ...state, shown: [...state.shown.filter((id) => id !== about.id).slice(0, 9), about.id], focus: about.id });
  });

  async function ask(message: string, shown = message, from = state) {
    if (busy) return;
    const mine = session.current;
    setBusy(true);
    setChat((c) => ({ ...c, entries: [...c.entries, { from: "user", text: shown }] }));
    try {
      const reply = await send(message, from);
      if (mine === session.current) {
        setChat((c) => ({ entries: [...c.entries, { from: "bot", reply }], state: reply.state }));
      }
    } catch (error) {
      if (mine === session.current) {
        const text = error instanceof Error ? error.message : "Something went wrong.";
        setChat((c) => ({ ...c, entries: [...c.entries, { from: "error", text }] }));
      }
    } finally {
      if (mine === session.current) setBusy(false);
      input.current?.focus({ preventScroll: true });
    }
  }

  function submit(event?: FormEvent) {
    event?.preventDefault();
    const text = draft.trim();
    if (!text || busy) return;
    setDraft("");
    void ask(text);
  }

  function restart() {
    session.current += 1;
    setBusy(false);
    setDraft("");
    setChat({ entries: [], state: EMPTY });
    input.current?.focus();
  }

  const last = entries.at(-1);
  const suggestions = last?.from === "bot" ? last.reply.suggestions
    : entries.length === 0 ? STARTERS : [];
  const current = tags(state);
  const newest = entries.findLastIndex((e) => e.from === "user");

  return (
    <div hidden={!shown} className="h-dvh">
      <div className="mx-auto flex h-full max-w-3xl flex-col">
      <Header page="chat">
        {entries.length > 0 && (
          <button type="button" onClick={restart}
            className="flex items-center gap-1.5 rounded-lg px-2 py-1 text-sm text-stone-600 hover:bg-stone-200 dark:text-stone-300 dark:hover:bg-stone-800">
            <RotateCcw className="size-4" aria-hidden /> New chat
          </button>
        )}
      </Header>

      <main className="flex-1 overflow-y-auto px-4 py-6">
        {entries.length === 0 && (
          <div className="mx-auto mt-[12vh] max-w-lg text-center">
            <h2 className="text-2xl font-semibold">Which laptop are you looking for?</h2>
            <p className="mt-2 text-stone-600 dark:text-stone-300">
              Tell me what you'll use it for, your budget and what matters to you. I search 8,462
              laptops and explain every suggestion.
            </p>
          </div>
        )}
        <div className="space-y-6" aria-live="polite">
          {entries.map((entry, i) => (
            <div key={i} ref={i === newest ? latest : undefined} className="scroll-mt-2">
              {entry.from === "user" && (
                <p className="rise ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-teal-700 px-4 py-2 break-words whitespace-pre-wrap text-white">
                  {entry.text}
                </p>
              )}
              {entry.from === "error" && (
                <p role="alert" className="text-red-700 dark:text-red-400">{entry.text}</p>
              )}
              {entry.from === "bot" && <BotMessage reply={entry.reply} />}
            </div>
          ))}
          {busy && <p className="animate-pulse text-stone-500">Looking…</p>}
        </div>
      </main>

      <footer className="space-y-2 border-t border-stone-200 px-4 pt-3 pb-3 dark:border-stone-800">
        {current.length > 0 && (
          <div role="group" aria-label="Current search"
            className="-mx-4 flex gap-1.5 overflow-x-auto px-4 whitespace-nowrap [scrollbar-width:none] sm:mx-0 sm:flex-wrap sm:px-0 items-center text-xs">
            <span className="text-stone-500 dark:text-stone-400">Searching:</span>
            {current.map(({ label, without }) => (
              <button key={label} type="button" disabled={busy} title="Remove"
                aria-label={`Remove: ${label}`}
                onClick={() => {
                  if (isEmpty(without)) restart();
                  else void ask("", `Remove: ${label}`, without);
                }}
                className="flex shrink-0 items-center gap-1 rounded-full bg-teal-100 py-1 pr-1.5 pl-2.5 text-teal-900 hover:bg-teal-200 disabled:opacity-50 dark:bg-teal-950 dark:text-teal-200 dark:hover:bg-teal-900">
                {label} <X className="size-3" aria-hidden />
              </button>
            ))}
          </div>
        )}
        {suggestions.length > 0 && !busy && (
          <div role="group" aria-label="Suggestions" className="-mx-4 flex gap-1.5 overflow-x-auto px-4 whitespace-nowrap [scrollbar-width:none] sm:mx-0 sm:flex-wrap sm:px-0">
            {suggestions.map((text) => (
              <button key={text} type="button" onClick={() => void ask(text)}
                className="shrink-0 rounded-full border border-stone-300 px-3 py-1 text-sm hover:border-teal-600 hover:text-teal-700 dark:border-stone-700 dark:hover:text-teal-400">
                {text}
              </button>
            ))}
          </div>
        )}
        <form onSubmit={submit} className="flex items-end gap-2 rounded-2xl border border-stone-300 bg-white p-2 focus-within:border-teal-600 dark:border-stone-700 dark:bg-stone-900">
          <textarea ref={input} value={draft} rows={1} maxLength={500} autoFocus
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) submit(e);
            }}
            aria-label="Your message" placeholder="Describe the laptop you need"
            className="field-sizing-content max-h-32 flex-1 resize-none bg-transparent px-2 py-1.5 outline-none placeholder:text-stone-400" />
          <button type="submit" disabled={busy || !draft.trim()} aria-label="Send"
            className="rounded-xl bg-teal-700 p-2 text-white hover:bg-teal-800 disabled:opacity-40">
            <ArrowUp className="size-5" aria-hidden />
          </button>
        </form>
        <p className="text-center text-xs text-stone-500 dark:text-stone-400">
          Prices come from the dataset and may be out of date. Check the shop before buying.
          {ai && " Some messages are sent to an AI service, so don't type private details."}
        </p>
      </footer>
      </div>
    </div>
  );
}
