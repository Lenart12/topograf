import { derived, writable } from 'svelte/store';
import type { CreateMapBaseRequest, RasterType } from './api/dto';

// Paper long and short side in metres
const PAPER = { a4: [0.297, 0.21], a3: [0.42, 0.297] };

export const map_settings = writable({
	velikost: 'a4' as 'a4' | 'a3',
	postavitev: 'l' as 'l' | 'p', // landscape or portrait
	target_scale: 25000,
	// Map area in D96/TM, set by CoordSelector (NaN until then)
	map_w: NaN,
	map_s: NaN,
	map_e: NaN,
	map_n: NaN,
	inside_border: undefined as boolean | undefined,
	raster_type: 'dtk50' as RasterType,
	zoom_adjust: 0,
	epsg: 'EPSG:3794',
	edge_wgs84: true
});

// Fields every map request (preview, reambulation, create) shares
export const base_request = derived(map_settings, (s): CreateMapBaseRequest => {
	const [long, short] = PAPER[s.velikost];
	const landscape = s.postavitev === 'l';
	return {
		map_w: s.map_w,
		map_s: s.map_s,
		map_e: s.map_e,
		map_n: s.map_n,
		epsg: s.epsg,
		raster_type: s.raster_type,
		zoom_adjust: s.zoom_adjust,
		map_size_w_m: landscape ? long : short,
		map_size_h_m: landscape ? short : long
	};
});
