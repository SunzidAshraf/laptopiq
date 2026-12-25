import type { Laptop } from "../api";
import { SPECS } from "../format";

export function Comparison({ laptops }: { laptops: Laptop[] }) {
  const rows: [string, (l: Laptop) => string][] = [
    ["Price", (l) => l.price || "Not known"],
    [`Score for ${laptops[0]?.fit.label}`, (l) => `${l.fit.score}/100`],
    ...SPECS,
    ["Reviewers liked", (l) => l.pros.slice(0, 3).join("; ") || "No review"],
    ["Reviewers disliked", (l) => l.cons.slice(0, 3).join("; ") || (l.has_own_review ? "Nothing listed" : "No review")],
  ];
  return (
    <div className="overflow-x-auto rounded-xl border border-stone-200 bg-white dark:border-stone-800 dark:bg-stone-900"
      role="region" aria-label="Comparison" tabIndex={0}>
      <table className="w-full min-w-[28rem] text-left text-sm">
        <thead>
          <tr>
            <td className="p-3" />
            {laptops.map((l) => (
              <th key={l.id} scope="col" className="p-3 align-top font-semibold">{l.model}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(([name, value]) => (
            <tr key={name} className="border-t border-stone-100 dark:border-stone-800">
              <th scope="row" className="w-24 p-3 sm:w-32 align-top font-normal text-stone-500 dark:text-stone-400">
                {name}
              </th>
              {laptops.map((l) => <td key={l.id} className="p-3 align-top">{value(l)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
