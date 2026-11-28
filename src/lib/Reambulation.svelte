<script lang="ts">
	import { AccordionItem } from '@skeletonlabs/skeleton';
	import ReambulationInstructions from '$lib/ReambulationInstructions.svelte';
	import { FormatMapReambulationRequest } from '$lib/api/dto';
	import RequestProgressBar from '$lib/RequestProgressBar.svelte';
	import { base_request, gurs_res, GURS_MAX_DETAIL_RES } from '$lib/map_settings';
	import { show_files } from '$lib';

	export let reambulation_layers: FileList;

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
				<p class="text-sm">Izbereš lahko več datotek hkrati.</p>
				<input
					class="input"
					id="reambulation_layer"
					type="file"
					accept="image/png,.pgw"
					multiple
					bind:files={reambulation_layers}
					use:show_files={reambulation_layers}
				/>
			</div>
		</div>
	</svelte:fragment>
</AccordionItem>
