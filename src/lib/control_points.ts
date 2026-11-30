import { get } from 'svelte/store';
import proj4 from '$lib/proj';
import { map_settings, type MapSettings } from './map_settings';
import {
	active_sheet,
	load_sheets,
	MAX_SHEETS,
	sheet_list,
	sheet_object,
	sheet_values,
	sheets
} from './sheets';
import {
	CP_STYLE_KEYS,
	POINT_STYLE_KEYS,
	type ControlPointFont,
	type ControlPointOptions,
	type ControlPointsConfig,
	type PointsDiff,
	points_merge
} from './api/dto';

export type ControlPoint = { id: number; options: ControlPointOptions };

// One course on every sheet: the points and their positions are shared, a sheet can change how a point looks
export const control_points = sheet_list<ControlPointOptions>('control_points', ['e', 'n']);

export type CpSettings = typeof CP_SETTINGS;
const CP_SETTINGS = {
	size: 2.5, // ISOM 5 mm control circle (radius in mm)
	name_shadow: true,
	center_dot: false, // ISOM symbols have no centre dot
	line_start_offset: 0.5, // ISOM asks for a gap between line and circle (mm)
	font: 'sans' as ControlPointFont,
	report: false,
	default_kind: 'auto' as 'auto' | ControlPointOptions['kind'],
	default_color: '#a626ff',
	default_connect: true,
	default_line_color: '#a626ff'
};
// The style keys can differ per sheet, the report and the new point defaults are the same on every sheet
export const cp_settings = sheet_object('cp_settings', CP_SETTINGS, [
	'report',
	'default_kind',
	'default_color',
	'default_connect',
	'default_line_color'
]);

let next_id = 0;

// Sheet ranges are point indices: after the course changes, f gives each range's new first and last index
function update_ranges(f: (first: number, last: number) => [number, number]) {
	const n = get(control_points).length;
	sheets.update((ss) =>
		ss.map((s) => (s.cp_range ? { ...s, cp_range: sheet_range(f(...s.cp_range), n) } : s))
	);
}

// A sheet that ends on the last point also draws a point added after it
export function add_cp(options: ControlPointOptions) {
	const last = get(control_points).length - 1;
	control_points.update((cps) => [...cps, { id: next_id++, options: { ...options } }]);
	update_ranges((first, l) => [first, l >= last ? last + 1 : l]);
}

// New point at (e, n) with the "Nastavitve novih KT" defaults
export function add_default_cp(e: number, n: number) {
	const s = get(cp_settings);
	const first = get(control_points).length === 0;
	add_cp({
		e,
		n,
		name: undefined,
		kind: s.default_kind === 'auto' ? (first ? 'directed_triangle' : 'circle') : s.default_kind,
		color: s.default_color,
		color_line: s.default_line_color,
		connect_next: s.default_connect
	});
}

export function move_cp(id: number, e: number, n: number) {
	control_points.update((cps) => {
		const cp = cps.find((c) => c.id === id);
		if (cp) Object.assign(cp.options, { e, n });
		return cps;
	});
}

export function swap_cp(i: number, j: number) {
	control_points.update((cps) => {
		[cps[i], cps[j]] = [cps[j], cps[i]];
		return cps;
	});
}

export function remove_cp(i: number) {
	control_points.update((cps) => cps.filter((_, j) => j !== i));
	update_ranges((first, last) => {
		const f = first > i ? first - 1 : first;
		return [f, Math.max(f, last >= i ? last - 1 : last)];
	});
}

export function clear_cps() {
	control_points.set([]);
	update_ranges((first, last) => [first, last]); // No points, so every range is dropped
}

// The point settings from a control points JSON or a map's conf.json, s for what it leaves out
export function cp_settings_from(json: Partial<ControlPointsConfig>, s: CpSettings): CpSettings {
	return {
		...s,
		size: json.cp_size !== undefined ? json.cp_size * 1000 : s.size,
		name_shadow: json.cp_name_shadow ?? s.name_shadow,
		center_dot: json.cp_center_dot ?? s.center_dot,
		line_start_offset:
			json.cp_line_start_offset !== undefined
				? json.cp_line_start_offset * 1000
				: s.line_start_offset,
		font: json.cp_font ?? s.font,
		report: json.cp_report ?? s.report
	};
}

// Replaces the points and their settings with the ones from a control points JSON or a map's conf.json
export function import_cps(json: ControlPointsConfig) {
	clear_cps();
	cp_settings.set(cp_settings_from(json, get(cp_settings)));
	for (const cp of json.cps) add_cp(cp);
}

// A sheet's range (first, last index) within a course of n points, none for the whole course
export function sheet_range(
	range: [number, number] | undefined,
	n: number
): [number, number] | undefined {
	if (!range || n === 0) return undefined;
	const [first, last] = range.map((i) => Math.min(i, n - 1));
	return first === 0 && last === n - 1 ? undefined : [first, last];
}

// The span a sheet draws: point i when first <= i <= last, the line from point i when first <= i < last.
// A sheet ending on the last point closes the loop when that point connects to the next, last is then n (the first point again)
export function drawn_span(
	range: [number, number] | undefined,
	cps: ControlPoint[]
): [number, number] {
	const n = cps.length;
	const [first, last] = range ?? [0, n - 1];
	return [first, last === n - 1 && cps[n - 1]?.options.connect_next ? n : last];
}

export const draws_point = (i: number, n: number, [first, last]: [number, number]) =>
	(first <= i && i <= last) || i + n <= last;

// A sheet's point settings and points as the request sends them
export function control_points_config(s: CpSettings, cps: ControlPoint[]): ControlPointsConfig {
	return {
		cp_size: s.size / 1000,
		cp_name_shadow: s.name_shadow,
		cp_center_dot: s.center_dot,
		cp_line_start_offset: s.line_start_offset / 1000,
		cp_font: s.font,
		cp_report: s.report,
		cps: cps.map((cp) => ({ ...cp.options, name: cp.options.name ?? '' }))
	};
}

// What a sheet changes of sheet 1's points
export function points_diff(a: ControlPointsConfig, b: ControlPointsConfig): PointsDiff {
	const d: Record<string, unknown> = {};
	for (const k of CP_STYLE_KEYS) if (b[k] !== a[k]) d[k] = b[k];
	const cps: Record<number, Record<string, unknown>> = {};
	b.cps.forEach((p, i) => {
		const o: Record<string, unknown> = {};
		for (const k of POINT_STYLE_KEYS) if (p[k] !== a.cps[i][k]) o[k] = p[k];
		if (Object.keys(o).length) cps[i] = o;
	});
	if (Object.keys(cps).length) d.cps = cps;
	return d;
}

// An exported course: sheet 1 at the top level, as a single-sheet file, under sheets what the others change of it
type Placed = { bounds?: [number, number, number, number]; cp_range?: [number, number] };
export type ControlPointsFile = ControlPointsConfig & Placed & { sheets?: (PointsDiff & Placed)[] };

export function control_points_json(
	sheets: { bounds: [number, number, number, number]; cp_range?: [number, number] }[]
): string {
	const settings = get(cp_settings.all);
	const cps = get(control_points.all);
	const [first, ...extra] = sheets.map(({ bounds, cp_range }, j) => ({
		...control_points_config(settings[j], cps[j]),
		bounds,
		cp_range: sheet_range(cp_range, cps[j].length)
	}));
	if (!extra.length) return JSON.stringify(first);
	const diffs = extra.map(({ bounds, cp_range, ...c }) => ({
		bounds,
		cp_range,
		...points_diff(first, c)
	}));
	return JSON.stringify({ ...first, sheets: diffs });
}

// Centred on the area a file was exported with, its size follows the current paper and scale
function centred(s: MapSettings, bounds: ControlPointsFile['bounds']): MapSettings {
	if (!bounds) return s;
	const [w, south, e, n] = bounds;
	const [lon, lat] = proj4('EPSG:3794', 'EPSG:4326', [(w + e) / 2, (south + n) / 2]);
	return { ...s, map_center_n: lat, map_center_e: lon };
}

// An exported course. A file with sheets replaces these sheets: each gets its area, range and points from the file
// and the rest from the same sheet here, or sheet 1 for a sheet added
export function import_cps_file(json: ControlPointsFile) {
	if (!json.sheets?.length) {
		active_sheet.set(0); // Into sheet 1's settings, the other sheets keep only what they change
		map_settings.set(centred(get(map_settings), json.bounds));
		return import_cps(json);
	}
	// A sheet's range is its own, never sheet 1's
	const confs = [
		json,
		...json.sheets.map((s) => ({
			...points_merge(json, s),
			bounds: s.bounds,
			cp_range: s.cp_range
		}))
	].slice(0, MAX_SHEETS);
	import_cps(json); // Gives the points their ids
	const ids = get(control_points).map((cp) => cp.id);
	const values = sheet_values();
	const at = (name: string, j: number) =>
		j < values[name].length ? values[name][j] : values[name][0];
	if (get(active_sheet) >= confs.length) active_sheet.set(0);
	load_sheets(
		{
			...Object.fromEntries(Object.keys(values).map((k) => [k, confs.map((_, j) => at(k, j))])),
			map_settings: confs.map((c, j) => centred(at('map_settings', j) as MapSettings, c.bounds)),
			cp_settings: confs.map((c, j) => cp_settings_from(c, at('cp_settings', j) as CpSettings)),
			control_points: confs.map((c) =>
				json.cps.map((p, k) => ({ id: ids[k], options: { ...c.cps[k], e: p.e, n: p.n } }))
			)
		},
		confs.map((c) => c.cp_range)
	);
}
