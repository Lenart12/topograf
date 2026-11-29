<script lang="ts">
	import type { PageData } from './$types';
	import SheetBadge from '$lib/SheetBadge.svelte';
	import { Accordion, AccordionItem } from '@skeletonlabs/skeleton';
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
	const details = [
		['Sled napake', 'mdi:bug-outline', traceback],
		['Zahteva ob napaki', 'mdi:code-json', data.error_json && pretty(data.error_json)],
		['conf.json', 'mdi:code-json', data.conf && pretty(data.conf)]
	].filter(([, , text]) => text);
</script>

<svelte:head>
	<title>Topograf - {e.title || e.id}</title>
</svelte:head>

<h2 class="h2 break-words">{e.title || '(brez naslova)'}</h2>

<div class="flex flex-wrap gap-2">
	{#if data.conf}
		<a class="btn variant-filled-primary" href="/maps/{e.id}" target="_blank"
			>Javna stran <iconify-icon icon="mdi:open-in-new"></iconify-icon></a
		>
	{/if}
	{#if e.status === 'ok'}
		<a class="btn variant-soft" href="/maps/{e.id}/map.pdf" target="_blank"
			>Karta <iconify-icon icon="mdi:file-pdf-box"></iconify-icon></a
		>
	{/if}
	{#if e.cp_report && e.status === 'ok'}
		<a class="btn variant-soft" href="/maps/{e.id}/cp_report.pdf" target="_blank"
			>Poročilo KT <iconify-icon icon="mdi:file-document-outline"></iconify-icon></a
		>
	{/if}
</div>

{#if e.error}
	<section class="card variant-soft-error p-4 space-y-2">
		<h3 class="h3">{e.error.type || 'Napaka'} <iconify-icon icon="mdi:alert-circle-outline"></iconify-icon></h3>
		<p class="break-words">{e.error.message}</p>
		<p class="text-sm">{e.error.time}</p>
	</section>
{/if}

<div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
	<section class="card variant-soft p-4 space-y-2">
		<h3 class="h3">Podatki <iconify-icon icon="mdi:information-outline"></iconify-icon></h3>
		<dl class="grid grid-cols-1 sm:grid-cols-[auto_1fr] gap-x-4 sm:gap-y-1">
			{#each properties as [label, value]}
				<dt class="font-bold">{label}</dt>
				<dd class="mb-2 sm:mb-0 break-words">{value}</dd>
			{/each}
		</dl>
	</section>
	{#if e.bbox}
		<section class="card variant-soft p-4 space-y-2 flex flex-col">
			<h3 class="h3">Območje <iconify-icon icon="mdi:map-outline"></iconify-icon></h3>
			<FootprintMap entries={[e]} popups={false} class="h-80 grow" />
		</section>
	{/if}
</div>

{#if data.files.some((f) => f.name === 'thumbnail.webp')}
	<section class="card variant-soft p-4 space-y-2">
		<h3 class="h3">Predogled <iconify-icon icon="mdi:image-outline"></iconify-icon></h3>
		<div class="relative">
			<img class="w-full" src="/maps/{e.id}/thumbnail.webp" alt="Predogled karte {e.title}" />
			<SheetBadge count={e.sheets} />
		</div>
	</section>
{/if}

{#if data.files.length}
	<section class="card variant-soft p-4 space-y-2">
		<h3 class="h3">Datoteke <iconify-icon icon="mdi:folder-outline"></iconify-icon></h3>
		<div class="table-container">
			<table class="table table-compact table-hover">
				<thead>
					<tr>
						<th>Ime</th>
						<th class="text-right">Velikost</th>
						<th class="text-right hidden sm:table-cell">Spremenjena</th>
					</tr>
				</thead>
				<tbody>
					{#each data.files as f}
						<tr>
							<td><a class="anchor" href="/maps/{e.id}/{f.name}" target="_blank">{f.name}</a></td>
							<td class="text-right">{fmt_bytes(f.bytes)}</td>
							<td class="text-right hidden sm:table-cell">{fmt_date(f.modified)}</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
	</section>
{/if}

{#if details.length}
	<Accordion regionControl="variant-soft" regionPanel="variant-soft">
		{#each details as [title, icon, text]}
			<AccordionItem>
				<svelte:fragment slot="summary">
					<h3 class="h3">{title} <iconify-icon {icon}></iconify-icon></h3>
				</svelte:fragment>
				<svelte:fragment slot="content">
					<pre class="pre text-xs whitespace-pre-wrap break-all">{text}</pre>
				</svelte:fragment>
			</AccordionItem>
		{/each}
	</Accordion>
{/if}
