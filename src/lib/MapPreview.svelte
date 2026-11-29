<script lang="ts">
	import type { Map, LatLngTuple, Layer, Marker, Polyline } from 'leaflet';
	import LeafletMap from './LeafletMap.svelte';
	import CpMarker from './CpMarker.svelte';
	import type { GetMapOptions } from './types';
	import { FormatMapPreviewRequest, type RasterType } from './api/dto';
	import { get_cp_name } from '$lib';
	import { onDestroy } from 'svelte';
	import RequestProgressBar from './RequestProgressBar.svelte';
	import { map_settings, base_request, inside_border } from './map_settings';
	import { layer_overlay, reambulation_placed, type ReambulationLayer } from './reambulation';
	import {
		control_points,
		cp_settings,
		add_default_cp,
		move_cp,
		type ControlPoint
	} from './control_points';

	let map_w: number;
	let map_s: number;
	let map_e: number;
	let map_n: number;
	let epsg: string;
	let raster_type: RasterType;
	let zoom_adjust: number;
	let pas_mix: number;
	$: ({ map_w, map_s, map_e, map_n, epsg, raster_type, zoom_adjust, pas_mix } = $base_request);
	export let preview_correct: boolean;

	export let clear_preview: () => void;
	export let update_preview: () => Promise<void>;

	let _map_w: number;
	let _map_s: number;
	let _map_e: number;
	let _map_n: number;
	let _epsg: string;
	let _raster_type: RasterType;
	let _zoom_adjust: number;
	let _pas_mix: number;

	$: preview_correct = _map_w === map_w && _map_s === map_s && _map_e === map_e && _map_n === map_n;

	let preview_promise: Promise<void> | undefined;
	let initial_text: HTMLDivElement;
	let coordinates_text: HTMLDivElement;

	let L: typeof import('leaflet');
	let map: Map;

	// Leaflet objects per control point id. The marker icon is our own element with a CpMarker
	// mounted in it, so it survives the map removing and re-adding layers.
	type CpLayers = { marker: Marker; view: CpMarker; line: Polyline | null };
	const cp_layers = new globalThis.Map<number, CpLayers>();

	function add_cp_layers(cp: ControlPoint): CpLayers {
		const el = document.createElement('div');
		const view = new CpMarker({
			target: el,
			props: { options: cp.options, name: '', rotation: 0, center_dot: false }
		});
		const marker = L.marker([cp.options.n, cp.options.e], {
			icon: L.divIcon({ className: '', html: el, iconSize: [0, 0] }),
			draggable: true
		});
		marker.on('drag', (e) => {
			const latlng = e.target.getLatLng();
			move_cp(cp.id, latlng.lng, latlng.lat);
		});
		return { marker, view, line: null };
	}

	function remove_cp_layers(layers: CpLayers) {
		layers.marker.remove();
		layers.line?.remove();
		layers.view.$destroy();
	}

	// Degrees to turn the triangle so its tip points to the next control point, same rule as the print
	function triangle_rotation(cps: ControlPoint[], i: number) {
		const cp = cps[i];
		const next = cps[(i + 1) % cps.length];
		const last = i === cps.length - 1;
		if (
			cp.options.kind !== 'directed_triangle' ||
			cps.length < 2 ||
			(last && !cp.options.connect_next)
		)
			return 0;
		const dx = next.options.e - cp.options.e;
		const dy = cp.options.n - next.options.n; // Screen y grows down
		if (dx === 0 && dy === 0) return 0;
		return (Math.atan2(dy, dx) * 180) / Math.PI + 90;
	}

	function sync_cps(cps: ControlPoint[], center_dot: boolean) {
		if (!L || !map) return;

		for (const [id, layers] of cp_layers) {
			if (!cps.some((cp) => cp.id === id)) {
				remove_cp_layers(layers);
				cp_layers.delete(id);
			}
		}

		const cp_count = cps.length;
		cps.forEach((cp, i) => {
			let layers = cp_layers.get(cp.id);
			if (!layers) {
				layers = add_cp_layers(cp);
				cp_layers.set(cp.id, layers);
			}
			const { marker, view } = layers;
			if (!map.hasLayer(marker)) marker.addTo(map);
			const latlng = marker.getLatLng();
			if (latlng.lat !== cp.options.n || latlng.lng !== cp.options.e) {
				marker.setLatLng([cp.options.n, cp.options.e]);
			}
			view.$set({
				options: cp.options,
				name: get_cp_name(cp, cps),
				rotation: triangle_rotation(cps, i),
				center_dot
			});

			const next_cp = cps[(i + 1) % cp_count];
			if (!cp.options.connect_next || cp_count < 2 || (cp_count == 2 && i == 1)) {
				layers.line?.remove();
				layers.line = null;
				return;
			}
			const line_from = [cp.options.n, cp.options.e] as LatLngTuple;
			const line_to = [next_cp.options.n, next_cp.options.e] as LatLngTuple;
			// Lines to or from skipped points are not printed, show them faded
			const skipped = cp.options.kind === 'skip' || next_cp.options.kind === 'skip';
			const line_style = {
				color: cp.options.color_line,
				opacity: skipped ? 0.5 : 1,
				dashArray: skipped ? '6 6' : undefined
			};
			if (!layers.line) layers.line = L.polyline([line_from, line_to], line_style);
			else layers.line.setLatLngs([line_from, line_to]).setStyle(line_style);
			if (!map.hasLayer(layers.line)) layers.line.addTo(map);
		});
	}

	$: sync_cps($control_points, $cp_settings.center_dot);

	// Uploaded reambulation layers over the preview raster and under the control point lines, cut to the previewed
	// area as on the map. Drawn here instead of in the preview image, so changing them needs no new preview
	let overlays: Layer[] = [];
	function sync_reambulation(layers: ReambulationLayer[]) {
		if (!L || !map) return;
		overlays.forEach((o) => o.remove());
		overlays = [];
		if (!_map_w) return; // No preview shown
		const area = [_map_w, _map_s, _map_e, _map_n];
		overlays = layers.map((l) =>
			layer_overlay(L, l, ([e, n]) => [n, e], 'reambulation', { clip: area }).addTo(map)
		);
	}
	$: sync_reambulation($reambulation_placed);

	onDestroy(() => {
		cp_layers.forEach(remove_cp_layers);
		cp_layers.clear();
		// Closing the accordion removes the Leaflet map; the parent must not call into it anymore
		clear_preview = () => {};
		preview_correct = false;
	});

	let map_preview_progress_id: string;
	let preview_seq = 0;
	async function update_raster(src: string) {
		console.log('update_raster', src, raster_type, epsg);
		if (
			preview_correct &&
			_raster_type === raster_type &&
			_zoom_adjust == zoom_adjust &&
			_pas_mix === pas_mix &&
			_epsg === epsg
		) {
			console.log('update_raster skip', src);
			return;
		}
		const seq = ++preview_seq;
		preview_promise = (async () => {
			// Use only these values after the awaits, the live ones may change while the preview loads
			const req = $base_request;
			const fd = FormatMapPreviewRequest({
				...req,
				edge_wgs84: $map_settings.edge_wgs84,
				layout: $map_settings.layout
			});
			const preflight = await fetch('/api/map_preview?preflight=true', {
				method: 'POST',
				body: fd
			});
			if (!preflight.ok) {
				throw new Error(await preflight.text());
			}
			const pf_response = await preflight;
			if (!pf_response.ok) {
				const text = await pf_response.text();
				throw new Error(text);
			}
			const pf_map_id = await pf_response.text();
			map_preview_progress_id = pf_map_id;

			const res = await fetch('/api/map_preview', {
				method: 'POST',
				body: fd
			});
			if (!res.ok) {
				throw new Error(await res.text());
			}
			const blob = await res.blob();
			if (seq !== preview_seq) return; // A newer preview was requested meanwhile
			const raster_url = URL.createObjectURL(blob);

			map.eachLayer(function (layer) {
				map.removeLayer(layer);
			});

			const map_bounds = L.latLngBounds([
				[req.map_n, req.map_w],
				[req.map_s, req.map_e]
			]);

			L.imageOverlay(raster_url, map_bounds, { pane: 'raster' }).addTo(map);
			map.setMaxBounds(map_bounds.pad(0.1));
			map.fitBounds(map_bounds);
			map.setView([(req.map_n + req.map_s) / 2, (req.map_w + req.map_e) / 2]);

			map.off('click');
			map.on('click', function (e) {
				if (preview_correct) add_default_cp(e.latlng.lng, e.latlng.lat);
			});

			// Add eProstor attribution
			map.attributionControl.addAttribution(
				'Podatki: <a href="https://www.e-prostor.gov.si">eProstor</a>'
			);

			_map_w = req.map_w;
			_map_s = req.map_s;
			_map_e = req.map_e;
			_map_n = req.map_n;
			_raster_type = req.raster_type;
			_zoom_adjust = req.zoom_adjust;
			_pas_mix = req.pas_mix;
			_epsg = req.epsg;

			sync_cps($control_points, $cp_settings.center_dot);
			sync_reambulation($reambulation_placed);
			console.log('update_raster end', src);
		})();

		const failed_settings = JSON.stringify($base_request);
		try {
			await preview_promise;
		} catch {
			// The error stays on screen (await block) until the settings change
			if (seq === preview_seq) failed_for = failed_settings;
			return;
		}
		if (seq === preview_seq) preview_promise = undefined; // Keep showing a newer request's progress
	}

	let failed_for = '';
	$: if (failed_for && JSON.stringify($base_request) !== failed_for) {
		failed_for = '';
		preview_promise = undefined;
	}

	$: raster_type !== undefined &&
		zoom_adjust !== undefined &&
		pas_mix !== undefined &&
		epsg !== undefined &&
		preview_correct &&
		update_raster('props');

	clear_preview = () => {
		map.eachLayer(function (layer) {
			map.removeLayer(layer);
		});
		map.setView([0, 0], 0);
		map.setMaxBounds([
			[0, 0],
			[0, 0]
		]);
		_map_w = 0;
		_map_s = 0;
		_map_e = 0;
		_map_n = 0;
		L.marker([0, 0], {
			icon: L.divIcon({
				className: '',
				html: initial_text
			})
		}).addTo(map);
	};

	update_preview = async () => {
		return await update_raster('update_preview');
	};

	let map_options: GetMapOptions = (L) => ({
		crs: L.CRS.Simple,
		minZoom: -5,
		maxZoom: 1,
		zoomSnap: 0 // So the preview fills the map instead of dropping to the next whole zoom
	});

	const on_map_ready = async () => {
		console.log('on_map_ready');
		console.log('bounds', map_w, map_s, map_e, map_n);
		// Raster, then reambulation layers, both under the control point lines in the overlay pane
		map.createPane('raster').style.zIndex = '350';
		map.createPane('reambulation').style.zIndex = '375';

		L.marker([0, 0], {
			icon: L.divIcon({
				className: '',
				html: initial_text
			})
		}).addTo(map);
		map.setView([0, 0], 0);
		map.setMaxBounds([
			[0, 0],
			[0, 0]
		]);
		// @ts-expect-error L.Control.Coordinates is not defined as a type but works in runtime
		L.Control.Coordinates = L.Control.extend({
			onAdd: () => {
				coordinates_text = L.DomUtil.create('div');
				coordinates_text.className = 'bg-surface-50 text-surface-900 text-center opacity-100 !m-0';
				coordinates_text.innerHTML = '';
				return coordinates_text;
			},
			onRemove: () => {}
		});
		// @ts-expect-error again...
		L.control.coordinates = (opts: object) => new L.Control.Coordinates(opts);
		// @ts-expect-error again...
		L.control.coordinates({ position: 'bottomleft' }).addTo(map);
		map.on('mousemove', function (e) {
			coordinates_text.innerHTML = `n=${e.latlng.lat.toFixed(0)}, e=${e.latlng.lng.toFixed(0)}`;
		});

		if (map_w && map_s && map_e && map_n) {
			update_raster('on_map_ready');
		}
	};
</script>

<div class="flex justify-center align-center flex-col m-2 gap-2">
	{#if preview_promise}
		{#await preview_promise}
			<div class="flex justify-center">
				<RequestProgressBar request_type="map_preview" bind:progress_id={map_preview_progress_id} />
			</div>
		{:catch error}
			<div class="variant-soft-warning p-4 rounded-container-token text-center">
				<p>
					<iconify-icon icon="material-symbols:warning-outline"></iconify-icon>
					Ups, prišlo je do napake.
				</p>
				<cite>{error.message}</cite>
			</div>
			<div class="flex justify-center w-100% mt-4">
				<button
					class="btn variant-filled-primary inline-block"
					on:click={() => update_raster('btn')}
				>
					Poskusi še enkrat <iconify-icon icon="mdi:map-plus"></iconify-icon></button
				>
			</div>
		{/await}
	{:else if $inside_border}
		{#if !preview_correct}
			{#if _map_w}
				<div class="variant-soft-warning p-4 rounded-container-token text-center">
					<p>
						<iconify-icon icon="material-symbols:warning-outline"></iconify-icon>
						Predogled se ne ujema z izbranimi nastavitvami. Ustvari nov predogled.
					</p>
				</div>
			{/if}
			<button
				class="btn variant-filled-primary w-fit self-center"
				on:click={() => update_raster('btn')}
			>
				Ustvari predogled
			</button>
		{/if}
	{:else}
		<div class="variant-filled-error text-center">
			<p>Območje ni znotraj meje DTK50.</p>
		</div>
	{/if}
</div>

<main>
	<LeafletMap class="variant-soft" bind:map bind:L bind:map_options on:ready={on_map_ready} />
	<div hidden>
		<div class="h1 center-transform" bind:this={initial_text}>Klikni gumb Ustvari predogled</div>
	</div>
</main>

<style>
	.center-transform {
		position: absolute;
		width: fit-content;
		height: fit-content;
		transform: translate(-50%, -50%);
	}
</style>
