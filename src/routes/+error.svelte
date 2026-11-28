<script lang="ts">
	import { page } from '$app/stores';

	// SvelteKit's own messages for unknown routes and uncaught errors are in English
	const defaults: Record<string, string> = {
		'Not Found': 'Stran ne obstaja',
		'Internal Error': 'Napaka na strežniku'
	};
	$: message = defaults[$page.error?.message ?? ''] ?? $page.error?.message;
</script>

<svelte:head>
	<title>Topograf - {$page.status}</title>
</svelte:head>

<main>
	<div class="container mx-auto p-0 md:p-8">
		<div class="card w-full p-4 md:p-8 space-y-4">
			<h1 class="h1">Prišlo je do napake!</h1>
			<section class="card variant-soft-error p-4 flex items-center gap-2">
				<iconify-icon icon="mdi:alert-circle-outline" class="text-2xl"></iconify-icon>
				<p>{$page.status}: {message}</p>
			</section>
			<a class="btn variant-filled-primary" href="/">
				Na začetno stran <iconify-icon icon="mdi:home"></iconify-icon>
			</a>
		</div>
	</div>
</main>
