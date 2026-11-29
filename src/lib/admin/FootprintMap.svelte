<script lang="ts">
	import { onDestroy, onMount } from 'svelte';
	import { BADGE_CLASS, sheets_label } from '$lib/SheetBadge.svelte';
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
			const box = el.appendChild(document.createElement('div'));
			box.className = 'relative w-48';
			const img = box.appendChild(document.createElement('img'));
			img.src = `/maps/${e.id}/thumbnail.webp`;
			img.className = 'w-48';
			if (e.sheets.length > 1) {
				const badge = box.appendChild(document.createElement('span'));
				badge.className = BADGE_CLASS;
				badge.textContent = sheets_label(e.sheets.length);
			}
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
			for (const { bbox } of e.sheets) {
				if (!bbox) continue;
				const [w, s, east, n] = bbox;
				const polygon = L.polygon([to_latlng(w, s), to_latlng(east, s), to_latlng(east, n), to_latlng(w, n)], {
					color: color(e.status),
					weight: 2,
					fillOpacity: 0.25
				});
				layer.addLayer(polygon);
			}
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
		// One popup listing every footprint under the click, not just the topmost one
		layer.on('click', (ev) => {
			if (!popups) return;
			const [x, y] = proj4('EPSG:4326', 'EPSG:3794', [ev.latlng.lng, ev.latlng.lat]);
			const hits = entries.filter((e) => e.sheets.some(({ bbox: b }) => b && b[0] <= x && x <= b[2] && b[1] <= y && y <= b[3]));
			if (!hits.length) return; // Footprint edges are straight in lat/lon, so a click right on one can miss its bbox
			const el = document.createElement('div');
			el.className = 'space-y-2';
			const p = L.popup().setLatLng(ev.latlng).setContent(el);
			let i = 0;
			const show = () => {
				el.replaceChildren(popup(hits[i]));
				if (hits.length > 1) {
					const nav = el.appendChild(document.createElement('div'));
					nav.className = 'flex items-center justify-between gap-2';
					const step = (icon: string, d: number) => {
						const b = nav.appendChild(document.createElement('button'));
						b.appendChild(document.createElement('iconify-icon')).setAttribute('icon', icon);
						b.className = 'btn-icon btn-icon-sm variant-filled-primary';
						b.disabled = !hits[i + d];
						// show() detaches the button, so Leaflet would no longer see the click as inside the popup and close it
						b.onclick = (ev) => (ev.stopPropagation(), (i += d), show());
					};
					step('mdi:chevron-left', -1);
					nav.appendChild(document.createElement('span')).textContent = `${i + 1} / ${hits.length}`;
					step('mdi:chevron-right', 1);
				}
				p.update();
			};
			show();
			p.openOn(map);
		});
		draw();
	});
	onDestroy(() => map?.remove());
</script>

<div class="w-full rounded-container-token {className}" bind:this={container}></div>
