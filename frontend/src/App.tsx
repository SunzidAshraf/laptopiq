import { useCallback, useEffect, useRef, useState } from "react";
import { Header } from "./components/Header";
import { Link } from "./components/Link";
import { Browse } from "./pages/Browse";
import { Chat } from "./pages/Chat";
import { LaptopPage } from "./pages/LaptopPage";
import { navigate, route, useAddress } from "./router";

export default function App() {
  const address = useAddress();
  const now = route(address);
  const [about, setAbout] = useState<{ id: number; model: string } | null>(null);
  const list = useRef("/laptops"); // the last list, with its filters, for "All laptops"
  const asked = useCallback(() => setAbout(null), []);

  useEffect(() => {
    if (now.page === "browse") list.current = address;
    if (now.page !== "laptop") {
      document.title = { chat: "LaptopIQ", browse: "All laptops · LaptopIQ", missing: "Not found · LaptopIQ" }[now.page];
    }
  }, [address, now.page]);

  return (
    <>
      {/* Stays in place while hidden, so that an answer on its way is not lost. */}
      <Chat shown={now.page === "chat"} about={about} onAsked={asked} />
      {now.page === "browse" && <Browse query={now.query} address={address} />}
      {now.page === "laptop" && (
        <LaptopPage key={now.id} id={now.id} query={now.query} address={address} back={list.current}
          onAsk={(laptop) => { setAbout(laptop); navigate("/"); }} />
      )}
      {now.page === "missing" && (
        <>
          <Header page="" />
          <main className="py-16 text-center">
            <p className="mb-3">This page does not exist.</p>
            <Link to="/laptops" className="underline">Show all laptops</Link>
          </main>
        </>
      )}
    </>
  );
}
