<script lang="ts">
	import { tick } from 'svelte';
	import { flip } from 'svelte/animate';
	import { Accordion, AccordionItem, SlideToggle } from '@skeletonlabs/skeleton';
	import MapPreview from '$lib/MapPreview.svelte';
	import { get_cp_name } from '$lib';
	import type { RasterType } from '$lib/api/dto';
	import {
		control_points,
		cp_settings,
		add_cp,
		swap_cp,
		remove_cp,
		clear_cps,
		control_points_json
	} from '$lib/control_points';

	export let map_w: number;
	export let map_s: number;
	export let map_e: number;
	export let map_n: number;
	export let epsg: string;
	export let raster_type: RasterType;
	export let zoom_adjust: number;
	export let map_size_w_m: number;
	export let map_size_h_m: number;
	export let inside_border: boolean;
	export let preview_correct: boolean;
	export let clear_preview: () => void;
	export let naslov1: string;

	let update_preview: () => Promise<void>;

	async function load_cps_json(event: Event) {
		const input = event.target as HTMLInputElement;
		if (!input.files || input.files.length === 0) return;

		const json = JSON.parse(await input.files[0].text());

		if (json.bounds) {
			[map_w, map_s, map_e, map_n] = json.bounds;
			await tick();
			await update_preview();
		}

		$cp_settings.size = json.cp_size * 1000;
		clear_cps();
		for (const cp of json.cps) add_cp(cp);
	}
</script>

<!-- Whole AccordionItem lives here: Skeleton unmounts closed content -->
<AccordionItem>
	<svelte:fragment slot="summary">
		<h3 class="h3">
			Kontrolne točke <iconify-icon icon="mdi:map-marker-multiple-outline"></iconify-icon>
		</h3>
	</svelte:fragment>
	<svelte:fragment slot="content">
		<MapPreview
			{map_w}
			{map_s}
			{map_e}
			{map_n}
			{epsg}
			{raster_type}
			{zoom_adjust}
			{map_size_w_m}
			{map_size_h_m}
			{inside_border}
			bind:preview_correct
			bind:update_preview
			bind:clear_preview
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
									bind:value={$cp_settings.size}
								/>
							</div>

							<div class="flex flex-row gap-2">
								<label for="cp_font">Pisava imen KT</label>
								<select
									class="select variant-soft p-1 w-auto input"
									id="cp_font"
									bind:value={$cp_settings.font}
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
										bind:checked={$cp_settings.name_shadow}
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
										bind:checked={$cp_settings.center_dot}
										rounded="rounded-none"
										size="sm"
										background="variant-soft"
										active="bg-primary-500"
									/>
								</div>
							</div>

							<div class="flex flex-row gap-2">
								<label for="cp_line_start_offset">Razmik med povezavo in KT (mm)</label>
								<input
									class="w-auto input variant-soft"
									id="cp_line_start_offset"
									type="number"
									step="0.5"
									bind:value={$cp_settings.line_start_offset}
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
									bind:value={$cp_settings.default_kind}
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
										$control_points = $control_points.map((cp, i) => {
											// @ts-expect-error converting from string to Kind
											cp.options.kind =
												$cp_settings.default_kind == 'auto'
													? i == 0
														? 'directed_triangle'
														: i == $control_points.length - 1 && !cp.options.connect_next
															? 'finish'
															: 'circle'
													: $cp_settings.default_kind;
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
									bind:value={$cp_settings.default_color}
								/>
								<button
									class="btn btn-sm variant-soft"
									on:click={() => {
										$control_points = $control_points.map((cp) => {
											cp.options.color = $cp_settings.default_color;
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
									bind:checked={$cp_settings.default_connect}
								/>
								<button
									class="btn btn-sm variant-soft"
									on:click={() => {
										$control_points = $control_points.map((cp) => {
											cp.options.connect_next = $cp_settings.default_connect;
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
									bind:value={$cp_settings.default_line_color}
								/>
								<button
									class="btn btn-sm variant-soft"
									on:click={() => {
										$control_points = $control_points.map((cp) => {
											cp.options.color_line = $cp_settings.default_line_color;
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

			{#if $control_points.length === 0}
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
				{#each $control_points as cp, i (cp.id)}
					{@const cp_count = $control_points.length}
					{@const is_first = i === 0}
					{@const is_last = i === cp_count - 1}
					<div animate:flip={{ delay: 0, duration: 300 }}>
						<AccordionItem>
							<svelte:fragment slot="summary">
								<div class="flex justify-between flex-wrap">
									<h4 class="h4 whitespace-nowrap">
										<span style:color="gray">#{cp.id}</span>
										{get_cp_name(cp, $control_points)}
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
											on:click|stopPropagation={() => remove_cp(i)}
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
											placeholder={get_cp_name(cp, $control_points)}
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
				{#if $control_points.length > 0}
					<button class="btn variant-filled-error" on:click={clear_cps}>
						<iconify-icon icon="mdi:map-marker-remove-variant"></iconify-icon> Odstrani vse kontrolne
						točke
					</button>
					<!-- Izvozi json -->
					<button
						class="btn variant-filled-primary"
						on:click={() => {
							const json = control_points_json([map_w, map_s, map_e, map_n]);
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
					on:change={load_cps_json}
				/>
				<label for="import_control_points" class="btn variant-filled-primary">
					<iconify-icon icon="mdi:file-upload"></iconify-icon> Uvozi JSON
				</label>
			</div>
		</div>
	</svelte:fragment>
</AccordionItem>
