<script lang="ts">
	import { browser } from '$app/environment';
	import { debounce } from 'ts-debounce';
	import CoordSelector from '$lib/CoordSelector.svelte';
	import { Accordion, AccordionItem, SlideToggle } from '@skeletonlabs/skeleton';
	import MapPreview from '$lib/MapPreview.svelte';
	import type { ControlPoint } from '$lib/types';
	import { get_cp_name } from '$lib';
	import { tick } from 'svelte';
	import type { PageData } from './$types';
	import {
		type RasterType,
		type ControlPointOptions,
		type ControlPointsConfig,
		type ControlPointFont,
		FormatMapCreateRequest,
		FormatMapReambulationRequest
	} from '$lib/api/dto';
	import RequestProgressBar from '$lib/RequestProgressBar.svelte';
	import { flip } from 'svelte/animate';

	export let data: PageData;

	// Konfiguracija
	let velikost: 'a4' | 'a3' = 'a4';
	let postavitev: 'l' | 'p' = 'l';
	let target_scale: number = 25000;

	$: map_size_w_m =
		postavitev == 'l' ? (velikost == 'a4' ? 0.297 : 0.42) : velikost == 'a4' ? 0.21 : 0.297;
	$: map_size_h_m =
		postavitev == 'l' ? (velikost == 'a4' ? 0.21 : 0.297) : velikost == 'a4' ? 0.297 : 0.42;

	let map_center_n: number = 45.79622469212008;
	let map_center_e: number = 14.36317920687543;
	let map_n: number;
	let map_e: number;
	let map_s: number;
	let map_w: number;
	let inside_border: boolean;

	let naslov1: string = 'Karta za orientacijo';
	let naslov2: string = '';
	let dodatno: string = 'Izdelal RJŠ za potrebe orientacije. Karta ni bila reambulirana.';
	let epsg: string = 'EPSG:3794';
	let edge_wgs84: boolean = true;
	let slikal: FileList;
	let slikad: FileList;
	let reambulation_layers: FileList;
	let raster_type: RasterType = 'dtk50';
	let zoom_adjust: number = 0;
	let control_points: ControlPoint[] = [];
	let create_map_progress_id: string;
	let reambulation_layers_progress_id: string;

	$: raster_managed_epsg = raster_type === 'dtk25';

	let control_points_size: number = 2.5; // ISOM 5 mm control circle
	let cp_name_shadow: boolean = true;
	let cp_center_dot: boolean = false; // ISOM symbols have no centre dot
	let cp_line_start_offset: number = 0.5; // ISOM asks for a gap between line and circle
	let cp_font: ControlPointFont = 'sans';
	let cp_default_kind: string = 'auto';
	let cp_default_color: string = '#a626ff';
	let cp_default_connect: boolean = true;
	let cp_default_line_color: string = '#a626ff';

	let download_link: HTMLElement;

	let get_map_promise: Promise<string>;
	function get_map() {
		const fd = FormatMapCreateRequest({
			map_size_w_m,
			map_size_h_m,
			map_w,
			map_s,
			map_e,
			map_n,
			target_scale,
			naslov1,
			naslov2,
			dodatno,
			epsg,
			edge_wgs84,
			slikal: slikal ? slikal[0] : undefined,
			slikad: slikad ? slikad[0] : undefined,
			reambulation_layers,
			raster_type,
			zoom_adjust,
			control_points: create_control_points_json(false)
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

	let reamulation_download_link: HTMLElement;
	let get_reambulation_layers_promise: Promise<string>;
	function get_reambulation_layers() {
		const fd = FormatMapReambulationRequest({
			map_w,
			map_s,
			map_e,
			map_n,
			epsg,
			raster_type,
			zoom_adjust,
			map_size_w_m,
			map_size_h_m
		});

		get_reambulation_layers_promise = (async () => {
			reamulation_download_link.innerHTML = '';
			const preflight = fetch('/api/map_reambulation?preflight=true', {
				method: 'POST',
				body: fd
			});

			const pf_response = await preflight;
			if (!pf_response.ok) {
				const text = await pf_response.text();
				throw new Error(text);
			}
			const pf_map_id = await pf_response.text();
			reambulation_layers_progress_id = pf_map_id;

			const request = fetch('/api/map_reambulation', {
				method: 'POST',
				body: fd
			});

			const response = await request;
			if (!response.ok) {
				const text = await response.text();
				throw new Error(text);
			}

			const zip_bytes = await response.blob();
			const zip_blob = new Blob([zip_bytes], { type: 'application/zip' });
			const zip_url = URL.createObjectURL(zip_blob);
			const zip_name = `reambulacija.${map_w}_${map_s}_${map_e}_${map_n}.zip`;

			reamulation_download_link.innerHTML = `<a class="btn variant-filled-primary" href="${zip_url}" download="${zip_name}">Prenesi reambulacijske sloje <iconify-icon icon="mdi:download"></iconify-icon></a>`;
			return 'Reambulacijski sloji so bili uspešno ustvarjeni.';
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
	$: ask_before_moving = preview_correct && control_points.length > 0;
	let clear_map_preview: () => void;
	const on_confirmed_move = () => {
		if (clear_map_preview) clear_map_preview();
	};

	function create_control_points_json(add_bounds: boolean = true): string {
		const cp_json = {
			cp_size: control_points_size / 1000,
			cp_name_shadow,
			cp_center_dot,
			cp_line_start_offset: cp_line_start_offset / 1000,
			cp_font,
			cps: control_points.map((cp) => {
				const opts = structuredClone(cp.options);
				opts.name = opts.name === undefined ? '' : opts.name;
				return opts;
			})
		} as ControlPointsConfig;
		if (add_bounds) {
			cp_json['bounds'] = [map_w, map_s, map_e, map_n];
		}
		return JSON.stringify(cp_json);
	}

	async function import_control_points(event: Event) {
		const input = event.target as HTMLInputElement;
		if (!input.files || input.files.length === 0) return;

		const file = input.files[0];
		const text = await file.text();
		const json = JSON.parse(text);

		if (json.bounds) {
			map_w = json.bounds[0];
			map_s = json.bounds[1];
			map_e = json.bounds[2];
			map_n = json.bounds[3];
			await tick();
			await update_preview();
		}

		control_points_size = json.cp_size * 1000;
		clear_cps();
		for (const cp of json.cps) {
			add_cp(cp);
		}
	}

	let update_preview: () => Promise<void>;
	let clear_cps: () => void;
	let add_cp: (opt: ControlPointOptions) => ControlPoint;
	let remove_cp: (idx: number) => void;
	let swap_cp: (idx1: number, idx2: number) => void;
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
						bind:map_size_w_m
						bind:map_size_h_m
						bind:target_scale
						bind:map_e
						bind:map_n
						bind:map_s
						bind:map_w
						bind:inside_border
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
										<input hidden type="radio" id="velikost_a4" bind:group={velikost} value="a4" />
										<label
											for="velikost_a4"
											class="p-2"
											class:variant-filled-primary={velikost == 'a4'}>A4</label
										>
										<input hidden type="radio" id="velikost_a3" bind:group={velikost} value="a3" />
										<label
											for="velikost_a3"
											class="p-2"
											class:variant-filled-primary={velikost == 'a3'}>A3</label
										>
									</div>
								</div>

								<div>
									<h4 class="h4">Postavitev karte</h4>
									<div class="btn-group variant-soft">
										<input
											hidden
											type="radio"
											id="postavitev_l"
											bind:group={postavitev}
											value="l"
										/>
										<label
											for="postavitev_l"
											class="p-2"
											class:variant-filled-primary={postavitev == 'l'}
											><iconify-icon icon="material-symbols:crop-landscape-outline-sharp"
											></iconify-icon></label
										>
										<input
											hidden
											type="radio"
											id="postavitev_p"
											bind:group={postavitev}
											value="p"
										/>
										<label
											for="postavitev_p"
											class="p-2"
											class:variant-filled-primary={postavitev == 'p'}
											><iconify-icon icon="material-symbols:crop-portrait-outline-sharp"
											></iconify-icon></label
										>
									</div>
								</div>

								<div>
									<h4 class="h4">Merilo</h4>
									<input class="input" type="number" bind:value={target_scale} />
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
							{#if map_e && map_n && map_s && map_w}
								<p class="lead">
									Trenutni izrez<sub>D96/TM</sub>: e<sub>min</sub>={map_w} n<sub>min</sub>={map_s},
									e<sub>max</sub>={map_e}, n<sub>max</sub>={map_n}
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
					<AccordionItem>
						<svelte:fragment slot="summary">
							<h3 class="h3">
								Napredne nastavitve <iconify-icon icon="material-symbols:settings-outline"
								></iconify-icon>
							</h3>
						</svelte:fragment>
						<svelte:fragment slot="content">
							<div class="space-y-2">
								<label for="raster_layer">
									<h3 class="h3">Rasterski sloj</h3>
								</label>
								<div class="btn-group variant-soft flex-wrap items-stretch">
									<input
										hidden
										type="radio"
										id="raster_dtk50"
										bind:group={raster_type}
										value="dtk50"
									/>
									<label
										for="raster_dtk50"
										class="p-2"
										class:variant-filled-primary={raster_type == 'dtk50'}>DTK50 (2014-2023)</label
									>

									<input
										hidden
										type="radio"
										id="raster_dtk25"
										bind:group={raster_type}
										value="dtk25"
									/>
									<label
										for="raster_dtk25"
										class="p-2"
										class:variant-filled-primary={raster_type == 'dtk25'}>DTK25 (1996)</label
									>

									<input
										hidden
										type="radio"
										id="raster_dtk10"
										bind:group={raster_type}
										value="dtk10"
									/>
									<label
										for="raster_dtk10"
										class="p-2"
										class:variant-filled-primary={raster_type == 'dtk10'}>DTK10 (1994)</label
									>

									<input
										hidden
										type="radio"
										id="raster_dtk5"
										bind:group={raster_type}
										value="dtk5"
									/>
									<label
										for="raster_dtk5"
										class="p-2"
										class:variant-filled-primary={raster_type == 'dtk5'}>DTK5 (1994)</label
									>

									<input hidden type="radio" id="raster_otm" bind:group={raster_type} value="otm" />
									<label
										for="raster_otm"
										class="p-2"
										class:variant-filled-primary={raster_type == 'otm'}>OpenTopoMap</label
									>

									<input hidden type="radio" id="raster_osm" bind:group={raster_type} value="osm" />
									<label
										for="raster_osm"
										class="p-2"
										class:variant-filled-primary={raster_type == 'osm'}>OpenStreetMap</label
									>

									<input hidden type="radio" id="raster_brez" bind:group={raster_type} value="" />
									<label
										for="raster_brez"
										class="p-2"
										class:variant-filled-primary={raster_type == ''}>Brez</label
									>
								</div>

								{#if raster_type === 'osm' || raster_type === 'otm'}
									<label for="zoom_adjust">
										<h3 class="h3">Nivo podrobnosti</h3>
									</label>
									<div class="card p-4">
										<p>
											<iconify-icon icon="material-symbols:info-outline"></iconify-icon>
											Ta nastavitev vpliva na nivo podrobnosti karte. Z večjim nivojem podrobnosti je
											vidnih več podatkov, vendar postanejo manjši, oz. manj berljivi. Podobno kot približevanje
											na spletnih zemljevidih.
										</p>
									</div>
									<div class="btn-group variant-soft flex-wrap items-stretch">
										<input
											hidden
											type="radio"
											id="zoom_adjust_0"
											bind:group={zoom_adjust}
											value={0}
										/>
										<label
											for="zoom_adjust_0"
											class="p-2"
											class:variant-filled-primary={zoom_adjust == 0}>Navadno</label
										>
										<input
											hidden
											type="radio"
											id="zoom_adjust_1"
											bind:group={zoom_adjust}
											value={1}
										/>
										<label
											for="zoom_adjust_1"
											class="p-2"
											class:variant-filled-primary={zoom_adjust == 1}>Bolj natančno</label
										>
										<input
											hidden
											type="radio"
											id="zoom_adjust--1"
											bind:group={zoom_adjust}
											value={-1}
										/>
										<label
											for="zoom_adjust--1"
											class="p-2"
											class:variant-filled-primary={zoom_adjust == -1}>Manj natančno</label
										>
									</div>
								{/if}

								{#if raster_type === 'dtk5' || raster_type === 'dtk10'}
									<div class="card p-4">
										<p>
											<iconify-icon icon="material-symbols:warning-outline"></iconify-icon>
											Ta sloj ne pokriva celotno območje Slovenije. Mogoče izdelava karte na tem območju
											ne bo mogoča!
										</p>
									</div>
								{/if}

								<h3 class="h3">Koordinatni sistemi</h3>
								{#if !raster_managed_epsg}
									<div>
										<label for="epsg">Koordinatni sistem karte</label>
										<div class="btn-group variant-soft flex-wrap items-stretch">
											<input
												hidden
												type="radio"
												id="epsg_d96_tm"
												bind:group={epsg}
												value="EPSG:3794"
											/>
											<label
												for="epsg_d96_tm"
												class="p-2"
												class:variant-filled-primary={epsg == 'EPSG:3794'}>D96/TM (EPSG:3794)</label
											>
											<input
												hidden
												type="radio"
												id="epsg_d48_gk"
												bind:group={epsg}
												value="EPSG:3912"
											/>
											<label
												for="epsg_d48_gk"
												class="p-2"
												class:variant-filled-primary={epsg == 'EPSG:3912'}>D48/GK (EPSG:3912)</label
											>
											<input
												hidden
												type="radio"
												id="epsg_slovenia_1996"
												bind:group={epsg}
												value="EPSG:8687"
											/>
											<label
												for="epsg_slovenia_1996"
												class="p-2"
												class:variant-filled-primary={epsg == 'EPSG:8687'}
												>Slovenia 1996/ UTM zone 33N (EPSG:8687)</label
											>
											<input
												hidden
												type="radio"
												id="epsg_wgs_84"
												bind:group={epsg}
												value="EPSG:32633"
											/>
											<label
												for="epsg_wgs_84"
												class="p-2"
												class:variant-filled-primary={epsg == 'EPSG:32633'}
												>WGS 84/ UTM zone 33N (EPSG:32633)</label
											>
											<input hidden type="radio" id="epsg_brez" bind:group={epsg} value="Brez" />
											<label
												for="epsg_brez"
												class="p-2"
												class:variant-filled-primary={epsg == 'Brez'}>Brez</label
											>
										</div>
									</div>
								{:else}
									<p>Ko je izbran DTK25, je koordinatni sistem karte vedno D48/GK (EPSG:3912)</p>
								{/if}

								<h3 class="h3">WGS84 na robu</h3>
								<div>
									<label for="edge_wgs84">
										<p>
											WGS84 koordinatni sistem na robu {edge_wgs84 ? 'vklopljen' : 'izklopljen'}
										</p>
										<div>
											<SlideToggle
												name="edge_wgs84"
												bind:checked={edge_wgs84}
												rounded="rounded-none"
												size="sm"
												active="bg-primary-500"
											/>
										</div>
									</label>
								</div>
							</div>
						</svelte:fragment>
					</AccordionItem>
					<AccordionItem>
						<svelte:fragment slot="summary">
							<h3 class="h3">
								Reambulacija <iconify-icon icon="mdi:layers-edit"></iconify-icon>
							</h3>
						</svelte:fragment>
						<svelte:fragment slot="content">
							<div class="space-y-2">
								<Accordion regionControl="variant-soft" regionPanel="variant-soft">
									<AccordionItem>
										<svelte:fragment slot="summary">
											<h3 class="h3">
												Navodila <iconify-icon icon="material-symbols:help"></iconify-icon>
											</h3>
										</svelte:fragment>
										<svelte:fragment slot="content">
											<p>
												Reambulacija je postopek, ki omogoča, da se izrisana karta prilagodi po
												zahtevah uporabnika. V orodju Topograf je ta postopek omogočen z uporabo
												reambulacijskega sloja, ki se naslika čez osnovni rasterski sloj. <br />
												<br />

												Za začetek prenesi reambulacijske sloje. V .zip datoteki se nahajajo
												naslednji sloji: prazen sloj, na katerega lahko narišeš svoje popravke
												(reambulacija), tvoj izbran rasterski sloj, ki služi kot podlaga za risanje
												(osnova), in sloj, ki vsebuje mrežo v izbranem koordinatnem sistemu
												(koordinate). Zraven so še podane istoimenske .pgw datoteke, ki omogočajo
												hitrejši vnos teh slojev v GIS programe. <br /> <br />

												Vse .png datoteke naložiš v urejevalniku slik (Photoshop/GIMP/Inkscape) kot
												svoj sloj in na reambulacijskem sloju narišeš svoje popravke. Ko končaš,
												shrani sloj kot .png datoteko in jo naloži pred ustvarjanjem karte. <br />
												<br />

												Položaj reambulacijskega sloja na karti je definiran na dva načina:
											</p>
											<ul class="ul">
												<li class="li">
													‣ V imenu datoteke - ime datoteke mora biti v obliki "Tvoje ime za
													sliko-vzhod_jug_zahod_sever.png", npr: "Popravki za
													Cerknico-447136_70883_453851_75370.png"
												</li>
												<li class="li">
													‣ <a
														class="underline"
														href="https://en.wikipedia.org/wiki/World_file"
														target="_blank">V stranskih datotekah</a
													> - to so datoteke s končnico .pgw, ki jih lahko generiraš z GIS programi (QGIS,
													ArcGIS). Te omogočajo izvoz reambulacijskih slojev iz GIS programov. Ime stranske
													datoteke mora bit enako kot ime slike, z drugo končnico. Npr: "Popravki za
													Cerknico.png" + "Popravki za Cerknico.pgw".
												</li>
											</ul>
											<p>
												Koordinate naj bodo podane v sistemu D96/TM (EPSG:3794) in niso nujno enake
												velikosti ali lokacije kot izbrano območje karte.
												<br /> <br />

												Pred ustvarjanjem karte naloži reambulacijske sloje, ki jih želiš uporabiti.
												Lahko jih izbereš več hkrati. Dodani sloji se bodo prikazali na karti v
												alfanumeričnem vrstnem redu glede na ime datoteke.
											</p>

											<p>
												Za primer si lahko preneseš ta reambulacijski sloj in si z njim ustvariš
												karto DTK50 nad Cerknico:
											</p>
											<ul>
												<li>
													‣ <a
														class="underline"
														href="Cerknica zelene ceste-447136.0_70883.0_453851.0_75370.png"
														download="">Cerknica zelene ceste-447136.0_70883.0_453851.0_75370.png</a
													>
												</li>
											</ul>
										</svelte:fragment>
									</AccordionItem>
								</Accordion>

								<div>
									<label for="reambulation_layer">
										<h3 class="h3">Reambulacijski sloji</h3>
									</label>
									<p class="text-sm">Izbereš lahko več datotek hkrati.</p>
									<input
										class="input"
										id="reambulation_layer"
										type="file"
										accept="image/png,.pgw"
										multiple
										bind:files={reambulation_layers}
									/>
								</div>
								<div class="flex flex-col justify-center items-center gap-2">
									<div class="flex justify-center w-100%">
										<div bind:this={reamulation_download_link}></div>
									</div>
									{#if get_reambulation_layers_promise}
										{#await get_reambulation_layers_promise}
											<div class="flex justify-center">
												<RequestProgressBar
													request_type="map_reambulation"
													bind:progress_id={reambulation_layers_progress_id}
												/>
											</div>
										{:then value}
											<div class="variant-filled-info text-center">
												<p>{value}</p>
											</div>
											<button class="btn variant-filled-primary" on:click={get_reambulation_layers}>
												Ustvari nove reambulacijske sloje <iconify-icon icon="mdi:layers-plus"
												></iconify-icon>
											</button>
										{:catch error}
											<div class="variant-filled-error text-center">
												<p>
													<iconify-icon icon="material-symbols:error"></iconify-icon>Ups, prišlo je
													do napake.
												</p>
												<cite
													><iconify-icon icon="material-symbols:chat-error-sharp"></iconify-icon>
													{error.message}</cite
												>
											</div>
											<div class="flex justify-center w-100% mt-4">
												<button
													class="btn variant-filled-primary inline-block"
													on:click={get_reambulation_layers}
													>Poizkusi še enkrat <iconify-icon icon="mdi:map-plus"
													></iconify-icon></button
												>
											</div>
										{/await}
									{:else}
										<button class="btn variant-filled-primary" on:click={get_reambulation_layers}>
											Ustvari nove reambulacijske sloje <iconify-icon icon="mdi:layers-plus"
											></iconify-icon>
										</button>
									{/if}
								</div>
							</div></svelte:fragment
						>
					</AccordionItem>
					<AccordionItem>
						<svelte:fragment slot="summary">
							<h3 class="h3">
								Kontrolne točke <iconify-icon icon="mdi:map-marker-multiple-outline"></iconify-icon>
							</h3>
						</svelte:fragment>
						<svelte:fragment slot="content">
							<MapPreview
								bind:map_w
								bind:map_s
								bind:map_e
								bind:map_n
								bind:epsg
								bind:raster_type
								bind:zoom_adjust
								bind:map_size_w_m
								bind:map_size_h_m
								bind:inside_border
								bind:preview_correct
								bind:control_points
								bind:cp_default_kind
								bind:cp_default_color
								bind:cp_default_connect
								bind:cp_default_line_color
								{cp_center_dot}
								bind:update_preview
								bind:clear_preview={clear_map_preview}
								bind:clear_cps
								bind:add_cp
								bind:remove_cp
								bind:swap_cp
							/>
							<div class="flex flex-col gap-2 my-8">
								<Accordion regionControl="variant-soft" regionPanel="variant-soft">
									<AccordionItem open>
										<svelte:fragment slot="summary">
											<h4 class="h4">
												Nastavitve KT <iconify-icon icon="mdi:cog-outline"></iconify-icon>
											</h4>
										</svelte:fragment>
										<svelte:fragment slot="content">
											<div class="flex flex-col gap-2">
												<div class="flex flex-row gap-2">
													<label for="control_points_size">Polmer kontrolnih točk (mm)</label>
													<input
														class="w-auto input variant-soft"
														id="control_points_size"
														type="number"
														step="0.5"
														bind:value={control_points_size}
													/>
												</div>

												<div class="flex flex-row gap-2">
													<label for="cp_font">Pisava imen KT</label>
													<select
														class="select variant-soft p-1 w-auto input"
														id="cp_font"
														bind:value={cp_font}
													>
														<option value="serif">Serif (Times New Roman)</option>
														<option value="sans">Sans serif (Arial)</option>
													</select>
												</div>

												<div class="flex flex-row gap-2">
													<div class="flex flex-row gap-2 items-center">
														<label for="cp_name_shadow">Bela obroba imena KT</label>
														<SlideToggle
															name="cp_name_shadow"
															bind:checked={cp_name_shadow}
															rounded="rounded-none"
															size="sm"
															background="variant-soft"
															active="bg-primary-500"
														/>
													</div>
												</div>

												<div class="flex flex-row gap-2">
													<div class="flex flex-row gap-2 items-center">
														<label for="cp_center_dot">Pika v središču KT</label>
														<SlideToggle
															name="cp_center_dot"
															bind:checked={cp_center_dot}
															rounded="rounded-none"
															size="sm"
															background="variant-soft"
															active="bg-primary-500"
														/>
													</div>
												</div>

												<div class="flex flex-row gap-2">
													<label for="cp_line_start_offset"
														>Odmik začetka povezave med KT (mm)</label
													>
													<input
														class="w-auto input variant-soft"
														id="cp_line_start_offset"
														type="number"
														step="0.5"
														bind:value={cp_line_start_offset}
													/>
												</div>

												<hr class="!border-t-2" />

												<h5 class="h5">
													Nastavitve novih KT <iconify-icon icon="mdi:map-marker"></iconify-icon>
												</h5>

												<div class="flex flex-row gap-2 items-center">
													<label for="cp_default_kind">Vrsta:</label>
													<select
														class="select variant-soft p-1 w-auto input"
														id="cp_default_kind"
														bind:value={cp_default_kind}
													>
														<option value="auto">Avtomatično</option>
														<option value="circle">Krog</option>
														<option value="triangle">Trikotnik</option>
														<option value="directed_triangle">Usmerjen trikotnik</option>
														<option value="finish">Cilj</option>
														<option value="dot">Pika</option>
														<option value="point">Lomna točka</option>
														<option value="skip">Skrita</option>
													</select>
													<button
														class="btn btn-sm variant-soft"
														on:click={() => {
															control_points = control_points.map((cp, i) => {
																// @ts-expect-error converting from string to Kind
																cp.options.kind =
																	cp_default_kind == 'auto'
																		? i == 0
																			? 'directed_triangle'
																			: i == control_points.length - 1 && !cp.options.connect_next
																				? 'finish'
																				: 'circle'
																		: cp_default_kind;
																return cp;
															});
														}}
														>Nastavi vsem <iconify-icon icon="mdi:check-all"></iconify-icon>
													</button>
												</div>

												<div class="flex flex-row gap-2 items-center">
													<label for="cp_default_color">Barva:</label>
													<input
														class="input !rounded-full !h-6 !w-6"
														id="cp_default_color"
														type="color"
														bind:value={cp_default_color}
													/>
													<button
														class="btn btn-sm variant-soft"
														on:click={() => {
															control_points = control_points.map((cp) => {
																cp.options.color = cp_default_color;
																return cp;
															});
														}}
														>Nastavi vsem <iconify-icon icon="mdi:check-all"></iconify-icon>
													</button>
												</div>

												<div class="flex flex-row gap-2 items-center">
													<label for="cp_default_connect">Povezava z naslednjim:</label>
													<SlideToggle
														name="cp_default_connect"
														rounded="rounded-none"
														size="sm"
														background="variant-soft"
														active="bg-primary-500"
														bind:checked={cp_default_connect}
													/>
													<button
														class="btn btn-sm variant-soft"
														on:click={() => {
															control_points = control_points.map((cp) => {
																cp.options.connect_next = cp_default_connect;
																return cp;
															});
														}}
														>Nastavi vsem <iconify-icon icon="mdi:check-all"></iconify-icon>
													</button>
												</div>

												<div class="flex flex-row gap-2 items-center">
													<label for="cp_default_line_color">Barva povezave:</label>
													<input
														class="input !rounded-full !h-6 !w-6"
														id="cp_default_line_color"
														type="color"
														bind:value={cp_default_line_color}
													/>
													<button
														class="btn btn-sm variant-soft"
														on:click={() => {
															control_points = control_points.map((cp) => {
																cp.options.color_line = cp_default_line_color;
																return cp;
															});
														}}
														>Nastavi vsem <iconify-icon icon="mdi:check-all"></iconify-icon>
													</button>
												</div>
											</div>
										</svelte:fragment>
									</AccordionItem>
								</Accordion>

								{#if control_points.length === 0}
									<div class="card p-4">
										<h4 class="h4">
											<iconify-icon icon="mdi:info"></iconify-icon> Ni kontrolnih točk
										</h4>
										<p class="lead">Dodaj nove kontrolne točke s klikom na zemljevid.</p>
									</div>
								{:else}
									<hr class="!border-t-2" />
								{/if}

								<Accordion regionControl="variant-soft" regionPanel="variant-soft">
									{#each control_points as cp, i (cp.id)}
										{@const cp_count = control_points.length}
										{@const is_first = i === 0}
										{@const is_last = i === cp_count - 1}
										<div animate:flip={{ delay: 0, duration: 300 }}>
											<AccordionItem>
												<svelte:fragment slot="summary">
													<div class="flex justify-between flex-wrap">
														<h4 class="h4 whitespace-nowrap">
															<span style:color="gray">#{cp.id}</span>
															{get_cp_name(cp, control_points)}
															<iconify-icon icon="mdi:map-marker"></iconify-icon>
														</h4>
														<div class="inline space-x-2 whitespace-nowrap">
															{#if !is_first}
																<button
																	class="btn variant-filled-primary"
																	on:click|stopPropagation={() => swap_cp(i, i - 1)}
																>
																	<iconify-icon icon="mdi:arrow-up"></iconify-icon>
																</button>
															{/if}
															{#if !is_last}
																<button
																	class="btn variant-filled-primary"
																	on:click|stopPropagation={() => swap_cp(i, i + 1)}
																>
																	<iconify-icon icon="mdi:arrow-down"></iconify-icon>
																</button>
															{/if}
															<button
																class="btn variant-filled-error"
																on:click|stopPropagation={() => {
																	// FIXME: This does not remove lines between points
																	// fix it later, atleast now the point is removed
																	// without the site becoming unresponsive
																	// remove_cp(i);
																	control_points = control_points.filter((_, j) => j !== i);
																}}
															>
																<iconify-icon icon="mdi:map-marker-remove-variant"></iconify-icon>
															</button>
														</div>
													</div>
												</svelte:fragment>
												<svelte:fragment slot="content">
													<div class="flex flex-col gap-2">
														<div class="flex flex-row gap-2">
															<label for="cp_n_{cp.id}">N:</label>
															<input
																class="w-auto input variant-soft"
																id="cp_n_{cp.id}"
																type="number"
																step="any"
																bind:value={cp.options.n}
															/>
														</div>
														<div class="flex flex-row gap-2">
															<label for="cp_e_{cp.id}">E:</label>
															<input
																class="w-auto input variant-soft"
																id="cp_e_{cp.id}"
																type="number"
																step="any"
																bind:value={cp.options.e}
															/>
														</div>

														<div class="flex flex-row gap-2">
															<label for="cp_name_{cp.id}">Ime:</label>
															<input
																class="flex-1 variant-soft p-1 w-auto input"
																id="cp_name_{cp.id}"
																type="text"
																placeholder={get_cp_name(cp, control_points)}
																bind:value={cp.options.name}
															/>
														</div>

														<div class="flex flex-row gap-2 items-center">
															<label for="cp_kind_{cp.id}">Vrsta:</label>
															<select
																class="select variant-soft p-1 w-auto input"
																id="cp_kind_{cp.id}"
																bind:value={cp.options.kind}
															>
																<option value="circle">Krog</option>
																<option value="triangle">Trikotnik</option>
																<option value="directed_triangle">Usmerjen trikotnik</option>
																<option value="finish">Cilj</option>
																<option value="dot">Pika</option>
																<option value="point">Lomna točka</option>
																<option value="skip">Skrita</option>
															</select>
														</div>

														{#if !['skip', 'point'].includes(cp.options.kind)}
															<div class="flex flex-row gap-2 items-center">
																<label for="cp_color_{cp.id}">Barva:</label>
																<input
																	class="input !rounded-full !h-6 !w-6"
																	id="cp_color_{cp.id}"
																	type="color"
																	bind:value={cp.options.color}
																/>
															</div>
														{/if}

														{#if cp.options.kind !== 'skip'}
															<div class="flex flex-row gap-2 items-center">
																<label for="cp_connect_next_{cp.id}">Povezava z naslednjim:</label>
																<SlideToggle
																	name="cp_connect_next_{cp.id}"
																	bind:checked={cp.options.connect_next}
																	rounded="rounded-none"
																	size="sm"
																	background="variant-soft"
																	active="bg-primary-500"
																/>
															</div>

															{#if cp.options.connect_next}
																<div class="flex flex-row gap-2 items-center">
																	<label for="cp_color_line_{cp.id}">Barva povezave:</label>
																	<input
																		class="input !rounded-full !h-6 !w-6"
																		id="cp_color_line_{cp.id}"
																		type="color"
																		bind:value={cp.options.color_line}
																	/>
																</div>
															{/if}
														{/if}
													</div>
												</svelte:fragment>
											</AccordionItem>
										</div>
									{/each}
								</Accordion>
								<div class="flex flex-row gap-2">
									{#if control_points.length > 0}
										<button class="btn variant-filled-error" on:click={clear_cps}>
											<iconify-icon icon="mdi:map-marker-remove-variant"></iconify-icon> Odstrani vse
											kontrolne točke
										</button>
										<!-- Izvozi json -->
										<button
											class="btn variant-filled-primary"
											on:click={() => {
												const json = create_control_points_json();
												const blob = new Blob([json], { type: 'application/json' });
												const url = URL.createObjectURL(blob);
												const a = document.createElement('a');
												a.href = url;
												a.download = `kt_${naslov1.replace(/[^a-zA-Z0-9À-ž]/gi, '_')}.json`;
												a.click();
												URL.revokeObjectURL(url);
											}}
										>
											<iconify-icon icon="mdi:file-download"></iconify-icon> Izvozi JSON
										</button>
									{/if}
									<input
										id="import_control_points"
										class="hidden"
										type="file"
										accept="application/json"
										on:change={import_control_points}
									/>
									<label for="import_control_points" class="btn variant-filled-primary">
										<iconify-icon icon="mdi:file-upload"></iconify-icon> Uvozi JSON
									</label>
								</div>
							</div>
						</svelte:fragment>
					</AccordionItem>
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
				{:else if inside_border === false}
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
