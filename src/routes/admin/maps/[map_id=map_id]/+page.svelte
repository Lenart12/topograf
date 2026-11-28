<script lang="ts">
	import type { PageData } from './$types';
	import FootprintMap from '$lib/admin/FootprintMap.svelte';
	import {
		fmt_bytes,
		fmt_date,
		fmt_int,
		KIND_LABELS,
		paper,
		RASTER_LABELS,
		STATUS_LABELS
	} from '$lib/admin/stats';

	export let data: PageData;

	const e = data.entry;
	const cm = (m: number) => (m * 100).toLocaleString('sl-SI', { maximumFractionDigits: 1 });
	const pretty = (text: string) => JSON.stringify(JSON.parse(text), null, 2);
	const error_json = data.error_json ? JSON.parse(data.error_json) : undefined;
	// Older error files hold the traceback themselves, newer ones keep it in the .log next to the request
	const traceback = error_json?.traceback ? error_json.traceback.join('\n') : data.error_log;

	const properties = [
		['ID', e.id],
		['Stanje', STATUS_LABELS[e.status]],
		['Vrsta', KIND_LABELS[e.kind] ?? e.kind],
		['Ustvarjena', fmt_date(e.created)],
		['Rasterski sloj', (RASTER_LABELS[e.raster] ?? e.raster) + (e.pas_mix && e.raster !== 'pas' ? ` + lidar senčenje ${e.pas_mix} %` : '')],
		['Merilo', e.scale ? `1 : ${fmt_int(e.scale)}` : ''],
		['Format', e.size_w_m ? `${paper(e)} (${cm(e.size_w_m)} × ${cm(e.size_h_m)} cm)` : ''],
		['Območje (D96/TM)', e.bbox ? `e ${fmt_int(e.bbox[0])} – ${fmt_int(e.bbox[2])} m, n ${fmt_int(e.bbox[1])} – ${fmt_int(e.bbox[3])} m` : ''],
		['Kontrolne točke', e.cps ? `${e.cps}${e.cp_report ? ', s poročilom' : ''}` : ''],
		['Reambulacija', e.reambulation ? `${e.reambulation} slojev` : ''],
		['Magnetni sever', e.mag_north ? 'Da' : ''],
		['Lastne slike', e.images ? 'Da' : ''],
		['Označbe', e.full_page ? 'Na karti' : ''],
		['Opomba', e.note],
		['Velikost', fmt_bytes(e.bytes)]
	].filter(([, v]) => v);
</script>

<svelte:head>
	<title>Topograf - {e.title || e.id}</title>
</svelte:head>

<main class="container mx-auto p-4 md:p-8 space-y-4">
	<div class="card p-4 md:p-8 space-y-4">
		<h1 class="h2 break-words">{e.title || '(brez naslova)'}</h1>
		<div class="flex flex-wrap gap-2">
			{#if data.conf}
				<a class="btn variant-filled-primary" href="/maps/{e.id}" target="_blank">
					Javna stran <iconify-icon icon="mdi:open-in-new"></iconify-icon>
				</a>
			{/if}
			{#if e.status === 'ok'}
				<a class="btn variant-soft" href="/maps/{e.id}/map.pdf" target="_blank">
					PDF <iconify-icon icon="mdi:file-pdf-box"></iconify-icon>
				</a>
			{/if}
			{#if e.cp_report && e.status === 'ok'}
				<a class="btn variant-soft" href="/maps/{e.id}/cp_report.pdf" target="_blank">
					Poročilo KT <iconify-icon icon="mdi:file-document-outline"></iconify-icon>
				</a>
			{/if}
		</div>

		{#if e.error}
			<section class="card variant-soft-error p-4 space-y-1">
				<h2 class="h4">{e.error.type || 'Napaka'}</h2>
				<p class="break-words">{e.error.message}</p>
				<p class="text-sm opacity-70">{e.error.time}</p>
			</section>
		{/if}

		<div class="grid lg:grid-cols-2 gap-4">
			<table class="table table-compact">
				<tbody>
					{#each properties as [name, value]}
						<tr>
							<th class="w-40">{name}</th>
							<td class="break-all">{value}</td>
						</tr>
					{/each}
				</tbody>
			</table>
			{#if e.bbox}
				<FootprintMap entries={[e]} popups={false} class="h-80 lg:h-full min-h-80" />
			{/if}
		</div>

		{#if data.files.some((f) => f.name === 'thumbnail.webp')}
			<img src="/maps/{e.id}/thumbnail.webp" alt="Predogled karte" class="max-h-[60vh] mx-auto" />
		{/if}

		{#if data.files.length}
			<section class="space-y-2">
				<h2 class="h4">Datoteke</h2>
				<table class="table table-compact">
					<tbody>
						{#each data.files as f}
							<tr>
								<td><a class="anchor" href="/maps/{e.id}/{f.name}" target="_blank">{f.name}</a></td>
								<td class="text-right tabular-nums">{fmt_bytes(f.bytes)}</td>
								<td class="text-right">{fmt_date(f.modified)}</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</section>
		{/if}

		{#if traceback}
			<details>
				<summary class="cursor-pointer h4">Sled napake</summary>
				<pre class="pre text-xs whitespace-pre-wrap">{traceback}</pre>
			</details>
		{/if}
		{#if data.error_json}
			<details>
				<summary class="cursor-pointer h4">Zahteva ob napaki</summary>
				<pre class="pre text-xs whitespace-pre-wrap">{pretty(data.error_json)}</pre>
			</details>
		{/if}
		{#if data.conf}
			<details>
				<summary class="cursor-pointer h4">conf.json</summary>
				<pre class="pre text-xs whitespace-pre-wrap">{pretty(data.conf)}</pre>
			</details>
		{/if}
	</div>
</main>
