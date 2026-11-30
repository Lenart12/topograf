<script lang="ts">
	export let files: FileList | undefined;
	export let id: string;
	export let accept: string;
	export let multiple = false;
	// A file shown in its main file's chip (a png's world file), removed with it
	export let sidecars = new Map<File, File>();

	let input: HTMLInputElement;
	// bind:files only reads the input, this also shows files set from code (restored from an existing map or removed)
	$: if (input) input.files = files ?? new DataTransfer().files;

	// By name, the order layers are drawn in (the last on top)
	$: shown = [...(files ?? [])]
		.filter((f) => ![...sidecars.values()].includes(f))
		.sort((a, b) => (a.name < b.name ? -1 : 1));

	function remove(...gone: (File | undefined)[]) {
		const dt = new DataTransfer();
		[...files!].forEach((f) => !gone.includes(f) && dt.items.add(f));
		files = dt.files.length ? dt.files : undefined;
	}

	// Another dialog adds to the files, a file with the same name is replaced (layers are matched by name)
	let add_input: HTMLInputElement;
	function add() {
		const added = [...add_input.files!];
		const dt = new DataTransfer();
		for (const f of [...(files ?? [])]
			.filter((f) => !added.some((a) => a.name === f.name))
			.concat(added))
			dt.items.add(f);
		files = dt.files;
		add_input.value = '';
	}
</script>

<div class="flex gap-1 items-center">
	<input class="input" {id} type="file" {accept} {multiple} bind:this={input} bind:files />
	{#if !multiple && files?.length}
		<button
			type="button"
			class="btn variant-filled-error self-stretch py-0"
			title="Odstrani"
			on:click={() => (files = undefined)}><iconify-icon icon="mdi:close"></iconify-icon></button
		>
	{/if}
	{#if multiple && files?.length}
		<input type="file" hidden {accept} multiple bind:this={add_input} on:change={add} />
		<button
			type="button"
			class="btn variant-filled-primary self-stretch py-0"
			title="Dodaj datoteke"
			on:click={() => add_input.click()}><iconify-icon icon="mdi:plus"></iconify-icon></button
		>
	{/if}
</div>
{#if multiple && files?.length}
	<div class="flex flex-wrap gap-1 mt-1">
		{#each shown as f}
			{@const side = sidecars.get(f)}
			<span class="chip variant-soft gap-1">
				<span
					>{f.name}
					{#if side}<span class="opacity-60" title={side.name}>.{side.name.split('.').pop()}</span
						>{/if}</span
				>
				<slot name="action" file={f} />
				<button
					type="button"
					class="flex hover:text-error-500"
					title="Odstrani"
					on:click={() => remove(f, side)}><iconify-icon icon="mdi:close"></iconify-icon></button
				>
			</span>
		{/each}
		{#if shown.length > 1}
			<button
				type="button"
				class="btn btn-sm variant-filled-error"
				on:click={() => (files = undefined)}
			>
				<iconify-icon icon="mdi:close"></iconify-icon> Odstrani vse
			</button>
		{/if}
	</div>
{/if}
