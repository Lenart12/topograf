<script lang="ts">
	import { FormatMapCreateRequest } from '$lib/api/dto';
	import { control_points, control_points_json, cp_settings } from '$lib/control_points';
	import { map_settings, base_request } from '$lib/map_settings';
	import RequestProgressBar from '$lib/RequestProgressBar.svelte';

	export let naslov1: string;
	export let naslov2: string;
	export let dodatno: string;
	export let slikal: FileList;
	export let slikad: FileList;
	export let reambulation_layers: FileList;

	let create_map_progress_id: string;

	// What a map request is made of, to tell when the created map no longer matches the settings.
	// Files by name, size and date, the map id on the server hashes their content instead.
	const file_key = (f?: File) => f && [f.name, f.size, f.lastModified];
	function request_key(..._dependencies: unknown[]) {
		return JSON.stringify([
			$base_request,
			$map_settings.target_scale,
			$map_settings.edge_wgs84,
			$map_settings.layout,
			$map_settings.box_corner,
			naslov1,
			naslov2,
			dodatno,
			file_key(slikal?.[0]),
			file_key(slikad?.[0]),
			[...(reambulation_layers ?? [])].map(file_key),
			control_points_json()
		]);
	}
	$: current_key = request_key(
		$base_request,
		$map_settings,
		naslov1,
		naslov2,
		dodatno,
		slikal,
		slikad,
		reambulation_layers,
		$control_points,
		$cp_settings
	);

	let creating = false;
	let create_error = '';
	let created_map_id = '';
	let created_key = '';
	let created_at = '';
	$: stale = created_map_id !== '' && current_key !== created_key;

	async function get_map() {
		creating = true;
		create_error = '';
		const key = current_key; // Changes made while the map is being made leave it stale
		try {
			const fd = FormatMapCreateRequest({
				...$base_request,
				target_scale: $map_settings.target_scale,
				edge_wgs84: $map_settings.edge_wgs84,
				layout: $map_settings.layout,
				box_corner: $map_settings.box_corner,
				naslov1,
				naslov2,
				dodatno,
				slikal: slikal ? slikal[0] : undefined,
				slikad: slikad ? slikad[0] : undefined,
				reambulation_layers,
				control_points: control_points_json()
			});

			const pf_response = await fetch('/api/create_map?preflight=true', {
				method: 'POST',
				body: fd
			});
			if (!pf_response.ok) throw new Error(await pf_response.text());
			create_map_progress_id = await pf_response.text();

			const response = await fetch('/api/create_map', { method: 'POST', body: fd });
			if (!response.ok) throw new Error(await response.text());

			created_map_id = await response.text();
			created_key = key;
			created_at = new Date().toLocaleTimeString('sl-SI', { hour: '2-digit', minute: '2-digit' });
		} catch (e) {
			create_error = e instanceof Error ? e.message : `${e}`;
		} finally {
			creating = false;
		}
	}
</script>

{#if creating}
	<div class="flex justify-center">
		<RequestProgressBar request_type="create_map" bind:progress_id={create_map_progress_id} />
	</div>
{:else}
	<div
		class="flex flex-col items-center gap-3 text-center"
		class:card={created_map_id || create_error}
		class:variant-soft={(created_map_id || create_error) && !stale}
		class:variant-soft-warning={stale}
		class:p-4={created_map_id || create_error}
	>
		{#if create_error}
			<p>
				<iconify-icon class="align-middle" icon="material-symbols:error"></iconify-icon>
				Ups, prišlo je do napake: {create_error}
			</p>
		{:else if stale}
			<p>
				<iconify-icon class="align-middle" icon="material-symbols:warning-outline"></iconify-icon>
				Nastavitve so se spremenile, karta iz {created_at} jim ne ustreza več.
			</p>
		{:else if created_map_id}
			<p>
				<iconify-icon class="align-middle" icon="mdi:check-circle"></iconify-icon>
				Karta je pripravljena.
			</p>
		{/if}

		<div class="flex flex-wrap justify-center gap-2">
			{#if !created_map_id || stale || create_error}
				<button
					class="btn variant-filled-primary"
					disabled={$map_settings.inside_border === false}
					on:click={get_map}
					>{create_error
						? 'Poskusi še enkrat'
						: stale
							? 'Ustvari posodobljeno karto'
							: 'Ustvari karto'} <iconify-icon icon="mdi:map-plus"></iconify-icon></button
				>
			{/if}
			{#if created_map_id}
				<a
					class="btn {stale || create_error ? 'variant-soft' : 'variant-filled-primary'}"
					href="/maps/{created_map_id}"
					target="_blank"
					>{stale ? 'Odpri prejšnjo karto' : 'Odpri karto'}
					<iconify-icon icon="mdi:map-search"></iconify-icon></a
				>
			{/if}
		</div>
	</div>
{/if}
