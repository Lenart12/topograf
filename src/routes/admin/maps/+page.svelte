<script lang="ts">
	import type { PageData } from './$types';
	import { onMount } from 'svelte';
	import { page } from '$app/stores';
	import { replaceState } from '$app/navigation';
	import BarChart from '$lib/admin/BarChart.svelte';
	import FootprintMap from '$lib/admin/FootprintMap.svelte';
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

	const PRESETS: [string, number][] = [
		['7 dni', 7],
		['30 dni', 30],
		['90 dni', 90],
		['1 leto', 365]
	];
	const STATUS_BADGES: Record<string, string> = {
		expired: 'variant-soft-warning',
		incomplete: 'variant-soft',
		error: 'variant-soft-error'
	};
	const PAGE_SIZE = 48;

	// Filters live in the URL, so a filtered view can be bookmarked
	const params = $page.url.searchParams;
	let from = params.get('from') ?? '';
	let to = params.get('to') ?? '';
	let status = params.get('status') ?? '';
	let raster = params.get('raster') ?? '';
	let q = params.get('q') ?? '';
	let view = params.get('view') ?? 'list';
	let shown = PAGE_SIZE;

	const now = Date.now();
	const day_string = (ms: number) => new Date(ms).toLocaleDateString('sv-SE'); // yyyy-mm-dd in local time
	const rasters = [...new Set(data.entries.map((e) => e.raster))].sort();
	const preset = (d: number) => {
		from = d ? day_string(now - d * DAY) : '';
		to = '';
	};

	$: from_ms = from ? new Date(`${from}T00:00`).getTime() : -Infinity;
	$: to_ms = to ? new Date(`${to}T23:59:59.999`).getTime() : Infinity;
	$: needle = q.trim().toLowerCase();
	$: filtered = data.entries.filter(
		(e) =>
			e.created >= from_ms &&
			e.created <= to_ms &&
			(!status || e.status === status || (status === 'error' && e.error)) &&
			(!raster || e.raster === raster) &&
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
			if (v) url.searchParams.set(k, v);
			else url.searchParams.delete(k);
		}
		if (url.href !== location.href) replaceState(url, {});
	}
</script>

<svelte:head>
	<title>Topograf - Karte</title>
</svelte:head>

<main class="container mx-auto p-4 md:p-8 space-y-4">
	<section class="card p-4 space-y-3">
		<div class="flex flex-wrap items-end gap-2">
			<label class="label">
				<span class="text-sm">Od</span>
				<input class="input" type="date" bind:value={from} />
			</label>
			<label class="label">
				<span class="text-sm">Do</span>
				<input class="input" type="date" bind:value={to} />
			</label>
			{#each PRESETS as [label, d]}
				<button class="btn btn-sm variant-soft" on:click={() => preset(d)}>{label}</button>
			{/each}
			<button class="btn btn-sm variant-soft" on:click={() => preset(0)}>Vse</button>
		</div>
		<div class="flex flex-wrap items-end gap-2">
			<label class="label">
				<span class="text-sm">Stanje</span>
				<select class="select" bind:value={status}>
					<option value="">Vse</option>
					<option value="ok">Ustvarjene</option>
					<option value="expired">Potekle</option>
					<option value="error">Z napako</option>
					<option value="incomplete">Nedokončane</option>
				</select>
			</label>
			<label class="label">
				<span class="text-sm">Rasterski sloj</span>
				<select class="select" bind:value={raster}>
					<option value="">Vsi</option>
					{#each rasters as r}
						<option value={r}>{RASTER_LABELS[r] ?? r}</option>
					{/each}
				</select>
			</label>
			<label class="label grow">
				<span class="text-sm">Iskanje</span>
				<input class="input" type="search" placeholder="Naslov, opomba ali ID" bind:value={q} />
			</label>
		</div>
	</section>

	<section class="card p-4 space-y-2">
		<h2 class="h4">
			{fmt_int(filtered.filter(is_map).length)} kart, {fmt_int(filtered.filter((e) => e.error).length)} napak · {buckets.title}
		</h2>
		<BarChart
			height={180}
			labels={buckets.labels}
			series={[
				{ label: 'Ustvarjene', data: buckets.count(filtered.filter(is_map)), color: 'series' },
				{ label: 'Neuspešne', data: buckets.count(filtered.filter(is_failed_map)), color: 'critical' }
			]}
		/>
	</section>

	<div class="flex gap-2">
		<button class="btn btn-sm {view === 'list' ? 'variant-filled-primary' : 'variant-soft'}" on:click={() => (view = 'list')}>
			Seznam <iconify-icon icon="mdi:view-grid-outline"></iconify-icon>
		</button>
		<button class="btn btn-sm {view === 'map' ? 'variant-filled-primary' : 'variant-soft'}" on:click={() => (view = 'map')}>
			Zemljevid <iconify-icon icon="mdi:map-outline"></iconify-icon>
		</button>
	</div>

	{#if view === 'map'}
		<FootprintMap entries={filtered} />
		<p class="text-sm opacity-70">Modro: ustvarjene, sivo: potekle ali nedokončane, rdeče: napake.</p>
	{:else}
		<div class="grid sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
			{#each filtered.slice(0, shown) as e (e.id)}
				<div class="card overflow-hidden flex flex-col">
					<a href="/admin/maps/{e.id}" class="aspect-[4/3] bg-surface-500/20 flex items-center justify-center">
						{#if is_map(e)}
							<img loading="lazy" src="/maps/{e.id}/thumbnail.webp" alt="" class="w-full h-full object-contain" />
						{:else}
							<iconify-icon icon="mdi:alert-circle-outline" class="text-4xl opacity-50"></iconify-icon>
						{/if}
					</a>
					<div class="p-3 space-y-1 text-sm">
						<a class="anchor font-semibold break-words" href="/admin/maps/{e.id}">{e.title || '(brez naslova)'}</a>
						<div class="opacity-70">{fmt_date(e.created)}</div>
						<div class="flex flex-wrap gap-1">
							{#if e.status !== 'ok'}
								<span class="badge {STATUS_BADGES[e.status]}">{STATUS_LABELS[e.status]}</span>
							{/if}
							{#if e.kind !== 'create_map'}
								<span class="badge variant-soft">{KIND_LABELS[e.kind] ?? e.kind}</span>
							{/if}
							<span class="badge variant-soft">{RASTER_LABELS[e.raster] ?? e.raster}</span>
							{#if e.scale}
								<span class="badge variant-soft">1 : {fmt_int(e.scale)}</span>
							{/if}
							{#if e.size_w_m}
								<span class="badge variant-soft">{paper(e)}</span>
							{/if}
							{#if e.cps}
								<span class="badge variant-soft">{e.cps} KT</span>
							{/if}
						</div>
						{#if e.error}
							<p class="text-error-500 break-words">{e.error.type}: {e.error.message}</p>
						{/if}
					</div>
				</div>
			{/each}
		</div>
		{#if shown < filtered.length}
			<button class="btn variant-soft w-full" on:click={() => (shown += PAGE_SIZE)}>
				Prikaži več ({fmt_int(filtered.length - shown)})
			</button>
		{/if}
	{/if}
</main>
