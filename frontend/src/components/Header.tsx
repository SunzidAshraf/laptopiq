import { Laptop as LaptopIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "./Link";

const TABS: ["chat" | "browse", string, string][] = [["chat", "/", "Chat"], ["browse", "/laptops", "Browse"]];

export function Header({ page, children }: { page: "chat" | "browse" | ""; children?: ReactNode }) {
  return (
    <header className="flex items-center gap-3 border-b border-stone-200 px-4 py-3 sm:gap-6 dark:border-stone-800">
      <h1 className="flex items-center gap-2 font-semibold">
        <LaptopIcon className="size-5 text-teal-700 dark:text-teal-400" aria-hidden /> LaptopIQ
      </h1>
      <nav aria-label="Pages" className="flex gap-1 text-sm">
        {TABS.map(([name, to, label]) => (
          <Link key={name} to={to} aria-current={page === name ? "page" : undefined}
            className="rounded-lg px-2.5 py-1 text-stone-600 hover:bg-stone-200 aria-[current=page]:bg-teal-100 aria-[current=page]:text-teal-900 dark:text-stone-300 dark:hover:bg-stone-800 dark:aria-[current=page]:bg-teal-950 dark:aria-[current=page]:text-teal-200">
            {label}
          </Link>
        ))}
      </nav>
      <div className="ml-auto">{children}</div>
    </header>
  );
}
