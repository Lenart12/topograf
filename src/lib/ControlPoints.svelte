<script lang="ts">
	import { tick } from 'svelte';
	import { flip } from 'svelte/animate';
	import { Accordion, AccordionItem, SlideToggle } from '@skeletonlabs/skeleton';
	import MapPreview from '$lib/MapPreview.svelte';
	import SheetField from '$lib/SheetField.svelte';
	import { get_cp_name } from '$lib';
	import { base_request, map_settings } from '$lib/map_settings';
	import { markings } from '$lib/markings';
	import proj4 from '$lib/proj';
	import type { ControlPointsConfig } from '$lib/api/dto';
	import {
		control_points,
		cp_settings,
		import_cps,
		swap_cp,
		remove_cp,
		clear_cps,
		control_points_json
	} from '$lib/control_points';

	export let preview_correct: boolean;
	export let clear_preview: () => void;

	let update_preview: () => Promise<void>;

	$: cps_outside = $control_points.filter(
		({ options: { e, n } }) =>
			e < $base_request.map_w ||
			e > $base_request.map_e ||
			n < $base_request.map_s ||
			n > $base_request.map_n
	).length;

	let import_error = '';
	async function load_cps_json(event: Event) {
		const input = event.target as HTMLInputElement;
		const file = input.files?.[0];
		input.value = ''; // So the same file can be imported again
		if (!file) return;

		import_error = '';
		let json: ControlPointsConfig;
		try {
			json = JSON.parse(await file.text());
			if (!Array.isArray(json.cps)) throw new Error('manjka seznam točk (cps)');
		} catch (e) {
			import_error = `Datoteke ni mogoče uvoziti: ${(e as Error).message}`;
			return;
		}

		if (json.bounds) {
			// Centre the area on the imported one, its size follows the current paper and scale
			const [w, s, e, n] = json.bounds;
			const [lon, lat] = proj4('EPSG:3794', 'EPSG:4326', [(w + e) / 2, (s + n) / 2]);
			$map_settings = { ...$map_settings, map_center_n: lat, map_center_e: lon };
		}
		import_cps(json);

		if (json.bounds) {
			await tick();
			update_preview().catch(() => {}); // Errors are shown by the preview itself
		}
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
		<MapPreview bind:preview_correct bind:update_preview bind:clear_preview />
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
							<SheetField
								class="flex flex-row flex-wrap gap-2 items-center"
								name="cp_settings"
								keys={['size']}
							>
								<label slot="label" for="control_points_size">Polmer kontrolnih točk (mm)</label>
								<input
									class="w-24 input variant-soft"
									id="control_points_size"
									type="number"
									step="0.5"
									bind:value={$cp_settings.size}
								/>
							</SheetField>

							<SheetField
								class="flex flex-row flex-wrap gap-2 items-center"
								name="cp_settings"
								keys={['font']}
							>
								<label slot="label" for="cp_font">Pisava imen KT</label>
								<select
									class="select variant-soft p-1 w-auto input"
									id="cp_font"
									bind:value={$cp_settings.font}
								>
									<option value="serif">Serif (Times New Roman)</option>
									<option value="sans">Sans serif (Arial)</option>
								</select>
							</SheetField>

							<div class="flex flex-row flex-wrap gap-2 items-center">
								<SheetField
									class="flex flex-row flex-wrap gap-2 items-center"
									name="cp_settings"
									keys={['name_shadow']}
								>
									<label slot="label" for="cp_name_shadow">Bela obroba imena KT</label>
									<SlideToggle
										name="cp_name_shadow"
										bind:checked={$cp_settings.name_shadow}
										rounded="rounded-none"
										size="sm"
										background="variant-soft"
										active="bg-primary-500"
									/>
								</SheetField>
							</div>

							<div class="flex flex-row flex-wrap gap-2 items-center">
								<SheetField
									class="flex flex-row flex-wrap gap-2 items-center"
									name="cp_settings"
									keys={['center_dot']}
								>
									<label slot="label" for="cp_center_dot">Pika v središču KT</label>
									<SlideToggle
										name="cp_center_dot"
										bind:checked={$cp_settings.center_dot}
										rounded="rounded-none"
										size="sm"
										background="variant-soft"
										active="bg-primary-500"
									/>
								</SheetField>
							</div>

							<SheetField
								class="flex flex-row flex-wrap gap-2 items-center"
								name="cp_settings"
								keys={['line_start_offset']}
							>
								<label slot="label" for="cp_line_start_offset">Razmik med povezavo in KT (mm)</label
								>
								<input
									class="w-24 input variant-soft"
									id="cp_line_start_offset"
									type="number"
									step="0.5"
									bind:value={$cp_settings.line_start_offset}
								/>
							</SheetField>

							<div class="flex flex-row flex-wrap gap-2 items-center">
								<div class="flex flex-row flex-wrap gap-2 items-center">
									<label for="cp_report">Ustvari poročilo KT</label>
									<SlideToggle
										name="cp_report"
										bind:checked={$cp_settings.report}
										rounded="rounded-none"
										size="sm"
										background="variant-soft"
										active="bg-primary-500"
									/>
								</div>
							</div>

							<hr class="!border-t-2" />

							<h5 class="h5">
								Nastavitve novih KT <iconify-icon icon="mdi:map-marker"></iconify-icon>
							</h5>

							<div class="flex flex-row flex-wrap gap-2 items-center">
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

							<div class="flex flex-row flex-wrap gap-2 items-center">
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

							<div class="flex flex-row flex-wrap gap-2 items-center">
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

							<div class="flex flex-row flex-wrap gap-2 items-center">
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
					{#if cps_outside > 0}
						<p class="variant-soft-warning p-2 rounded-container-token">
							<iconify-icon icon="material-symbols:warning-outline"></iconify-icon>
							Kontrolne točke izven območja karte: {cps_outside}. Premakni ali odstrani jih.
						</p>
					{/if}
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
									<SheetField name="control_points" item={cp.id} link={false}>
										<h4 slot="label" class="h4 whitespace-nowrap">
											<span style:color="gray">#{cp.id}</span>
											{get_cp_name(cp, $control_points)}
											<iconify-icon icon="mdi:map-marker"></iconify-icon>
										</h4>
									</SheetField>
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
									<div class="flex flex-row flex-wrap gap-2 items-center">
										<label for="cp_n_{cp.id}">N:</label>
										<input
											class="w-auto input variant-soft"
											id="cp_n_{cp.id}"
											type="number"
											step="any"
											bind:value={cp.options.n}
										/>
									</div>
									<div class="flex flex-row flex-wrap gap-2 items-center">
										<label for="cp_e_{cp.id}">E:</label>
										<input
											class="w-auto input variant-soft"
											id="cp_e_{cp.id}"
											type="number"
											step="any"
											bind:value={cp.options.e}
										/>
									</div>

									<SheetField
										class="flex flex-row flex-wrap gap-2 items-center"
										name="control_points"
										keys={['name']}
										item={cp.id}
									>
										<label slot="label" for="cp_name_{cp.id}">Ime:</label>
										<input
											class="flex-1 variant-soft p-1 w-auto input"
											id="cp_name_{cp.id}"
											type="text"
											placeholder={get_cp_name(cp, $control_points)}
											bind:value={cp.options.name}
										/>
									</SheetField>

									<SheetField
										class="flex flex-row flex-wrap gap-2 items-center"
										name="control_points"
										keys={['kind']}
										item={cp.id}
									>
										<label slot="label" for="cp_kind_{cp.id}">Vrsta:</label>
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
									</SheetField>

									{#if !['skip', 'point'].includes(cp.options.kind)}
										<SheetField
											class="flex flex-row flex-wrap gap-2 items-center"
											name="control_points"
											keys={['color']}
											item={cp.id}
										>
											<label slot="label" for="cp_color_{cp.id}">Barva:</label>
											<input
												class="input !rounded-full !h-6 !w-6"
												id="cp_color_{cp.id}"
												type="color"
												bind:value={cp.options.color}
											/>
										</SheetField>
									{/if}

									{#if cp.options.kind !== 'skip'}
										<SheetField
											class="flex flex-row flex-wrap gap-2 items-center"
											name="control_points"
											keys={['connect_next']}
											item={cp.id}
										>
											<label slot="label" for="cp_connect_next_{cp.id}"
												>Povezava z naslednjim:</label
											>
											<SlideToggle
												name="cp_connect_next_{cp.id}"
												bind:checked={cp.options.connect_next}
												rounded="rounded-none"
												size="sm"
												background="variant-soft"
												active="bg-primary-500"
											/>
										</SheetField>

										{#if cp.options.connect_next}
											<SheetField
												class="flex flex-row flex-wrap gap-2 items-center"
												name="control_points"
												keys={['color_line']}
												item={cp.id}
											>
												<label slot="label" for="cp_color_line_{cp.id}">Barva povezave:</label>
												<input
													class="input !rounded-full !h-6 !w-6"
													id="cp_color_line_{cp.id}"
													type="color"
													bind:value={cp.options.color_line}
												/>
											</SheetField>
										{/if}
									{/if}
								</div>
							</svelte:fragment>
						</AccordionItem>
					</div>
				{/each}
			</Accordion>
			<div class="flex flex-row flex-wrap gap-2 items-center">
				{#if $control_points.length > 0}
					<button class="btn variant-filled-error" on:click={clear_cps}>
						<iconify-icon icon="mdi:map-marker-remove-variant"></iconify-icon> Odstrani vse kontrolne
						točke
					</button>
					<!-- Izvozi json -->
					<button
						class="btn variant-filled-primary"
						on:click={() => {
							const json = control_points_json([
								$base_request.map_w,
								$base_request.map_s,
								$base_request.map_e,
								$base_request.map_n
							]);
							const blob = new Blob([json], { type: 'application/json' });
							const url = URL.createObjectURL(blob);
							const a = document.createElement('a');
							a.href = url;
							a.download = `kt_${$markings.naslov1.replace(/[^a-zA-Z0-9À-ž]/gi, '_')}.json`;
							a.click();
							URL.revokeObjectURL(url);
						}}
					>
						<iconify-icon icon="mdi:file-download"></iconify-icon> Izvozi JSON
					</button>
				{/if}
				<input
					id="import_control_points"
					class="sr-only peer"
					type="file"
					accept="application/json"
					on:change={load_cps_json}
				/>
				<label
					for="import_control_points"
					class="btn variant-filled-primary peer-focus-visible:ring-2 peer-focus-visible:ring-primary-300"
				>
					<iconify-icon icon="mdi:file-upload"></iconify-icon> Uvozi JSON
				</label>
			</div>
			{#if import_error}
				<p class="variant-soft-error p-2 rounded-container-token">{import_error}</p>
			{/if}
		</div>
	</svelte:fragment>
</AccordionItem>
