import { ChevronLeft, ChevronRight, Info, SlidersHorizontal, X } from "lucide-react";
import { useEffect, useLayoutEffect, useState, type ReactNode } from "react";
import type { Facets, LaptopPage } from "../api";
import { activeFilters, change, chosenScreen, clearFilters, nameOf, screen, SCREENS, switchCurrency,
  toggle } from "../browse";
import { Header } from "../components/Header";
import { SmallCard } from "../components/SmallCard";
import { navigate, restoreScroll } from "../router";
import { useGet } from "../useGet";

const BOX = "w-full rounded-lg border border-stone-300 bg-white px-2 py-1.5 dark:border-stone-700 dark:bg-stone-900";
const SORTS = [["score", "Highest score"], ["price", "Lowest price"], ["price_desc", "Highest price"],
  ["weight", "Lightest"], ["ram", "Most RAM"], ["screen", "Largest screen"],
  ["battery", "Largest battery (Wh)"], ["name", "Name"]] as const;
const WAIT = 400; // after the last key, before searching

/** A text or number field that searches shortly after typing stops. */
function Typed({ label, value, onValue, type = "text", placeholder }: {
  label: string; value: string; onValue: (value: string) => void;
  type?: "text" | "number"; placeholder?: string;
}) {
  const [draft, setDraft] = useState(value);
  const [from, setFrom] = useState(value);
  if (value !== from) { // changed elsewhere, for example by the Back button
    setFrom(value);
    if (type === "text" ? value !== draft.trim() : value !== draft) setDraft(value);
  }
  const clean = draft.trim();
  const valid = type === "text" || clean === "" || (Number.isFinite(Number(clean)) && Number(clean) >= 0);
  useEffect(() => {
    if (clean === value || !valid) return;
    const timer = setTimeout(() => onValue(clean), WAIT);
    return () => clearTimeout(timer);
  });
  return (
    <input type={type === "number" ? "text" : "search"} inputMode={type === "number" ? "decimal" : undefined}
      value={draft} maxLength={type === "number" ? 9 : 100} aria-label={label} placeholder={placeholder}
      aria-invalid={!valid} onChange={(e) => setDraft(e.target.value)}
      className={`${BOX} aria-invalid:border-red-600`} />
  );
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <fieldset>
      <legend className="mb-1.5 font-medium">{title}</legend>
      {children}
    </fieldset>
  );
}

function Choice({ label, value, options, onValue }: {
  label: string; value: string; options: (readonly [string, string])[]; onValue: (value: string) => void;
}) {
  return (
    <select aria-label={label} value={value} onChange={(e) => onValue(e.target.value)} className={BOX}>
      {options.map(([name, text]) => <option key={name} value={name}>{text}</option>)}
    </select>
  );
}

function Checks({ name, options, query, go }: {
  name: string; options: { value: string; count: number }[]; query: string; go: (query: string) => void;
}) {
  const chosen = new URLSearchParams(query).getAll(name);
  return (
    <div className="max-h-52 space-y-1 overflow-y-auto pr-1">
      {options.map(({ value, count }) => (
        <label key={value} className="flex cursor-pointer items-center gap-2">
          <input type="checkbox" checked={chosen.includes(value)} className="accent-teal-700"
            onChange={() => go(toggle(query, name, value))} />
          <span className="min-w-0 flex-1 break-words">{nameOf(value)}</span>
          <span className="text-xs text-stone-500 tabular-nums dark:text-stone-400">
            {count.toLocaleString("en-US")}
          </span>
        </label>
      ))}
    </div>
  );
}

function Filters({ query, facets, go }: { query: string; facets: Facets; go: (query: string) => void }) {
  const now = new URLSearchParams(query);
  const value = (name: string) => now.get(name) ?? "";
  const set = (name: string) => (v: string) => go(change(query, name, v));
  const taka = value("currency") === "bdt";
  return (
    <div className="space-y-5 text-sm">
      <Group title="Budget">
        <div className="mb-2 flex gap-1" role="group" aria-label="Currency">
          {([["usd", "$ Dollar"], ["bdt", "৳ Taka"]] as const).map(([name, label]) => (
            <button key={name} type="button" aria-pressed={taka === (name === "bdt")}
              onClick={() => go(switchCurrency(query, name, facets.bdt_per_usd))}
              className="flex-1 rounded-lg border border-stone-300 px-2 py-1 aria-pressed:border-teal-700 aria-pressed:bg-teal-100 aria-pressed:text-teal-900 dark:border-stone-700 dark:aria-pressed:bg-teal-950 dark:aria-pressed:text-teal-200">
              {label}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2">
          <Typed type="number" label="Lowest price" placeholder="From" value={value("price_min")} onValue={set("price_min")} />
          <span aria-hidden>–</span>
          <Typed type="number" label="Highest price" placeholder="To" value={value("price_max")} onValue={set("price_max")} />
        </div>
        {taka && (
          <p className="mt-1 text-xs text-stone-500 dark:text-stone-400">
            Counted as ৳{facets.bdt_per_usd} for each dollar, which is this project's assumption.
          </p>
        )}
      </Group>
      <Group title="Brand"><Checks name="brand" options={facets.brand} query={query} go={go} /></Group>
      <Group title="RAM">
        <Choice label="RAM" value={value("ram_min")} onValue={set("ram_min")}
          options={[["", "Any"], ...["8", "16", "32", "64"].map((n) => [n, `${n} GB or more`] as const)]} />
      </Group>
      <Group title="Storage">
        <Choice label="Storage" value={value("storage_min")} onValue={set("storage_min")}
          options={[["", "Any"], ["256", "256 GB or more"], ["512", "512 GB or more"],
            ["1024", "1 TB or more"], ["2048", "2 TB or more"]]} />
      </Group>
      <Group title="Graphics">
        <Choice label="Graphics" value={value("graphics")} onValue={set("graphics")}
          options={[["", "Any"], ["dedicated", "Dedicated (for games, 3D, AI)"], ["integrated", "Integrated"]]} />
      </Group>
      <Group title="Screen size">
        <Choice label="Screen size" value={chosenScreen(query)} onValue={(v) => go(screen(query, v))}
          options={[["", "Any"], ...SCREENS.map(([name]) => [name, name] as const)]} />
      </Group>
      <Group title="Weight">
        <Choice label="Weight" value={value("weight_max")} onValue={set("weight_max")}
          options={[["", "Any"], ...["1.2", "1.5", "2", "2.5"].map((n) => [n, `Up to ${n} kg`] as const)]} />
      </Group>
      <Group title="Processor"><Checks name="cpu" options={facets.cpu_maker} query={query} go={go} /></Group>
      <Group title="Screen type"><Checks name="panel" options={facets.panel_type} query={query} go={go} /></Group>
      <Group title="System"><Checks name="os" options={facets.os} query={query} go={go} /></Group>
      <Group title="Other">
        {[["touch", "Touchscreen"], ["reviewed", "Has a review"]].map(([name, label]) => (
          <label key={name} className="flex cursor-pointer items-center gap-2 py-0.5">
            <input type="checkbox" className="accent-teal-700" checked={value(name!) === "true"}
              onChange={(e) => set(name!)(e.target.checked ? "true" : "")} />
            {label}
          </label>
        ))}
      </Group>
    </div>
  );
}

function Pages({ query, page, pages }: { query: string; page: number; pages: number }) {
  if (pages < 2) return null;
  const button = "flex items-center gap-1 rounded-lg border border-stone-300 px-3 py-1.5 hover:border-teal-600 disabled:opacity-40 dark:border-stone-700";
  const open = (n: number) => {
    navigate(`/laptops?${change(query, "page", String(n))}`);
    window.scrollTo(0, 0);
  };
  return (
    <nav aria-label="Result pages" className="flex items-center justify-center gap-4 py-6 text-sm">
      <button type="button" className={button} disabled={page <= 1} onClick={() => open(page - 1)}>
        <ChevronLeft className="size-4" aria-hidden /> Previous
      </button>
      <span className="tabular-nums">Page {page} of {pages}</span>
      <button type="button" className={button} disabled={page >= pages} onClick={() => open(page + 1)}>
        Next <ChevronRight className="size-4" aria-hidden />
      </button>
    </nav>
  );
}

export function Browse({ query, address }: { query: string; address: string }) {
  const { data, error, busy, retry } = useGet<LaptopPage>(`/api/laptops${query && `?${query}`}`);
  const { data: facets } = useGet<Facets>("/api/facets");
  const [open, setOpen] = useState(false); // the filters, on a small screen
  const now = new URLSearchParams(query);
  const go = (next: string) => navigate(`/laptops${next && `?${next}`}`, { stay: true });
  const type = (next: string) => navigate(`/laptops${next && `?${next}`}`, { replace: true, stay: true });
  const active = activeFilters(query, facets ?? null);

  useLayoutEffect(() => { if (!busy) restoreScroll(address); }, [address, busy]);

  return (
    <>
      <Header page="browse" />
      <main className="mx-auto max-w-6xl gap-8 px-4 py-6 lg:grid lg:grid-cols-[15rem_1fr]">
        <aside aria-label="Filters">
          <button type="button" onClick={() => setOpen(!open)} aria-expanded={open}
            className="mb-4 flex w-full items-center justify-center gap-2 rounded-lg border border-stone-300 py-2 text-sm lg:hidden dark:border-stone-700">
            <SlidersHorizontal className="size-4" aria-hidden />
            {open ? "Hide filters" : `Filters${active.length ? ` (${active.length})` : ""}`}
          </button>
          <div className={`${open ? "mb-6" : "hidden"} lg:block`}>
            {facets && <Filters query={query} facets={facets} go={go} />}
          </div>
        </aside>
        <div className="min-w-0">
          <h2 className="mb-3 text-xl font-semibold">All laptops</h2>
          <div className="mb-3 grid gap-2 text-sm sm:grid-cols-[1fr_auto_auto]">
            <Typed label="Search by name, processor or graphics" value={now.get("q") ?? ""}
              placeholder="Name, processor or graphics, like ThinkPad or RTX 4060"
              onValue={(v) => type(change(query, "q", v))} />
            <Choice label="Score for" value={now.get("use") ?? "general"}
              onValue={(v) => go(change(query, "use", v === "general" ? null : v))}
              options={Object.entries(facets?.uses ?? { general: "general use" })
                .map(([name, label]) => [name, `Score for ${label}`] as const)} />
            <Choice label="Order" value={now.get("sort") ?? "score"}
              onValue={(v) => go(change(query, "sort", v === "score" ? null : v))} options={[...SORTS]} />
          </div>
          {active.length > 0 && (
            <div role="group" aria-label="Active filters" className="mb-3 flex flex-wrap gap-1.5 text-xs">
              {active.map(({ label, without }) => (
                <button key={label} type="button" onClick={() => go(without)} aria-label={`Remove: ${label}`}
                  className="flex items-center gap-1 rounded-full bg-teal-100 py-1 pr-1.5 pl-2.5 text-teal-900 hover:bg-teal-200 dark:bg-teal-950 dark:text-teal-200 dark:hover:bg-teal-900">
                  {label} <X className="size-3" aria-hidden />
                </button>
              ))}
              <button type="button" onClick={() => go(clearFilters(query))} className="px-1.5 underline">
                Clear all
              </button>
            </div>
          )}
          {error ? (
            <div role="alert" className="space-y-3 py-10 text-center">
              <p className="text-red-700 dark:text-red-400">{error}</p>
              <button type="button" onClick={retry} className="mr-4 underline">Try again</button>
              <button type="button" onClick={() => go("")} className="underline">Show all laptops</button>
            </div>
          ) : (
            <div aria-busy={busy} className={busy ? "opacity-60" : ""}>
              <p aria-live="polite" className="mb-3 text-sm text-stone-600 dark:text-stone-300">
                {data ? `${data.total.toLocaleString("en-US")} ${data.total === 1 ? "laptop" : "laptops"}` : "Loading…"}
              </p>
              {data && data.unknown > 0 && (
                <p className="mb-3 flex gap-1.5 text-xs text-stone-500 dark:text-stone-400">
                  <Info className="mt-px size-3.5 shrink-0" aria-hidden />
                  {data.unknown.toLocaleString("en-US")} more might fit, but the data doesn't give a spec you
                  filter on, so they are left out.
                </p>
              )}
              {data?.total === 0 && (
                <p className="py-10 text-center">No laptop has all of this. Remove a filter above.</p>
              )}
              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {data?.laptops.map((l) => <SmallCard key={l.id} laptop={l} query={query} />)}
              </div>
              {data && <Pages query={query} page={data.page} pages={data.pages} />}
              <p className="text-center text-xs text-stone-500 dark:text-stone-400">
                Prices come from the dataset and may be out of date. Scores are this project's own
                estimates from the specs, not benchmark results.
              </p>
            </div>
          )}
        </div>
      </main>
    </>
  );
}
