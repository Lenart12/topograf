<script lang="ts">
	import type { PageData } from './$types';
	import SheetBadge from '$lib/SheetBadge.svelte';
	import { onMount } from 'svelte';
	import { page } from '$app/stores';
	import { replaceState } from '$app/navigation';
	import BarChart from '$lib/admin/BarChart.svelte';
	import FootprintMap from '$lib/admin/FootprintMap.svelte';
	import Options from '$lib/admin/Options.svelte';
	import {
		DAY,
		fmt_date,
		fmt_int,
		is_failed_map,
		is_map,
		KIND_LABELS,
		paper,
		RASTER_LABELS,
		STATUS_LABELS,
		time_buckets
	} from '$lib/admin/stats';

	export let data: PageData;

	const PRESETS: [number, string][] = [
		[7, '7 dni'],
		[30, '30 dni'],
		[90, '90 dni'],
		[365, '1 leto'],
		[0, 'Vse']
	];
	const STATUSES: [string, string][] = [
		['', 'Vse'],
		['ok', 'Ustvarjene'],
		['expired', 'Potekle'],
		['error', 'Z napako'],
		['incomplete', 'Nedokončane']
	];
	const VIEWS: [string, string][] = [
		['list', 'Seznam'],
		['map', 'Zemljevid']
	];
	const PAGE_SIZE = 48;

	// Filters live in the URL, so a filtered view can be bookmarked
	const params = $page.url.searchParams;
	let from = params.get('from') ?? '';
	let to = params.get('to') ?? '';
	let status: string | number = params.get('status') ?? '';
	let raster: string | number = params.get('raster') ?? '';
	let q = params.get('q') ?? '';
	let view: string | number = params.get('view') ?? 'list';
	let shown = PAGE_SIZE;

	const now = Date.now();
	const day_string = (ms: number) => new Date(ms).toLocaleDateString('sv-SE'); // yyyy-mm-dd in local time
	const preset_from = (d: number) => (d ? day_string(now - d * DAY) : '');
	const raster_key = (r: string) => r || 'none'; // Maps without a raster layer, '' is "all" in the filter
	const rasters: [string, string][] = [
		['', 'Vsi'],
		...[...new Set(data.entries.flatMap((e) => e.sheets.map((s) => s.raster)))].sort().map((r) => [raster_key(r), RASTER_LABELS[r] ?? r] as [string, string])
	];

	$: from_ms = from ? new Date(`${from}T00:00`).getTime() : -Infinity;
	$: to_ms = to ? new Date(`${to}T23:59:59.999`).getTime() : Infinity;
	$: needle = q.trim().toLowerCase();
	$: filtered = data.entries.filter(
		(e) =>
			e.created >= from_ms &&
			e.created <= to_ms &&
			(!status || e.status === status || (status === 'error' && e.error)) &&
			(!raster || e.sheets.some((s) => raster_key(s.raster) === raster)) &&
			(!needle || `${e.title} ${e.note} ${e.id}`.toLowerCase().includes(needle))
	);
	$: {
		filtered;
		shown = PAGE_SIZE;
	}
	$: buckets = time_buckets(Number.isFinite(from_ms) ? from_ms : (filtered.at(-1)?.created ?? now), Math.min(to_ms, now));

	let mounted = false;
	onMount(() => (mounted = true));
	$: if (mounted) {
		const url = new URL($page.url);
		for (const [k, v] of Object.entries({ from, to, status, raster, q, view: view === 'list' ? '' : view })) {
			if (v) url.searchParams.set(k, `${v}`);
			else url.searchParams.delete(k);
		}
		if (url.href !== location.href) replaceState(url, {});
	}
</script>

<svelte:head>
	<title>Topograf - Karte</title>
</svelte:head>

<section class="card variant-soft p-4 space-y-4">
	<h3 class="h3">Filtri <iconify-icon icon="mdi:filter-outline"></iconify-icon></h3>
	<div class="flex flex-wrap gap-x-8 gap-y-4">
		<div class="space-y-1">
			<h4 class="h4">Obdobje</h4>
			<div class="btn-group variant-soft flex-wrap">
				{#each PRESETS as [d, label]}
					<button
						class:variant-filled-primary={!to && from === preset_from(d)}
						on:click={() => {
							from = preset_from(d);
							to = '';
						}}>{label}</button
					>
				{/each}
			</div>
		</div>
		<div class="space-y-1 w-full sm:w-auto">
			<h4 class="h4">Od – do</h4>
			<div class="flex items-center gap-2">
				<input class="input p-2 min-w-0 flex-1" type="date" aria-label="Od" bind:value={from} />
				<span>–</span>
				<input class="input p-2 min-w-0 flex-1" type="date" aria-label="Do" bind:value={to} />
			</div>
		</div>
		<div class="space-y-1">
			<h4 class="h4">Stanje</h4>
			<Options name="status" options={STATUSES} bind:value={status} />
		</div>
		<div class="space-y-1">
			<h4 class="h4">Rasterski sloj</h4>
			<Options name="raster" options={rasters} bind:value={raster} />
		</div>
		<div class="space-y-1 grow">
			<label for="search"><h4 class="h4">Iskanje</h4></label>
			<input class="input p-2" id="search" type="search" placeholder="Naslov, opomba ali ID" bind:value={q} />
		</div>
	</div>
</section>

<section class="card variant-soft p-4 space-y-2">
	<h3 class="h3">
		{fmt_int(filtered.filter(is_map).length)} kart, {fmt_int(filtered.filter((e) => e.error).length)} napak
		<iconify-icon icon="mdi:chart-bar"></iconify-icon>
	</h3>
	<p class="text-sm opacity-75">Karte {buckets.title}</p>
	<BarChart
		height={180}
		labels={buckets.labels}
		series={[
			{ label: 'Ustvarjene', data: buckets.count(filtered.filter(is_map)), color: 'series' },
			{ label: 'Neuspešne', data: buckets.count(filtered.filter(is_failed_map)), color: 'critical' }
		]}
	/>
</section>

<Options name="view" options={VIEWS} bind:value={view} />

{#if view === 'map'}
	<section class="card variant-soft p-4 space-y-2">
		<FootprintMap entries={filtered} />
		<p class="text-sm opacity-75">Ustvarjene v barvi teme, potekle in nedokončane sive, napake rdeče.</p>
	</section>
{:else}
	<div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
		{#each filtered.slice(0, shown) as e (e.id)}
			<section class="card variant-soft overflow-hidden flex flex-col">
				<a href="/admin/maps/{e.id}" class="aspect-[4/3] flex items-center justify-center relative">
					{#if is_map(e)}
						<img loading="lazy" src="/maps/{e.id}/thumbnail.webp" alt="Predogled karte {e.title}" class="w-full h-full object-contain" />
						<SheetBadge count={e.sheets.length} />
					{:else}
						<iconify-icon icon="mdi:alert-circle-outline" class="text-4xl text-error-500"></iconify-icon>
					{/if}
				</a>
				<div class="p-4 space-y-1">
					<a class="anchor font-bold break-words" href="/admin/maps/{e.id}">{e.title || '(brez naslova)'}</a>
					<p class="text-sm">{fmt_date(e.created)}</p>
					<p class="text-sm opacity-75">
						{[
							e.status === 'ok' ? '' : STATUS_LABELS[e.status],
							e.kind === 'create_map' ? '' : (KIND_LABELS[e.kind] ?? e.kind),
							[...new Set(e.sheets.map((s) => RASTER_LABELS[s.raster] ?? s.raster))].join(' + '),
							e.scale ? `1 : ${fmt_int(e.scale)}` : '',
							e.size_w_m ? paper(e) : '',
							e.cps ? `${e.cps} KT` : ''
						]
							.filter(Boolean)
							.join(' · ')}
					</p>
					{#if e.error}
						<p class="text-error-500 text-sm break-words">{e.error.type}: {e.error.message}</p>
					{/if}
				</div>
			</section>
		{/each}
	</div>
	{#if shown < filtered.length}
		<div class="flex justify-center">
			<button class="btn variant-filled-primary" on:click={() => (shown += PAGE_SIZE)}>
				Prikaži več ({fmt_int(filtered.length - shown)}) <iconify-icon icon="mdi:chevron-down"></iconify-icon>
			</button>
		</div>
	{/if}
{/if}
