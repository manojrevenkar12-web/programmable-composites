const n0 = new Intl.NumberFormat("en", { maximumFractionDigits: 0 });
const n1 = new Intl.NumberFormat("en", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

export const int = (x: number) => n0.format(x);
export const one = (x: number) => n1.format(x);
export const pct = (x: number) => `${n0.format(x * 100)}%`;
export const delta = (ours: number, base: number) => (base === 0 ? "n/a" : `${ours < base ? "−" : "+"}${n0.format(Math.abs((ours / base - 1) * 100))}%`);
/** "day 41, 14:20": the lab's clock (day index, decimal hour). */
export const when = (day: number, hour: number) => {
  const h = Math.floor(hour);
  const m = Math.round((hour - h) * 60);
  return `day ${day}, ${String(h).padStart(2, "0")}:${String(m === 60 ? 59 : m).padStart(2, "0")}`;
};
