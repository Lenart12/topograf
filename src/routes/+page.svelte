<script lang="ts">
	import { browser } from '$app/environment';
	import { debounce } from 'ts-debounce';
	import CoordSelector from '$lib/CoordSelector.svelte';
	import { Accordion, AccordionItem } from '@skeletonlabs/skeleton';
	import Instructions from '$lib/Instructions.svelte';
	import ControlPoints from '$lib/ControlPoints.svelte';
	import { control_points, control_points_json } from '$lib/control_points';
	import type { PageData } from './$types';
	import { FormatMapCreateRequest } from '$lib/api/dto';
	import { map_settings, base_request } from '$lib/map_settings';
	import AdvancedSettings from '$lib/AdvancedSettings.svelte';
	import RequestProgressBar from '$lib/RequestProgressBar.svelte';
	import Reambulation from '$lib/Reambulation.svelte';

	export let data: PageData;

	let naslov1: string = 'Karta za orientacijo';
	let naslov2: string = '';
	let dodatno: string = 'Izdelal RJŠ za potrebe orientacije. Karta ni bila reambulirana.';
	let slikal: FileList;
	let slikad: FileList;
	let reambulation_layers: FileList;
	let create_map_progress_id: string;

	let download_link: HTMLElement;

	let get_map_promise: Promise<string>;
	function get_map() {
		get_map_promise = (async () => {
			// Inside the promise, so a bad value shows as an error instead of failing silently
			const fd = FormatMapCreateRequest({
				...$base_request,
				target_scale: $map_settings.target_scale,
				edge_wgs84: $map_settings.edge_wgs84,
				naslov1,
				naslov2,
				dodatno,
				slikal: slikal ? slikal[0] : undefined,
				slikad: slikad ? slikad[0] : undefined,
				reambulation_layers,
				control_points: control_points_json()
			});

			download_link.innerHTML = '';
			const preflight = fetch('/api/create_map?preflight=true', {
				method: 'POST',
				body: fd
			});

			const pf_response = await preflight;
			if (!pf_response.ok) {
				const text = await pf_response.text();
				throw new Error(text);
			}
			const pf_map_id = await pf_response.text();
			create_map_progress_id = pf_map_id;

			const request = fetch('/api/create_map', {
				method: 'POST',
				body: fd
			});

			const response = await request;
			if (!response.ok) {
				const text = await response.text();
				throw new Error(text);
			}

			const map_id = await response.text();
			if (pf_map_id !== map_id) {
				console.error('Map ID mismatch', pf_map_id, map_id);
			}
			window.open(`/maps/${map_id}`, '_blank');

			download_link.innerHTML = `<a class="btn variant-filled-primary" href="/maps/${map_id}" target="_blank">Odpri karto <iconify-icon icon="mdi:map-search"></iconify-icon></a>`;

			return 'Karta je bila uspešno ustvarjena.';
		})();
	}

	// Applied on change, not per keystroke, so half-typed values don't move the area
	let scale_error = '';
	function set_scale(e: Event) {
		const v = (e.target as HTMLInputElement).valueAsNumber;
		if (Number.isInteger(v) && v >= 1000 && v <= 100000) {
			scale_error = '';
			$map_settings.target_scale = v;
		} else scale_error = 'Merilo mora biti celo število med 1:1000 in 1:100000.';
	}
	function set_center(key: 'map_center_n' | 'map_center_e', e: Event) {
		const input = e.target as HTMLInputElement;
		if (Number.isFinite(input.valueAsNumber)) $map_settings[key] = input.valueAsNumber;
		else input.value = String($map_settings[key]);
	}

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
						<p class="variant-soft-error p-2 mt-2 rounded-container-token">
							<iconify-icon icon="material-symbols:error"></iconify-icon>
							{outside_border_text}
						</p>
					{/if}
				</div>
			</div>

			<div class="p-4">
				<Accordion regionControl="variant-soft" regionPanel="variant-soft">
					<AccordionItem open>
						<svelte:fragment slot="summary">
							<h3 class="h3">
								Postavitev <iconify-icon icon="material-symbols:resize"></iconify-icon>
							</h3>
						</svelte:fragment>
						<svelte:fragment slot="content">
							<div class="flex flex-row gap-8 flex-wrap">
								<div>
									<h4 class="h4">Velikost</h4>
									<div class="btn-group variant-soft">
										<input
											class="sr-only"
											type="radio"
											id="velikost_a5"
											bind:group={$map_settings.velikost}
											value="a5"
										/>
										<label
											for="velikost_a5"
											class="p-2"
											class:variant-filled-primary={$map_settings.velikost == 'a5'}>A5</label
										>
										<input
											class="sr-only"
											type="radio"
											id="velikost_a4"
											bind:group={$map_settings.velikost}
											value="a4"
										/>
										<label
											for="velikost_a4"
											class="p-2"
											class:variant-filled-primary={$map_settings.velikost == 'a4'}>A4</label
										>
										<input
											class="sr-only"
											type="radio"
											id="velikost_a3"
											bind:group={$map_settings.velikost}
											value="a3"
										/>
										<label
											for="velikost_a3"
											class="p-2"
											class:variant-filled-primary={$map_settings.velikost == 'a3'}>A3</label
										>
										<input
											class="sr-only"
											type="radio"
											id="velikost_custom"
											bind:group={$map_settings.velikost}
											value="custom"
										/>
										<label
											for="velikost_custom"
											class="p-2"
											class:variant-filled-primary={$map_settings.velikost == 'custom'}
											>Po meri</label
										>
									</div>
								</div>

								{#if $map_settings.velikost == 'custom'}
									<div>
										<h4 class="h4">Širina × višina (cm)</h4>
										<div class="flex items-center gap-2">
											<input
												class="input w-24"
												type="number"
												min="14"
												max="100"
												step="0.1"
												aria-label="Širina papirja v cm"
												bind:value={$map_settings.custom_w_cm}
											/>
											×
											<input
												class="input w-24"
												type="number"
												min="10"
												max="100"
												step="0.1"
												aria-label="Višina papirja v cm"
												bind:value={$map_settings.custom_h_cm}
											/>
										</div>
										{#if !($map_settings.custom_w_cm >= 14 && $map_settings.custom_w_cm <= 100 && $map_settings.custom_h_cm >= 10 && $map_settings.custom_h_cm <= 100)}
											<p class="text-error-500 text-sm">
												Širina mora biti 14–100 cm, višina 10–100 cm.
											</p>
										{/if}
									</div>
								{:else}
									<div>
										<h4 class="h4">Postavitev karte</h4>
										<div class="btn-group variant-soft">
											<input
												class="sr-only"
												type="radio"
												id="postavitev_l"
												bind:group={$map_settings.postavitev}
												value="l"
											/>
											<label
												for="postavitev_l"
												class="p-2"
												class:variant-filled-primary={$map_settings.postavitev == 'l'}
												><span class="sr-only">Ležeče</span><iconify-icon
													icon="material-symbols:crop-landscape-outline-sharp"
												></iconify-icon></label
											>
											<input
												class="sr-only"
												type="radio"
												id="postavitev_p"
												bind:group={$map_settings.postavitev}
												value="p"
											/>
											<label
												for="postavitev_p"
												class="p-2"
												class:variant-filled-primary={$map_settings.postavitev == 'p'}
												><span class="sr-only">Pokončno</span><iconify-icon
													icon="material-symbols:crop-portrait-outline-sharp"
												></iconify-icon></label
											>
										</div>
									</div>
								{/if}

								<div>
									<label for="merilo"><h4 class="h4">Merilo</h4></label>
									<div class="input-group input-group-divider grid-cols-[auto_1fr] w-48">
										<div class="input-group-shim">1 :</div>
										<input
											id="merilo"
											type="number"
											min="1000"
											max="100000"
											step="1"
											list="merila"
											value={$map_settings.target_scale}
											on:change={set_scale}
										/>
									</div>
									<datalist id="merila">
										{#each [5000, 10000, 15000, 20000, 25000, 50000] as m}<option value={m}
											></option>{/each}
									</datalist>
									{#if scale_error}
										<p class="text-error-500 text-sm">{scale_error}</p>
									{/if}
								</div>
							</div>
							<br />
							<p class="lead">
								Sredina karte<sub>WGS84</sub>: lat=<input
									class="input inline-block w-auto"
									type="number"
									step="any"
									aria-label="Zemljepisna širina sredine karte"
									value={$map_settings.map_center_n}
									on:change={(e) => set_center('map_center_n', e)}
								/>
								lon=<input
									class="input inline-block w-auto"
									type="number"
									step="any"
									aria-label="Zemljepisna dolžina sredine karte"
									value={$map_settings.map_center_e}
									on:change={(e) => set_center('map_center_e', e)}
								/>
							</p>
							{#if $map_settings.map_e && $map_settings.map_n && $map_settings.map_s && $map_settings.map_w}
								<p class="lead">
									Trenutno območje<sub>D96/TM</sub>: e<sub>min</sub>={$map_settings.map_w} n<sub
										>min</sub
									>={$map_settings.map_s}, e<sub>max</sub>={$map_settings.map_e}, n<sub>max</sub
									>={$map_settings.map_n}
								</p>
							{/if}
						</svelte:fragment>
					</AccordionItem>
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

			<div class="pt-8">
				<div class="flex justify-center w-100%">
					<div bind:this={download_link}></div>
				</div>
				{#if outside_border}
					<div class="variant-filled-error text-center mb-4">
						<p>{outside_border_text}</p>
					</div>
				{/if}
				{#if get_map_promise}
					{#await get_map_promise}
						<div class="flex justify-center">
							<RequestProgressBar
								request_type="create_map"
								bind:progress_id={create_map_progress_id}
							/>
						</div>
					{:then value}
						<div class="variant-filled-info text-center">
							<p>{value}</p>
						</div>
						<div class="flex justify-center w-100% mt-4">
							<button
								class="btn variant-filled-primary inline-block"
								disabled={outside_border}
								on:click={get_map}
								>Ustvari novo karto <iconify-icon icon="mdi:map-plus"></iconify-icon></button
							>
						</div>
					{:catch error}
						<div class="variant-filled-error text-center">
							<p>
								<iconify-icon icon="material-symbols:error"></iconify-icon>Ups, prišlo je do napake.
							</p>
							<cite
								><iconify-icon icon="material-symbols:chat-error-sharp"></iconify-icon>
								{error.message}</cite
							>
						</div>
						<div class="flex justify-center w-100% mt-4">
							<button
								class="btn variant-filled-primary inline-block"
								disabled={outside_border}
								on:click={get_map}
								>Poskusi še enkrat <iconify-icon icon="mdi:map-plus"></iconify-icon></button
							>
						</div>
					{/await}
				{:else}
					<div class="flex justify-center w-100%">
						<button
							class="btn variant-filled-primary inline-block"
							disabled={outside_border}
							on:click={get_map}
							>Ustvari karto <iconify-icon icon="mdi:map-plus"></iconify-icon></button
						>
					</div>
				{/if}
			</div>
		</div>
	</div>
</main>
