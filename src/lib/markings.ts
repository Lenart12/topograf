import { derived, writable } from 'svelte/store';
import { base_request, map_settings, reambulation_layers } from './map_settings';
import { control_points, control_points_json, cp_settings } from './control_points';

// The Označbe section: titles, the extra line and the logos
export const markings = writable({
	naslov1: 'Karta za orientacijo',
	naslov2: '',
	dodatno: 'Izdelal RJŠ za potrebe orientacije. Karta ni bila reambulirana.',
	slikal: undefined as FileList | undefined,
	slikad: undefined as FileList | undefined
});

// What a map request is made of, to tell when settings no longer match a map.
// Files by name, size and date, the map id on the server hashes their content instead.
const file_key = (f?: File) => f && [f.name, f.size, f.lastModified];
export const request_key = derived(
	[base_request, map_settings, markings, reambulation_layers, control_points, cp_settings],
	([r, s, m, layers]) =>
		JSON.stringify([
			r,
			s.target_scale,
			s.edge_wgs84,
			s.layout,
			s.box_corner,
			s.mag_north,
			m.naslov1,
			m.naslov2,
			m.dodatno,
			file_key(m.slikal?.[0]),
			file_key(m.slikad?.[0]),
			[...(layers ?? [])].map(file_key),
			control_points_json()
		])
);
