<script lang="ts">
	import { AccordionItem } from '@skeletonlabs/skeleton';
	import { map_settings } from '$lib/map_settings';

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
	function set_center(key: 'map_center_n' | 'map_center_e', e: Event) {
		const input = e.target as HTMLInputElement;
		if (Number.isFinite(input.valueAsNumber)) $map_settings[key] = input.valueAsNumber;
		else input.value = $map_settings[key].toFixed(6);
	}

	$: custom_size_valid =
		$map_settings.custom_w_cm >= 14 &&
		$map_settings.custom_w_cm <= 100 &&
		$map_settings.custom_h_cm >= 10 &&
		$map_settings.custom_h_cm <= 100;
	$: area_known =
		$map_settings.map_e && $map_settings.map_n && $map_settings.map_s && $map_settings.map_w;
</script>

<AccordionItem open>
	<svelte:fragment slot="summary">
		<h3 class="h3">
			Postavitev <iconify-icon icon="material-symbols:resize"></iconify-icon>
		</h3>
	</svelte:fragment>
	<svelte:fragment slot="content">
		<div class="flex flex-wrap gap-x-8 gap-y-4">
			<div class="space-y-1">
				<h4 class="h4">Velikost</h4>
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
							class="p-2"
							class:variant-filled-primary={$map_settings.velikost == value}>{label}</label
						>
					{/each}
				</div>
			</div>

			{#if $map_settings.velikost == 'custom'}
				<div class="space-y-1">
					<h4 class="h4">Širina × višina (cm)</h4>
					<div class="flex items-center gap-2">
						<input
							class="input w-24 p-2"
							type="number"
							min="14"
							max="100"
							step="0.1"
							aria-label="Širina papirja v cm"
							bind:value={$map_settings.custom_w_cm}
						/>
						×
						<input
							class="input w-24 p-2"
							type="number"
							min="10"
							max="100"
							step="0.1"
							aria-label="Višina papirja v cm"
							bind:value={$map_settings.custom_h_cm}
						/>
					</div>
					{#if !custom_size_valid}
						<p class="text-error-500 text-sm">Širina mora biti 14–100 cm, višina 10–100 cm.</p>
					{/if}
				</div>
			{:else}
				<div class="space-y-1">
					<h4 class="h4">Postavitev karte</h4>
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
								class="p-2 flex items-center gap-1"
								class:variant-filled-primary={$map_settings.postavitev == value}
								><iconify-icon {icon}></iconify-icon>{label}</label
							>
						{/each}
					</div>
				</div>
			{/if}

			<div class="space-y-1">
				<label for="merilo"><h4 class="h4">Merilo</h4></label>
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
			</div>

			<div class="space-y-1">
				<h4 class="h4">Označbe</h4>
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
							class="p-2 flex items-center gap-1"
							class:variant-filled-primary={$map_settings.layout == value}
							><iconify-icon {icon}></iconify-icon>{label}</label
						>
					{/each}
				</div>
			</div>

			{#if $map_settings.layout == 'full_page'}
				<div class="space-y-1">
					<h4 class="h4">Položaj označb</h4>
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
								class="p-2 flex items-center h-10"
								title={label}
								aria-label={label}
								class:variant-filled-primary={$map_settings.box_corner == value}
								><iconify-icon {icon}></iconify-icon></label
							>
						{/each}
					</div>
				</div>
			{/if}
		</div>

		<div class="space-y-1 mt-4">
			<h4 class="h4">Sredina karte <span class="text-sm font-normal opacity-70">WGS84</span></h4>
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
			{#if area_known}
				<p class="text-sm opacity-70">
					Območje D96/TM: e {fmt_int($map_settings.map_w)} – {fmt_int($map_settings.map_e)} m, n {fmt_int(
						$map_settings.map_s
					)} – {fmt_int($map_settings.map_n)} m
				</p>
			{/if}
		</div>
	</svelte:fragment>
</AccordionItem>
