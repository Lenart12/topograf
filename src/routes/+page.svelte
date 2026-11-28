<script lang="ts">
	import { browser } from '$app/environment';
	import { onMount, tick } from 'svelte';
	import proj4 from '$lib/proj';
	import { show_files } from '$lib';
	import { debounce } from 'ts-debounce';
	import CoordSelector from '$lib/CoordSelector.svelte';
	import { Accordion, AccordionItem } from '@skeletonlabs/skeleton';
	import Instructions from '$lib/Instructions.svelte';
	import ControlPoints from '$lib/ControlPoints.svelte';
	import { control_points, import_cps } from '$lib/control_points';
	import type { PageData } from './$types';
	import {
		map_settings,
		base_request,
		grid_margin_m,
		PAPER,
		reambulation_layers
	} from '$lib/map_settings';
	import AdvancedSettings from '$lib/AdvancedSettings.svelte';
	import Reambulation from '$lib/Reambulation.svelte';
	import MapLayout from '$lib/MapLayout.svelte';
	import CreateMap from '$lib/CreateMap.svelte';
	import { markings, request_key } from '$lib/markings';

	export let data: PageData;

	$: outside_border = $map_settings.inside_border === false;
	const outside_border_text =
		'Območje karte sega čez mejo DTK50 (rdeča črta). Premakni ga znotraj meje, da lahko ustvariš karto.';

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

		if (suggested_title.length > 30) {
			suggested_title = suggested_title.slice(0, 27) + '...';
		}

		if (title_edited) return;
		$markings = { ...$markings, naslov1: suggested_title, naslov2: 'Karta za orientacijo' };
	}, 500);
	$: set_title($map_settings.map_center_n, $map_settings.map_center_e);

	// The source map info goes once the settings no longer match it. The snapshot waits for the files and for
	// CoordSelector to draw the area, which can come later
	let source_key = '';
	let prefill_loaded = false;
	const snapshot = (key: string, loaded: boolean) => {
		if (loaded && !source_key && !isNaN($map_settings.map_w)) source_key = key;
	};
	$: snapshot($request_key, prefill_loaded);
	$: source_stale = source_key !== '' && $request_key !== source_key;

	// Editing a map (?from=<id>) starts from all of its settings and uploads
	onMount(async () => {
		const p = data.prefill;
		if (!p) return;
		const [w, h] = [p.map_size_w_m, p.map_size_h_m];
		const paper = (Object.keys(PAPER) as (keyof typeof PAPER)[]).find(
			(k) => PAPER[k][0] === Math.max(w, h) && PAPER[k][1] === Math.min(w, h)
		);
		const [lon, lat] = proj4('EPSG:3794', 'EPSG:4326', [
			(p.map_w + p.map_e) / 2,
			(p.map_s + p.map_n) / 2
		]);
		$map_settings = {
			...$map_settings,
			velikost: paper ?? 'custom',
			postavitev: w >= h ? 'l' : 'p',
			custom_w_cm: Math.round(w * 1000) / 10,
			custom_h_cm: Math.round(h * 1000) / 10,
			target_scale: p.target_scale,
			map_center_n: lat,
			map_center_e: lon,
			raster_type: p.raster_type,
			zoom_adjust: p.zoom_adjust,
			pas_mix_on: p.pas_mix > 0,
			pas_mix: p.pas_mix || 100,
			epsg: p.epsg,
			edge_wgs84: p.edge_wgs84,
			layout: p.layout,
			box_corner: p.box_corner,
			mag_north: p.mag_north
		};
		title_edited = true; // Moving the centre must not replace the titles with a suggestion
		$markings = { ...$markings, naslov1: p.naslov1, naslov2: p.naslov2, dodatno: p.dodatno };
		import_cps(p.control_points);

		const files: Record<string, DataTransfer> = {};
		for (const { key, url, name } of p.inputs) {
			const blob = await (await fetch(url)).blob();
			(files[key] ??= new DataTransfer()).items.add(new File([blob], name));
		}
		$markings = {
			...$markings,
			slikal: files.slikal?.files,
			slikad: files.slikad?.files
		};
		$reambulation_layers = files.reambulation_layers?.files;
		await tick();
		prefill_loaded = true;
	});

	let ask_before_moving: boolean;
	let preview_correct: boolean = false;
	$: ask_before_moving = preview_correct && $control_points.length > 0;
	let clear_map_preview: () => void;
	const on_confirmed_move = () => {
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
							Nastavitve so prevzete s <a class="anchor" href="/maps/{data.prefill.id}">karte</a>.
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
						map_size_w_m={$base_request.map_size_w_m}
						map_size_h_m={$base_request.map_size_h_m}
						target_scale={$map_settings.target_scale}
						margin_m={$grid_margin_m}
						bind:map_e={$map_settings.map_e}
						bind:map_n={$map_settings.map_n}
						bind:map_s={$map_settings.map_s}
						bind:map_w={$map_settings.map_w}
						bind:inside_border={$map_settings.inside_border}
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
							<div>
								<label for="naslov1">
									<span> Naslov prva vrstica </span>
									{#if title_edited && suggested_title && !$markings.naslov1.includes(suggested_title)}
										<span>
											- Predlagan naslov: {suggested_title}
											<button
												class="btn p-0 variant-filled-surface"
												on:click={() => {
													$markings.naslov1 = suggested_title;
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
									maxlength="30"
									type="text"
									bind:value={$markings.naslov1}
									on:input={() => {
										title_edited = true;
									}}
								/>
							</div>

							<div>
								<label for="naslov2">Naslov druga vrstica</label>
								<input
									class="input"
									id="naslov2"
									maxlength="30"
									type="text"
									bind:value={$markings.naslov2}
									on:input={() => {
										title_edited = true;
									}}
								/>
							</div>
							<br />
							<h4 class="h4">Dodatno</h4>
							<div>
								<label for="dodatno"
									>Dodatna vrstica (Tretja vrstica v desnem stolpcu na ustvarjeni karti)</label
								>
								<input
									class="input"
									id="dodatno"
									type="text"
									maxlength="70"
									bind:value={$markings.dodatno}
								/>
							</div>
							<br />
							<h4 class="h4">Slike</h4>
							<div>
								<label for="slikal">Slika levo od naslova</label>
								<input
									class="input"
									id="slikal"
									type="file"
									accept="image/png, image/jpeg"
									bind:files={$markings.slikal}
									use:show_files={$markings.slikal}
								/>
							</div>

							<div>
								<label for="slikad">Slika desno od naslova</label>
								<input
									class="input"
									id="slikad"
									type="file"
									accept="image/png, image/jpeg"
									bind:files={$markings.slikad}
									use:show_files={$markings.slikad}
								/>
							</div>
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
