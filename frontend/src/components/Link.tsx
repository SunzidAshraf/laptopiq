import type { AnchorHTMLAttributes } from "react";
import { navigate } from "../router";

/** A normal link, except that a plain click does not reload the page. */
export function Link({ to, stay, ...rest }: { to: string; stay?: boolean }
  & Omit<AnchorHTMLAttributes<HTMLAnchorElement>, "href">) {
  return (
    <a {...rest} href={to} onClick={(event) => {
      if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      navigate(to, { stay });
    }} />
  );
}
