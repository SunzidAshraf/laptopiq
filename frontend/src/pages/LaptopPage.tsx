import { ArrowLeft, MessageCircle } from "lucide-react";
import { useLayoutEffect, type ReactNode } from "react";
import type { Details, Laptop } from "../api";
import { change, nameOf } from "../browse";
import { Header } from "../components/Header";
import { List, LowPrice, ScoreParts } from "../components/LaptopCard";
import { Link } from "../components/Link";
import { SmallCard } from "../components/SmallCard";
import { SPECS, storage } from "../format";
import { restoreScroll } from "../router";
import { useGet } from "../useGet";

const UNKNOWN = "Not known";

/** Everything in the data about the hardware. What is missing says so. */
function specs(l: Details["laptop"]): [string, string][] {
  const size = [l.dimension_width_mm, l.dimension_depth_mm, l.dimension_height_mm];
  const drives = [l.ssd_gb && `${storage(l.ssd_gb)} SSD`, l.hdd_gb && `${storage(l.hdd_gb)} hard disk`]
    .filter(Boolean).join(" + ");
  const extra: Record<string, string> = {
    Processor: l.cpu_cores ? ` (${l.cpu_cores} cores)` : "",
    Graphics: `${l.gpu_vram_gb ? `, ${l.gpu_vram_gb} GB of its own memory` : ""}${l.gpu_type ? ` (${l.gpu_type})` : ""}`,
    RAM: l.ram_status === "conflicting" ? " (the source gives two values; this is the lower one)" : "",
    Storage: l.storage_status === "at_least" ? " or more (only the first drive's size is given)"
      : drives ? ` (${drives})` : "",
  };
  return [
    ...SPECS.map(([name, value]): [string, string] => {
      const text = value(l);
      if (name === "Storage" && drives && !drives.includes("+") && drives.startsWith(text)) return [name, drives];
      return [name, text === UNKNOWN ? text : text + (extra[name] ?? "")];
    }),
    ["Brightness", l.brightness_nits ? `${Math.round(l.brightness_nits)} nits` : UNKNOWN],
    ["Size", size.every(Boolean) ? `${size.map((n) => +n!.toFixed(1)).join(" × ")} mm (width, depth, height)` : UNKNOWN],
    ["System", l.os ? nameOf(l.os) : UNKNOWN],
  ];
}

const Card = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="rounded-xl border border-stone-200 bg-white p-4 text-sm dark:border-stone-800 dark:bg-stone-900">
    <h3 className="mb-3 text-base font-semibold">{title}</h3>
    {children}
  </section>
);

const Rows = ({ rows }: { rows: [string, string][] }) => (
  <dl className="grid grid-cols-[6.5rem_1fr] gap-x-3 gap-y-2">
    {rows.map(([name, value]) => (
      <div key={name} className="contents">
        <dt className="text-stone-500 dark:text-stone-400">{name}</dt>
        <dd className="min-w-0 break-words">{value}</dd>
      </div>
    ))}
  </dl>
);

const Group = ({ title, note, laptops, query }: {
  title: string; note: string; laptops: Laptop[]; query: string;
}) => laptops.length === 0 ? null : (
  <section className="mt-8">
    <h3 className="text-lg font-semibold">{title}</h3>
    <p className="mb-3 text-sm text-stone-600 dark:text-stone-300">{note}</p>
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {laptops.map((l) => <SmallCard key={l.id} laptop={l} query={query} />)}
    </div>
  </section>
);

export function LaptopPage({ id, query, address, onAsk, back }: {
  id: string; query: string; address: string; back: string;
  onAsk: (laptop: { id: number; model: string }) => void;
}) {
  const { data, error, busy, retry } = useGet<Details>(`/api/laptops/${id}${query && `?${query}`}`);
  const laptop = data?.laptop;
  const others = data ? data.variant_count - data.variants.length : 0;

  useLayoutEffect(() => { if (!busy) restoreScroll(address); }, [address, busy]);
  useLayoutEffect(() => {
    if (laptop) document.title = `${laptop.model} · LaptopIQ`;
  }, [laptop]);

  return (
    <>
      <Header page="" />
      <main className="mx-auto max-w-5xl px-4 py-6">
        <Link to={back} className="mb-4 inline-flex items-center gap-1 text-sm text-teal-700 hover:underline dark:text-teal-400">
          <ArrowLeft className="size-4" aria-hidden /> All laptops
        </Link>
        {error && (
          <div role="alert" className="py-10 text-center">
            <p className="mb-3 text-red-700 dark:text-red-400">{error}</p>
            <button type="button" onClick={retry} className="underline">Try again</button>
          </div>
        )}
        {!laptop && !error && <p className="py-10 text-center text-stone-500">Loading…</p>}
        {laptop && !error && (
          <div aria-busy={busy} className={busy ? "opacity-60" : ""}>
            <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
              <div className="min-w-0">
                <h2 className="text-2xl font-semibold break-words">{laptop.model}</h2>
                <p className="mt-1 text-lg">{laptop.price || "Price not known"}</p>
                <div className="text-sm">
                  {laptop.price && (
                    <p className="text-stone-500 dark:text-stone-400">
                      From the dataset, not today's price.
                    </p>
                  )}
                  {laptop.low_price && <LowPrice />}
                </div>
              </div>
              <button type="button" onClick={() => onAsk({ id: laptop.id, model: laptop.model })}
                className="flex items-center gap-2 rounded-xl bg-teal-700 px-4 py-2 text-sm text-white hover:bg-teal-800">
                <MessageCircle className="size-4" aria-hidden /> Ask about it in the chat
              </button>
            </div>
            <div className="grid items-start gap-4 md:grid-cols-2">
              <div className="space-y-4">
                <Card title="Specs"><Rows rows={specs(laptop)} /></Card>
                <Card title="As written in the listing">
                  <Rows rows={[["Ports, wireless", laptop.connectivity ?? UNKNOWN],
                    ["Webcam", laptop.camera ?? UNKNOWN], ["Extras", laptop.extras ?? UNKNOWN],
                    ["Processor", laptop.cpu ?? UNKNOWN]]} />
                  <p className="mt-3 text-xs text-stone-500 dark:text-stone-400">
                    This text is copied as it is and was not checked. Look at the shop's page before buying.
                  </p>
                </Card>
              </div>
              <div className="space-y-4">
                <Card title="Scores">
                  <div role="group" aria-label="Score for" className="mb-4 grid grid-cols-2 gap-1.5">
                    {laptop.scores.map(({ use, label, score }) => (
                      <Link key={use} stay aria-current={use === laptop.fit.use ? "true" : undefined}
                        to={`/laptops/${id}?${change(query, "use", use)}`}
                        className="flex justify-between gap-2 rounded-lg border border-stone-200 px-2.5 py-1.5 hover:border-teal-600 aria-[current=true]:border-teal-700 aria-[current=true]:bg-teal-100 aria-[current=true]:text-teal-900 dark:border-stone-700 dark:aria-[current=true]:bg-teal-950 dark:aria-[current=true]:text-teal-200">
                        <span>{label[0]?.toUpperCase() + label.slice(1)}</span>
                        <span className="tabular-nums">{score}</span>
                      </Link>
                    ))}
                  </div>
                  <ScoreParts laptop={laptop} />
                </Card>
                <Card title="What reviewers said">
                  {laptop.pros.length + laptop.cons.length > 0 ? (
                    <div className="space-y-3">
                      <List title="Liked" items={laptop.pros} />
                      <List title="Disliked" items={laptop.cons} />
                    </div>
                  ) : <p>There is no review of this laptop in the data.</p>}
                  <p className="mt-3 text-xs text-stone-500 dark:text-stone-400">
                    {laptop.has_own_review ? "Specs and review points: Notebookcheck."
                      : "Specs: public laptop listings."}
                  </p>
                </Card>
              </div>
            </div>
            <Group title="Other versions of this model" laptops={data.variants} query={query}
              note={others > 0 ? `The ${data.variants.length} cheapest of ${data.variant_count}.` : "Same model, different parts."} />
            <Group title="Similar laptops" laptops={data.alternatives} query={query}
              note="Other models with the same kind of graphics, closest in price, screen size, RAM and weight." />
          </div>
        )}
      </main>
    </>
  );
}
