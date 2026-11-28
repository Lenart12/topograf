<script lang="ts">
	import { page } from '$app/stores';

	$: path = $page.url.pathname;
</script>

<svelte:head>
	<meta name="robots" content="noindex" />
</svelte:head>

{#if path !== '/admin/login'}
	<nav class="container mx-auto px-4 md:px-8 pt-4 flex flex-wrap gap-2 items-center">
		<a class="btn btn-sm {path === '/admin' ? 'variant-filled-primary' : 'variant-soft'}" href="/admin">
			Pregled <iconify-icon icon="mdi:chart-bar"></iconify-icon>
		</a>
		<a class="btn btn-sm {path.startsWith('/admin/maps') ? 'variant-filled-primary' : 'variant-soft'}" href="/admin/maps">
			Karte <iconify-icon icon="mdi:map-search-outline"></iconify-icon>
		</a>
		<form method="post" action="/admin/login?/logout" class="ml-auto">
			<button class="btn btn-sm variant-soft">Odjava <iconify-icon icon="mdi:logout"></iconify-icon></button>
		</form>
	</nav>
{/if}
<slot />
