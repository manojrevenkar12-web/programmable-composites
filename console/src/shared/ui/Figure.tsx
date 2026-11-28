/** A number with its unit and what it means: the console's main unit of information. */
export function Figure({ value, unit, label, tone = "ink" }: { value: string; unit?: string; label: string; tone?: "ink" | "cobalt" | "ok" | "fail" | "amber" }) {
  const colour = { ink: "text-ink", cobalt: "text-cobalt", ok: "text-ok", fail: "text-fail", amber: "text-amber" }[tone];
  return (
    <div className="card">
      <p className="eyebrow">{label}</p>
      <p className={`mt-2 font-mono text-figure ${colour}`}>
        {value}
        {unit && <span className="ml-1 text-base text-pencil">{unit}</span>}
      </p>
    </div>
  );
}
