<script lang="ts">
	import { Accordion, AccordionItem } from '@skeletonlabs/skeleton';
	import { FormatMapReambulationRequest } from '$lib/api/dto';
	import RequestProgressBar from '$lib/RequestProgressBar.svelte';
	import { base_request, gurs_res, GURS_MAX_DETAIL_RES } from '$lib/map_settings';

	export let reambulation_layers: FileList;

	let progress_id: string;
	let download: { url: string; name: string } | undefined;
	let get_reambulation_layers_promise: Promise<string>;
	function get_reambulation_layers() {
		const req = $base_request;
		const fd = FormatMapReambulationRequest(req);

		get_reambulation_layers_promise = (async () => {
			download = undefined;
			const pf_response = await fetch('/api/map_reambulation?preflight=true', {
				method: 'POST',
				body: fd
			});
			if (!pf_response.ok) throw new Error(await pf_response.text());
			progress_id = await pf_response.text();

			const response = await fetch('/api/map_reambulation', {
				method: 'POST',
				body: fd
			});
			if (!response.ok) throw new Error(await response.text());

			const zip_blob = new Blob([await response.blob()], { type: 'application/zip' });
			download = {
				url: URL.createObjectURL(zip_blob),
				name: `reambulacija.${req.map_w}_${req.map_s}_${req.map_e}_${req.map_n}.zip`
			};
			return 'Reambulacijski sloji so bili uspešno ustvarjeni.';
		})();
	}
</script>

<!-- Whole AccordionItem lives here: Skeleton unmounts closed content, which would drop request state -->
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
							Reambulacija je postopek, ki omogoča, da se izrisana karta prilagodi po zahtevah
							uporabnika. V orodju Topograf je ta postopek omogočen z uporabo reambulacijskega
							sloja, ki se naslika čez osnovni rasterski sloj. <br />
							<br />

							Za začetek prenesi reambulacijske sloje. V .zip datoteki se nahajajo naslednji sloji:
							prazen sloj, na katerega lahko narišeš svoje popravke (reambulacija), tvoj izbran
							rasterski sloj, ki služi kot podlaga za risanje (osnova), sloj, ki vsebuje mrežo v
							izbranem koordinatnem sistemu (koordinate), ter lidar senčenje (PAS) in ortofoto (POF)
							Geodetske uprave RS. Sloja PAS in POF imata večjo ločljivost, zato ju v urejevalniku
							slik pomanjšaj na velikost ostalih slojev. Zraven so še podane istoimenske .pgw
							datoteke, ki omogočajo hitrejši vnos teh slojev v GIS programe. <br /> <br />

							Vse .png datoteke naložiš v urejevalniku slik (Photoshop/GIMP/Inkscape) kot svoj sloj
							in na reambulacijskem sloju narišeš svoje popravke. Ko končaš, shrani sloj kot .png
							datoteko in jo naloži pred ustvarjanjem karte. <br />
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
								> - to so datoteke s končnico .pgw, ki jih lahko generiraš z GIS programi (QGIS, ArcGIS).
								Te omogočajo izvoz reambulacijskih slojev iz GIS programov. Ime stranske datoteke mora
								bit enako kot ime slike, z drugo končnico. Npr: "Popravki za Cerknico.png" + "Popravki
								za Cerknico.pgw".
							</li>
						</ul>
						<p>
							Koordinate naj bodo podane v sistemu D96/TM (EPSG:3794) in niso nujno enake velikosti
							ali lokacije kot izbrano območje karte.
							<br /> <br />

							Pred ustvarjanjem karte naloži reambulacijske sloje, ki jih želiš uporabiti. Lahko jih
							izbereš več hkrati. Dodani sloji se bodo prikazali na karti v alfanumeričnem vrstnem
							redu glede na ime datoteke.
						</p>

						<p>
							Za primer si lahko preneseš ta reambulacijski sloj in si z njim ustvariš karto DTK50
							nad Cerknico:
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

			<div class="card p-4 space-y-2">
				<h4 class="h4">
					Prenesi reambulacijske sloje <iconify-icon icon="mdi:download"></iconify-icon>
				</h4>
				{#if $gurs_res > GURS_MAX_DETAIL_RES}
					<div class="variant-soft-warning p-4 rounded-container-token">
						<p>
							<iconify-icon icon="material-symbols:warning-outline"></iconify-icon>
							Izbrano območje je preveliko za največjo podrobnost slojev PAS in POF. Uporabljena bo ločljivost
							{$gurs_res.toLocaleString('sl-SI')} m/piksel namesto
							{GURS_MAX_DETAIL_RES.toLocaleString('sl-SI')} m/piksel. Za več podrobnosti izberi manjše
							območje (večje merilo ali manjši format karte).
						</p>
					</div>
				{/if}
				<div class="flex flex-col justify-center items-center gap-2">
					<div class="flex justify-center w-100%">
						{#if download}
							<a class="btn variant-filled-primary" href={download.url} download={download.name}
								>Prenesi reambulacijske sloje <iconify-icon icon="mdi:download"></iconify-icon></a
							>
						{/if}
					</div>
					{#if get_reambulation_layers_promise}
						{#await get_reambulation_layers_promise}
							<div class="flex justify-center">
								<RequestProgressBar request_type="map_reambulation" bind:progress_id />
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
									<iconify-icon icon="material-symbols:error"></iconify-icon>Ups, prišlo je do
									napake.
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
									>Poizkusi še enkrat <iconify-icon icon="mdi:map-plus"></iconify-icon></button
								>
							</div>
						{/await}
					{:else}
						<button class="btn variant-filled-primary" on:click={get_reambulation_layers}>
							Ustvari nove reambulacijske sloje <iconify-icon icon="mdi:layers-plus"></iconify-icon>
						</button>
					{/if}
				</div>
			</div>

			<div class="card p-4 space-y-2">
				<label for="reambulation_layer">
					<h4 class="h4">
						Naloži reambulacijske sloje <iconify-icon icon="mdi:upload"></iconify-icon>
					</h4>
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
		</div>
	</svelte:fragment>
</AccordionItem>
