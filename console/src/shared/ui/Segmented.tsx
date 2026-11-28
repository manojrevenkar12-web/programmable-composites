import { motion } from "framer-motion";
import { dur, ease } from "../motion";

export function Segmented<T extends string>({ value, options, onChange, label }: {
  value: T; options: { value: T; label: string }[]; onChange: (v: T) => void; label: string;
}) {
  return (
    <div role="tablist" aria-label={label} className="inline-flex flex-wrap gap-1 rounded-card border border-rule bg-sheet p-1">
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button key={o.value} role="tab" aria-selected={on} onClick={() => onChange(o.value)}
            className={`relative rounded px-3 py-1.5 text-sm transition-colors ${on ? "text-sheet" : "text-graphite hover:text-ink"}`}>
            {on && (
              <motion.span layoutId={`seg-${label}`} className="absolute inset-0 rounded bg-ink"
                transition={{ duration: dur.standard, ease: ease.move }} />
            )}
            <span className="relative">{o.label}</span>
          </button>
        );
      })}
    </div>
  );
}
