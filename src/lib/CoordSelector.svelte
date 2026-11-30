<script lang="ts">
	import type { LatLngExpression, Layer, Map, Marker } from 'leaflet';
	import proj4 from '$lib/proj';
	import * as dtk50 from '$lib/dtk50_borders';
	import LeafletMap from './LeafletMap.svelte';
	import { createEventDispatcher } from 'svelte';
	import { ask } from '$lib/confirm';
	import {
		layer_overlay,
		reambulation_placed,
		to_d96,
		type ReambulationLayer
	} from '$lib/reambulation';

	export let map_center_e: number;
	export let map_center_n: number;
	let _map_center_e: number;
	let _map_center_n: number;

	let L: typeof import('leaflet');
	let map: Map;
	let map_center_marker: Marker;
	let frames: Layer[] = [];

	// Every sheet's map area in D96/TM [w, s, e, n], the active one has the centre marker
	export let sheets: { bounds: number[]; inside: boolean }[];
	export let active: number;
	let _active: number;
	export let ask_before_moving: boolean = false;

	const dispatch = createEventDispatcher();

	let draw_frames: (list: typeof sheets, active: number) => void;
	let place_marker: (latlng: LatLngExpression, confirm?: boolean) => Promise<void>;

	const confirm_move = async () => {
		if (
			ask_before_moving &&
			!(await ask(
				'Premaknem območje karte?',
				'Predogled bo treba ustvariti znova. Kontrolne točke ostanejo na svojih koordinatah, zato so lahko izven novega območja.'
			))
		) {
			return false;
		}
		dispatch('confirmed_move');
		ask_before_moving = false;
		return true;
	};

	// Uploaded reambulation layers over the tiles, below the borders and the map area, each with a dashed outline
	const LAYER_GRID = 4;
	let overlays: Layer[] = [];
	function sync_reambulation(layers: ReambulationLayer[]) {
		if (!map?.getPane('reambulation')) return;
		overlays.forEach((o) => o.remove());
		const to_latlng = (p: number[]) =>
			proj4('EPSG:3794', 'EPSG:4326', p).reverse() as LatLngExpression;
		overlays = layers.flatMap((l) => {
			const { width: w, height: h, t } = l;
			// Edge points at the grid steps, so the outline follows the image's triangles
			const steps = [...Array(LAYER_GRID).keys()].map((k) => k / LAYER_GRID);
			const outline = [
				...steps.map((k) => [k * w, 0]),
				...steps.map((k) => [w, k * h]),
				...steps.map((k) => [w - k * w, h]),
				...steps.map((k) => [0, h - k * h])
			].map(([x, y]) => to_latlng(to_d96(t, x, y)));
			return [
				layer_overlay(L, l, to_latlng, 'reambulation', { grid: LAYER_GRID }).addTo(map),
				L.polygon(outline, {
					color: '#2563eb',
					weight: 2,
					dashArray: '6 4',
					fill: false,
					interactive: false
				}).addTo(map)
			];
		});
	}
	$: sync_reambulation($reambulation_placed);

	const on_map_ready = async () => {
		map.setView([45.7962, 14.3632], 14);
		map.createPane('reambulation').style.zIndex = '350';
		sync_reambulation($reambulation_placed);

		// L.tileLayer('https://maps.komelt.dev/DTK_25/tiles/png/{z}/{y}/{x}.png', {
		L.tileLayer('https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png', {
			maxZoom: 17,
			attribution:
				'Map data: &copy; <a href="https://www.opentopomap.org">OpenTopoMap</a> contributors'
		}).addTo(map);

		// Draw DTK50 border
		const dtk50_polygon = L.polygon(dtk50.dtk50_pages_border);
		map.fitBounds(dtk50_polygon.getBounds());
		map.setMaxBounds(dtk50_polygon.getBounds().pad(0.1));
		map.options.minZoom = map.getZoom();

		// Draw DTK50 border inverted
		function invert_polygon(polygon: LatLngExpression[]): LatLngExpression[][] {
			const whole_world = [
				[-90, -180],
				[90, -180],
				[90, 180],
				[-90, 180]
			];
			const inverted_polygon = [whole_world, polygon] as LatLngExpression[][];
			return inverted_polygon;
		}
		L.polygon(invert_polygon(dtk50.dtk50_pages_border), {
			color: 'red',
			fillColor: 'black',
			fillOpacity: 0.75,
			interactive: false
		}).addTo(map);

		L.polygon([dtk50.dtk50_pages_border, dtk50.dtk50_raster_border], {
			stroke: false,
			fillColor: 'gray',
			fillOpacity: 0.75,
			interactive: false
		}).addTo(map);

		// Other sheets dashed and lighter, numbered once there are several: a large see-through number in the middle,
		// white with an outline in the frame's colour, so it reads on the dark fill and on the light map alike
		draw_frames = (list, active) => {
			frames.forEach((f) => f.remove());
			frames = list.flatMap(({ bounds: [w, s, e, n], inside }, i) => {
				const latlngs = [
					[w, s],
					[e, s],
					[e, n],
					[w, n]
				].map((point) => proj4('EPSG:3794', 'EPSG:4326', point).reverse() as LatLngExpression);
				const color = inside ? 'black' : 'red';
				const frame = L.polygon(
					latlngs,
					i === active
						? { color, fillColor: color, fillOpacity: 0.5 }
						: { color, fillColor: color, fillOpacity: 0.2, weight: 2, dashArray: '6 4' }
				).addTo(map);
				if (list.length === 1) return [frame];
				// An SVG stretched over the frame, so Leaflet scales the number with it, also while zooming
				const [fw, fh] = [e - w, n - s];
				const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
				svg.setAttribute('viewBox', `0 0 ${fw} ${fh}`);
				svg.innerHTML = `<text x="${fw / 2}" y="${fh / 2}" text-anchor="middle" dominant-baseline="central" font-size="${fh * 0.6}" font-weight="800" fill="white" stroke="${color}" stroke-width="${fh / 40}" paint-order="stroke" opacity="0.6">${i + 1}</text>`;
				const label = L.svgOverlay(svg, frame.getBounds(), { interactive: false }).addTo(map);
				return [frame, label];
			});
		};

		place_marker = async (latlng: LatLngExpression, confirm: boolean | undefined = true) => {
			if (confirm && !(await confirm_move())) {
				console.log('place to', latlng, 'canceled');
				return;
			}
			console.log('place to', latlng, 'confirmed', confirm);
			if (map_center_marker) {
				map.removeLayer(map_center_marker);
			}
			map_center_marker = L.marker(latlng, {
				draggable: true
			}).addTo(map);
			map.setView(latlng);
			latlng = map_center_marker.getLatLng();
			_map_center_n = latlng.lat;
			_map_center_e = latlng.lng;
			map_center_n = latlng.lat;
			map_center_e = latlng.lng;
			const set_center = () => {
				latlng = map_center_marker.getLatLng();
				_map_center_n = latlng.lat;
				_map_center_e = latlng.lng;
				map_center_n = latlng.lat;
				map_center_e = latlng.lng;
			};
			// The area follows the marker while dragging, or once dropped when the move has to be confirmed first
			let drag_from: LatLngExpression;
			map_center_marker.on('dragstart', () => (drag_from = map_center_marker.getLatLng()));
			map_center_marker.on('drag', () => {
				if (ask_before_moving) return;
				dispatch('confirmed_move');
				set_center();
			});
			map_center_marker.on('dragend', async () => {
				if (await confirm_move()) set_center();
				else map_center_marker.setLatLng(drag_from);
			});
		};

		map.on('click', (e) => {
			place_marker(e.latlng);
		});

		_active = active;
		place_marker([map_center_n, map_center_e]);
		draw_frames(sheets, active);
	};

	$: if (draw_frames) draw_frames(sheets, active);

	// Another sheet: its centre, without asking, since no sheet moves
	$: if (place_marker && active !== _active) {
		_active = active;
		place_marker([map_center_n, map_center_e], false);
	}

	// A centre set elsewhere (the lat/lon fields, a layer's area, an import): Cancel puts the old one back
	async function move_to_center() {
		if (!(await confirm_move())) {
			map_center_n = _map_center_n;
			map_center_e = _map_center_e;
			return;
		}
		place_marker([map_center_n, map_center_e], false);
	}
	$: if (
		place_marker !== undefined &&
		(map_center_e !== _map_center_e || map_center_n !== _map_center_n)
	)
		move_to_center();
</script>

<main>
	<LeafletMap bind:map bind:L on:ready={on_map_ready} />
</main>
