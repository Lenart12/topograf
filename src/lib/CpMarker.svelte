<script lang="ts">
	import type { ControlPointOptions } from './api/dto';

	export let options: ControlPointOptions;
	export let name: string;
	export let rotation: number;
	export let center_dot: boolean;
</script>

<div class="kt-marker">
	<svg width="3.5em" viewBox="-14 -14 28 28" xmlns="http://www.w3.org/2000/svg">
		{#if options.kind === 'circle'}
			<circle r="9" fill="none" stroke={options.color} stroke-width="2" />
			{#if center_dot}<circle r="1.5" fill={options.color} />{/if}
		{:else if options.kind === 'triangle' || options.kind === 'directed_triangle'}
			<polygon
				transform="rotate({rotation})"
				points="0,-12.5 10.8,6.25 -10.8,6.25"
				fill="none"
				stroke={options.color}
				stroke-width="2"
			/>
			{#if center_dot}<circle r="1.5" fill={options.color} />{/if}
		{:else if options.kind === 'finish'}
			<circle r="7.2" fill="none" stroke={options.color} stroke-width="2" />
			<circle r="10.8" fill="none" stroke={options.color} stroke-width="2" />
			{#if center_dot}<circle r="1.5" fill={options.color} />{/if}
		{:else if options.kind === 'dot'}
			<circle r="2.5" fill={options.color} />
		{:else if options.kind === 'point'}
			<!-- Not printed, the lines meet here; small joint so it can be dragged -->
			<circle r="2" fill={options.color_line} />
		{:else}
			<!-- Not printed, together with its lines; faded so it can still be edited -->
			<circle
				r="9"
				fill="none"
				stroke={options.color}
				stroke-width="2"
				stroke-dasharray="3 3"
				opacity="0.5"
			/>
		{/if}
	</svg>
	<span class="kt-label whitespace-nowrap" class:opacity-50={options.kind === 'skip'}>{name}</span>
</div>

<style>
	.kt-marker {
		position: absolute;
		transform: translate(-50%, -50%);
	}

	.kt-marker svg {
		display: block;
		filter: drop-shadow(0 0 1px white);
	}

	.kt-label {
		position: absolute;
		top: 60%;
		left: 85%;
		color: white;
		text-shadow: 0 0 0.3em black;
	}
</style>
