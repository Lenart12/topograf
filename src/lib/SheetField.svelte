<script lang="ts">
	import { active_sheet, is_overridden, promote, revert, sheets } from '$lib/sheets';

	// A setting on sheets 2+: a link icon while it follows sheet 1, a revert button once it has its own value
	export let name: string; // store name
	export let keys: string[] | undefined = undefined; // the store's keys this field edits, none for a single value
	export let item: number | undefined = undefined; // control point id, for its own keys
	export let link = true; // the link icon while it follows sheet 1
	let klass = '';
	export { klass as class };

	$: overridden = $active_sheet > 0 && is_overridden($sheets[$active_sheet], name, keys, item);
	$: inherited = $active_sheet > 0 && !overridden;
	// On sheet 1: the sheets that have their own value
	$: own =
		$active_sheet === 0
			? $sheets.flatMap((s, j) => (j > 0 && is_overridden(s, name, keys, item) ? [j + 1] : []))
			: [];
</script>

<div class="group/sheet {klass}">
	<div class="flex items-center gap-1">
		<slot name="label" />
		{#if inherited && link}
			<iconify-icon
				class="opacity-70"
				icon="mdi:link-variant"
				title="Sledi listu 1"
				aria-label="Sledi listu 1"
			></iconify-icon>
		{:else if own.length}
			<span
				class="flex items-center gap-0.5 text-xs opacity-70"
				title="Spremenjeno na listu {own.join(', ')}"
				aria-label="Spremenjeno na listu {own.join(', ')}"
				><iconify-icon icon="mdi:pencil"></iconify-icon>{own.length < $sheets.length - 1
					? own.join(', ')
					: ''}</span
			>
		{:else if overridden}
			<button
				type="button"
				class="flex hover:text-primary-500"
				title="Nazaj na vrednost lista 1"
				aria-label="Nazaj na vrednost lista 1"
				on:click|stopPropagation={() => revert(name, keys, item)}
				><iconify-icon icon="mdi:restore"></iconify-icon></button
			>
			<!-- Shown on hover, always where there is no hover -->
			<button
				type="button"
				class="flex opacity-0 group-hover/sheet:opacity-100 focus-visible:opacity-100 [@media(hover:none)]:opacity-100 hover:text-primary-500"
				title="Naj ta vrednost velja za list 1 in liste, ki mu sledijo"
				aria-label="Naj ta vrednost velja za list 1 in liste, ki mu sledijo"
				on:click|stopPropagation={() => promote(name, keys, item)}
				><iconify-icon icon="mdi:arrow-collapse-left"></iconify-icon></button
			>
		{/if}
	</div>
	<slot />
</div>
