<script lang="ts">
	import { browser } from '$app/environment';
	import { debounce } from 'ts-debounce';
	import CoordSelector from '$lib/CoordSelector.svelte';
	import { Accordion, AccordionItem } from '@skeletonlabs/skeleton';
	import ControlPoints from '$lib/ControlPoints.svelte';
	import { control_points, control_points_json } from '$lib/control_points';
	import type { PageData } from './$types';
	import { FormatMapCreateRequest } from '$lib/api/dto';
	import { map_settings, base_request } from '$lib/map_settings';
	import AdvancedSettings from '$lib/AdvancedSettings.svelte';
	import RequestProgressBar from '$lib/RequestProgressBar.svelte';
	import Reambulation from '$lib/Reambulation.svelte';

	export let data: PageData;

	let map_center_n: number = 45.79622469212008;
	let map_center_e: number = 14.36317920687543;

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

		get_map_promise = (async () => {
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

	let navodila_open = false;

	let title_edited = false;
	let suggested_title = '';

	const set_title = debounce(async (lat: number, lon: number) => {
		if (!browser || isNaN(lat) || isNaN(lon)) return;

		const response = await fetch(
			`https://nominatim.openstreetmap.org/reverse?lat=${lat}&lon=${lon}&format=json&addressdetails=0&zoom=12`
		);
		const data = await response.json();

		suggested_title = data.name;

		if (suggested_title.length > 30) {
			suggested_title = suggested_title.slice(0, 27) + '...';
		}

		if (title_edited) return;
		naslov1 = suggested_title;
		naslov2 = 'Karta za orientacijo';
	}, 500);
	$: set_title(map_center_n, map_center_e);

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
				<Accordion regionControl="variant-soft" regionPanel="variant-soft">
					<AccordionItem bind:open={navodila_open}>
						<svelte:fragment slot="summary">
							<h3 class="h3">
								Navodila <iconify-icon icon="material-symbols:help"></iconify-icon>
							</h3>
							(Klikni tu za {!navodila_open ? 'razširitev' : 'skritje'})
						</svelte:fragment>
						<svelte:fragment slot="content">
							<p class="lead">
								Na zemljevidu izberi želeno območje in nastavitve karte. Klikni na gumb "Ustvari
								karto" in počakaj na rezultat. Ko je karta pripravljena, se bo odprl nov zavihek s
								tvojo karto in tudi pojavil gumb za ogled karte. Če si po ogledu zavovoljen, lahko
								karto potem preneseš ali deliš povezavo do nje, vendar ne računaj na to, da bo
								ostala dostopna za vedno.

								<br /><br />
								Na računalniku lahko zemljevid premikaš z drsenjem miške in povečuješ z vrtenjem kolesca
								ob držanju tipke CTRL oz. CMD. Na mobilnih napravah lahko zemljevid premikaš in povečaš
								samo s potezo dveh prstov.

								<br /><br />
								Izrez izbereš tako, da klikneš na zemljevid kjer ga bo centriralo na izbrano lokacijo.
								Potem ga lahko premikaš s premikom miške med držanjem klika na sredinsko oznako. Tvoja
								izbira bo označena s črnim okvirjem, ki prikazuje izrez karte. Poleg tega je v odseku
								<i>Postavitev</i> možen tudi vnos koordinat sredine izbranega izreza.

								<br /><br />
								Območje vseh listov DTK50 je označeno z rdečo črto. Če je izrez izven območja DTK50,
								se prikazuje opozorilo. Na notranji strani roba tega območja je s sivo obarvano območje,
								ki na DTK50 nima podatkov, vendar je še vedno na listih. Ker ima DTK50 drug koordinatni
								sistem (D96/TM) kot zemljevid, na kateri izbiraš izrez, se bo izrez raztegnil tako, da
								bo pravokoten v TM koordinatnih sistemih. Zato njegov črn okvir ne bo izgledal čisto
								poravnan glede na zemljevid.

								<br /><br />
								V nastavitvah je več odsekov, ki vplivajo na izgled karte. Vsakega se lahko razširi in
								skrije s klikom na naslov odseka, tako kot ta navodila.
							</p>
						</svelte:fragment>
					</AccordionItem>
				</Accordion>
				<div class="mt-2">
					<CoordSelector
						bind:map_center_e
						bind:map_center_n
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
											hidden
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
											hidden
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
											hidden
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
											hidden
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
												bind:value={$map_settings.custom_w_cm}
											/>
											×
											<input
												class="input w-24"
												type="number"
												min="10"
												max="100"
												step="0.1"
												bind:value={$map_settings.custom_h_cm}
											/>
										</div>
									</div>
								{:else}
									<div>
										<h4 class="h4">Postavitev karte</h4>
										<div class="btn-group variant-soft">
											<input
												hidden
												type="radio"
												id="postavitev_l"
												bind:group={$map_settings.postavitev}
												value="l"
											/>
											<label
												for="postavitev_l"
												class="p-2"
												class:variant-filled-primary={$map_settings.postavitev == 'l'}
												><iconify-icon icon="material-symbols:crop-landscape-outline-sharp"
												></iconify-icon></label
											>
											<input
												hidden
												type="radio"
												id="postavitev_p"
												bind:group={$map_settings.postavitev}
												value="p"
											/>
											<label
												for="postavitev_p"
												class="p-2"
												class:variant-filled-primary={$map_settings.postavitev == 'p'}
												><iconify-icon icon="material-symbols:crop-portrait-outline-sharp"
												></iconify-icon></label
											>
										</div>
									</div>
								{/if}

								<div>
									<h4 class="h4">Merilo</h4>
									<input class="input" type="number" bind:value={$map_settings.target_scale} />
								</div>
							</div>
							<br />
							<p class="lead">
								Sredina karte<sub>WGS84</sub>: lat=<input
									class="input inline-block w-auto"
									type="number"
									step="any"
									bind:value={map_center_n}
								/>
								lon=<input
									class="input inline-block w-auto"
									type="number"
									step="any"
									bind:value={map_center_e}
								/>
							</p>
							{#if $map_settings.map_e && $map_settings.map_n && $map_settings.map_s && $map_settings.map_w}
								<p class="lead">
									Trenutni izrez<sub>D96/TM</sub>: e<sub>min</sub>={$map_settings.map_w} n<sub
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
								<input class="input" id="dodatno" type="text" bind:value={dodatno} />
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
							<button class="btn variant-filled-primary inline-block" on:click={get_map}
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
							<button class="btn variant-filled-primary inline-block" on:click={get_map}
								>Poizkusi še enkrat <iconify-icon icon="mdi:map-plus"></iconify-icon></button
							>
						</div>
					{/await}
				{:else if $map_settings.inside_border === false}
					<div class="variant-filled-error text-center">
						<p>
							<iconify-icon icon="material-symbols:error"></iconify-icon>Karta je izven območja
							DTK50.
						</p>
					</div>
				{:else}
					<div class="flex justify-center w-100%">
						<button class="btn variant-filled-primary inline-block" on:click={get_map}
							>Ustvari karto <iconify-icon icon="mdi:map-plus"></iconify-icon></button
						>
					</div>
				{/if}
			</div>
		</div>
	</div>
</main>
