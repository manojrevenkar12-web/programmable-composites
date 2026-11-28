import { motion } from "framer-motion";
import { STAGGER, dur, ease } from "../../shared/motion";

const COLOUR: Record<number, string> = { 0: "var(--color-ply-0)", 45: "var(--color-ply-45)", [-45]: "var(--color-ply-m45)", 90: "var(--color-ply-90)" };
const NAME: Record<number, string> = { 0: "0°", 45: "+45°", [-45]: "−45°", 90: "90°" };

/** The full symmetric stack, outer ply on top; the mid-plane is marked. */
export function PlyStack({ half }: { half: number[] }) {
  const full = [...half, ...[...half].reverse()];
  return (
    <figure aria-label={`Stacking sequence [${half.map((a) => NAME[a]).join("/")}]s`}>
      <div className="flex flex-col gap-[2px]">
        {full.map((a, i) => (
          <motion.div key={i} className="flex items-center gap-3"
            initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }}
            transition={{ duration: dur.standard, ease: ease.out, delay: Math.min(i * STAGGER, 0.4) }}>
            <span className="h-3 flex-1 rounded-sm" style={{ background: COLOUR[a] }} />
            <span className="w-10 text-right font-mono text-micro text-pencil">{NAME[a]}</span>
            {i === half.length - 1 && <span className="sr-only">mid-plane</span>}
          </motion.div>
        ))}
      </div>
      <figcaption className="mt-3 flex flex-wrap gap-3 font-mono text-micro text-graphite">
        {[0, 45, -45, 90].map((a) => (
          <span key={a} className="inline-flex items-center gap-1.5">
            <span className="h-2 w-4 rounded-sm" style={{ background: COLOUR[a] }} /> {NAME[a]} × {full.filter((x) => x === a).length}
          </span>
        ))}
      </figcaption>
    </figure>
  );
}
