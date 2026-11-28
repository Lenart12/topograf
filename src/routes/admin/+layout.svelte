<script lang="ts">
	import { page } from '$app/stores';

	$: path = $page.url.pathname;
</script>

<svelte:head>
	<meta name="robots" content="noindex" />
</svelte:head>

{#if path === '/admin/login'}
	<slot />
{:else}
	<main>
		<div class="container mx-auto p-0 md:p-8">
			<div class="card inline-block w-full px-0 pb-4 md:p-8">
				<div class="card-header flex flex-wrap items-center gap-4">
					<h1 class="h1 mr-auto">Administracija</h1>
					<div class="btn-group variant-soft">
						<a href="/admin" class:variant-filled-primary={path === '/admin'}>
							Pregled <iconify-icon icon="mdi:chart-bar"></iconify-icon>
						</a>
						<a href="/admin/maps" class:variant-filled-primary={path.startsWith('/admin/maps')}>
							Karte <iconify-icon icon="mdi:map-search-outline"></iconify-icon>
						</a>
					</div>
					<form method="post" action="/admin/login?/logout">
						<button class="btn variant-soft">Odjava <iconify-icon icon="mdi:logout"></iconify-icon></button>
					</form>
				</div>
				<div class="px-4 mt-4 space-y-4">
					<slot />
				</div>
			</div>
		</div>
	</main>
{/if}
