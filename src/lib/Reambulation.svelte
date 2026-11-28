<script lang="ts">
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
	import proj4 from '$lib/proj';

	let progress_id: string;
	let download: { url: string; name: string } | undefined;
	let get_reambulation_layers_promise: Promise<string> | undefined;
	// A finished download belongs to the area and settings it was made for
	let made_for = '';
	$: if (made_for && JSON.stringify($base_request) !== made_for) {
		made_for = '';
		download = undefined;
		get_reambulation_layers_promise = undefined;
	}

	const stem = (f: File) => f.name.replace(/\.[^.]+$/, '');
	const same = (a: number[], b: number[]) => a.every((v, i) => Math.abs(v - b[i]) <= 1);

	// Area of one layer image: from its name "name-W_S_E_N", as the downloaded layers are, else from its world file
	// and image size. Bounds in the name win, as in get_transform_for_image in raster.py
	async function image_bounds(img: File, files: File[]) {
		const bounds = stem(img).split('-').pop()!.split('_').map(Number);
		if (bounds.length === 4 && bounds.every(Number.isFinite)) return bounds;
		const pgw = files.find((f) => f.name.endsWith('.pgw') && stem(f) === stem(img));
		if (!pgw) return;
		const t = (await pgw.text()).trim().split(/\s+/).map(Number);
		if (t.length < 6 || !t.every(Number.isFinite)) return;
		const [a, d, b, e, c, f] = t;
		const { width, height } = await createImageBitmap(img);
		// C, F is the top-left pixel centre. Bounding box of the corners, the layer can be rotated
		const corners = [0, width].flatMap((x) =>
			[0, height].map((y) => [a * (x - 0.5) + b * (y - 0.5) + c, d * (x - 0.5) + e * (y - 0.5) + f])
		);
		const xs = corners.map((p) => p[0]);
		const ys = corners.map((p) => p[1]);
		return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
	}

	async function layer_areas(list: FileList | undefined) {
		const files = [...(list ?? [])];
		const areas = new Map<File, number[]>();
		for (const img of files.filter((f) => !f.name.endsWith('.pgw'))) {
			const bounds = await image_bounds(img, files).catch(() => undefined); // An image the browser can't read
			if (bounds) areas.set(img, bounds);
		}
		return areas;
	}
	let areas = new Map<File, number[]>();
	function load_areas(files: FileList | undefined) {
		// A slower read for files already replaced must not win
		layer_areas(files).then((a) => files === $reambulation_layers && (areas = a));
	}
	$: load_areas($reambulation_layers);
	$: area = [$map_settings.map_w, $map_settings.map_s, $map_settings.map_e, $map_settings.map_n];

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
		const m = get(grid_margin_m);
		// Edges are rounded to metres, a few units of scale off, so round to the nearest 50
		const scale = Math.round((e - w) / (get(base_request).map_size_w_m - m[1] - m[3]) / 50) * 50;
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
		made_for = JSON.stringify(req);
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

			<div class="card p-4 space-y-2">
				<label for="reambulation_layer">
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
						{/if}
					</svelte:fragment>
				</FileInput>
				{#if moved_off}
					<div class="variant-soft-warning p-4 rounded-container-token">
						<p>
							<iconify-icon icon="material-symbols:warning-outline"></iconify-icon>
							Karta je postavljena na sredino sloja, a se območje ne ujema povsem. Sloji so bili verjetno
							ustvarjeni z drugim formatom karte ali drugačnim robom. Preveri format, merilo in postavitev.
						</p>
					</div>
				{/if}
			</div>
		</div>
	</svelte:fragment>
</AccordionItem>
