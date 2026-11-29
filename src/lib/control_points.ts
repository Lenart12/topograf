import { get } from 'svelte/store';
import { sheet_list, sheet_object } from './sheets';
import type { ControlPointFont, ControlPointOptions, ControlPointsConfig } from './api/dto';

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
	default_kind: 'auto',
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

export function add_cp(options: ControlPointOptions) {
	control_points.update((cps) => [...cps, { id: next_id++, options: { ...options } }]);
}

// New point at (e, n) with the "Nastavitve novih KT" defaults
export function add_default_cp(e: number, n: number) {
	const s = get(cp_settings);
	const first = get(control_points).length === 0;
	add_cp({
		e,
		n,
		name: undefined,
		kind: (s.default_kind === 'auto'
			? first
				? 'directed_triangle'
				: 'circle'
			: s.default_kind) as ControlPointOptions['kind'],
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
}

export function clear_cps() {
	control_points.set([]);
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

export function control_points_json(bounds?: [number, number, number, number]): string {
	const cp_json = control_points_config(get(cp_settings), get(control_points));
	if (bounds) cp_json.bounds = bounds;
	return JSON.stringify(cp_json);
}
