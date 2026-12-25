import { ChevronDown, Quote, TriangleAlert } from "lucide-react";
import { useId, useState } from "react";
import type { Laptop } from "../api";
import { laptopAddress } from "../browse";
import { SPECS, storage } from "../format";
import { Link } from "./Link";

export function ScoreParts({ laptop }: { laptop: Laptop }) {
  const { parts, weights, label } = laptop.fit;
  return (
    <div>
      <h4 className="mb-1 font-medium">Why this score for {label}</h4>
      <ul className="space-y-1.5">
        {Object.entries(parts).map(([name, points]) => (
          <li key={name} className="grid grid-cols-[6.5rem_1fr_5.5rem] items-center gap-2">
            <span>{name[0]?.toUpperCase() + name.slice(1)}</span>
            <span className="h-1.5 overflow-hidden rounded-full bg-stone-200 dark:bg-stone-700">
              <span className="block h-full rounded-full bg-teal-600 dark:bg-teal-400"
                style={{ width: `${points ?? 0}%` }} />
            </span>
            <span className="text-right text-xs text-stone-500 tabular-nums dark:text-stone-400">
              {points ?? "?"}/100 · {weights[name]}%
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-stone-500 dark:text-stone-400">
        The percentage is how much each part counts. The points are this project's own estimates from
        the specs, not benchmark results. Unknown parts (?) earn nothing.
      </p>
    </div>
  );
}

export const List = ({ title, items }: { title: string; items: string[] }) =>
  items.length ? (
    <div>
      <h4 className="font-medium">{title}</h4>
      <ul className="list-disc pl-5">{items.map((item) => <li key={item}>{item}</li>)}</ul>
    </div>
  ) : null;

export const facts = (laptop: Laptop) => [
  laptop.cpu_name, laptop.gpu, laptop.ram_gb && `${laptop.ram_gb} GB RAM`,
  laptop.storage_gb && storage(laptop.storage_gb),
  laptop.screen_inches && `${laptop.screen_inches}"`,
  laptop.weight_kg && `${+laptop.weight_kg.toFixed(2)} kg`,
].filter(Boolean).join(" · ");

export const LowPrice = () => (
  <p className="mt-2 flex gap-1.5 text-amber-700 dark:text-amber-400">
    <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
    This price is unusually low for these specs. It may be a mistake in the data.
  </p>
);

export function LaptopCard({ laptop, place, startOpen = false }: {
  laptop: Laptop;
  place?: number;
  startOpen?: boolean;
}) {
  const [open, setOpen] = useState(startOpen);
  const details = useId();
  return (
    <article className="rounded-xl border border-stone-200 bg-white p-4 text-sm shadow-xs dark:border-stone-800 dark:bg-stone-900">
      <div className="flex items-start justify-between gap-3">
        <h3 className="min-w-0 text-base font-semibold break-words">
          {place && <span className="mr-1.5 text-stone-400">{place}.</span>}{laptop.model}
        </h3>
        <div className="shrink-0 text-right">
          <div className="font-semibold">{laptop.price || "Price not known"}</div>
          <div className="text-xs text-teal-700 dark:text-teal-400">
            {laptop.fit.score}/100 for {laptop.fit.label}
          </div>
        </div>
      </div>
      <p className="mt-1 text-stone-600 dark:text-stone-300">{facts(laptop)}</p>
      {laptop.misses && (
        <p className="mt-2 text-amber-700 dark:text-amber-400">Does not meet: {laptop.misses}</p>
      )}
      {laptop.low_price && <LowPrice />}
      {laptop.praise.length > 0 && (
        <p className="mt-2 flex gap-1.5">
          <Quote className="mt-0.5 size-4 shrink-0 text-teal-600" aria-hidden />
          <span>Review: {laptop.praise.join("; ")}</span>
        </p>
      )}
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
        <button type="button" onClick={() => setOpen(!open)} aria-expanded={open}
          aria-controls={details}
          className="flex items-center gap-1 text-teal-700 hover:underline dark:text-teal-400">
          {open ? "Hide details" : "Details and score"}
          <ChevronDown className={`size-4 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden />
        </button>
        <Link to={laptopAddress(laptop.id, laptop.fit.use ? `use=${laptop.fit.use}` : "")}
          className="text-teal-700 hover:underline dark:text-teal-400">Full page</Link>
      </div>
      {open && (
        <div id={details} className="mt-3 space-y-4 border-t border-stone-200 pt-3 dark:border-stone-800">
          <ScoreParts laptop={laptop} />
          <dl className="grid grid-cols-[6.5rem_1fr] gap-x-2 gap-y-1">
            {SPECS.map(([name, value]) => (
              <div key={name} className="contents">
                <dt className="text-stone-500 dark:text-stone-400">{name}</dt>
                <dd className="break-words">{value(laptop)}</dd>
              </div>
            ))}
          </dl>
          <List title="Reviewers liked" items={laptop.pros} />
          <List title="Reviewers disliked" items={laptop.cons} />
          <p className="text-xs text-stone-500 dark:text-stone-400">
            {laptop.has_own_review ? "Specs and review points: Notebookcheck." :
              "Source: public laptop listings. No review in the data."}
            {laptop.similar_models > 0 && ` ${laptop.similar_models} similar models also match.`}
          </p>
        </div>
      )}
    </article>
  );
}
