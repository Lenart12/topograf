import type { AdminMapEntry } from '$lib/types';

export const DAY = 86_400_000;

export const RASTER_LABELS: Record<string, string> = {
  dtk50: 'DTK50',
  dtk25: 'DTK25',
  dtk10: 'DTK10',
  dtk5: 'DTK5',
  pas: 'Lidar (PAS)',
  pof: 'Ortofoto (POF)',
  otm: 'OpenTopoMap',
  osm: 'OpenStreetMap',
  '': 'Brez'
};
export const STATUS_LABELS: Record<AdminMapEntry['status'], string> = {
  ok: 'Ustvarjena',
  expired: 'Potekla',
  incomplete: 'Nedokončana',
  error: 'Napaka'
};
export const KIND_LABELS: Record<string, string> = {
  create_map: 'Karta',
  map_preview: 'Predogled',
  map_reambulation: 'Reambulacija'
};

export const is_map = (e: AdminMapEntry) => e.status === 'ok' || e.status === 'expired';
export const is_failed_map = (e: AdminMapEntry) => e.status === 'error' && e.kind === 'create_map';

export const fmt_int = (v: number) => Math.round(v).toLocaleString('sl-SI');
export const fmt_date = (ms: number) => new Date(ms).toLocaleString('sl-SI', { dateStyle: 'medium', timeStyle: 'short' });
export const fmt_pct = (part: number, whole: number) => (whole ? `${((100 * part) / whole).toLocaleString('sl-SI', { maximumFractionDigits: 1 })} %` : '–');
export function fmt_bytes(b: number) {
  const units = ['B', 'kB', 'MB', 'GB', 'TB'];
  const i = b > 0 ? Math.min(units.length - 1, Math.floor(Math.log(b) / Math.log(1000))) : 0;
  return `${(b / 1000 ** i).toLocaleString('sl-SI', { maximumFractionDigits: i ? 1 : 0 })} ${units[i]}`;
}

const PAPERS: Record<string, string> = { '14.8×21': 'A5', '21×29.7': 'A4', '29.7×42': 'A3', '42×59.4': 'A2', '59.4×84.1': 'A1' };
export function paper(e: { size_w_m: number; size_h_m: number }) {
  const [a, b] = [e.size_w_m, e.size_h_m].map((m) => Math.round(m * 1000) / 10).sort((x, y) => x - y);
  return PAPERS[`${a}×${b}`] ?? `${a.toLocaleString('sl-SI')} × ${b.toLocaleString('sl-SI')} cm`;
}

const SCALE_BINS = [5000, 10000, 15000, 25000, 50000];
export function scale_bin(scale: number) {
  const top = SCALE_BINS.find((s) => scale <= s);
  return top ? `do 1 : ${fmt_int(top)}` : `nad 1 : ${fmt_int(SCALE_BINS[SCALE_BINS.length - 1])}`;
}
export const SCALE_BIN_ORDER = [...SCALE_BINS.map(scale_bin), scale_bin(Infinity)];

// [label, count] pairs, most frequent first unless an order is given
export function count_by(entries: AdminMapEntry[], key: (e: AdminMapEntry) => string, order?: string[]) {
  const counts = new Map<string, number>();
  for (const e of entries) counts.set(key(e), (counts.get(key(e)) ?? 0) + 1);
  const pairs = [...counts];
  return order ? order.filter((k) => counts.has(k)).map((k) => [k, counts.get(k)!] as const) : pairs.sort((a, b) => b[1] - a[1]);
}

export const FEATURES: [string, (e: AdminMapEntry) => boolean][] = [
  ['Kontrolne točke', (e) => e.cps > 0],
  ['Poročilo KT', (e) => e.cp_report],
  ['Reambulacija', (e) => e.reambulation > 0],
  ['Lidar senčenje', (e) => e.pas_mix > 0],
  ['Magnetni sever', (e) => e.mag_north],
  ['Lastne slike', (e) => e.images],
  ['Označbe na karti', (e) => e.full_page],
  ['Večlistna karta', (e) => e.sheets.length > 1]
];

// Time axis buckets: days for up to two months, weeks for up to two years, months beyond
export function time_buckets(from: number, to: number) {
  const unit = to - from <= 62 * DAY ? 'day' : to - from <= 730 * DAY ? 'week' : 'month';
  const start = (ts: number) => {
    const d = new Date(ts);
    d.setHours(0, 0, 0, 0);
    if (unit === 'week') d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
    if (unit === 'month') d.setDate(1);
    return d.getTime();
  };
  const next = (ts: number) => {
    const d = new Date(ts);
    if (unit === 'month') d.setMonth(d.getMonth() + 1);
    else d.setDate(d.getDate() + (unit === 'week' ? 7 : 1));
    return d.getTime();
  };
  const starts: number[] = [];
  for (let t = start(from); t <= to; t = next(t)) starts.push(t);
  const position = new Map(starts.map((s, i) => [s, i]));
  const count = (entries: AdminMapEntry[]) => {
    const counts = starts.map(() => 0);
    for (const e of entries) {
      const i = position.get(start(e.created));
      if (i !== undefined) counts[i]++;
    }
    return counts;
  };
  const labels = starts.map((t) =>
    new Date(t).toLocaleDateString('sl-SI', unit === 'month' ? { month: 'short', year: 'numeric' } : { day: 'numeric', month: 'numeric', year: '2-digit' })
  );
  const title = { day: 'na dan', week: 'na teden', month: 'na mesec' }[unit];
  return { title, labels, count };
}
