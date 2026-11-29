import { derived } from 'svelte/store';
import type { LatLngExpression, Layer, Map, Point, ZoomAnimEvent } from 'leaflet';
import { reambulation_layers } from './map_settings';
import { active_sheet } from './sheets';

// An uploaded layer image placed in D96/TM: t maps a pixel corner (x right, y down) to [e, n]
export type ReambulationLayer = {
	file: File;
	url: string;
	width: number;
	height: number;
	t: number[];
	bounds: number[]; // [w, s, e, n] around the corners
	pgw?: File; // the world file that placed it
};

export const to_d96 = (t: number[], x: number, y: number) => [
	t[0] * x + t[1] * y + t[2],
	t[3] * x + t[4] * y + t[5]
];

const stem = (f: File) => f.name.replace(/\.[^.]+$/, '');

// From the name "name-W_S_E_N", as the downloaded layers are, else from the world file with the same name. Bounds
// in the name win, as in get_transform_for_image in raster.py
async function load_layer(img: File, files: File[]): Promise<ReambulationLayer | undefined> {
	const url = URL.createObjectURL(img);
	const el = new Image();
	el.src = url;
	try {
		await el.decode();
	} catch {
		URL.revokeObjectURL(url); // Not an image the browser can read
		return;
	}
	const [width, height] = [el.naturalWidth, el.naturalHeight];
	let t: number[] | undefined;
	let pgw: File | undefined;
	const name_bounds = stem(img).split('-').pop()!.split('_').map(Number);
	if (name_bounds.length === 4 && name_bounds.every(Number.isFinite)) {
		const [w, s, e, n] = name_bounds;
		t = [(e - w) / width, 0, w, 0, -(n - s) / height, n];
	} else {
		const world = files.find((f) => f.name.endsWith('.pgw') && stem(f) === stem(img));
		const p = (await world?.text())?.trim().split(/\s+/).map(Number);
		if (p && p.length >= 6 && p.every(Number.isFinite)) {
			const [a, d, b, e, c, f] = p;
			t = [a, b, c - (a + b) / 2, d, e, f - (d + e) / 2]; // C, F is the top-left pixel centre
			pgw = world;
		}
	}
	if (!t) {
		URL.revokeObjectURL(url);
		return;
	}
	const corners = [0, width].flatMap((x) => [0, height].map((y) => to_d96(t, x, y)));
	const xs = corners.map((p) => p[0]);
	const ys = corners.map((p) => p[1]);
	const bounds = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
	return { file: img, url, width, height, t, bounds, pgw };
}

// Placed layers per sheet in drawing order: by file name, the last on top, as the generator draws them.
// Sheets sharing sheet 1's files share their placement
let lists_now: (FileList | undefined)[] = [];
const sheet_lists = derived(
	reambulation_layers.all,
	(lists, set) => {
		// Any sheet's edit gives a new list of the same files, that would load the images again
		if (lists.length !== lists_now.length || lists.some((l, i) => l !== lists_now[i]))
			set((lists_now = lists));
	},
	lists_now
);
export const sheet_layers_placed = derived(
	sheet_lists,
	(lists, set) => {
		let stale = false;
		const unique = [...new Set(lists)];
		Promise.all(unique.map(place)).then((placed) => {
			if (stale) placed.flat().forEach((l) => URL.revokeObjectURL(l.url));
			else set(lists.map((l) => placed[unique.indexOf(l)]));
		});
		return () => {
			stale = true;
		};
	},
	[] as ReambulationLayer[][]
);
async function place(list: FileList | undefined) {
	const files = [...(list ?? [])].sort((a, b) => (a.name < b.name ? -1 : 1));
	const images = files.filter((f) => !f.name.endsWith('.pgw'));
	const layers = await Promise.all(images.map((img) => load_layer(img, files)));
	return layers.filter((l) => l !== undefined);
}

// The active sheet's
export const reambulation_placed = derived(
	[sheet_layers_placed, active_sheet],
	([all, i]) => all[i] ?? []
);

// Old object URLs go once the next set is shown
let shown: ReambulationLayer[] = [];
sheet_layers_placed.subscribe((all) => {
	shown.forEach((l) => URL.revokeObjectURL(l.url));
	shown = all.flat();
});

// The layer image on a Leaflet map, placed with CSS matrices. Each piece of the image gets the affine map through
// three of its points projected to the map. For an affine map (CRS.Simple in D96) one piece, the whole image, is
// exact. Web Mercator bends the layer (about 10 m across an A3 1:25000 map), so there grid cuts it into grid x grid
// cells of two triangles, each exact at its corners. clip ([w, s, e, n] in D96) hides the image outside the map
// area, as the generator only draws what falls on the map. It needs grid 1
export function layer_overlay(
	L: typeof import('leaflet'),
	layer: ReambulationLayer,
	to_latlng: (d96: number[]) => LatLngExpression,
	pane: string,
	{ clip, grid = 1 }: { clip?: number[]; grid?: number } = {}
): Layer {
	const { width: w, height: h, t } = layer;
	const polygon = (pts: number[][]) => `polygon(${pts.map(([x, y]) => `${x}px ${y}px`).join(',')})`;
	// Image pixel triangles, each [three points it is placed by, clip-path or '']
	const pieces: [number[][], string][] = [];
	if (grid === 1) {
		let clip_path = '';
		if (clip) {
			const [cw, cs, ce, cn] = clip;
			const det = t[0] * t[4] - t[1] * t[3];
			const to_px = ([x, y]: number[]) => [
				(t[4] * (x - t[2]) - t[1] * (y - t[5])) / det,
				(t[0] * (y - t[5]) - t[3] * (x - t[2])) / det
			];
			clip_path = polygon(
				[
					[cw, cn],
					[ce, cn],
					[ce, cs],
					[cw, cs]
				].map(to_px)
			);
		}
		pieces.push([
			[
				[0, 0],
				[w, 0],
				[0, h]
			],
			clip_path
		]);
	} else {
		for (let i = 0; i < grid; i++)
			for (let j = 0; j < grid; j++) {
				const [x0, x1, y0, y1] = [
					(w * i) / grid,
					(w * (i + 1)) / grid,
					(h * j) / grid,
					(h * (j + 1)) / grid
				];
				for (const tri of [
					[
						[x0, y0],
						[x1, y0],
						[x0, y1]
					],
					[
						[x1, y1],
						[x0, y1],
						[x1, y0]
					]
				])
					pieces.push([tri, polygon(tri)]);
			}
	}
	const imgs = pieces.map(([, clip_path]) => {
		const img = L.DomUtil.create('img', 'leaflet-image-layer leaflet-zoom-animated');
		img.src = layer.url;
		img.style.width = `${w}px`;
		img.style.height = `${h}px`;
		img.style.transformOrigin = '0 0';
		img.style.clipPath = clip_path;
		return img;
	});

	let map: Map;
	const place = (to_layer_point: (ll: LatLngExpression) => Point) =>
		pieces.forEach(([[s0, s1, s2]], k) => {
			const [d0, d1, d2] = [s0, s1, s2].map(([x, y]) => to_layer_point(to_latlng(to_d96(t, x, y))));
			// The affine map taking s0, s1, s2 to d0, d1, d2
			const [ux, uy, vx, vy] = [s1[0] - s0[0], s1[1] - s0[1], s2[0] - s0[0], s2[1] - s0[1]];
			const [dux, duy, dvx, dvy] = [d1.x - d0.x, d1.y - d0.y, d2.x - d0.x, d2.y - d0.y];
			const det = ux * vy - uy * vx;
			const a = (dux * vy - dvx * uy) / det;
			const c = (dvx * ux - dux * vx) / det;
			const b = (duy * vy - dvy * uy) / det;
			const d = (dvy * ux - duy * vx) / det;
			const e = d0.x - a * s0[0] - c * s0[1];
			const f = d0.y - b * s0[0] - d * s0[1];
			imgs[k].style.transform = `matrix(${a},${b},${c},${d},${e},${f})`;
		});
	const reset = () => place((ll) => map.latLngToLayerPoint(ll));
	// Placed for where the zoom animation ends, the CSS transition (leaflet-zoom-animated) moves it there along with
	// the tiles, as ImageOverlay does
	const animate = (e: ZoomAnimEvent) =>
		// @ts-expect-error private, what ImageOverlay animates with
		place((ll) => map._latLngToNewLayerPoint(ll, e.zoom, e.center));
	const events = { zoom: reset, viewreset: reset, zoomanim: animate };
	const Overlay = L.Layer.extend({
		options: { pane },
		onAdd(m: Map) {
			map = m;
			const pane_el = this.getPane();
			imgs.forEach((img) => pane_el.appendChild(img));
			map.on(events);
			reset();
		},
		onRemove() {
			imgs.forEach((img) => img.remove());
			map.off(events);
		}
	});
	return new Overlay();
}
