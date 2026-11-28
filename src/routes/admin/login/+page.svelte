<script lang="ts">
	import type { ActionData } from './$types';

	export let form: ActionData;
</script>

<svelte:head>
	<title>Topograf - Administracija</title>
</svelte:head>

<main class="container mx-auto p-4 md:p-8 flex justify-center">
	<form method="post" action="?/login" class="card w-full max-w-sm p-4 md:p-8 space-y-4">
		<h1 class="h2">Administracija</h1>
		{#if form?.message}
			<section class="card variant-soft-error p-3 flex items-center gap-2">
				<iconify-icon icon="mdi:alert-circle-outline" class="text-xl"></iconify-icon>
				<p>{form.message}</p>
			</section>
		{/if}
		<label class="label">
			<span>Geslo</span>
			<!-- svelte-ignore a11y-autofocus -->
			<input class="input" type="password" name="password" autocomplete="current-password" required autofocus />
		</label>
		<button class="btn variant-filled-primary w-full">
			Prijava <iconify-icon icon="mdi:login"></iconify-icon>
		</button>
	</form>
</main>
