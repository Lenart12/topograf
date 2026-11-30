<script lang="ts">
	import { AccordionItem, SlideToggle } from '@skeletonlabs/skeleton';
	import { onDestroy } from 'svelte';
	import { map_settings } from '$lib/map_settings';
	import SheetField from '$lib/SheetField.svelte';
	import { GRID_STEPS, grid_step_name } from '$lib/api/dto';

	// Applied on release, so dragging does not request a preview for every step
	let pas_mix: number;
	// Also when set from code, e.g. editing an existing map
	onDestroy(map_settings.subscribe((s) => (pas_mix = s.pas_mix)));

	$: raster_managed_epsg = $map_settings.raster_type === 'dtk25';
</script>

<AccordionItem>
	<svelte:fragment slot="summary">
		<h3 class="h3">
			Napredne nastavitve <iconify-icon icon="material-symbols:settings-outline"></iconify-icon>
		</h3>
	</svelte:fragment>
	<svelte:fragment slot="content">
		<div class="space-y-2">
			<SheetField class="space-y-2" name="map_settings" keys={['raster_type']}>
				<label slot="label" for="raster_layer">
					<h3 class="h3">Rasterski sloj</h3>
				</label>
				<div class="btn-group variant-soft flex-wrap items-stretch">
					<input
						class="sr-only"
						type="radio"
						id="raster_dtk50"
						bind:group={$map_settings.raster_type}
						value="dtk50"
					/>
					<label
						for="raster_dtk50"
						class="p-2 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
						class:variant-filled-primary={$map_settings.raster_type == 'dtk50'}
						>DTK50 (2017-2025)</label
					>

					<input
						class="sr-only"
						type="radio"
						id="raster_dtk25"
						bind:group={$map_settings.raster_type}
						value="dtk25"
					/>
					<label
						for="raster_dtk25"
						class="p-2 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
						class:variant-filled-primary={$map_settings.raster_type == 'dtk25'}>DTK25 (1996)</label
					>

					<input
						class="sr-only"
						type="radio"
						id="raster_dtk10"
						bind:group={$map_settings.raster_type}
						value="dtk10"
					/>
					<label
						for="raster_dtk10"
						class="p-2 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
						class:variant-filled-primary={$map_settings.raster_type == 'dtk10'}>DTK10 (1994)</label
					>

					<input
						class="sr-only"
						type="radio"
						id="raster_dtk5"
						bind:group={$map_settings.raster_type}
						value="dtk5"
					/>
					<label
						for="raster_dtk5"
						class="p-2 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
						class:variant-filled-primary={$map_settings.raster_type == 'dtk5'}>DTK5 (1994)</label
					>

					<input
						class="sr-only"
						type="radio"
						id="raster_pas"
						bind:group={$map_settings.raster_type}
						value="pas"
					/>
					<label
						for="raster_pas"
						class="p-2 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
						class:variant-filled-primary={$map_settings.raster_type == 'pas'}
						>Lidar senčenje (PAS)</label
					>

					<input
						class="sr-only"
						type="radio"
						id="raster_pof"
						bind:group={$map_settings.raster_type}
						value="pof"
					/>
					<label
						for="raster_pof"
						class="p-2 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
						class:variant-filled-primary={$map_settings.raster_type == 'pof'}>Ortofoto (POF)</label
					>

					<input
						class="sr-only"
						type="radio"
						id="raster_otm"
						bind:group={$map_settings.raster_type}
						value="otm"
					/>
					<label
						for="raster_otm"
						class="p-2 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
						class:variant-filled-primary={$map_settings.raster_type == 'otm'}>OpenTopoMap</label
					>

					<input
						class="sr-only"
						type="radio"
						id="raster_osm"
						bind:group={$map_settings.raster_type}
						value="osm"
					/>
					<label
						for="raster_osm"
						class="p-2 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
						class:variant-filled-primary={$map_settings.raster_type == 'osm'}>OpenStreetMap</label
					>

					<input
						class="sr-only"
						type="radio"
						id="raster_brez"
						bind:group={$map_settings.raster_type}
						value=""
					/>
					<label
						for="raster_brez"
						class="p-2 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
						class:variant-filled-primary={$map_settings.raster_type == ''}>Brez</label
					>
				</div>
			</SheetField>

			{#if $map_settings.raster_type === 'osm' || $map_settings.raster_type === 'otm'}
				<SheetField class="space-y-2" name="map_settings" keys={['zoom_adjust']}>
					<label slot="label" for="zoom_adjust">
						<h3 class="h3">Nivo podrobnosti</h3>
					</label>
					<div class="card p-4">
						<p>
							<iconify-icon icon="material-symbols:info-outline"></iconify-icon>
							Ta nastavitev vpliva na nivo podrobnosti karte. Z večjim nivojem podrobnosti je vidnih
							več podatkov, vendar postanejo manjši, oz. manj berljivi. Podobno kot približevanje na
							spletnih zemljevidih.
						</p>
					</div>
					<div class="btn-group variant-soft flex-wrap items-stretch">
						<input
							class="sr-only"
							type="radio"
							id="zoom_adjust_0"
							bind:group={$map_settings.zoom_adjust}
							value={0}
						/>
						<label
							for="zoom_adjust_0"
							class="p-2 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
							class:variant-filled-primary={$map_settings.zoom_adjust == 0}>Navadno</label
						>
						<input
							class="sr-only"
							type="radio"
							id="zoom_adjust_1"
							bind:group={$map_settings.zoom_adjust}
							value={1}
						/>
						<label
							for="zoom_adjust_1"
							class="p-2 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
							class:variant-filled-primary={$map_settings.zoom_adjust == 1}>Bolj natančno</label
						>
						<input
							class="sr-only"
							type="radio"
							id="zoom_adjust--1"
							bind:group={$map_settings.zoom_adjust}
							value={-1}
						/>
						<label
							for="zoom_adjust--1"
							class="p-2 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
							class:variant-filled-primary={$map_settings.zoom_adjust == -1}>Manj natančno</label
						>
					</div>
				</SheetField>
			{/if}

			{#if $map_settings.raster_type === 'dtk5' || $map_settings.raster_type === 'dtk10'}
				<div class="card p-4">
					<p>
						<iconify-icon icon="material-symbols:warning-outline"></iconify-icon>
						Ta sloj ne pokriva celotnega območja Slovenije, zato na nekaterih območjih izdelava karte
						ne bo mogoča.
					</p>
				</div>
			{/if}

			<SheetField class="space-y-2" name="map_settings" keys={['epsg']}>
				<h3 slot="label" class="h3">Koordinatni sistemi</h3>
				{#if !raster_managed_epsg}
					<div>
						<label for="epsg">Koordinatni sistem karte</label>
						<div class="btn-group variant-soft flex-wrap items-stretch">
							<input
								class="sr-only"
								type="radio"
								id="epsg_d96_tm"
								bind:group={$map_settings.epsg}
								value="EPSG:3794"
							/>
							<label
								for="epsg_d96_tm"
								class="p-2 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
								class:variant-filled-primary={$map_settings.epsg == 'EPSG:3794'}
								>D96/TM (EPSG:3794)</label
							>
							<input
								class="sr-only"
								type="radio"
								id="epsg_d48_gk"
								bind:group={$map_settings.epsg}
								value="EPSG:3912"
							/>
							<label
								for="epsg_d48_gk"
								class="p-2 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
								class:variant-filled-primary={$map_settings.epsg == 'EPSG:3912'}
								>D48/GK (EPSG:3912)</label
							>
							<input
								class="sr-only"
								type="radio"
								id="epsg_slovenia_1996"
								bind:group={$map_settings.epsg}
								value="EPSG:8687"
							/>
							<label
								for="epsg_slovenia_1996"
								class="p-2 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
								class:variant-filled-primary={$map_settings.epsg == 'EPSG:8687'}
								>Slovenia 1996 / UTM zone 33N (EPSG:8687)</label
							>
							<input
								class="sr-only"
								type="radio"
								id="epsg_wgs_84"
								bind:group={$map_settings.epsg}
								value="EPSG:32633"
							/>
							<label
								for="epsg_wgs_84"
								class="p-2 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
								class:variant-filled-primary={$map_settings.epsg == 'EPSG:32633'}
								>WGS 84 / UTM zone 33N (EPSG:32633)</label
							>
							<input
								class="sr-only"
								type="radio"
								id="epsg_brez"
								bind:group={$map_settings.epsg}
								value="Brez"
							/>
							<label
								for="epsg_brez"
								class="p-2 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
								class:variant-filled-primary={$map_settings.epsg == 'Brez'}>Brez</label
							>
						</div>
					</div>
				{:else}
					<p>Ko je izbran DTK25, je koordinatni sistem karte vedno D48/GK (EPSG:3912) z mrežo 1 km</p>
				{/if}
			</SheetField>

			{#if !raster_managed_epsg && $map_settings.epsg !== 'Brez'}
				<SheetField class="space-y-2" name="map_settings" keys={['grid_step']}>
					<h3 slot="label" class="h3">Razmik mreže</h3>
					<div class="btn-group variant-soft flex-wrap items-stretch">
						{#each GRID_STEPS as step}
							<input
								class="sr-only"
								type="radio"
								id="grid_step_{step}"
								bind:group={$map_settings.grid_step}
								value={step}
							/>
							<label
								for="grid_step_{step}"
								class="p-2 [input:focus-visible+&]:ring-2 [input:focus-visible+&]:ring-primary-300"
								class:variant-filled-primary={$map_settings.grid_step == step}
								>{grid_step_name(step)}</label
							>
						{/each}
					</div>
				</SheetField>
			{/if}

			<SheetField class="space-y-2" name="map_settings" keys={['edge_wgs84']}>
				<h3 slot="label" class="h3">WGS84 na robu</h3>
				<div>
					<label for="edge_wgs84">
						<p>
							WGS84 koordinatni sistem na robu {$map_settings.edge_wgs84
								? 'vklopljen'
								: 'izklopljen'}
						</p>
						<div>
							<SlideToggle
								name="edge_wgs84"
								label="WGS84 na robu"
								bind:checked={$map_settings.edge_wgs84}
								rounded="rounded-none"
								size="sm"
								active="bg-primary-500"
							/>
						</div>
					</label>
				</div>
			</SheetField>

			<SheetField class="space-y-2" name="map_settings" keys={['mag_north']}>
				<h3 slot="label" class="h3">Magnetni sever</h3>
				<div>
					<label for="mag_north">
						<p>
							Črte proti magnetnemu severu {$map_settings.mag_north ? 'vklopljene' : 'izklopljene'}
						</p>
						<div>
							<SlideToggle
								name="mag_north"
								label="Magnetni sever"
								bind:checked={$map_settings.mag_north}
								rounded="rounded-none"
								size="sm"
								active="bg-primary-500"
							/>
						</div>
					</label>
				</div>
			</SheetField>

			{#if $map_settings.raster_type !== 'pas'}
				<SheetField class="space-y-2" name="map_settings" keys={['pas_mix_on', 'pas_mix']}>
					<h3 slot="label" class="h3">Mešanje lidar senčenja</h3>
					<div>
						<label for="pas_mix_on">
							<p>
								Mešanje sloja lidar senčenja z rasterskim slojem {$map_settings.pas_mix_on
									? 'vklopljeno'
									: 'izklopljeno'}
							</p>
							<div>
								<SlideToggle
									name="pas_mix_on"
									label="Mešanje lidar senčenja"
									bind:checked={$map_settings.pas_mix_on}
									rounded="rounded-none"
									size="sm"
									active="bg-primary-500"
								/>
							</div>
						</label>
					</div>
					{#if $map_settings.pas_mix_on}
						<p class="text-sm">
							Poudari relief tako, da se rasterski sloj osenči z lidar senčenjem. Pri 100 % so sence
							enako temne kot na samem sloju PAS, pri nižjih vrednostih pa sorazmerno svetlejše.
						</p>
						<div class="flex flex-row gap-4 items-center">
							<input
								class="flex-1"
								id="pas_mix"
								type="range"
								min="5"
								max="100"
								step="5"
								bind:value={pas_mix}
								on:change={() => ($map_settings.pas_mix = pas_mix)}
							/>
							<span class="w-12 text-right">{pas_mix} %</span>
						</div>
					{/if}
				</SheetField>
			{/if}
		</div>
	</svelte:fragment>
</AccordionItem>
