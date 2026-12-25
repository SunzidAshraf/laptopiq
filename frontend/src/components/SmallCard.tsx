import type { Laptop } from "../api";
import { laptopAddress } from "../browse";
import { facts, LowPrice } from "./LaptopCard";
import { Link } from "./Link";

/** One laptop in a list. The whole card opens its page. */
export function SmallCard({ laptop, query = "" }: { laptop: Laptop; query?: string }) {
  return (
    <article className="relative flex flex-col rounded-xl border border-stone-200 bg-white p-4 text-sm shadow-xs hover:border-teal-600 dark:border-stone-800 dark:bg-stone-900">
      <h3 className="font-semibold break-words">
        <Link to={laptopAddress(laptop.id, query)} className="after:absolute after:inset-0 after:rounded-xl">
          {laptop.model}
        </Link>
      </h3>
      <p className="mt-1 text-stone-600 dark:text-stone-300">{facts(laptop)}</p>
      {laptop.low_price && <LowPrice />}
      <div className="mt-auto flex flex-wrap items-baseline justify-between gap-x-3 pt-3">
        <span className="font-semibold">{laptop.price || "Price not known"}</span>
        <span className="text-xs text-teal-700 dark:text-teal-400">
          {laptop.fit.score}/100 for {laptop.fit.label}
        </span>
      </div>
      {laptop.has_own_review && (
        <span className="text-xs text-stone-500 dark:text-stone-400">Has a review</span>
      )}
    </article>
  );
}
