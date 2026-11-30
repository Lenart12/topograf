<script lang="ts">
	import { error_text } from '$lib';
	import type { Map, LatLngTuple, Layer, Marker, Polyline } from 'leaflet';
	import LeafletMap from './LeafletMap.svelte';
	import CpMarker from './CpMarker.svelte';
	import type { GetMapOptions } from './types';
	import { FormatMapPreviewRequest } from './api/dto';
	import { get_cp_name } from '$lib';
	import { onDestroy } from 'svelte';
	import { get } from 'svelte/store';
	import RequestProgressBar from './RequestProgressBar.svelte';
	import { map_settings, inside_border, sheet_requests } from './map_settings';
	import { layer_overlay, sheet_layers_placed, type ReambulationLayer } from './reambulation';
	import {
		control_points,
		cp_settings,
		add_default_cp,
		move_cp,
		sheet_range,
		drawn_span,
		draws_point,
		type ControlPoint
	} from './control_points';
	import { active_sheet, MAX_SHEETS, sheets } from './sheets';

	export let preview_correct: boolean;

	export let clear_preview: () => void;
	export let update_preview: () => Promise<void>;

	// Every sheet's raster in its own place, so the whole course is planned in one view. A changed area needs a new
	// preview (asked for, points may end up outside), a changed raster only refreshes it
	const areas_of = (rs: typeof $sheet_requests) =>
		rs.map((r) => [r.map_w, r.map_s, r.map_e, r.map_n]);
	const raster_of = (rs: typeof $sheet_requests) =>
		JSON.stringify(rs.map((r) => [r.raster_type, r.zoom_adjust, r.pas_mix, r.epsg, r.grid_step]));
	let previewed_areas: number[][] = []; // Empty while no preview is shown
	let previewed_raster = '';
	$: areas_key = JSON.stringify(areas_of($sheet_requests));
	$: raster_key = raster_of($sheet_requests);
	$: preview_correct = previewed_areas.length > 0 && JSON.stringify(previewed_areas) === areas_key;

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

	// Points and lines the active sheet does not draw (outside its range) are muted
	const MUTED = 0.3;
	function sync_cps(cps: ControlPoint[], center_dot: boolean, range?: [number, number]) {
		if (!L || !map) return;
		const span = drawn_span(range, cps);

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
			marker.setOpacity(draws_point(i, cp_count, span) ? 1 : MUTED);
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
			const drawn = span[0] <= i && i < span[1];
			const line_style = {
				color: cp.options.color_line,
				opacity: (skipped ? 0.5 : 1) * (drawn ? 1 : MUTED),
				dashArray: skipped ? '6 6' : undefined
			};
			if (!layers.line) layers.line = L.polyline([line_from, line_to], line_style);
			else layers.line.setLatLngs([line_from, line_to]).setStyle(line_style);
			if (!map.hasLayer(layers.line)) layers.line.addTo(map);
		});
	}

	$: active_range = sheet_range($sheets[$active_sheet]?.cp_range, $control_points.length);
	$: sync_cps($control_points, $cp_settings.center_dot, active_range);

	// Each sheet's uploaded reambulation layers over its preview raster and under the control point lines, cut to
	// its previewed area as on the map. Drawn here instead of in the preview image, so changing them needs no new
	// preview
	let overlays: Layer[] = [];
	function sync_reambulation(sheets: ReambulationLayer[][]) {
		if (!map?.getPane('sheet0')) return;
		overlays.forEach((o) => o.remove());
		overlays = previewed_areas.flatMap((area, i) =>
			(sheets[i] ?? []).map((l) =>
				layer_overlay(L, l, ([e, n]) => [n, e], `sheet${i}`, { clip: area }).addTo(map)
			)
		);
	}
	$: sync_reambulation($sheet_layers_placed);

	// Where sheets overlap, the active one is on top
	function raise_active(active: number) {
		for (let i = 0; i < MAX_SHEETS; i++) {
			const pane = map?.getPane(`sheet${i}`);
			if (pane) pane.style.zIndex = i === active ? '360' : '350';
		}
	}
	$: raise_active($active_sheet);

	onDestroy(() => {
		release(shown_urls);
		cp_layers.forEach(remove_cp_layers);
		cp_layers.clear();
		// Closing the accordion removes the Leaflet map; the parent must not call into it anymore
		clear_preview = () => {};
		preview_correct = false;
	});

	let map_preview_progress_id: string;
	let preview_sheet = ''; // "List k/n" while the preview of several sheets loads
	let preview_seq = 0;
	let shown_urls: string[] = []; // The sheet images on the map, released when replaced
	const release = (urls: string[]) => urls.forEach((u) => URL.revokeObjectURL(u));
	async function update_raster(src: string) {
		console.log('update_raster', src);
		if (preview_correct && previewed_raster === raster_key) {
			console.log('update_raster skip', src);
			return;
		}
		const seq = ++preview_seq;
		preview_promise = (async () => {
			// Use only these values after the awaits, the live ones may change while the preview loads
			const reqs = $sheet_requests;
			const settings = get(map_settings.all);
			const urls: string[] = [];
			try {
				for (const [i, req] of reqs.entries()) {
					preview_sheet = reqs.length > 1 ? `List ${i + 1}/${reqs.length}` : '';
					const fd = FormatMapPreviewRequest({
						...req,
						edge_wgs84: settings[i].edge_wgs84,
						layout: settings[i].layout
					});
					const preflight = await fetch('/api/map_preview?preflight=true', {
						method: 'POST',
						body: fd
					});
					if (!preflight.ok) {
						throw new Error(await preflight.text());
					}
					map_preview_progress_id = await preflight.text();

					const res = await fetch('/api/map_preview', {
						method: 'POST',
						body: fd
					});
					if (!res.ok) {
						throw new Error(await res.text());
					}
					const blob = await res.blob();
					if (seq !== preview_seq) return release(urls); // A newer preview was requested meanwhile
					urls.push(URL.createObjectURL(blob));
				}
			} catch (e) {
				release(urls);
				throw e;
			}

			map.eachLayer(function (layer) {
				map.removeLayer(layer);
			});

			const sheet_bounds = (r: (typeof reqs)[number]) =>
				L.latLngBounds([
					[r.map_n, r.map_w],
					[r.map_s, r.map_e]
				]);
			// zIndex 0 instead of Leaflet's 1, so the reambulation layers added after it in the pane draw on top
			reqs.forEach((r, i) =>
				L.imageOverlay(urls[i], sheet_bounds(r), { pane: `sheet${i}`, zIndex: 0 }).addTo(map)
			);
			release(shown_urls);
			shown_urls = urls;
			// A faint outline over the reambulation layers and under the course, so overlapping sheets show where each
			// one ends
			if (reqs.length > 1)
				reqs.forEach((r) =>
					L.rectangle(sheet_bounds(r), {
						color: 'black',
						weight: 1.5,
						opacity: 0.25,
						dashArray: '6 4',
						fill: false,
						interactive: false
					}).addTo(map)
				);
			const map_bounds = reqs.map(sheet_bounds).reduce((all, b) => all.extend(b));
			map.setMaxBounds(map_bounds.pad(0.1));
			map.fitBounds(map_bounds);

			map.off('click');
			map.on('click', function (e) {
				if (preview_correct) add_default_cp(e.latlng.lng, e.latlng.lat);
			});

			// Add eProstor attribution
			map.attributionControl.addAttribution(
				'Podatki: <a href="https://www.e-prostor.gov.si">eProstor</a>'
			);

			previewed_areas = areas_of(reqs);
			previewed_raster = raster_of(reqs);

			sync_cps($control_points, $cp_settings.center_dot, active_range);
			sync_reambulation($sheet_layers_placed);
			console.log('update_raster end', src);
		})();

		const failed_settings = JSON.stringify($sheet_requests);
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
	$: if (failed_for && JSON.stringify($sheet_requests) !== failed_for) {
		failed_for = '';
		preview_promise = undefined;
	}

	$: if (preview_correct && raster_key !== previewed_raster) update_raster('props');

	clear_preview = () => {
		map.eachLayer(function (layer) {
			map.removeLayer(layer);
		});
		map.setView([0, 0], 0);
		map.setMaxBounds([
			[0, 0],
			[0, 0]
		]);
		previewed_areas = [];
		overlays.forEach((o) => o.remove());
		overlays = [];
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
		// A pane per sheet: its raster, then its reambulation layers, under the control point lines in the overlay pane
		for (let i = 0; i < MAX_SHEETS; i++) map.createPane(`sheet${i}`);
		raise_active($active_sheet);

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

		update_raster('on_map_ready');
	};
</script>

<div class="flex justify-center align-center flex-col m-2 gap-2">
	{#if preview_promise}
		{#await preview_promise}
			{#if preview_sheet}<p class="text-center">{preview_sheet}</p>{/if}
			<div class="flex justify-center">
				<RequestProgressBar request_type="map_preview" bind:progress_id={map_preview_progress_id} />
			</div>
		{:catch error}
			<div class="variant-soft-warning p-4 rounded-container-token text-center">
				<p>
					<iconify-icon icon="material-symbols:warning-outline"></iconify-icon>
					Ups, prišlo je do napake.
				</p>
				<cite>{error_text(error)}</cite>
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
			{#if previewed_areas.length}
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
