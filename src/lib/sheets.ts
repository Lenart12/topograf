import { derived, get, writable, type Writable } from 'svelte/store';

// Sheet 1 holds the settings, every other sheet only the values that differ from them, by store name
export const MAX_SHEETS = 5;
export type Sheet = { overrides: Record<string, unknown>; cp_range?: [number, number] };
export const sheets = writable<Sheet[]>([{ overrides: {} }]);
export const active_sheet = writable(0);

const NONE = Symbol('no override');
type Override = unknown;

// How a store's value splits into sheet 1's value and one sheet's override
type Layer<T> = {
	base: Writable<T>;
	// Sheet i's value: a fresh copy, so in-place writes (bind on a nested field) never touch sheet 1's value
	apply(base: T, override: Override, has: boolean): T;
	// The new sheet 1 value and the override that give value v on a sheet other than 1
	write(v: T, base: T): [T, Override | typeof NONE];
};
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const layers: Record<string, { layer: Layer<any>; all: { subscribe: any } }> = {};

function layered<T>(name: string, layer: Layer<T>) {
	const all = derived([layer.base, sheets], ([b, ss]) =>
		ss.map((s, i) => (i === 0 ? b : layer.apply(b, s.overrides[name], name in s.overrides)))
	);
	layers[name] = { layer, all };
	// Sheet 1 only while a removed sheet's index is still active; an own value can be undefined (no files)
	const view = derived([all, active_sheet], ([a, i]) => (i < a.length ? a[i] : a[0]));
	function set(v: T) {
		const i = get(active_sheet);
		if (i === 0) return layer.base.set(v);
		const [base, override] = layer.write(v, get(layer.base));
		layer.base.set(base);
		sheets.update((ss) => {
			const overrides = { ...ss[i].overrides };
			if (override === NONE) delete overrides[name];
			else overrides[name] = override;
			ss[i] = { ...ss[i], overrides };
			return ss;
		});
	}
	return {
		subscribe: view.subscribe,
		set,
		update: (f: (v: T) => T) => set(f(get(view))),
		all
	};
}

// A flat object, each key overridden on its own. Shared keys are the same on every sheet, written to sheet 1
export function sheet_object<T extends Record<string, unknown>>(
	name: string,
	initial: T,
	shared: (keyof T)[] = []
) {
	const write = (v: T, b: T): [T, Override | typeof NONE] => {
		const base = { ...b };
		for (const k of shared) base[k] = v[k];
		const override: Partial<T> = {};
		for (const k in v) if (!shared.includes(k) && v[k] !== base[k]) override[k] = v[k];
		return [base, Object.keys(override).length ? override : NONE];
	};
	return layered<T>(name, {
		base: writable(initial),
		apply: (b, o) => ({ ...b, ...(o as Partial<T>) }),
		write
	});
}

// A single value (a FileList), overridden as a whole
export function sheet_value<T>(name: string, initial: T) {
	return layered<T>(name, {
		base: writable(initial),
		apply: (b, o, has) => (has ? (o as T) : b),
		write: (v, b) => [b, v === b ? NONE : v]
	});
}

// A list of items with ids: membership, order and the shared keys go to sheet 1, the other keys are overridden per item
export function sheet_list<O extends Record<string, unknown>>(name: string, shared: (keyof O)[]) {
	type Item = { id: number; options: O };
	type Overrides = Record<number, Partial<O>>;
	return layered<Item[]>(name, {
		base: writable([]),
		apply: (b, o) =>
			b.map((it) => ({ id: it.id, options: { ...it.options, ...(o as Overrides)?.[it.id] } })),
		write: (v, b) => {
			const old = new Map(b.map((it) => [it.id, it.options]));
			const base = v.map((it) => {
				const options = old.get(it.id);
				if (!options) return { id: it.id, options: { ...it.options } };
				const merged = { ...options };
				for (const k of shared) merged[k] = it.options[k];
				return { id: it.id, options: merged };
			});
			const override: Overrides = {};
			v.forEach((it, i) => {
				const d: Partial<O> = {};
				for (const k in it.options) if (it.options[k] !== base[i].options[k]) d[k] = it.options[k];
				if (Object.keys(d).length) override[it.id] = d;
			});
			return [base, Object.keys(override).length ? override : NONE];
		}
	});
}

// Sheets from each store's value per sheet: the first becomes sheet 1, the others keep what differs from it
export function load_sheets(
	values: Record<string, unknown[]>,
	cp_ranges: (Sheet['cp_range'] | undefined)[]
) {
	const overrides: Record<string, unknown>[] = cp_ranges.map(() => ({}));
	for (const [name, { layer }] of Object.entries(layers)) {
		const vs = values[name];
		layer.base.set(vs[0]);
		vs.forEach((v, j) => {
			const [, o] = layer.write(v, vs[0]);
			if (j > 0 && o !== NONE) overrides[j][name] = o;
		});
	}
	// A lone sheet draws the whole course, its range can only be changed while there are several
	sheets.set(
		overrides.map((o, j) => ({
			overrides: o,
			cp_range: cp_ranges.length > 1 ? cp_ranges[j] : undefined
		}))
	);
}

// Every store's value on every sheet
export function sheet_values() {
	return Object.fromEntries(
		Object.entries(layers).map(([name, { all }]) => [name, get(all) as unknown[]])
	);
}

// A copy of the active sheet, placed by the caller
export function add_sheet() {
	const ss = get(sheets);
	if (ss.length >= MAX_SHEETS) return;
	sheets.set([...ss, { overrides: { ...ss[get(active_sheet)].overrides } }]);
	active_sheet.set(ss.length);
}

export function remove_sheet(i: number) {
	const ss = get(sheets);
	if (ss.length < 2) return;
	const values = sheet_values();
	const a = get(active_sheet);
	active_sheet.set(a > i ? a - 1 : Math.min(a, ss.length - 2));
	const keep = <T>(l: T[]) => l.filter((_, j) => j !== i);
	load_sheets(
		Object.fromEntries(Object.entries(values).map(([k, v]) => [k, keep(v)])),
		keep(ss.map((s) => s.cp_range))
	);
}

// Overridden on the sheet: the store (a single value), some of its keys, or some keys of one list item
export function is_overridden(s: Sheet, name: string, keys?: string[], item?: number) {
	if (!(name in s.overrides)) return false;
	let o = s.overrides[name] as Record<string, unknown> | undefined;
	if (item !== undefined) o = o?.[item] as Record<string, unknown> | undefined;
	if (!keys) return item === undefined || o !== undefined;
	return o !== undefined && keys.some((k) => k in o);
}

// The active sheet's own value becomes sheet 1's, so every sheet following sheet 1 gets it too
export function promote(name: string, keys?: string[], item?: number) {
	const o = get(sheets)[get(active_sheet)].overrides[name] as Record<string, unknown>;
	const pick = (x: unknown) =>
		keys
			? Object.fromEntries(Object.entries(x ?? {}).filter(([k]) => keys.includes(k)))
			: (x as object);
	const base = layers[name].layer.base;
	if (item !== undefined)
		base.update((b: { id: number; options: object }[]) =>
			b.map((it) => (it.id === item ? { ...it, options: { ...it.options, ...pick(o[item]) } } : it))
		);
	else if (keys) base.update((b: object) => ({ ...b, ...pick(o) }));
	else base.set(o);
	revert(name, keys, item);
}

// Back to sheet 1's value on the active sheet: the store, some of its keys, or one list item's keys (all without keys)
export function revert(name: string, keys?: string[], item?: number) {
	const i = get(active_sheet);
	sheets.update((ss) => {
		const overrides = { ...ss[i].overrides };
		const drop = (o: Record<string, unknown>) => {
			const r = { ...o };
			for (const k of keys!) delete r[k];
			return Object.keys(r).length ? r : undefined;
		};
		let o: Record<string, unknown> | undefined;
		if (item === undefined) o = keys && drop(overrides[name] as Record<string, unknown>);
		else {
			const items = { ...(overrides[name] as Record<number, Record<string, unknown>>) };
			const it = keys && drop(items[item] ?? {});
			if (it) items[item] = it;
			else delete items[item];
			o = Object.keys(items).length ? items : undefined;
		}
		if (o === undefined) delete overrides[name];
		else overrides[name] = o;
		ss[i] = { ...ss[i], overrides };
		return ss;
	});
}
