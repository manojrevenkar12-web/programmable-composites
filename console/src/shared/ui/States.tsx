import { motion } from "framer-motion";
import type { ReactNode } from "react";
import { dur, ease } from "../motion";

/** Skeleton shaped like the content that will replace it. */
export function Skeleton({ rows = 4, label }: { rows?: number; label: string }) {
  return (
    <div role="status" aria-label={`Loading ${label}`} className="card space-y-3">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="h-4 animate-pulse rounded bg-rule-soft" style={{ width: `${92 - i * 11}%` }} />
      ))}
    </div>
  );
}

export function ErrorState({ what, error, onRetry }: { what: string; error: Error; onRetry: () => void }) {
  return (
    <motion.div role="alert" className="card border-fail/40 bg-fail-soft/40"
      initial={{ opacity: 0 }} animate={{ opacity: 1, transition: { duration: dur.quick, ease: ease.out } }}>
      <p className="font-medium text-fail">Could not load {what}.</p>
      <p className="mt-1 font-mono text-micro text-graphite">{error.message}</p>
      <button onClick={onRetry} className="mt-4 rounded border border-fail/50 px-3 py-1.5 text-sm text-fail hover:bg-fail-soft">
        Try again
      </button>
    </motion.div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="card text-center">
      <p className="font-medium text-graphite">{title}</p>
      {children && <div className="mt-1 text-sm text-pencil">{children}</div>}
    </div>
  );
}
