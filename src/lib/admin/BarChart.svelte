<script lang="ts">
	import { onDestroy, onMount } from 'svelte';
	import { BarController, BarElement, CategoryScale, Chart, Legend, LinearScale, Tooltip } from 'chart.js';

	Chart.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip, Legend);

	export let labels: string[];
	export let series: { label: string; data: number[]; color: 'series' | 'critical' }[];
	export let horizontal = false;
	export let height = 260;

	// Validated reference palette (dataviz skill), stepped separately for each mode
	const THEMES = {
		light: { series: '#257de0', critical: '#dc3c3d', text: '#666666', grid: '#e7e7e7', axis: '#c2c2c2' },
		dark: { series: '#338ced', critical: '#dc3c3d', text: '#9c9c9c', grid: '#303030', axis: '#474747' }
	};

	let canvas: HTMLCanvasElement;
	let chart: Chart<'bar'> | undefined;
	let dark = true;
	let observer: MutationObserver;

	function render(..._deps: unknown[]) {
		if (!canvas) return;
		chart?.destroy();
		const t = THEMES[dark ? 'dark' : 'light'];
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
		const update = () => {
			dark = document.documentElement.classList.contains('dark');
			render();
		};
		observer = new MutationObserver(update);
		observer.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
		update();
	});
	onDestroy(() => {
		observer?.disconnect();
		chart?.destroy();
	});
</script>

<div class="relative w-full" style="height: {height}px">
	<canvas bind:this={canvas}></canvas>
</div>
