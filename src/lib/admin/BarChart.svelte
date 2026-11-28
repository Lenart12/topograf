<script lang="ts">
	import { onDestroy, onMount } from 'svelte';
	import { BarController, BarElement, CategoryScale, Chart, Legend, LinearScale, Tooltip } from 'chart.js';

	Chart.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip, Legend);

	export let labels: string[];
	export let series: { label: string; data: number[]; color: 'series' | 'critical' }[];
	export let horizontal = false;
	export let height = 260;

	let canvas: HTMLCanvasElement;
	let chart: Chart<'bar'> | undefined;
	let observer: MutationObserver;

	// Colours and font of the Skeleton theme, the text follows the light/dark mode
	function theme() {
		const root = getComputedStyle(document.body); // Skeleton theme tokens are set on <body data-theme>
		const own = getComputedStyle(canvas);
		const token = (name: string, alpha = 1) => `rgba(${root.getPropertyValue(name).trim().split(' ').join(', ')}, ${alpha})`;
		return {
			series: token('--color-primary-500'),
			critical: token('--color-error-500'),
			grid: token('--color-surface-500', 0.2),
			axis: token('--color-surface-500', 0.6),
			text: own.color,
			font: own.fontFamily
		};
	}

	function render(..._deps: unknown[]) {
		if (!canvas) return;
		chart?.destroy();
		const t = theme();
		Chart.defaults.font.family = t.font;
		const value_axis = { beginAtZero: true, stacked: true, ticks: { color: t.text, precision: 0 }, grid: { color: t.grid }, border: { color: t.axis } };
		const label_axis = { stacked: true, ticks: { color: t.text }, grid: { display: false }, border: { color: t.axis } };
		chart = new Chart(canvas, {
			type: 'bar',
			data: {
				labels,
				datasets: series.map((s) => ({
					label: s.label,
					data: s.data,
					backgroundColor: t[s.color],
					hoverBackgroundColor: t[s.color],
					maxBarThickness: 24,
					borderRadius: 4,
					borderSkipped: 'start'
				}))
			},
			options: {
				indexAxis: horizontal ? 'y' : 'x',
				maintainAspectRatio: false,
				animation: false,
				interaction: { mode: 'index', intersect: false },
				plugins: { legend: { display: series.length > 1, labels: { color: t.text, boxWidth: 12 } } },
				scales: horizontal ? { x: value_axis, y: label_axis } : { x: label_axis, y: value_axis }
			}
		});
	}
	$: render(canvas, labels, series, horizontal);

	onMount(() => {
		// Skeleton's light switch toggles the dark class on <html>
		observer = new MutationObserver(() => render());
		observer.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
	});
	onDestroy(() => {
		observer?.disconnect();
		chart?.destroy();
	});
</script>

<div class="relative w-full" style="height: {height}px">
	<canvas bind:this={canvas}></canvas>
</div>
