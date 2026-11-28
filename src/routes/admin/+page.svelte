<script lang="ts">
	import type { PageData } from './$types';
	import BarChart from '$lib/admin/BarChart.svelte';
	import {
		count_by,
		DAY,
		FEATURES,
		fmt_bytes,
		fmt_date,
		fmt_int,
		fmt_pct,
		is_failed_map,
		is_map,
		KIND_LABELS,
		paper,
		RASTER_LABELS,
		scale_bin,
		SCALE_BIN_ORDER,
		time_buckets
	} from '$lib/admin/stats';

	export let data: PageData;

	const PERIODS: [string, number][] = [
		['Vse', 0],
		['Zadnje leto', 365],
		['90 dni', 90],
		['30 dni', 30],
		['7 dni', 7]
	];
	const CACHE_LABELS: Record<string, string> = {
		maps: 'Karte',
		raster: 'Rastri',
		tiles: 'Spletne ploščice',
		map_previews: 'Predogledi',
		reambulations: 'Reambulacije',
		uploads: 'Naložene datoteke',
		errors: 'Napake'
	};
	let days = 0;

	const now = Date.now();
	const all_maps = data.entries.filter(is_map);
	const recent = (d: number) => all_maps.filter((e) => e.created >= now - d * DAY).length;

	$: from = days ? now - days * DAY : (data.entries.at(-1)?.created ?? now);
	$: in_period = data.entries.filter((e) => e.created >= from);
	$: maps = in_period.filter(is_map);
	$: failed = in_period.filter(is_failed_map);
	$: other_errors = in_period.filter((e) => e.error && e.kind !== 'create_map');
	$: errors = in_period.filter((e) => e.error);
	$: buckets = time_buckets(from, now);
	$: pairs_chart = (pairs: (readonly [string, number])[], label: string) => ({
		labels: pairs.map(([k]) => k),
		series: [{ label, data: pairs.map(([, v]) => v), color: 'series' as const }]
	});
	$: rasters = pairs_chart(count_by(maps, (e) => RASTER_LABELS[e.raster] ?? e.raster), 'Karte');
	$: scales = pairs_chart(count_by(maps, (e) => scale_bin(e.scale), SCALE_BIN_ORDER), 'Karte');
	$: papers = pairs_chart(count_by(maps, paper), 'Karte');
	$: features = pairs_chart(
		FEATURES.map(([name, used]) => [name, maps.filter(used).length] as const),
		'Karte'
	);
	$: error_types = count_by(errors, (e) => e.error?.type || 'Neznana');

	$: tiles = [
		['Ustvarjene karte', fmt_int(maps.length), `${fmt_int(all_maps.length)} vse skupaj`],
		['Zadnjih 24 ur', fmt_int(recent(1)), `7 dni: ${fmt_int(recent(7))} · 30 dni: ${fmt_int(recent(30))}`],
		['Neuspešne karte', fmt_int(failed.length), `${fmt_pct(failed.length, failed.length + maps.length)} zahtev`],
		['Druge napake', fmt_int(other_errors.length), 'predogledi in reambulacije'],
		['Potekle karte', fmt_int(maps.filter((e) => e.status === 'expired').length), 'PDF izbrisan po 6 mesecih'],
		['Obdelava', `${data.queue.running} / ${data.queue.limit}`, `${data.queue.waiting} v čakanju`],
		['Prosto na disku', fmt_bytes(data.disk.free), `od ${fmt_bytes(data.disk.total)} (${fmt_pct(data.disk.free, data.disk.total)})`],
		['Kontrolne točke', fmt_int(maps.reduce((s, e) => s + e.cps, 0)), `povprečno ${(maps.length ? maps.reduce((s, e) => s + e.cps, 0) / maps.length : 0).toLocaleString('sl-SI', { maximumFractionDigits: 1 })} na karto`]
	];
</script>

<svelte:head>
	<title>Topograf - Administracija</title>
</svelte:head>

<main class="container mx-auto p-4 md:p-8 space-y-4">
	<div class="flex flex-wrap items-center gap-2">
		<h1 class="h2 mr-auto">Pregled</h1>
		{#each PERIODS as [label, d]}
			<button class="btn btn-sm {days === d ? 'variant-filled-primary' : 'variant-soft'}" on:click={() => (days = d)}>{label}</button>
		{/each}
	</div>

	<div class="grid grid-cols-2 lg:grid-cols-4 gap-4">
		{#each tiles as [label, value, sub]}
			<div class="card p-4">
				<div class="text-sm opacity-70">{label}</div>
				<div class="text-2xl font-semibold">{value}</div>
				<div class="text-xs opacity-70">{sub}</div>
			</div>
		{/each}
	</div>

	<section class="card p-4 space-y-2">
		<h2 class="h4">Karte {buckets.title}</h2>
		<BarChart
			labels={buckets.labels}
			series={[
				{ label: 'Ustvarjene', data: buckets.count(maps), color: 'series' },
				{ label: 'Neuspešne', data: buckets.count(failed), color: 'critical' }
			]}
		/>
	</section>

	<div class="grid md:grid-cols-2 gap-4">
		<section class="card p-4 space-y-2">
			<h2 class="h4">Rasterski sloj</h2>
			<BarChart {...rasters} horizontal />
		</section>
		<section class="card p-4 space-y-2">
			<h2 class="h4">Merilo</h2>
			<BarChart {...scales} horizontal />
		</section>
		<section class="card p-4 space-y-2">
			<h2 class="h4">Format</h2>
			<BarChart {...papers} horizontal />
		</section>
		<section class="card p-4 space-y-2">
			<h2 class="h4">Uporaba možnosti</h2>
			<BarChart {...features} horizontal />
		</section>
	</div>

	<div class="grid md:grid-cols-3 gap-4">
		<section class="card p-4 space-y-2 md:col-span-2">
			<h2 class="h4">Zadnje napake</h2>
			{#if errors.length === 0}
				<p class="opacity-70">V tem obdobju ni napak.</p>
			{/if}
			<div class="flex flex-wrap gap-2">
				{#each error_types as [type, count]}
					<span class="badge variant-soft-error">{type}: {count}</span>
				{/each}
			</div>
			<ul class="space-y-2">
				{#each errors.slice(0, 15) as e}
					<li>
						<a class="anchor" href="/admin/maps/{e.id}">{fmt_date(e.created)}</a>
						<span class="badge variant-soft">{KIND_LABELS[e.kind] ?? e.kind}</span>
						<span class="opacity-70">{e.error?.type}:</span>
						<span class="break-all">{e.error?.message}</span>
					</li>
				{/each}
			</ul>
		</section>
		<section class="card p-4 space-y-2">
			<h2 class="h4">Prostor</h2>
			<table class="w-full">
				{#each Object.entries(data.cache_bytes).sort((a, b) => b[1] - a[1]) as [dir, bytes]}
					<tr>
						<td>{CACHE_LABELS[dir] ?? dir}</td>
						<td class="text-right tabular-nums">{fmt_bytes(bytes)}</td>
					</tr>
				{/each}
			</table>
			<p class="text-xs opacity-70">Osveženo {fmt_date(data.refreshed_at)}</p>
		</section>
	</div>
</main>
