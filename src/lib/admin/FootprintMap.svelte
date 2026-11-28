<script lang="ts">
	import { onDestroy, onMount } from 'svelte';
	import type { FeatureGroup, Map } from 'leaflet';
	import proj4 from '$lib/proj';
	import type { AdminMapEntry } from '$lib/types';
	import { fmt_date, STATUS_LABELS } from './stats';

	export let entries: AdminMapEntry[];
	export let popups = true;
	let className = 'h-[70vh]';
	export { className as class };

	// Theme colour tokens per status
	const TOKENS: Record<AdminMapEntry['status'], string> = {
		ok: '--color-primary-500',
		expired: '--color-surface-500',
		incomplete: '--color-surface-500',
		error: '--color-error-500'
	};

	let container: HTMLDivElement;
	let L: typeof import('leaflet');
	let map: Map;
	let layer: FeatureGroup;

	const to_latlng = (e: number, n: number) => {
		const [lon, lat] = proj4('EPSG:3794', 'EPSG:4326', [e, n]);
		return [lat, lon] as [number, number];
	};

	function popup(e: AdminMapEntry) {
		const el = document.createElement('div');
		el.className = 'space-y-1';
		if (e.status === 'ok' || e.status === 'expired') {
			const img = el.appendChild(document.createElement('img'));
			img.src = `/maps/${e.id}/thumbnail.webp`;
			img.className = 'w-48';
		}
		el.appendChild(document.createElement('b')).textContent = e.title || '(brez naslova)';
		el.appendChild(document.createElement('div')).textContent = `${fmt_date(e.created)} · ${STATUS_LABELS[e.status]}`;
		const a = el.appendChild(document.createElement('a'));
		a.href = `/admin/maps/${e.id}`;
		a.textContent = 'Podrobnosti';
		return el;
	}

	function draw(..._deps: unknown[]) {
		if (!layer) return;
		layer.clearLayers();
		const root = getComputedStyle(document.body); // Skeleton theme tokens are set on <body data-theme>
		const color = (status: AdminMapEntry['status']) => `rgb(${root.getPropertyValue(TOKENS[status]).trim().split(' ').join(', ')})`;
		// Oldest first, so the newest footprints are drawn on top
		for (const e of [...entries].reverse()) {
			if (!e.bbox) continue;
			const [w, s, east, n] = e.bbox;
			const polygon = L.polygon([to_latlng(w, s), to_latlng(east, s), to_latlng(east, n), to_latlng(w, n)], {
				color: color(e.status),
				weight: 2,
				fillOpacity: 0.25
			});
			if (popups) polygon.bindPopup(() => popup(e));
			layer.addLayer(polygon);
		}
		// Follows the filters; with nothing to show the view stays where it was
		const bounds = layer.getBounds();
		if (bounds.isValid()) map.fitBounds(bounds, { padding: [20, 20], maxZoom: 14 });
	}
	$: draw(entries);

	onMount(async () => {
		L = await import('leaflet');
		map = L.map(container, { preferCanvas: true });
		L.tileLayer('https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png', {
			maxZoom: 17,
			attribution: 'Map data: &copy; <a href="https://www.opentopomap.org">OpenTopoMap</a> contributors'
		}).addTo(map);
		layer = L.featureGroup().addTo(map);
		map.setView([46.12, 14.82], 8); // Slovenia, until draw fits the footprints
		draw();
	});
	onDestroy(() => map?.remove());
</script>

<div class="w-full rounded-container-token {className}" bind:this={container}></div>
