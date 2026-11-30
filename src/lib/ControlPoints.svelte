<script lang="ts">
	import { tick } from 'svelte';
	import { flip } from 'svelte/animate';
	import { Accordion, AccordionItem, SlideToggle } from '@skeletonlabs/skeleton';
	import MapPreview from '$lib/MapPreview.svelte';
	import SheetField from '$lib/SheetField.svelte';
	import { get_cp_name } from '$lib';
	import { ask } from '$lib/confirm';
	import { MAX_CP_NAME } from '$lib/api/dto';
	import { sheet_requests } from '$lib/map_settings';
	import { active_sheet, sheets } from '$lib/sheets';
	import { markings } from '$lib/markings';
	import {
		control_points,
		cp_settings,
		swap_cp,
		remove_cp,
		clear_cps,
		control_points_json,
		import_cps_file,
		type ControlPointsFile,
		sheet_range,
		drawn_span,
		draws_point
	} from '$lib/control_points';

	export let preview_correct: boolean;
	export let clear_preview: () => void;

	let update_preview: () => Promise<void>;

	$: cps_outside = $control_points.filter(({ options: { e, n } }) =>
		$sheet_requests.every((r) => e < r.map_w || e > r.map_e || n < r.map_s || n > r.map_n)
	);

	// The points the active sheet draws, all by default
	let range: [number, number];
	$: range = sheet_range($sheets[$active_sheet].cp_range, $control_points.length) ?? [
		0,
		$control_points.length - 1
	];
	$: span = drawn_span(range, $control_points);
	function set_range(end: 0 | 1, e: Event) {
		const r: [number, number] = [range[0], range[1]];
		r[end] = Number((e.target as HTMLSelectElement).value);
		if (r[0] > r[1]) r[1 - end] = r[end];
		$sheets[$active_sheet].cp_range = sheet_range(r, $control_points.length);
	}

	// An unconnected last point is the finish, its symbol follows its name
	function set_connect_next(i: number, connect_next: boolean) {
		$control_points = $control_points.map((cp, j) => {
			if (j !== i) return cp;
			const { kind } = cp.options;
			const last = i === $control_points.length - 1;
			const finish = last && (kind === 'circle' || kind === 'finish');
			return {
				...cp,
				options: {
					...cp.options,
					connect_next,
					kind: finish ? (connect_next ? 'circle' : 'finish') : kind
				}
			};
		});
	}

	const confirm_all = (what: string) =>
		ask(
			`Nastavim ${what} vsem ${$control_points.length} točkam?`,
			'Njihove lastne nastavitve se izgubijo.'
		);

	let import_error = '';
	async function load_cps_json(event: Event) {
		const input = event.target as HTMLInputElement;
		const file = input.files?.[0];
		input.value = ''; // So the same file can be imported again
		if (!file) return;

		import_error = '';
		let json: ControlPointsFile;
		try {
			json = JSON.parse(await file.text());
			if (!Array.isArray(json.cps)) throw new Error('manjka seznam točk (cps)');
		} catch (e) {
			import_error = `Datoteke ni mogoče uvoziti: ${(e as Error).message}`;
			return;
		}

		if (
			$control_points.length &&
			!(await ask('Uvozim kontrolne točke?', 'Uvoz zamenja obstoječe kontrolne točke.'))
		)
			return;
		import_cps_file(json);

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
										id="cp_name_shadow"
										label="Bela obroba imena KT"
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
										id="cp_center_dot"
										label="Pika v središču KT"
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
										id="cp_report"
										label="Ustvari poročilo KT"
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
									on:click={async () => {
										if (!(await confirm_all('vrsto'))) return;
										$control_points = $control_points.map((cp, i) => {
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
									>Nastavi vsem točkam <iconify-icon icon="mdi:check-all"></iconify-icon>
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
									on:click={async () => {
										if (!(await confirm_all('barvo'))) return;
										$control_points = $control_points.map((cp) => {
											cp.options.color = $cp_settings.default_color;
											return cp;
										});
									}}
									>Nastavi vsem točkam <iconify-icon icon="mdi:check-all"></iconify-icon>
								</button>
							</div>

							<div class="flex flex-row flex-wrap gap-2 items-center">
								<label for="cp_default_connect">Povezava z naslednjim:</label>
								<SlideToggle
									name="cp_default_connect"
									id="cp_default_connect"
									label="Povezava z naslednjim"
									rounded="rounded-none"
									size="sm"
									background="variant-soft"
									active="bg-primary-500"
									bind:checked={$cp_settings.default_connect}
								/>
								<button
									class="btn btn-sm variant-soft"
									on:click={async () => {
										if (!(await confirm_all('povezavo'))) return;
										$control_points = $control_points.map((cp) => {
											cp.options.connect_next = $cp_settings.default_connect;
											return cp;
										});
									}}
									>Nastavi vsem točkam <iconify-icon icon="mdi:check-all"></iconify-icon>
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
									on:click={async () => {
										if (!(await confirm_all('barvo povezave'))) return;
										$control_points = $control_points.map((cp) => {
											cp.options.color_line = $cp_settings.default_line_color;
											return cp;
										});
									}}
									>Nastavi vsem točkam <iconify-icon icon="mdi:check-all"></iconify-icon>
								</button>
							</div>

							{#if $sheets.length > 1}
								<hr class="!border-t-2" />

								<h5 class="h5">
									Večlistna karta <iconify-icon icon="mdi:file-multiple"></iconify-icon>
								</h5>

								<!-- The range needs points to choose from, the hint applies before them too -->
								<div
									class="flex flex-row flex-wrap gap-2 items-center"
									class:hidden={$control_points.length === 0}
								>
									<span>Točke na listu {$active_sheet + 1}: od</span>
									<select
										class="select variant-soft p-1 w-auto input"
										aria-label="Prva točka na listu"
										on:change={(e) => set_range(0, e)}
									>
										<!-- selected on each option: rebuilt options would otherwise show the first one inserted -->
										{#each $control_points as cp, i (cp.id)}
											<option value={i} selected={i === range[0]}
												>{get_cp_name(cp, $control_points)}</option
											>
										{/each}
									</select>
									<span>do</span>
									<select
										class="select variant-soft p-1 w-auto input"
										aria-label="Zadnja točka na listu"
										on:change={(e) => set_range(1, e)}
									>
										<!-- selected on each option: rebuilt options would otherwise show the first one inserted -->
										{#each $control_points as cp, i (cp.id)}
											<option value={i} selected={i === range[1]}
												>{get_cp_name(cp, $control_points)}</option
											>
										{/each}
									</select>
								</div>
								<p class="text-sm opacity-70">
									Kontrolne točke, njihov položaj in vrstni red so skupni vsem listom. Na listu {$active_sheet +
										1} se nariše del proge, izbran zgoraj (privzeto vsa proga). Ime, vrsto in barve točke
									lahko spremeniš samo na tem listu, drugi listi pa ostanejo nespremenjeni.
								</p>
							{/if}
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
			{#if cps_outside.length > 0}
				<p class="variant-soft-warning p-2 rounded-container-token">
					<iconify-icon icon="material-symbols:warning-outline"></iconify-icon>
					Izven območja karte: {cps_outside
						.map((cp) => get_cp_name(cp, $control_points))
						.join(', ')}. Premakni območje ali točke.
				</p>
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
										<h4
											slot="label"
											class="h4 whitespace-nowrap"
											class:opacity-40={!draws_point(i, cp_count, span)}
											title={!draws_point(i, cp_count, span)
												? `Na listu ${$active_sheet + 1} se ne nariše`
												: undefined}
										>
											<span style:color="gray">#{cp.id}</span>
											{get_cp_name(cp, $control_points)}
											<iconify-icon icon="mdi:map-marker"></iconify-icon>
										</h4>
									</SheetField>
									<div class="inline space-x-2 whitespace-nowrap">
										{#if !is_first}
											<button
												class="btn variant-filled-primary"
												aria-label="Premakni gor"
												title="Premakni gor"
												on:click|stopPropagation={() => swap_cp(i, i - 1)}
											>
												<iconify-icon icon="mdi:arrow-up"></iconify-icon>
											</button>
										{/if}
										{#if !is_last}
											<button
												class="btn variant-filled-primary"
												aria-label="Premakni dol"
												title="Premakni dol"
												on:click|stopPropagation={() => swap_cp(i, i + 1)}
											>
												<iconify-icon icon="mdi:arrow-down"></iconify-icon>
											</button>
										{/if}
										<button
											class="btn variant-filled-error"
											aria-label="Odstrani točko"
											title="Odstrani točko"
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
											maxlength={MAX_CP_NAME}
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
												id="cp_connect_next_{cp.id}"
												label="Povezava z naslednjim"
												checked={cp.options.connect_next}
												on:change={() => set_connect_next(i, !cp.options.connect_next)}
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
					<button
						class="btn variant-filled-error"
						on:click={async () =>
							(await ask(
								`Odstranim vse kontrolne točke (${$control_points.length})?`,
								'Tega ni mogoče razveljaviti.'
							)) && clear_cps()}
					>
						<iconify-icon icon="mdi:map-marker-remove-variant"></iconify-icon> Odstrani vse kontrolne
						točke
					</button>
					<!-- Izvozi json -->
					<button
						class="btn variant-filled-primary"
						on:click={() => {
							const json = control_points_json(
								$sheet_requests.map((r, j) => ({
									bounds: [r.map_w, r.map_s, r.map_e, r.map_n],
									cp_range: $sheets[j].cp_range
								}))
							);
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
