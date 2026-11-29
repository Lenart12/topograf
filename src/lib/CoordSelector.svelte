<script lang="ts">
	import type { LatLngExpression, Layer, Map, Marker, Polygon } from 'leaflet';
	import proj4 from '$lib/proj';
	import * as dtk50 from '$lib/dtk50_borders';
	import LeafletMap from './LeafletMap.svelte';
	import { createEventDispatcher } from 'svelte';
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
	let map_border: Polygon;

	export let bounds: number[]; // Map area in D96/TM [w, s, e, n]
	export let inside_border: boolean;
	export let ask_before_moving: boolean = false;

	const dispatch = createEventDispatcher();

	let draw_map_border: (bounds: number[], inside_border: boolean) => void;
	let place_marker: (latlng: LatLngExpression) => void;

	const confirm_move = () => {
		if (
			ask_before_moving &&
			!confirm(
				'Ali res želiš premakniti območje karte?\nPredogled bo treba ustvariti znova. Kontrolne točke ostanejo na svojih koordinatah, zato so lahko izven novega območja.'
			)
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

		draw_map_border = ([w, s, e, n], inside_border) => {
			const rectangle_latlng = [
				[w, s],
				[e, s],
				[e, n],
				[w, n]
			].map((point) => proj4('EPSG:3794', 'EPSG:4326', point).reverse() as LatLngExpression);
			if (map_border) map.removeLayer(map_border);
			const color = inside_border ? 'black' : 'red';
			map_border = L.polygon(rectangle_latlng, { color, fillColor: color, fillOpacity: 0.5 });
			map_border.addTo(map);
		};

		place_marker = (latlng: LatLngExpression, confirm: boolean | undefined = true) => {
			if (confirm && !confirm_move()) {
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
			map_center_marker.on('move', (e) => {
				console.log('move', e);
				if (!confirm_move()) {
					console.log('stopping!');
					// @ts-expect-error e is LeafletEvent but should be MarkerDragEvent or something
					place_marker(e.oldLatLng, false);
					return;
				}
				latlng = map_center_marker.getLatLng();
				_map_center_n = latlng.lat;
				_map_center_e = latlng.lng;
				map_center_n = latlng.lat;
				map_center_e = latlng.lng;
			});
		};

		map.on('click', (e) => {
			place_marker(e.latlng);
		});

		place_marker([map_center_n, map_center_e]);
		draw_map_border(bounds, inside_border);
	};

	$: if (draw_map_border) draw_map_border(bounds, inside_border);

	$: (map_center_e !== _map_center_e || map_center_n !== _map_center_n) &&
		place_marker &&
		place_marker([map_center_n, map_center_e]);
</script>

<main>
	<LeafletMap bind:map bind:L on:ready={on_map_ready} />
</main>
