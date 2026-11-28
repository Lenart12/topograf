<script lang="ts">
	// Option buttons as in the map settings: a radio group styled as a btn-group
	export let name: string;
	export let options: [string | number, string][];
	export let value: string | number;
</script>

<div class="btn-group variant-soft flex-wrap items-stretch">
	{#each options as [v, label]}
		<input class="sr-only" type="radio" id="{name}_{v}" {name} bind:group={value} value={v} />
		<label for="{name}_{v}" class="p-2" class:variant-filled-primary={value === v}>{label}</label>
	{/each}
</div>
