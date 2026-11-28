<script lang="ts">
	import type { PageData } from './$types';
	import BarChart from '$lib/admin/BarChart.svelte';
	import Options from '$lib/admin/Options.svelte';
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

	const PERIODS: [number, string][] = [
		[0, 'Vse'],
		[365, 'Zadnje leto'],
		[90, '90 dni'],
		[30, '30 dni'],
		[7, '7 dni']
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
	let days: number | string = 0;

	const now = Date.now();
	const all_maps = data.entries.filter(is_map);
	const recent = (d: number) => all_maps.filter((e) => e.created >= now - d * DAY).length;

	$: from = days ? now - Number(days) * DAY : (data.entries.at(-1)?.created ?? now);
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

<div class="space-y-1">
	<h4 class="h4">Obdobje</h4>
	<Options name="period" options={PERIODS} bind:value={days} />
</div>

<div class="grid grid-cols-2 lg:grid-cols-4 gap-4">
	{#each tiles as [label, value, sub]}
		<section class="card variant-soft p-4">
			<p class="font-bold">{label}</p>
			<p class="h3">{value}</p>
			<p class="text-sm opacity-75">{sub}</p>
		</section>
	{/each}
</div>

<section class="card variant-soft p-4 space-y-2">
	<h3 class="h3">Karte {buckets.title} <iconify-icon icon="mdi:chart-bar"></iconify-icon></h3>
	<BarChart
		labels={buckets.labels}
		series={[
			{ label: 'Ustvarjene', data: buckets.count(maps), color: 'series' },
			{ label: 'Neuspešne', data: buckets.count(failed), color: 'critical' }
		]}
	/>
</section>

<div class="grid grid-cols-1 md:grid-cols-2 gap-4">
	<section class="card variant-soft p-4 space-y-2">
		<h3 class="h3">Rasterski sloj <iconify-icon icon="mdi:layers-outline"></iconify-icon></h3>
		<BarChart {...rasters} horizontal />
	</section>
	<section class="card variant-soft p-4 space-y-2">
		<h3 class="h3">Merilo <iconify-icon icon="mdi:ruler"></iconify-icon></h3>
		<BarChart {...scales} horizontal />
	</section>
	<section class="card variant-soft p-4 space-y-2">
		<h3 class="h3">Format <iconify-icon icon="material-symbols:resize"></iconify-icon></h3>
		<BarChart {...papers} horizontal />
	</section>
	<section class="card variant-soft p-4 space-y-2">
		<h3 class="h3">Uporaba možnosti <iconify-icon icon="mdi:tune-variant"></iconify-icon></h3>
		<BarChart {...features} horizontal />
	</section>
</div>

<div class="grid grid-cols-1 md:grid-cols-3 gap-4">
	<section class="card variant-soft p-4 space-y-2 md:col-span-2">
		<h3 class="h3">Zadnje napake <iconify-icon icon="mdi:alert-circle-outline"></iconify-icon></h3>
		{#if errors.length === 0}
			<p>V tem obdobju ni napak.</p>
		{:else}
			<dl class="grid grid-cols-1 sm:grid-cols-[auto_1fr] gap-x-4 sm:gap-y-1">
				{#each error_types as [type, count]}
					<dt class="font-bold">{type}</dt>
					<dd class="mb-2 sm:mb-0">{count}</dd>
				{/each}
			</dl>
			<div class="table-container">
				<table class="table table-compact table-hover">
					<thead>
						<tr>
							<th>Čas</th>
							<th class="hidden sm:table-cell">Vrsta</th>
							<th>Napaka</th>
						</tr>
					</thead>
					<tbody>
						{#each errors.slice(0, 15) as e}
							<tr>
								<td><a class="anchor whitespace-nowrap" href="/admin/maps/{e.id}">{fmt_date(e.created)}</a></td>
								<td class="hidden sm:table-cell">{KIND_LABELS[e.kind] ?? e.kind}</td>
								<td class="break-all !whitespace-normal">{e.error?.type}: {e.error?.message}</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{/if}
	</section>
	<section class="card variant-soft p-4 space-y-2">
		<h3 class="h3">Prostor <iconify-icon icon="mdi:harddisk"></iconify-icon></h3>
		<dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
			{#each Object.entries(data.cache_bytes).sort((a, b) => b[1] - a[1]) as [dir, bytes]}
				<dt class="font-bold">{CACHE_LABELS[dir] ?? dir}</dt>
				<dd class="text-right">{fmt_bytes(bytes)}</dd>
			{/each}
		</dl>
		<p class="text-sm opacity-75">Zadnja obnova kazala: {fmt_date(data.rebuilt_at)}</p>
	</section>
</div>
