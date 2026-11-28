<script lang="ts">
	import type { ActionData } from './$types';

	export let form: ActionData;
</script>

<svelte:head>
	<title>Topograf - Administracija</title>
</svelte:head>

<main>
	<div class="container max-w-xl mx-auto p-0 md:p-8">
		<div class="card inline-block w-full px-0 pb-4 md:p-8">
			<div class="card-header">
				<h1 class="h1">Administracija</h1>
			</div>
			<form method="post" action="?/login" class="px-4 mt-4 space-y-4">
				{#if form?.message}
					<section class="card variant-soft-error p-4 flex items-center gap-2">
						<iconify-icon icon="mdi:alert-circle-outline" class="text-2xl"></iconify-icon>
						<p>{form.message}</p>
					</section>
				{/if}
				<div class="space-y-1">
					<label for="password"><h4 class="h4">Geslo</h4></label>
					<!-- svelte-ignore a11y-autofocus -->
					<input class="input p-2" id="password" type="password" name="password" autocomplete="current-password" required autofocus />
				</div>
				<button class="btn variant-filled-primary">
					Prijava <iconify-icon icon="mdi:login"></iconify-icon>
				</button>
			</form>
		</div>
	</div>
</main>
