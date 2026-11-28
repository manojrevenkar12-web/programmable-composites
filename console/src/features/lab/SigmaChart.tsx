import { motion } from "framer-motion";
import type { LabSnapshot } from "../../shared/data";
import { dur, ease } from "../../shared/motion";

const FILL: Record<string, string> = { cnt: "var(--color-cobalt)", gnp: "var(--color-amber)" };

/** Measured conductivity against filler loading, with the physics prior and the spec line. */
export function SigmaChart({ lab }: { lab: LabSnapshot }) {
  const W = 560, H = 300, ml = 52, mr = 16, mt = 16, mb = 40;
  const ys = [...lab.log.filter((m) => m.log10_sigma_z !== null).map((m) => m.log10_sigma_z!), ...lab.prior.map((p) => p.log10_sigma_z)];
  const ymin = Math.floor(Math.min(-1, ...ys)), ymax = Math.ceil(Math.max(3, ...ys));
  const sx = (w: number) => ml + ((W - ml - mr) * w) / 3;
  const sy = (v: number) => H - mb - ((H - mt - mb) * (v - ymin)) / (ymax - ymin);
  const line = (f: string) => lab.prior.filter((p) => p.filler === f).map((p, i) => `${i ? "L" : "M"}${sx(p.filler_wt).toFixed(1)},${sy(p.log10_sigma_z).toFixed(1)}`).join(" ");
  const spec = lab.spec.log10_sigma_z.min;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" className="w-full" aria-label="Measured through-thickness conductivity against filler loading">
      {Array.from({ length: ymax - ymin + 1 }, (_, i) => ymin + i).map((v) => (
        <g key={v}>
          <line x1={ml} x2={W - mr} y1={sy(v)} y2={sy(v)} stroke="var(--color-rule-soft)" />
          <text x={ml - 8} y={sy(v) + 4} textAnchor="end" fontSize="10" className="fill-pencil font-mono">{v}</text>
        </g>
      ))}
      {[0, 1, 2, 3].map((w) => <text key={w} x={sx(w)} y={H - mb + 16} textAnchor="middle" fontSize="10" className="fill-pencil font-mono">{w} wt%</text>)}
      <line x1={ml} x2={W - mr} y1={sy(spec)} y2={sy(spec)} stroke="var(--color-ok)" strokeDasharray="4 3" />
      <text x={W - mr} y={sy(spec) - 6} textAnchor="end" fontSize="10" className="fill-ok font-mono">spec ≥ {spec}</text>
      {["cnt", "gnp"].map((f) => <path key={f} d={line(f)} fill="none" stroke={FILL[f]} strokeOpacity="0.45" strokeWidth="2" strokeDasharray="2 3" />)}
      {lab.log.map((m, i) => m.processable && m.log10_sigma_z !== null ? (
        <motion.circle key={i} cx={sx(m.filler_wt)} cy={sy(m.log10_sigma_z)} r="5" fill={FILL[m.filler]} stroke="var(--color-sheet)" strokeWidth="1.5"
          initial={{ opacity: 0, scale: 0.4 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: dur.quick, ease: ease.out, delay: Math.min(i * 0.03, 0.5) }} />
      ) : (
        <text key={i} x={sx(m.filler_wt)} y={H - mb - 6} textAnchor="middle" fontSize="12" fill="var(--color-fail)" aria-label="could not be infused">×</text>
      ))}
      <circle cx={ml + 4} cy={mt + 4} r="4" fill={FILL.cnt} /><text x={ml + 12} y={mt + 8} fontSize="10" className="fill-graphite font-mono">CNT</text>
      <circle cx={ml + 52} cy={mt + 4} r="4" fill={FILL.gnp} /><text x={ml + 60} y={mt + 8} fontSize="10" className="fill-graphite font-mono">GNP</text>
      <text x={ml} y={H - 6} fontSize="10" className="fill-pencil font-mono">log10 S/m · dotted: micromechanics prediction · ×: resin too viscous to infuse</text>
    </svg>
  );
}
