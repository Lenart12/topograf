<script lang="ts" context="module">
	export const sheets_label = (n: number) =>
		`${n} ${n === 2 ? 'lista' : n < 5 ? 'listi' : 'listov'}`;
	export const BADGE_CLASS =
		'badge variant-filled-primary absolute top-2 right-2 gap-1 pointer-events-none';
</script>

<script lang="ts">
	// Over a map's thumbnail (in a relative box), which only shows sheet 1
	export let count: number | undefined;
</script>

{#if count && count > 1}
	<span class={BADGE_CLASS} title="Predogled kaže list 1">
		<iconify-icon icon="mdi:file-multiple"></iconify-icon>{sheets_label(count)}
	</span>
{/if}
