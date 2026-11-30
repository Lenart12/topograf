<script lang="ts">
	import { Accordion, AccordionItem } from '@skeletonlabs/skeleton';
</script>

<Accordion regionControl="variant-soft" regionPanel="variant-soft">
	<AccordionItem>
		<svelte:fragment slot="summary">
			<h3 class="h3">
				Navodila <iconify-icon icon="material-symbols:help"></iconify-icon>
			</h3>
		</svelte:fragment>
		<svelte:fragment slot="content">
			<div class="space-y-4">
				<p>
					Z reambulacijo karto popraviš ali dopolniš, npr. dodaš nove poti ali označiš prepovedana
					območja. Popravke narišeš na prozoren sloj, ki se pri izdelavi naslika čez rasterski sloj
					karte.
				</p>

				<ol class="list-decimal pl-6 space-y-1">
					<li>Izberi območje in nastavitve karte.</li>
					<li>Klikni <i>Ustvari nove reambulacijske sloje</i> in prenesi datoteko .zip.</li>
					<li>
						Datoteke .png odpri v urejevalniku slik (GIMP, Photoshop, Krita …) kot sloje ene slike.
					</li>
					<li>Popravke nariši na sloj <i>reambulacija</i>, ostale sloje uporabi kot podlago.</li>
					<li>
						Shrani samo sloj z risbo kot prozoren .png, z enakim imenom datoteke, in ga naloži v
						<i>Naloži reambulacijske sloje</i>.
					</li>
					<li>Ustvari karto.</li>
				</ol>

				<div>
					<h4 class="h4">Vsebina datoteke .zip</h4>
					<ul class="list-disc pl-6 space-y-1">
						<li><b>reambulacija</b> – prazen prozoren sloj za tvoje popravke</li>
						<li><b>osnova</b> – izbrani rasterski sloj</li>
						<li><b>koordinate</b> – mreža v izbranem koordinatnem sistemu</li>
						<li>
							<b>pas</b> in <b>pof</b> – lidar senčenje (PAS) in ortofoto (POF) za lažje risanje poti.
							Imata večjo ločljivost, zato ju v urejevalniku pomanjšaj na velikost ostalih slojev.
						</li>
					</ul>
					<p class="mt-2">
						Vsak sloj ima zraven datoteko .pgw, s katero ga brez dodatnih nastavitev odpreš v GIS
						programih (QGIS, ArcGIS).
					</p>
				</div>

				<div>
					<h4 class="h4">Položaj sloja</h4>
					<p>Položaj naloženega sloja se prebere na enega od dveh načinov:</p>
					<ul class="list-disc pl-6 space-y-1">
						<li>
							<b>Iz imena datoteke</b> v obliki <code>ime-zahod_jug_vzhod_sever.png</code>, npr.
							<code>Popravki za Cerknico-447136_70883_453851_75370.png</code>. Imena slojev iz .zip
							so že v tej obliki.
						</li>
						<li>
							<b
								>Iz
								<a class="anchor" href="https://en.wikipedia.org/wiki/World_file" target="_blank"
									>stranske datoteke .pgw</a
								></b
							>
							z enakim imenom, npr. <code>Popravki.png</code> + <code>Popravki.pgw</code>. To je
							primerno za sloje, izvožene iz GIS programov. Ko se .pgw ujema s sliko in je pravilna,
							sta obe datoteki prikazani kot en sloj z oznako <code>.pgw</code> ob imenu in se odstranita
							skupaj.
						</li>
					</ul>
					<p class="mt-2">
						Z <iconify-icon icon="mdi:crosshairs-gps"></iconify-icon> pri naloženem sloju postaviš karto
						na območje sloja: sredino, usmerjenost in merilo za izbrani format karte. Tako ponovno dobiš
						karto, iz katere so sloji, tudi če se je zavihek vmes zaprl.
					</p>
					<p class="mt-2">
						Koordinate so v sistemu D96/TM (EPSG:3794). Sloj ima lahko drugačno velikost in območje
						kot karta. Uporabi se samo del, ki pade na karto.
					</p>
					<p class="mt-2">
						Naloženi sloji se pokažejo na zemljevidu za izbiro območja (modra črtkana obroba) in v
						predogledu. Natančen položaj preveriš v predogledu, saj se podloga OpenTopoMap od DTK
						lahko razlikuje za nekaj deset metrov. Na karti sta mreža in lidar senčenje narisana čez
						sloje, v predogledu pa pod njimi.
					</p>
				</div>

				<div>
					<h4 class="h4">Več slojev</h4>
					<p>
						Naložiš lahko več slojev hkrati, z + jih dodaš še več, z
						<iconify-icon icon="mdi:close"></iconify-icon> pa posameznega odstraniš. Na karto se naslikajo
						po abecednem vrstnem redu imen datotek, zadnji je na vrhu.
					</p>
					<p class="mt-2">
						Pri večlistni karti sloje preneseš in naložiš za izbrani list. List brez svojih slojev
						uporabi sloje lista 1.
					</p>
				</div>

				<div>
					<h4 class="h4">Primer</h4>
					<p>
						Prenesi
						<a
							class="anchor"
							href="Cerknica zelene ceste-447136.0_70883.0_453851.0_75370.png"
							download="">ta reambulacijski sloj</a
						>
						in ga naloži pri karti DTK50 nad Cerknico.
					</p>
				</div>
			</div>
		</svelte:fragment>
	</AccordionItem>
</Accordion>
