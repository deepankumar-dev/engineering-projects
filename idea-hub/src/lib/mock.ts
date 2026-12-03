// Deterministic pseudo-random generator so each idea's demo data
// looks stable across renders but different from every other idea.
export function mulberry32(seed: number) {
  let a = seed;
  return function () {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function rngFor(seed: number, salt = 0) {
  return mulberry32(seed * 9301 + salt * 49297 + 233280);
}

export function randRange(rng: () => number, min: number, max: number) {
  return min + rng() * (max - min);
}

export function randInt(rng: () => number, min: number, max: number) {
  return Math.floor(randRange(rng, min, max + 1));
}

export function pick<T>(rng: () => number, arr: T[]): T {
  return arr[Math.floor(rng() * arr.length)];
}

export function series(seed: number, salt: number, n: number, start: number, volatility: number) {
  const rng = rngFor(seed, salt);
  const out: number[] = [start];
  for (let i = 1; i < n; i++) {
    const drift = (rng() - 0.48) * volatility;
    out.push(Math.max(0, out[i - 1] * (1 + drift)));
  }
  return out;
}

export function fmtCurrency(n: number, ccy = "INR") {
  const symbol = ccy === "INR" ? "₹" : "$";
  if (Math.abs(n) >= 10000000) return `${symbol}${(n / 10000000).toFixed(2)}Cr`;
  if (Math.abs(n) >= 100000) return `${symbol}${(n / 100000).toFixed(2)}L`;
  if (Math.abs(n) >= 1000) return `${symbol}${(n / 1000).toFixed(1)}k`;
  return `${symbol}${n.toFixed(0)}`;
}

export function fmtPct(n: number) {
  return `${n >= 0 ? "+" : ""}${n.toFixed(2)}%`;
}

export function uid() {
  return Math.random().toString(36).slice(2, 10);
}

const COMPANIES = ["Aarav Tech", "Nimbus Retail", "Solaris Energy", "Vertex Pharma", "Orion Steel", "Kavya Foods", "Bluewave Logistics", "Zenith Motors", "Indus Textiles", "Meridian Bank", "Pinnacle Realty", "Sundial Agro", "Novaspan IT", "Coral Chemicals", "Granite Cement"];
export function companyName(rng: () => number) {
  return pick(rng, COMPANIES);
}
