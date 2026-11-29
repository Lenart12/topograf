import { derived } from 'svelte/store';
import { sheet_object, sheets } from './sheets';
import { map_settings, reambulation_layers } from './map_settings';
import { control_points, cp_settings } from './control_points';

// The Označbe section: titles, the extra line and the logos
export const markings = sheet_object('markings', {
	naslov1: 'Karta za orientacijo',
	naslov2: '',
	dodatno: 'Izdelal RJŠ za potrebe orientacije. Karta ni bila reambulirana.',
	slikal: undefined as FileList | undefined,
	slikad: undefined as FileList | undefined
});

// What a map request is made of on every sheet, to tell when settings no longer match a map.
// Files by name, size and date, the map id on the server hashes their content instead.
const file_key = (f?: File) => f && [f.name, f.size, f.lastModified];
export const request_key = derived(
	[
		map_settings.all,
		markings.all,
		reambulation_layers.all,
		control_points.all,
		cp_settings.all,
		sheets
	],
	([s, m, layers, cps, cp, ss]) =>
		JSON.stringify([s, m, layers, cps, cp, ss.map((sh) => sh.cp_range)], (k, v) =>
			k.startsWith('default_')
				? undefined
				: globalThis.FileList && v instanceof FileList
					? [...v].map(file_key)
					: v
		) // New point defaults are not on the map
);
