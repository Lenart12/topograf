<script lang="ts">
	import { get } from 'svelte/store';
	import {
		CP_STYLE_KEYS,
		FormatMapCreateRequest,
		POINT_STYLE_KEYS,
		SHEET_KEYS,
		type ControlPointsConfig
	} from '$lib/api/dto';
	import { control_points, control_points_config, cp_settings } from '$lib/control_points';
	import { markings, request_key } from '$lib/markings';
	import {
		map_settings,
		inside_border,
		reambulation_layers,
		sheet_requests
	} from '$lib/map_settings';
	import { sheets } from '$lib/sheets';
	import RequestProgressBar from '$lib/RequestProgressBar.svelte';

	let create_map_progress_id: string;

	let creating = false;
	let create_error = '';
	let created_map_id = '';
	let created_key = '';
	let created_at = '';
	$: stale = created_map_id !== '' && $request_key !== created_key;

	// Sheet i as a full request
	function sheet_fields(i: number) {
		const s = get(map_settings.all)[i];
		const m = get(markings.all)[i];
		return {
			...get(sheet_requests)[i],
			target_scale: s.target_scale,
			edge_wgs84: s.edge_wgs84,
			layout: s.layout,
			box_corner: s.box_corner,
			mag_north: s.mag_north,
			naslov1: m.naslov1,
			naslov2: m.naslov2,
			dodatno: m.dodatno,
			slikal: m.slikal,
			slikad: m.slikad,
			reambulation_layers: get(reambulation_layers.all)[i],
			control_points: control_points_config(get(cp_settings.all)[i], get(control_points.all)[i])
		};
	}

	// Sheets after the first as what they change from it, their own files under extra_sheets.<i>.<key>
	function extra_sheets() {
		const ss = get(sheets);
		if (ss.length === 1) return undefined;
		const a = sheet_fields(0);
		const files: [string, File][] = [];
		const json = ss.slice(1).map((sheet, j) => {
			const b = sheet_fields(j + 1);
			const o: Record<string, unknown> = {};
			for (const k of SHEET_KEYS) if (b[k] !== a[k]) o[k] = b[k];
			const prefix = `extra_sheets.${j}`;
			for (const k of ['slikal', 'slikad', 'reambulation_layers'] as const) {
				if (b[k] === a[k]) continue;
				o[k] = true;
				const list =
					k === 'reambulation_layers' ? [...(b[k] ?? [])] : [...(b[k] ?? [])].slice(0, 1);
				for (const f of list) files.push([`${prefix}.${k}`, f]);
			}
			const cp: Record<string, unknown> = {};
			for (const k of CP_STYLE_KEYS)
				if (b.control_points[k] !== a.control_points[k]) cp[k] = b.control_points[k];
			const cps: Record<number, Record<string, unknown>> = {};
			b.control_points.cps.forEach((p, i) => {
				const d: Record<string, unknown> = {};
				for (const k of POINT_STYLE_KEYS) if (p[k] !== a.control_points.cps[i][k]) d[k] = p[k];
				if (Object.keys(d).length) cps[i] = d;
			});
			if (Object.keys(cps).length) cp.cps = cps;
			if (Object.keys(cp).length) o.control_points = cp;
			if (sheet.cp_range) o.cp_range = sheet.cp_range;
			return o;
		});
		return { json: JSON.stringify(json), files };
	}

	async function get_map() {
		creating = true;
		create_error = '';
		const key = $request_key; // Changes made while the map is being made leave it stale
		try {
			const first = sheet_fields(0);
			const fd = FormatMapCreateRequest({
				...first,
				slikal: first.slikal?.[0],
				slikad: first.slikad?.[0],
				control_points: JSON.stringify(first.control_points satisfies ControlPointsConfig),
				cp_range: $sheets[0].cp_range,
				sheet_label: $sheets.length > 1 && !$map_settings.sheet_label ? false : undefined,
				extra_sheets: extra_sheets()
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
		class:variant-soft={created_map_id && !stale && !create_error}
		class:variant-soft-warning={stale || create_error}
		class:p-4={created_map_id || create_error}
	>
		{#if create_error}
			<p>
				<iconify-icon class="align-middle" icon="material-symbols:warning-outline"></iconify-icon>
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
				<button class="btn variant-filled-primary" disabled={!$inside_border} on:click={get_map}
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
