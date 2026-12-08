<script lang="ts">
	export let length: number;
	export let limit: number;
	$: too_long = length > 2 * limit;
</script>

{#if length > limit}
	<p
		class="{too_long
			? 'variant-soft-error'
			: 'variant-soft-warning'} p-2 mt-2 rounded-container-token"
	>
		<iconify-icon class="align-middle" icon="material-symbols:warning-outline"></iconify-icon>
		{limit === 0
			? 'Pri teh nastavitvah pod karto ni prostora za to vrstico.'
			: too_long
				? `Predolgo (največ ${2 * limit} znakov).`
				: `Daljše od običajnih ${limit} znakov, zato bo pisava mogoče manjša.`}
	</p>
{/if}
