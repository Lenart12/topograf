<script lang="ts">
	import { tick } from 'svelte';
	import { AccordionItem, SlideToggle } from '@skeletonlabs/skeleton';
	import { base_request, map_settings } from '$lib/map_settings';
	import { active_sheet, add_sheet, MAX_SHEETS, remove_sheet, sheets } from '$lib/sheets';
	import SheetField from '$lib/SheetField.svelte';
	import proj4 from '$lib/proj';
	import { MAX_PAPER_CM } from '$lib/api/dto';
	import { ask } from '$lib/confirm';

	const sizes = [
		['a5', 'A5'],
		['a4', 'A4'],
		['a3', 'A3'],
		['custom', 'Po meri']
	] as const;
	const orientations = [
		['l', 'Ležeče', 'material-symbols:crop-landscape-outline-sharp'],
		['p', 'Pokončno', 'material-symbols:crop-portrait-outline-sharp']
	] as const;
	const layouts = [
		['footer', 'Pod karto', 'material-symbols:call-to-action-outline-sharp'],
		['full_page', 'Na karti', 'material-symbols:fullscreen-sharp']
	] as const;
	const corners = [
		['nw', 'Zgoraj levo', 'material-symbols:north-west'],
		['ne', 'Zgoraj desno', 'material-symbols:north-east'],
		['sw', 'Spodaj levo', 'material-symbols:south-west'],
		['se', 'Spodaj desno', 'material-symbols:south-east']
	] as const;
	const fmt_int = (v: number) => Math.round(v).toLocaleString('sl-SI');

	// Applied on change, not per keystroke, so half-typed values don't move the area
	let scale_error = '';
	function set_scale(e: Event) {
		const v = (e.target as HTMLInputElement).valueAsNumber;
		if (Number.isInteger(v) && v >= 1000 && v <= 100000) {
			scale_error = '';
			$map_settings.target_scale = v;
		} else scale_error = 'Merilo mora biti celo število med 1:1000 in 1:100000.';
	}
	// 6 decimals are ~10 cm, the full float only clutters the field
	async function set_center(key: 'map_center_n' | 'map_center_e', e: Event) {
		const input = e.target as HTMLInputElement;
		if (Number.isFinite(input.valueAsNumber)) $map_settings[key] = input.valueAsNumber;
		await tick(); // A cancelled move puts the old centre back
		input.value = $map_settings[key].toFixed(6);
	}

	// A copy of the active sheet to its east, overlapping it by 1 cm of paper
	function new_sheet() {
		const r = $base_request;
		const s = $map_settings;
		const [e, n] = proj4('EPSG:4326', 'EPSG:3794', [s.map_center_e, s.map_center_n]);
		add_sheet();
		const [lon, lat] = proj4('EPSG:3794', 'EPSG:4326', [
			e + r.map_e - r.map_w - 0.01 * s.target_scale,
			n
		]);
		$map_settings = { ...$map_settings, map_center_n: lat, map_center_e: lon };
	}
	async function delete_sheet(i: number) {
		const after = $sheets.length - 1 - i;
		const renumbered =
			after === 0
				? ''
				: after === 1
					? ` List ${i + 2} postane list ${i + 1}.`
					: ` Listi od ${i + 2} naprej se preštevilčijo.`;
		if (
			await ask(
				`Odstranim list ${i + 1}?`,
				`List se odstrani z vsemi svojimi nastavitvami.${renumbered}`
			)
		)
			remove_sheet(i);
	}
	const paper_keys = ['velikost', 'postavitev', 'custom_w_cm', 'custom_h_cm'];

	$: custom_size_valid =
		$map_settings.custom_w_cm >= 14 &&
		$map_settings.custom_h_cm >= 10 &&
		Math.max($map_settings.custom_w_cm, $map_settings.custom_h_cm) <= MAX_PAPER_CM[0] &&
		Math.min($map_settings.custom_w_cm, $map_settings.custom_h_cm) <= MAX_PAPER_CM[1];
</script>

<AccordionItem open>
	<svelte:fragment slot="summary">
		<h3 class="h3">
			Postavitev <iconify-icon icon="material-symbols:resize"></iconify-icon>
		</h3>
	</svelte:fragment>
	<svelte:fragment slot="content">
		{#if $sheets.length > 1}
			<div class="space-y-1 mb-4">
				<h4 class="h4">Listi</h4>
				<!-- Not a btn-group: its hover changes the colour of the selected sheet too -->
				<div class="flex flex-wrap gap-2">
					{#each $sheets as _, i}
						<div
							class="flex rounded-token"
							class:variant-filled-primary={$active_sheet === i}
							class:variant-soft={$active_sheet !== i}
						>
							<button type="button" class="p-2 pr-1" on:click={() => ($active_sheet = i)}
								>List {i + 1}</button
							>
							<button
								type="button"
								class="flex items-center px-2"
								title="Odstrani list {i + 1}"
								aria-label="Odstrani list {i + 1}"
								on:click={() => delete_sheet(i)}
								><iconify-icon icon="mdi:close"></iconify-icon></button
							>
						</div>
					{/each}
					{#if $sheets.length < MAX_SHEETS}
						<button
							type="button"
							class="flex items-center p-2 rounded-token variant-soft"
							title="Dodaj list"
							aria-label="Dodaj list"
							on:click={new_sheet}><iconify-icon icon="mdi:plus"></iconify-icon></button
						>
					{/if}
				</div>
				<p class="text-sm opacity-70">
					{#if $active_sheet === 0}
						List 1 je osnova: kar nastaviš tu, velja za vse liste, razen kjer ima list svojo
						vrednost. Z <iconify-icon class="align-middle" icon="mdi:pencil"></iconify-icon> so označene
						nastavitve, ki jih ima kak drug list drugačne.
					{:else}
						Nastavitve z <iconify-icon class="align-middle" icon="mdi:link-variant"></iconify-icon>
						sledijo listu 1. Kar spremeniš, velja samo za list {$active_sheet + 1}. Klik na
						<iconify-icon class="align-middle" icon="mdi:restore"></iconify-icon> vrne vrednost
						lista 1, klik na
						<iconify-icon class="align-middle" icon="mdi:arrow-collapse-left"></iconify-icon> pa vrednost
						tega lista prenese na list 1 in liste, ki mu sledijo.
					{/if}
				</p>
			</div>
			<!-- The same on every sheet, so no link or revert -->
			<div class="space-y-1 mb-4">
				<h4 class="h4">Oštevilči liste</h4>
				<label for="sheet_label">
					<p>
						{$map_settings.sheet_label ? 'Listi oštevilčeni' : 'Listi niso oštevilčeni'}
					</p>
					<div>
						<SlideToggle
							name="sheet_label"
							label="Oštevilči liste"
							bind:checked={$map_settings.sheet_label}
							rounded="rounded-none"
							size="sm"
							active="bg-primary-500"
						/>
					</div>
				</label>
			</div>
		{/if}
		<div class="flex flex-wrap gap-x-8 gap-y-4">
			<SheetField class="space-y-1" name="map_settings" keys={paper_keys}>
				<h4 slot="label" class="h4">Velikost</h4>
				<div class="btn-group variant-soft">
					{#each sizes as [value, label]}
						<input
							class="sr-only"
							type="radio"
							id="velikost_{value}"
							bind:group={$map_settings.velikost}
							{value}
						/>
						<label
							for="velikost_{value}"
							class="p-2 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
							class:variant-filled-primary={$map_settings.velikost == value}>{label}</label
						>
					{/each}
				</div>
			</SheetField>

			{#if $map_settings.velikost == 'custom'}
				<SheetField class="space-y-1" name="map_settings" keys={paper_keys}>
					<h4 slot="label" class="h4">Širina × višina (cm)</h4>
					<div class="flex items-center gap-2">
						<input
							class="input w-24 p-2"
							type="number"
							min="14"
							max={MAX_PAPER_CM[0]}
							step="0.1"
							aria-label="Širina papirja v cm"
							bind:value={$map_settings.custom_w_cm}
						/>
						×
						<input
							class="input w-24 p-2"
							type="number"
							min="10"
							max={MAX_PAPER_CM[0]}
							step="0.1"
							aria-label="Višina papirja v cm"
							bind:value={$map_settings.custom_h_cm}
						/>
					</div>
					{#if !custom_size_valid}
						<p class="text-error-500 text-sm">
							Širina mora biti vsaj 14 cm, višina vsaj 10 cm, papir največ A2 (42 × 59,4 cm).
						</p>
					{/if}
				</SheetField>
			{:else}
				<SheetField class="space-y-1" name="map_settings" keys={paper_keys}>
					<h4 slot="label" class="h4">Usmerjenost</h4>
					<div class="btn-group variant-soft">
						{#each orientations as [value, label, icon]}
							<input
								class="sr-only"
								type="radio"
								id="postavitev_{value}"
								bind:group={$map_settings.postavitev}
								{value}
							/>
							<label
								for="postavitev_{value}"
								class="p-2 flex items-center gap-1 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
								class:variant-filled-primary={$map_settings.postavitev == value}
								><iconify-icon {icon}></iconify-icon>{label}</label
							>
						{/each}
					</div>
				</SheetField>
			{/if}

			<SheetField class="space-y-1" name="map_settings" keys={['target_scale']}>
				<label slot="label" for="merilo"><h4 class="h4">Merilo</h4></label>
				<div class="flex items-center gap-2">
					1 :
					<input
						class="input w-32 p-2"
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
					{#each [5000, 10000, 15000, 20000, 25000, 50000] as m}<option value={m}></option>{/each}
				</datalist>
				{#if scale_error}
					<p class="text-error-500 text-sm">{scale_error}</p>
				{/if}
			</SheetField>

			<SheetField class="space-y-1" name="map_settings" keys={['layout']}>
				<h4 slot="label" class="h4">Položaj označb</h4>
				<div class="btn-group variant-soft">
					{#each layouts as [value, label, icon]}
						<input
							class="sr-only"
							type="radio"
							id="layout_{value}"
							bind:group={$map_settings.layout}
							{value}
						/>
						<label
							for="layout_{value}"
							class="p-2 flex items-center gap-1 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
							class:variant-filled-primary={$map_settings.layout == value}
							><iconify-icon {icon}></iconify-icon>{label}</label
						>
					{/each}
				</div>
			</SheetField>

			{#if $map_settings.layout == 'full_page'}
				<SheetField class="space-y-1" name="map_settings" keys={['box_corner']}>
					<h4 slot="label" class="h4">Položaj označb</h4>
					<div class="btn-group variant-soft">
						{#each corners as [value, label, icon]}
							<input
								class="sr-only"
								type="radio"
								id="box_corner_{value}"
								bind:group={$map_settings.box_corner}
								{value}
							/>
							<label
								for="box_corner_{value}"
								class="p-2 flex items-center h-10 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
								title={label}
								aria-label={label}
								class:variant-filled-primary={$map_settings.box_corner == value}
								><iconify-icon {icon}></iconify-icon></label
							>
						{/each}
					</div>
				</SheetField>
			{/if}
		</div>

		<SheetField class="space-y-1 mt-4" name="map_settings" keys={['map_center_n', 'map_center_e']}>
			<h4 slot="label" class="h4">
				Sredina karte <span class="text-sm font-normal opacity-70">WGS84</span>
			</h4>
			<div class="flex flex-wrap gap-x-4 gap-y-2">
				<label class="flex items-center gap-2"
					>Širina (lat)
					<input
						class="input w-36 p-2"
						type="number"
						step="any"
						value={$map_settings.map_center_n.toFixed(6)}
						on:change={(e) => set_center('map_center_n', e)}
					/>
				</label>
				<label class="flex items-center gap-2"
					>Dolžina (lon)
					<input
						class="input w-36 p-2"
						type="number"
						step="any"
						value={$map_settings.map_center_e.toFixed(6)}
						on:change={(e) => set_center('map_center_e', e)}
					/>
				</label>
			</div>
			<p class="text-sm opacity-70">
				Območje D96/TM: e {fmt_int($base_request.map_w)} – {fmt_int($base_request.map_e)} m, n {fmt_int(
					$base_request.map_s
				)} – {fmt_int($base_request.map_n)} m
			</p>
		</SheetField>
		{#if $sheets.length === 1}
			<div class="space-y-1 mt-4">
				<h4 class="h4">Večlistna karta</h4>
				<button
					type="button"
					class="flex items-center gap-1 p-2 rounded-token variant-soft"
					on:click={new_sheet}
					><iconify-icon icon="mdi:file-plus-outline"></iconify-icon>Dodaj list</button
				>
			</div>
		{/if}
	</svelte:fragment>
</AccordionItem>
