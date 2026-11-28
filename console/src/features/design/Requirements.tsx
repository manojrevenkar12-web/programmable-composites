import { motion } from "framer-motion";
import { LABELS, type Bounds } from "../../shared/data";
import { dur, ease } from "../../shared/motion";

const fmt = (v: number) => (Math.abs(v) >= 100 ? v.toFixed(0) : v.toFixed(2));

/** Each requirement with the verified value and how much room is left. */
export function Requirements({ require, perf, margins }: {
  require: Record<string, Bounds>; perf: Record<string, number> | null; margins: Record<string, number> | null;
}) {
  return (
    <ul className="divide-y divide-rule-soft">
      {Object.entries(require).map(([k, b], i) => {
        const v = perf?.[k];
        const m = margins?.[k];
        const ok = m !== undefined && m >= 0;
        const bound = [b.min !== null ? `≥ ${fmt(b.min)}` : null, b.max !== null ? `≤ ${fmt(b.max)}` : null].filter(Boolean).join(" and ");
        return (
          <motion.li key={k} className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 py-3"
            initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}
            transition={{ duration: dur.standard, ease: ease.out, delay: i * 0.05 }}>
            <span className="text-sm text-graphite">{LABELS[k] ?? k}</span>
            <span className={`rounded px-2 py-0.5 font-mono text-micro ${v === undefined ? "bg-rule-soft text-pencil" : ok ? "bg-ok-soft text-ok" : "bg-fail-soft text-fail"}`}>
              {v === undefined ? "not met" : ok ? "met" : "missed"}
            </span>
            <span className="font-mono text-sm">
              {v !== undefined ? fmt(v) : "–"} <span className="text-pencil">required {bound}</span>
            </span>
            {m !== undefined && <span className="font-mono text-micro text-pencil">margin {fmt(m)}</span>}
          </motion.li>
        );
      })}
    </ul>
  );
}
