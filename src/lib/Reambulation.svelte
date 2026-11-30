<script lang="ts">
	import { error_text } from '$lib';
	import { AccordionItem } from '@skeletonlabs/skeleton';
	import ReambulationInstructions from '$lib/ReambulationInstructions.svelte';
	import { FormatMapReambulationRequest } from '$lib/api/dto';
	import RequestProgressBar from '$lib/RequestProgressBar.svelte';
	import { get } from 'svelte/store';
	import {
		base_request,
		grid_margin_m,
		gurs_res,
		GURS_MAX_DETAIL_RES,
		map_settings,
		reambulation_layers
	} from '$lib/map_settings';
	import FileInput from '$lib/FileInput.svelte';
	import SheetField from '$lib/SheetField.svelte';
	import proj4 from '$lib/proj';
	import { reambulation_placed } from '$lib/reambulation';

	let progress_id: string;
	// made_for: the area and settings, a move only marks the download as made for another area
	let download: { url: string; name: string; made_for: string } | undefined;
	let get_reambulation_layers_promise: Promise<string> | undefined;
	$: download_elsewhere = download && download.made_for !== JSON.stringify($base_request);
	function set_download(d: typeof download) {
		if (download) URL.revokeObjectURL(download.url);
		download = d;
	}

	const same = (a: number[], b: number[]) => a.every((v, i) => Math.abs(v - b[i]) <= 1);
	$: areas = new Map($reambulation_placed.map((l) => [l.file, l.bounds]));
	$: pgws = new Map($reambulation_placed.flatMap((l) => (l.pgw ? [[l.file, l.pgw]] : [])));
	$: area = [$base_request.map_w, $base_request.map_s, $base_request.map_e, $base_request.map_n];

	// Where the last move put the map, warned about while the map stays there but the area differs
	let moved_to: { bounds: number[]; lat: number; lon: number } | undefined;
	$: moved_off =
		moved_to &&
		moved_to.lat === $map_settings.map_center_n &&
		moved_to.lon === $map_settings.map_center_e &&
		!same(moved_to.bounds, area);

	// Centre, orientation and scale that give the layer's area on the current paper and frame
	function move_to_layer(bounds: number[]) {
		const [w, s, e, n] = bounds;
		const [lon, lat] = proj4('EPSG:3794', 'EPSG:4326', [(w + e) / 2, (s + n) / 2]);
		$map_settings = { ...$map_settings, postavitev: e - w >= n - s ? 'l' : 'p' };
		const paper_w = get(base_request).map_size_w_m;
		const m = grid_margin_m($map_settings, paper_w);
		// Edges are rounded to metres, a few units of scale off, so round to the nearest 50
		const scale = Math.round((e - w) / (paper_w - m[1] - m[3]) / 50) * 50;
		$map_settings = {
			...$map_settings,
			map_center_n: lat,
			map_center_e: lon,
			target_scale: Math.min(100000, Math.max(1000, scale))
		};
		moved_to = { bounds, lat, lon };
	}

	function get_reambulation_layers() {
		const req = $base_request;
		const fd = FormatMapReambulationRequest(req);

		get_reambulation_layers_promise = (async () => {
			set_download(undefined);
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
			set_download({
				url: URL.createObjectURL(zip_blob),
				name: `reambulacija.${req.map_w}_${req.map_s}_${req.map_e}_${req.map_n}.zip`,
				made_for: JSON.stringify(req)
			});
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
			<ReambulationInstructions />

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
					{#if download_elsewhere}
						<div class="variant-soft-warning p-4 rounded-container-token">
							<p>
								<iconify-icon icon="material-symbols:warning-outline"></iconify-icon>
								Sloji za prenos so bili ustvarjeni za prejšnje območje ali nastavitve karte. Za trenutno
								območje ustvari nove.
							</p>
						</div>
					{/if}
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
									{error_text(error)}</cite
								>
							</div>
							<div class="flex justify-center w-100% mt-4">
								<button
									class="btn variant-filled-primary inline-block"
									on:click={get_reambulation_layers}
									>Poskusi še enkrat <iconify-icon icon="mdi:map-plus"></iconify-icon></button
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

			<SheetField class="card p-4 space-y-2" name="reambulation_layers">
				<label slot="label" for="reambulation_layer">
					<h4 class="h4">
						Naloži reambulacijske sloje <iconify-icon icon="mdi:upload"></iconify-icon>
					</h4>
				</label>
				<p class="text-sm">
					Izbereš lahko več datotek hkrati{#if $reambulation_layers?.length}, s + jih dodaš še več{/if}.
				</p>
				<FileInput
					id="reambulation_layer"
					accept="image/png,.pgw"
					multiple
					sidecars={pgws}
					bind:files={$reambulation_layers}
				>
					<svelte:fragment slot="action" let:file>
						{@const bounds = areas.get(file)}
						{#if bounds && !same(bounds, area)}
							<button
								type="button"
								class="flex hover:text-primary-500"
								title="Postavi karto na območje sloja"
								on:click={() => move_to_layer(bounds)}
								><iconify-icon icon="mdi:crosshairs-gps"></iconify-icon></button
							>
						{:else if !bounds && !file.name.endsWith('.pgw')}
							<span
								class="flex text-warning-500"
								title="Položaja sloja ni mogoče prebrati: ime naj se konča z -Z_J_V_S ali dodaj datoteko .pgw"
								><iconify-icon icon="material-symbols:warning-outline"></iconify-icon></span
							>
						{/if}
					</svelte:fragment>
				</FileInput>
				{#if moved_off}
					<div class="variant-soft-warning p-4 rounded-container-token">
						<p>
							<iconify-icon icon="material-symbols:warning-outline"></iconify-icon>
							Karta je postavljena na sredino sloja, a se območje ne ujema povsem. Sloji so bili verjetno
							ustvarjeni z drugim formatom karte ali drugačnim robom. Preveri format, merilo in usmerjenost.
						</p>
					</div>
				{/if}
			</SheetField>
		</div>
	</svelte:fragment>
</AccordionItem>
