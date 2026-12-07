<script lang="ts">
	import { browser } from '$app/environment';
	import { onMount, tick } from 'svelte';
	import proj4 from '$lib/proj';
	import { debounce } from 'ts-debounce';
	import CoordSelector from '$lib/CoordSelector.svelte';
	import { Accordion, AccordionItem } from '@skeletonlabs/skeleton';
	import Instructions from '$lib/Instructions.svelte';
	import ControlPoints from '$lib/ControlPoints.svelte';
	import { get } from 'svelte/store';
	import { control_points, cp_settings, cp_settings_from, import_cps } from '$lib/control_points';
	import { expand_sheets } from '$lib/api/dto';
	import type { PageData } from './$types';
	import {
		map_settings,
		inside_border,
		paper_size,
		sheet_inside,
		sheet_requests,
		PAPER
	} from '$lib/map_settings';
	import { markings_char_limits } from '$lib/layout';
	import AdvancedSettings from '$lib/AdvancedSettings.svelte';
	import Reambulation from '$lib/Reambulation.svelte';
	import MapLayout from '$lib/MapLayout.svelte';
	import CreateMap from '$lib/CreateMap.svelte';
	import FileInput from '$lib/FileInput.svelte';
	import SheetField from '$lib/SheetField.svelte';
	import { markings, request_key } from '$lib/markings';
	import { active_sheet, load_sheets } from '$lib/sheets';

	export let data: PageData;

	$: outside_border = !$inside_border;
	const outside_border_text =
		'Območje karte sega čez mejo DTK50 (rdeča črta). Premakni ga znotraj meje, da lahko ustvariš karto.';

	$: [paper_w, paper_h] = paper_size($map_settings);
	$: markings_limits = markings_char_limits(
		$map_settings,
		paper_w,
		paper_h,
		Number(Boolean($markings.slikal?.length)) + Number(Boolean($markings.slikad?.length))
	);
	const fit_title = (t: string, max: number) =>
		max <= 0 ? '' : t.length > max ? (max > 3 ? t.slice(0, max - 3) + '...' : t.slice(0, max)) : t;
	$: fitted_suggested_title = fit_title(suggested_title, markings_limits.max_title);

	let title_edited = false;
	let suggested_title = '';

	// The reactive call below fires on any map_settings change, not just the centre
	let last_center = '';
	const set_title = debounce(async (lat: number, lon: number) => {
		if (!browser || isNaN(lat) || isNaN(lon) || `${lat},${lon}` === last_center) return;
		last_center = `${lat},${lon}`;

		const response = await fetch(
			`https://nominatim.openstreetmap.org/reverse?lat=${lat}&lon=${lon}&format=json&addressdetails=0&zoom=12`
		);
		const data = await response.json();
		if (!data.name) return; // Nothing named here, e.g. at sea

		suggested_title = data.name;

		if (title_edited || $active_sheet !== 0) return; // Sheet 1's title, also when another sheet was opened meanwhile
		$markings = {
			...$markings,
			naslov1: fit_title(suggested_title, markings_limits.max_title),
			naslov2: fit_title('Karta za orientacijo', markings_limits.max_title)
		};
	}, 500);
	// From sheet 1's centre
	$: if ($active_sheet === 0) set_title($map_settings.map_center_n, $map_settings.map_center_e);

	// The source map info goes once the settings no longer match it. The snapshot waits for the files
	let source_key = '';
	let prefill_loaded = false;
	const snapshot = (key: string, loaded: boolean) => {
		if (loaded && !source_key) source_key = key;
	};
	$: snapshot($request_key, prefill_loaded);
	$: source_stale = source_key !== '' && $request_key !== source_key;

	// Leaving the page loses the points (an edited map's own settings can be opened again)
	$: unsaved = $control_points.length > 0 && (source_key === '' || source_stale);

	// A stored sheet's values as map settings
	type Conf = NonNullable<PageData['prefill']>;
	function settings_of(c: Conf) {
		const [w, h] = [c.map_size_w_m, c.map_size_h_m];
		const paper = (Object.keys(PAPER) as (keyof typeof PAPER)[]).find(
			(k) => PAPER[k][0] === Math.max(w, h) && PAPER[k][1] === Math.min(w, h)
		);
		const [lon, lat] = proj4('EPSG:3794', 'EPSG:4326', [
			(c.map_w + c.map_e) / 2,
			(c.map_s + c.map_n) / 2
		]);
		return {
			...get(map_settings.all)[0],
			velikost: paper ?? ('custom' as const),
			postavitev: w >= h ? ('l' as const) : ('p' as const),
			custom_w_cm: Math.round(w * 1000) / 10,
			custom_h_cm: Math.round(h * 1000) / 10,
			target_scale: c.target_scale,
			map_center_n: lat,
			map_center_e: lon,
			raster_type: c.raster_type,
			zoom_adjust: c.zoom_adjust,
			pas_mix_on: c.pas_mix > 0,
			pas_mix: c.pas_mix || 100,
			epsg: c.epsg,
			grid_step: c.grid_step,
			edge_wgs84: c.edge_wgs84,
			layout: c.layout,
			box_corner: c.box_corner,
			mag_north: c.mag_north,
			sheet_label: c.sheet_label
		};
	}

	// Editing a map (?from=<id>) starts from all of its settings, sheets and uploads
	onMount(async () => {
		const p = data.prefill;
		if (!p) return;
		const extra = p.extra_sheets ?? [];
		const confs = expand_sheets(p);
		title_edited = true; // Moving the centre must not replace the titles with a suggestion
		moved = true; // The edited map's own area, nothing to confirm
		import_cps(p.control_points); // Gives the points their ids
		const ids = get(control_points).map((cp) => cp.id);

		const transfers: Record<string, DataTransfer> = {};
		for (const { key, url, name } of p.inputs) {
			const blob = await (await fetch(url)).blob();
			(transfers[key] ??= new DataTransfer()).items.add(new File([blob], name));
		}
		const files = Object.fromEntries(Object.entries(transfers).map(([k, dt]) => [k, dt.files]));
		// A sheet's own files when it has them, else the same list as sheet 1, so they are not its own
		const file = (i: number, key: string) =>
			i > 0 && key in extra[i - 1] ? files[`extra_sheets.${i - 1}.${key}`] : files[key];
		load_sheets(
			{
				map_settings: confs.map(settings_of),
				markings: confs.map((c, i) => ({
					naslov1: c.naslov1,
					naslov2: c.naslov2,
					dodatno: c.dodatno,
					slikal: file(i, 'slikal'),
					slikad: file(i, 'slikad')
				})),
				reambulation_layers: confs.map((_, i) => file(i, 'reambulation_layers')),
				cp_settings: confs.map((c) => cp_settings_from(c.control_points, get(cp_settings.all)[0])),
				control_points: confs.map((c) =>
					c.control_points.cps.map((options, j) => ({ id: ids[j], options }))
				)
			},
			confs.map((c) => c.cp_range)
		);
		await tick();
		prefill_loaded = true;
	});

	// Moving the area asks once while there are points, again after a new preview
	let ask_before_moving: boolean;
	let preview_correct: boolean = false;
	let moved = false;
	$: if (preview_correct) moved = false;
	$: ask_before_moving = $control_points.length > 0 && !moved;
	let clear_map_preview: () => void;
	const on_confirmed_move = () => {
		moved = true;
		if (clear_map_preview) clear_map_preview();
	};
</script>

<svelte:head>
	<!-- Primary Meta Tags -->
	<title>Topograf - Ustvari svojo karto</title>
	<meta name="title" content="Topograf - Ustvari svojo karto" />
	<meta
		name="description"
		content="S Topografom lahko ustvariš svojo topografsko karto za orientacijska tekmovanja"
	/>

	<!-- Open Graph / Facebook -->
	<meta property="og:type" content="website" />
	<meta property="og:url" content={data.request_origin} />
	<meta property="og:title" content="Topograf - Ustvari svojo karto" />
	<meta
		property="og:description"
		content="S Topografom lahko ustvariš svojo topografsko karto za orientacijska tekmovanja"
	/>
	<meta property="og:image" content="{data.request_origin}/topograf-logo.webp" />

	<!-- Twitter -->
	<meta property="twitter:card" content="summary_large_image" />
	<meta property="twitter:url" content={data.request_origin} />
	<meta property="twitter:title" content="Topograf - Ustvari svojo karto" />
	<meta
		property="twitter:description"
		content="S Topografom lahko ustvariš svojo topografsko karto za orientacijska tekmovanja"
	/>
	<meta property="twitter:image" content="{data.request_origin}/topograf-logo.webp" />
</svelte:head>

<svelte:window on:beforeunload={(e) => unsaved && e.preventDefault()} />

<main>
	<div class="container mx-auto p-0 md:p-8">
		<div class="card inline-block w-full px-0 pb-4 md:p-8">
			<div class="card-header">
				<h1 class="h1">Ustvari svojo karto!</h1>
			</div>

			<div class="px-4 mt-4">
				<Instructions />
				{#if data.prefill && !source_stale}
					<div class="variant-soft-primary p-4 mt-2 rounded-container-token">
						<p>
							Nastavitve so prevzete s <a class="anchor" href="/maps/{data.prefill.id}" target="_blank">karte</a>.
							Ob spremembah se ustvari nova karta, obstoječa ostane.
						</p>
					</div>
				{/if}
				{#if data.prefill?.lost.length}
					<div class="variant-soft-warning p-4 mt-2 rounded-container-token">
						<p>
							<iconify-icon icon="material-symbols:warning-outline"></iconify-icon>
							Ni več shranjeno, naloži znova: {data.prefill.lost.join(', ')}.
						</p>
					</div>
				{/if}
				<div class="mt-2">
					<CoordSelector
						bind:map_center_e={$map_settings.map_center_e}
						bind:map_center_n={$map_settings.map_center_n}
						sheets={$sheet_requests.map((r, i) => ({
							bounds: [r.map_w, r.map_s, r.map_e, r.map_n],
							inside: $sheet_inside[i]
						}))}
						active={$active_sheet}
						bind:ask_before_moving
						on:confirmed_move={on_confirmed_move}
					/>
					{#if outside_border}
						<div class="variant-soft-warning p-4 mt-2 rounded-container-token text-center">
							<p>
								<iconify-icon icon="material-symbols:warning-outline"></iconify-icon>
								{outside_border_text}
							</p>
						</div>
					{/if}
				</div>
			</div>

			<div class="p-4">
				<Accordion regionControl="variant-soft" regionPanel="variant-soft">
					<MapLayout />
					<AccordionItem open>
						<svelte:fragment slot="summary">
							<h3 class="h3">
								Označbe <iconify-icon icon="material-symbols:text-ad-sharp"></iconify-icon>
							</h3>
						</svelte:fragment>
						<svelte:fragment slot="content">
							<h4 class="h4">Naslovi</h4>
							<SheetField name="markings" keys={['naslov1']}>
								<label slot="label" for="naslov1">
									<span> Naslov, 1. vrstica </span>
									{#if title_edited && fitted_suggested_title && !$markings.naslov1.includes(fitted_suggested_title)}
										<span>
											- Predlagan naslov: {fitted_suggested_title}
											<button
												class="btn p-0 variant-filled-surface"
												aria-label="Uporabi predlagan naslov"
												title="Uporabi predlagan naslov"
												on:click={() => {
													$markings.naslov1 = fitted_suggested_title;
													title_edited = false;
												}}
											>
												<iconify-icon icon="material-symbols:variable-insert-outline"
												></iconify-icon>
											</button>
										</span>
									{/if}
								</label>
								<input
									class="input"
									id="naslov1"
									type="text"
									bind:value={$markings.naslov1}
									on:input={() => {
										title_edited = true;
									}}
								/>
								{#if $markings.naslov1.length > markings_limits.max_title}
									{@const too_long = $markings.naslov1.length > 2 * markings_limits.max_title}
									<p
										class="{too_long
											? 'variant-soft-error'
											: 'variant-soft-warning'} p-2 mt-2 rounded-container-token"
									>
										<iconify-icon class="align-middle" icon="material-symbols:warning-outline"
										></iconify-icon>
										{markings_limits.max_title === 0
											? 'Pri teh nastavitvah pod karto ni prostora za naslov.'
											: too_long
												? `Predolg (največ ${2 * markings_limits.max_title} znakov).`
												: `Daljši od običajnih ${markings_limits.max_title} znakov, zato bo pisava manjša.`}
									</p>
								{/if}
							</SheetField>

							<SheetField name="markings" keys={['naslov2']}>
								<label slot="label" for="naslov2">Naslov, 2. vrstica</label>
								<input
									class="input"
									id="naslov2"
									type="text"
									bind:value={$markings.naslov2}
									on:input={() => {
										title_edited = true;
									}}
								/>
								{#if $markings.naslov2.length > markings_limits.max_title}
									{@const too_long = $markings.naslov2.length > 2 * markings_limits.max_title}
									<p
										class="{too_long
											? 'variant-soft-error'
											: 'variant-soft-warning'} p-2 mt-2 rounded-container-token"
									>
										<iconify-icon class="align-middle" icon="material-symbols:warning-outline"
										></iconify-icon>
										{markings_limits.max_title === 0
											? 'Pri teh nastavitvah pod karto ni prostora za naslov.'
											: too_long
												? `Predolg (največ ${2 * markings_limits.max_title} znakov).`
												: `Daljši od običajnih ${markings_limits.max_title} znakov, zato bo pisava manjša.`}
									</p>
								{/if}
							</SheetField>
							<br />
							<h4 class="h4">Dodatno</h4>
							<SheetField name="markings" keys={['dodatno']}>
								<label slot="label" for="dodatno"
									>Dodatna vrstica (spodaj desno, pod viri)</label
								>
								<input
									class="input"
									id="dodatno"
									type="text"
									bind:value={$markings.dodatno}
								/>
								{#if $markings.dodatno.length > markings_limits.max_dodatno}
									{@const too_long = $markings.dodatno.length > 2 * markings_limits.max_dodatno}
									<p
										class="{too_long
											? 'variant-soft-error'
											: 'variant-soft-warning'} p-2 mt-2 rounded-container-token"
									>
										<iconify-icon class="align-middle" icon="material-symbols:warning-outline"
										></iconify-icon>
										{too_long
											? `Predolga (največ ${2 * markings_limits.max_dodatno} znakov).`
											: `Daljša od običajnih ${markings_limits.max_dodatno} znakov, zato bo pisava manjša.`}
									</p>
								{/if}
							</SheetField>
							<br />
							<h4 class="h4">Slike</h4>
							<SheetField name="markings" keys={['slikal']}>
								<label slot="label" for="slikal">Slika levo od naslova</label>
								<FileInput
									id="slikal"
									accept="image/png, image/jpeg"
									bind:files={$markings.slikal}
								/>
							</SheetField>

							<SheetField name="markings" keys={['slikad']}>
								<label slot="label" for="slikad">Slika desno od naslova</label>
								<FileInput
									id="slikad"
									accept="image/png, image/jpeg"
									bind:files={$markings.slikad}
								/>
							</SheetField>
						</svelte:fragment>
					</AccordionItem>
					<AdvancedSettings />
					<Reambulation />
					<ControlPoints bind:preview_correct bind:clear_preview={clear_map_preview} />
				</Accordion>
			</div>

			<div class="px-4 pt-8 space-y-4">
				{#if outside_border}
					<div class="variant-soft-warning p-4 rounded-container-token text-center">
						<p>
							<iconify-icon icon="material-symbols:warning-outline"></iconify-icon>
							{outside_border_text}
						</p>
					</div>
				{/if}

				<CreateMap />
			</div>
		</div>
	</div>
</main>
