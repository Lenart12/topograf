<script lang="ts">
	import { browser } from '$app/environment';
	import { debounce } from 'ts-debounce';
	import CoordSelector from '$lib/CoordSelector.svelte';
	import { Accordion, AccordionItem } from '@skeletonlabs/skeleton';
	import Instructions from '$lib/Instructions.svelte';
	import ControlPoints from '$lib/ControlPoints.svelte';
	import { control_points } from '$lib/control_points';
	import type { PageData } from './$types';
	import { map_settings, base_request } from '$lib/map_settings';
	import AdvancedSettings from '$lib/AdvancedSettings.svelte';
	import Reambulation from '$lib/Reambulation.svelte';
	import MapLayout from '$lib/MapLayout.svelte';
	import CreateMap from '$lib/CreateMap.svelte';

	export let data: PageData;

	let naslov1: string = 'Karta za orientacijo';
	let naslov2: string = '';
	let dodatno: string = 'Izdelal RJŠ za potrebe orientacije. Karta ni bila reambulirana.';
	let slikal: FileList;
	let slikad: FileList;
	let reambulation_layers: FileList;
	$: outside_border = $map_settings.inside_border === false;
	const outside_border_text =
		'Območje karte sega čez mejo DTK50 (rdeča črta). Premakni ga znotraj meje, da lahko ustvariš karto.';

	let title_edited = false;
	let suggested_title = '';

	const set_title = debounce(async (lat: number, lon: number) => {
		if (!browser || isNaN(lat) || isNaN(lon)) return;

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
		naslov1 = suggested_title;
		naslov2 = 'Karta za orientacijo';
	}, 500);
	$: set_title($map_settings.map_center_n, $map_settings.map_center_e);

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
				<div class="mt-2">
					<CoordSelector
						bind:map_center_e={$map_settings.map_center_e}
						bind:map_center_n={$map_settings.map_center_n}
						map_size_w_m={$base_request.map_size_w_m}
						map_size_h_m={$base_request.map_size_h_m}
						target_scale={$map_settings.target_scale}
						edge_wgs84={$map_settings.edge_wgs84}
						epsg={$map_settings.raster_type === 'dtk25' ? 'EPSG:3912' : $map_settings.epsg}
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
									{#if title_edited && suggested_title && !naslov1.includes(suggested_title)}
										<span>
											- Predlagan naslov: {suggested_title}
											<button
												class="btn p-0 variant-filled-surface"
												on:click={() => {
													naslov1 = suggested_title;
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
									bind:value={naslov1}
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
									bind:value={naslov2}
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
								<input class="input" id="dodatno" type="text" maxlength="70" bind:value={dodatno} />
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
									bind:files={slikal}
								/>
							</div>

							<div>
								<label for="slikad">Slika desno od naslova</label>
								<input
									class="input"
									id="slikad"
									type="file"
									accept="image/png, image/jpeg"
									bind:files={slikad}
								/>
							</div>
						</svelte:fragment>
					</AccordionItem>
					<AdvancedSettings />
					<Reambulation bind:reambulation_layers />
					<ControlPoints {naslov1} bind:preview_correct bind:clear_preview={clear_map_preview} />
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

				<CreateMap {naslov1} {naslov2} {dodatno} {slikal} {slikad} {reambulation_layers} />
			</div>
		</div>
	</div>
</main>
