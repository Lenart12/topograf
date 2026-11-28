<script lang="ts">
	export let files: FileList | undefined;
	export let id: string;
	export let accept: string;
	export let multiple = false;

	let input: HTMLInputElement;
	// bind:files only reads the input, this also shows files set from code (restored from an existing map or removed)
	$: if (input) input.files = files ?? new DataTransfer().files;

	function remove(i: number) {
		const dt = new DataTransfer();
		[...files!].forEach((f, j) => j !== i && dt.items.add(f));
		files = dt.files.length ? dt.files : undefined;
	}
</script>

<input class="input" {id} type="file" {accept} {multiple} bind:this={input} bind:files />
{#if files?.length}
	<div class="flex flex-wrap gap-1 mt-1">
		{#each files as f, i}
			<button type="button" class="chip variant-soft" title="Odstrani" on:click={() => remove(i)}>
				<span>{f.name}</span><iconify-icon icon="mdi:close"></iconify-icon>
			</button>
		{/each}
		{#if files.length > 1}
			<button type="button" class="chip variant-soft-error" on:click={() => (files = undefined)}>
				<span>Odstrani vse</span><iconify-icon icon="mdi:close"></iconify-icon>
			</button>
		{/if}
	</div>
{/if}
