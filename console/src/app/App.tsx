import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useState } from "react";
import { DataPage } from "../features/data/DataPage";
import { DesignPage } from "../features/design/DesignPage";
import { LabPage } from "../features/lab/LabPage";
import { ResultsPage } from "../features/results/ResultsPage";
import { rise } from "../shared/motion";

const ROUTES = [
  { id: "design", label: "Inverse design", Page: DesignPage },
  { id: "lab", label: "Lab assistant", Page: LabPage },
  { id: "data", label: "Test data", Page: DataPage },
  { id: "results", label: "Evidence", Page: ResultsPage },
] as const;
type RouteId = (typeof ROUTES)[number]["id"];

function useHashRoute(): RouteId {
  const read = () => (ROUTES.find((r) => `#/${r.id}` === window.location.hash)?.id ?? "design") as RouteId;
  const [route, setRoute] = useState<RouteId>(read);
  useEffect(() => {
    const on = () => setRoute(read());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}

export function App() {
  const route = useHashRoute();
  const { Page } = ROUTES.find((r) => r.id === route)!;
  return (
    <div className="mx-auto max-w-7xl px-gutter pb-16">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-rule py-6">
        <div>
          <p className="eyebrow">Organic materials research · decision support</p>
          <p className="mt-1 text-xl font-semibold tracking-tight">Programmable composites</p>
        </div>
        <nav aria-label="Sections" className="flex flex-wrap gap-1">
          {ROUTES.map((r) => (
            <a key={r.id} href={`#/${r.id}`} aria-current={r.id === route ? "page" : undefined}
              className={`rounded px-3 py-1.5 text-sm ${r.id === route ? "bg-ink text-sheet" : "text-graphite hover:bg-rule-soft"}`}>
              {r.label}
            </a>
          ))}
        </nav>
      </header>
      <AnimatePresence mode="wait">
        <motion.main key={route} {...rise} className="pt-8">
          <Page />
        </motion.main>
      </AnimatePresence>
    </div>
  );
}
