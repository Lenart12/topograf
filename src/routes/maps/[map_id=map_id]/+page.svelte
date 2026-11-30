<script lang="ts">
	import type { PageData } from './$types';
	import { expand_sheets, grid_step_name } from '$lib/api/dto';
	import { get_cp_name } from '$lib';
	import SheetBadge from '$lib/SheetBadge.svelte';
	import { onMount } from 'svelte';
	import proj4 from '$lib/proj';
	import RequestProgressBar from '$lib/RequestProgressBar.svelte';

	export let data: PageData;
	let pdf_viewer: HTMLObjectElement;

	const c = data.map_config;
	const fmt_int = (v: number) => Math.round(v).toLocaleString('sl-SI');
	const fmt_cm = (m: number) =>
		(m * 100).toLocaleString('sl-SI', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
	const raster_names: Record<string, string> = {
		dtk50: 'DTK50',
		dtk25: 'DTK25',
		dtk10: 'DTK10',
		dtk5: 'DTK5',
		pas: 'Lidar senčenje (PAS)',
		pof: 'Ortofoto (POF)',
		otm: 'OpenTopoMap',
		osm: 'OpenStreetMap',
		'': 'Brez'
	};
	const corner_names: Record<string, string> = {
		nw: 'zgoraj levo',
		ne: 'zgoraj desno',
		sw: 'spodaj levo',
		se: 'spodaj desno'
	};
	const epsg_names: Record<string, string> = {
		'EPSG:3794': 'D96/TM (EPSG:3794)',
		'EPSG:3912': 'D48/GK (EPSG:3912)',
		'EPSG:8687': 'Slovenia 1996 / UTM zone 33N (EPSG:8687)',
		'EPSG:32633': 'WGS 84 / UTM zone 33N (EPSG:32633)',
		Brez: 'Brez'
	};
	const cps = c.control_points?.cps ?? [];
	// Points without their own name are named like in the editor and on the map (START, KT1 … FINISH)
	const points = cps.map((options, id) => ({ id, options }));
	const cp_count = cps.length;
	const kind_names: Record<string, string> = {
		circle: 'Krog',
		triangle: 'Trikotnik',
		directed_triangle: 'Usmerjen trikotnik',
		finish: 'Cilj',
		dot: 'Pika',
		point: 'Lomna točka',
		skip: 'Skrita'
	};
	// Straight line leg from the previous point, only where a line is drawn (same rule as the print)
	const legs = cps.map((cp, i) => {
		const prev = cps[(i - 1 + cp_count) % cp_count];
		if (cp_count < 2 || !prev.connect_next || prev.kind === 'skip' || cp.kind === 'skip')
			return undefined;
		const leg = Math.hypot(cp.e - prev.e, cp.n - prev.n);
		return leg < 1 ? undefined : leg; // Same spot, e.g. start repeated as finish
	});
	const cp_wgs84 = cps.map((cp) => {
		const [lon, lat] = proj4('EPSG:3794', 'EPSG:4326', [cp.e, cp.n]);
		return `${lat.toFixed(6)}, ${lon.toFixed(6)}`;
	});
	let copied_cp: number | undefined;
	const copy_wgs84 = async (i: number) => {
		await navigator.clipboard.writeText(cp_wgs84[i]);
		copied_cp = i;
		setTimeout(() => {
			if (copied_cp === i) copied_cp = undefined;
		}, 1500);
	};
	const course_length = legs.reduce((sum: number, leg) => sum + (leg ?? 0), 0);
	const sheets = expand_sheets(c);
	// Older maps may miss some fields, rows without a value are not shown
	const map_properties = [
		['Merilo', `1 : ${fmt_int(c.target_scale)}`],
		['Velikost', `${fmt_cm(c.map_size_w_m)} × ${fmt_cm(c.map_size_h_m)} cm`],
		['Listi', sheets.length > 1 ? `${sheets.length}` : ''],
		...sheets.map((s, i) => [
			sheets.length > 1 ? `Območje lista ${i + 1} (D96/TM)` : 'Območje (D96/TM)',
			`e ${fmt_int(s.map_w)} – ${fmt_int(s.map_e)} m, n ${fmt_int(s.map_s)} – ${fmt_int(s.map_n)} m`
		]),
		[
			'Rasterski sloj',
			(c.raster_type !== undefined ? raster_names[c.raster_type] : '') +
				(c.pas_mix && c.raster_type !== 'pas' ? ` + lidar senčenje (PAS) ${c.pas_mix} %` : '')
		],
		['Koordinatni sistem', c.raster_type === 'dtk25' ? epsg_names['EPSG:3912'] : (epsg_names[c.epsg] ?? c.epsg)],
		[
			'Razmik mreže',
			c.raster_type === 'dtk25' ? '1 km' : c.epsg !== 'Brez' ? grid_step_name(c.grid_step ?? 1000) : ''
		],
		['WGS84 na robu', c.edge_wgs84 ? 'Da' : 'Ne'],
		[
			'Položaj označb',
			c.layout === 'full_page' ? `Na karti, ${corner_names[c.box_corner ?? 'se']}` : 'Pod karto'
		],
		['Magnetni sever', c.mag_north ? 'Da' : ''],
		['Kontrolne točke', cp_count ? `${cp_count}` : ''],
		['Dodatno', c.dodatno]
	].filter(([, value]) => value);

	const pdf_aspect_ratio = data.map_config.map_size_w_m / data.map_config.map_size_h_m;
	const resize_pdf = () => {
		if (!pdf_viewer) return;
		const pdf_width = pdf_viewer.clientWidth;
		const toolbar_height = 32;
		const pdf_height = pdf_width / pdf_aspect_ratio + toolbar_height;
		pdf_viewer.height = `${pdf_height}px`;
	};

	const naslovi_parts = [] as String[];
	if (data.map_config.naslov1) naslovi_parts.push(data.map_config.naslov1);
	if (data.map_config.naslov2) naslovi_parts.push(data.map_config.naslov2);
	const naslov = naslovi_parts.join(' - ') || 'Karta';
	const target_filename = naslov.substring(0, 60).replace(/[^a-zA-Z0-9À-ž\- ]/g, '_');

	onMount(() => {
		if (!pdf_viewer) return; // Expired map, no PDF to show
		pdf_viewer.onload = resize_pdf;
		window.onresize = resize_pdf;
	});

	// Expired maps are recreated from their stored settings into the same id, then the page reloads.
	// A map made without the control point report can get it the same way.
	let regenerate_promise: Promise<void> | undefined;
	let report_promise: Promise<void> | undefined;
	let regenerate_progress_id: string;
	async function regenerate_request(query = '') {
		regenerate_progress_id = c.id;
		const response = await fetch(`/api/create_map/${c.id}/regenerate${query}`, { method: 'POST' });
		if (!response.ok) throw new Error(await response.text());
		location.reload();
	}
	const regenerate = () => (regenerate_promise = regenerate_request());
	const create_report = () => (report_promise = regenerate_request('?cp_report=true'));
</script>

<svelte:head>
	<!-- Primary Meta Tags -->
	<title>Topograf - {naslov}</title>
	<meta name="title" content="Topograf - {naslov}" />
	<meta name="description" content="Topografska karta ustvarjena s Topografom" />

	<!-- Open Graph / Facebook -->
	<meta property="og:type" content="website" />
	<meta property="og:url" content="{data.request_origin}/maps/{data.map_config.id}" />
	<meta property="og:title" content="Topograf - {naslov}" />
	<meta property="og:description" content="Topografska karta ustvarjena s Topografom" />
	<meta
		property="og:image"
		content="{data.request_origin}/maps/{data.map_config.id}/thumbnail.webp"
	/>

	<!-- Twitter -->
	<meta property="twitter:card" content="summary_large_image" />
	<meta property="twitter:url" content="{data.request_origin}/maps/{data.map_config.id}" />
	<meta property="twitter:title" content="Topograf - {naslov}" />
	<meta property="twitter:description" content="Topografska karta ustvarjena s Topografom" />
	<meta
		property="twitter:image"
		content="{data.request_origin}/maps/{data.map_config.id}/thumbnail.webp"
	/>
</svelte:head>

<main>
	<div class="container mx-auto p-0 md:p-8">
		<div class="card inline-block w-full px-0 pb-4 md:p-8">
			<div class="card-header">
				<h1 class="h1">{naslov}</h1>
			</div>

			<div class="px-4 mt-4 space-y-4">
				{#if data.expired}
					<section class="card variant-soft-warning p-4 space-y-2">
						<h3 class="h3">
							Karta ni več shranjena <iconify-icon icon="mdi:clock-alert-outline"></iconify-icon>
						</h3>
						<p>
							Karte, starejše od 6 mesecev, ne hranimo. Ostale so nastavitve in predogled, zato jo
							lahko ustvariš znova. Uporabljeni bodo trenutni rasterski podatki, zato se lahko
							nekoliko razlikuje od izvirne.
						</p>
						{#if data.lost.length}
							<p>Ne bo vključeno, ker ni več shranjeno: {data.lost.join(', ')}.</p>
						{/if}
						{#if regenerate_promise}
							{#await regenerate_promise}
								<RequestProgressBar
									request_type="create_map"
									bind:progress_id={regenerate_progress_id}
								/>
							{:catch error}
								<p class="variant-filled-error p-2">{error.message}</p>
								<button class="btn variant-filled-primary" on:click={regenerate}
									>Poskusi še enkrat <iconify-icon icon="mdi:refresh"></iconify-icon></button
								>
							{/await}
						{:else}
							<button class="btn variant-filled-primary" on:click={regenerate}
								>Ustvari znova <iconify-icon icon="mdi:refresh"></iconify-icon></button
							>
						{/if}
					</section>
				{/if}

				<div class="flex flex-wrap gap-2">
					{#if !data.expired}
						<a
							class="btn variant-filled-primary"
							href="{c.id}/map.pdf"
							download="{target_filename}.pdf"
							>Prenesi karto <iconify-icon icon="mdi:download"></iconify-icon></a
						>
					{/if}
					{#if !data.expired && data.map_cp_report_exists}
						<a
							class="btn variant-filled-primary"
							href="{c.id}/cp_report.pdf"
							download="{target_filename}_KT.pdf"
							>Prenesi poročilo KT <iconify-icon icon="mdi:download"></iconify-icon></a
						>
					{:else if !data.expired && cp_count > 0 && !report_promise}
						<button class="btn variant-soft-primary" on:click={create_report}
							>Ustvari poročilo KT <iconify-icon icon="mdi:file-document-plus-outline"></iconify-icon
							></button
						>
					{/if}
					<a class="btn variant-soft" href="/?from={c.id}"
						>Uredi karto <iconify-icon icon="mdi:pencil"></iconify-icon></a
					>
					<a class="btn variant-soft" href="/"
						>Ustvari novo karto <iconify-icon icon="mdi:map-plus"></iconify-icon></a
					>
				</div>

				{#if report_promise}
					{#await report_promise}
						<RequestProgressBar request_type="create_map" bind:progress_id={regenerate_progress_id} />
					{:catch error}
						<p class="variant-filled-error p-2">{error.message}</p>
						<button class="btn variant-filled-primary" on:click={create_report}
							>Poskusi še enkrat <iconify-icon icon="mdi:refresh"></iconify-icon></button
						>
					{/await}
				{/if}

				<section class="card variant-soft p-4 space-y-2">
					<h3 class="h3">Podatki <iconify-icon icon="mdi:information-outline"></iconify-icon></h3>
					<dl class="grid grid-cols-1 sm:grid-cols-[auto_1fr] gap-x-4 sm:gap-y-1">
						{#each map_properties as [label, value]}
							<dt class="font-bold">{label}</dt>
							<dd class="mb-2 sm:mb-0">{value}</dd>
						{/each}
					</dl>
				</section>

				{#if !data.expired || data.thumbnail_exists}
					<section class="card variant-soft p-4 space-y-2">
						<h3 class="h3">
							Predogled <iconify-icon icon={data.expired ? 'mdi:image-outline' : 'mdi:file-pdf-box'}
							></iconify-icon>
						</h3>
						{#if !data.expired}
							<object
								bind:this={pdf_viewer}
								width="100%"
								height="600"
								type="application/pdf"
								title="{target_filename}.pdf"
								data="{c.id}/map.pdf"
							>
								<a class="anchor" href="{c.id}/map.pdf">Prenesi PDF</a>
							</object>
						{:else}
							<div class="relative">
								<img class="w-full" src="{c.id}/thumbnail.webp" alt="Predogled karte {naslov}" />
								<SheetBadge count={sheets.length} />
							</div>
						{/if}
					</section>
				{/if}

				{#if cp_count}
					<section class="card variant-soft p-4 space-y-2">
						<h3 class="h3">Kontrolne točke <iconify-icon icon="mdi:map-marker"></iconify-icon></h3>
						<div class="table-container">
							<table class="table table-compact table-hover">
								<thead>
									<tr>
										<th>Ime</th>
										<th>Vrsta</th>
										<th class="text-right">e (m)</th>
										<th class="text-right">n (m)</th>
										<th class="text-right">WGS84</th>
										<th class="text-right">Razdalja (m)</th>
									</tr>
								</thead>
								<tbody>
									{#each cps as cp, i}
										<tr>
											<td>{get_cp_name(points[i], points)}</td>
											<td>{kind_names[cp.kind] ?? cp.kind}</td>
											<td class="text-right">{fmt_int(cp.e)}</td>
											<td class="text-right">{fmt_int(cp.n)}</td>
											<td class="text-right">
												<button
													class="btn btn-sm variant-soft"
													title="Kopiraj WGS84 koordinate"
													on:click={() => copy_wgs84(i)}
													>{cp_wgs84[i]}
													<iconify-icon icon={copied_cp === i ? 'mdi:check' : 'mdi:content-copy'}
													></iconify-icon></button
												>
											</td>
											<td class="text-right">{legs[i] === undefined ? '' : fmt_int(legs[i])}</td>
										</tr>
									{/each}
								</tbody>
								{#if course_length}
									<tfoot>
										<tr>
											<th colspan="5">Dolžina proge (zračna črta)</th>
											<td class="text-right font-bold">{fmt_int(course_length)}</td>
										</tr>
									</tfoot>
								{/if}
							</table>
						</div>
					</section>
				{/if}
			</div>
		</div>
	</div>
</main>
