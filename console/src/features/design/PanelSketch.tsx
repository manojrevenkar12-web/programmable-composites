import type { Panel } from "../../shared/data";

/** Plan view of the panel with its design loads drawn to scale against each other. */
export function PanelSketch({ panel }: { panel: Panel }) {
  const W = 320, H = 220, pad = 46;
  const s = Math.min((W - 2 * pad) / panel.a, (H - 2 * pad) / panel.b);
  const w = panel.a * s, h = panel.b * s, x0 = (W - w) / 2, y0 = (H - h) / 2;
  const peak = Math.max(Math.abs(panel.Nx), Math.abs(panel.Ny), Math.abs(panel.Nxy), 1);
  const len = (v: number) => 10 + 26 * (Math.abs(v) / peak);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" className="w-full"
      aria-label={`Panel ${panel.a} by ${panel.b} mm; Nx ${panel.Nx}, Ny ${panel.Ny}, Nxy ${panel.Nxy} N/mm`}>
      <defs>
        <marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0,0 L8,4 L0,8 z" fill="var(--color-cobalt)" />
        </marker>
      </defs>
      <rect x={x0} y={y0} width={w} height={h} fill="var(--color-cobalt-soft)" stroke="var(--color-ink)" strokeWidth="1.2" />
      {panel.Nx !== 0 && (
        <>
          <line x1={x0 - len(panel.Nx) - 4} y1={H / 2} x2={x0 - 4} y2={H / 2} stroke="var(--color-cobalt)" strokeWidth="2" markerEnd={panel.Nx < 0 ? "url(#arrow)" : undefined} markerStart={panel.Nx > 0 ? "url(#arrow)" : undefined} />
          <line x1={x0 + w + len(panel.Nx) + 4} y1={H / 2} x2={x0 + w + 4} y2={H / 2} stroke="var(--color-cobalt)" strokeWidth="2" markerEnd={panel.Nx < 0 ? "url(#arrow)" : undefined} markerStart={panel.Nx > 0 ? "url(#arrow)" : undefined} />
          <text x={x0 - 6} y={H / 2 - 8} textAnchor="end" className="fill-graphite font-mono" fontSize="10">Nx {panel.Nx}</text>
        </>
      )}
      {panel.Ny !== 0 && (
        <>
          <line x1={W / 2} y1={y0 - len(panel.Ny) - 4} x2={W / 2} y2={y0 - 4} stroke="var(--color-cobalt)" strokeWidth="2" markerEnd={panel.Ny < 0 ? "url(#arrow)" : undefined} markerStart={panel.Ny > 0 ? "url(#arrow)" : undefined} />
          <line x1={W / 2} y1={y0 + h + len(panel.Ny) + 4} x2={W / 2} y2={y0 + h + 4} stroke="var(--color-cobalt)" strokeWidth="2" markerEnd={panel.Ny < 0 ? "url(#arrow)" : undefined} markerStart={panel.Ny > 0 ? "url(#arrow)" : undefined} />
          <text x={W / 2 + 8} y={y0 - 10} className="fill-graphite font-mono" fontSize="10">Ny {panel.Ny}</text>
        </>
      )}
      {panel.Nxy !== 0 && (
        <>
          <line x1={x0 + w * 0.25} y1={y0 - 6} x2={x0 + w * 0.25 + len(panel.Nxy)} y2={y0 - 6} stroke="var(--color-amber)" strokeWidth="2" markerEnd="url(#arrow)" />
          <line x1={x0 + w * 0.75} y1={y0 + h + 6} x2={x0 + w * 0.75 - len(panel.Nxy)} y2={y0 + h + 6} stroke="var(--color-amber)" strokeWidth="2" markerEnd="url(#arrow)" />
          <text x={x0 + w * 0.75 + 6} y={y0 + h + 18} className="fill-graphite font-mono" fontSize="10">Nxy {panel.Nxy}</text>
        </>
      )}
      <text x={x0 + w / 2} y={y0 + h / 2 + 4} textAnchor="middle" className="fill-graphite font-mono" fontSize="11">
        {panel.a} × {panel.b} mm
      </text>
    </svg>
  );
}
