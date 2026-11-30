<script lang="ts">
	import { Accordion, AccordionItem } from '@skeletonlabs/skeleton';

	let navodila_open = false;
</script>

<Accordion regionControl="variant-soft" regionPanel="variant-soft">
	<AccordionItem bind:open={navodila_open}>
		<svelte:fragment slot="summary">
			<h3 class="h3">
				Navodila in informacije <iconify-icon icon="material-symbols:help"></iconify-icon>
			</h3>
			(Klikni tu za {!navodila_open ? 'razširitev' : 'skritje'})
		</svelte:fragment>
		<svelte:fragment slot="content">
			<div class="space-y-4">
				<ol class="list-decimal pl-6 space-y-1">
					<li>Na zemljevidu izberi območje karte.</li>
					<li>
						V odseku <i>Postavitev</i> izberi velikost papirja, usmerjenost, merilo in položaj
						označb, v odseku <i>Označbe</i> pa naslov in logotipa.
					</li>
					<li>
						Po želji v odsekih <i>Napredne nastavitve</i>, <i>Reambulacija</i> in
						<i>Kontrolne točke</i> izberi rasterski sloj in mrežo, dodaj svoje popravke ali vriši kontrolne
						točke.
					</li>
					<li>
						Klikni <i>Ustvari karto</i>. Ko je karta pripravljena, klikni <i>Odpri karto</i> (odpre se v novem zavihku), kjer jo
						lahko preneseš ali deliš povezavo do nje. PDF karte hranimo 6 mesecev.
					</li>
				</ol>

				<div>
					<h4 class="h4">Zemljevid</h4>
					<p>
						Na računalniku zemljevid premikaš z miško, povečuješ pa z vrtenjem kolesca ob držanju
						tipke CTRL (CMD na Macu). Na telefonu ga premikaš in povečuješ z dvema prstoma.
					</p>
				</div>

				<div>
					<h4 class="h4">Izbira območja</h4>
					<p>
						Klikni na zemljevid, da postaviš sredino karte, nato jo premikaš tako, da povlečeš
						sredinsko oznako. Črn okvir prikazuje območje, ki bo na karti. Koordinate sredine lahko
						vpišeš tudi ročno v odseku <i>Postavitev</i>.
					</p>
				</div>

				<div>
					<h4 class="h4">Meja podatkov</h4>
					<p>
						Rdeča črta označuje mejo listov DTK50. Če okvir sega čez njo, se okvir obarva rdeče in
						karte ni mogoče ustvariti. Sivi pas ob notranji strani meje je del listov, a brez
						podatkov. Karta je pravokotna v koordinatnem sistemu D96/TM, zato okvir na zemljevidu ni
						povsem poravnan s smerjo sever–jug.
					</p>
				</div>

				<div>
					<h4 class="h4">Velikost in merilo</h4>
					<p>
						Izbereš lahko A5, A4, A3 ali velikost po meri (širina vsaj 14 cm, višina vsaj 10 cm, največ A2: 42 × 59,4 cm) ter
						ležečo ali pokončno usmerjenost. Večje merilo (npr. 1:10000) pomeni manjše območje z več
						podrobnostmi. Na papirju, ožjem od 20 cm, je naslov v svoji vrstici nad merilom in viri,
						zato je sama karta nekoliko nižja.
					</p>
					<p>
						Označbe (naslov, merilo, koordinatni sistem in vir) so lahko <i>pod karto</i> ali
						<i>na karti</i>: karta zapolni celo stran, označbe pa so v okvirju v izbranem kotu.
						Okvir prekrije kontrolne točke pod njim, zato izberi kot, kjer jih ni.
					</p>
				</div>

				<div>
					<h4 class="h4">Označbe</h4>
					<p>
						Naslov ima lahko eno ali dve vrstici in je na sredini pod karto ali v okvirju. Levo in
						desno od njega lahko dodaš sliko (npr. logotip rodu ali tekmovanja). Dodatna vrstica se
						izpiše spodaj desno, pod viri.
					</p>
				</div>

				<div>
					<h4 class="h4">Rasterski sloj</h4>
					<p>V odseku <i>Napredne nastavitve</i> izbereš podlago karte:</p>
					<ul class="list-disc pl-6 space-y-1">
						<li>
							<b>DTK50</b> je najnovejša državna topografska karta in pokriva vso Slovenijo.
						</li>
						<li>
							<b>DTK25, DTK10 in DTK5</b> so starejše in podrobnejše karte. DTK10 in DTK5 ne
							pokrivata vse Slovenije. (Pravilna označba za DTK10 in DTK5 je pravzaprav <i>TTN10</i>
							oz. <i>TTN5</i>)
						</li>
						<li>
							<b>Lidar senčenje (PAS)</b> prikazuje relief, <b>ortofoto (POF)</b> pa letalski posnetek.
						</li>
						<li>
							<b>OpenTopoMap in OpenStreetMap</b> sta prosti spletni karti. Pri njiju lahko nastaviš
							tudi nivo podrobnosti.
						</li>
						<li><b>Brez</b> izriše samo mrežo in označbe na belem papirju.</li>
					</ul>
					<p class="mt-2">
						Z <i>mešanjem lidar senčenja</i> lahko kateremukoli sloju dodaš senčen relief, kar poudari
						obliko terena.
					</p>
				</div>

				<div>
					<h4 class="h4">Mreža in rob</h4>
					<p>
						Koordinatni sistem karte določa kilometrsko mrežo in koordinate ob robu. Pri DTK25 je
						vedno D48/GK, kot na izvirni karti. Z izbiro <i>Brez</i> mreže ni. Okvir s koordinatami WGS84
						na robu lahko izklopiš. Brez mreže ali brez okvirja WGS84 je karta večja, ker potrebuje manj
						roba.
					</p>
				</div>

				<div>
					<h4 class="h4">Predogled in kontrolne točke</h4>
					<p>
						V odseku <i>Kontrolne točke</i> klikni <i>Ustvari predogled</i>, da vidiš, kako bo karta
						izgledala. Če nato spremeniš območje ali velikost, se pokaže opozorilo, da predogled ni
						več aktualen.
					</p>
					<p class="mt-2">
						S klikom na zemljevid predogleda dodaš kontrolno točko, s povlekom jo premakneš. Točke
						se samodejno imenujejo START, KT1, KT2 … in FINISH, lahko pa jim določiš svoje ime,
						vrsto, barvo in povezavo z naslednjo točko. Točke lahko izvoziš v datoteko JSON in jih
						kasneje znova uvoziš. Če v <i>Nastavitvah KT</i> vklopiš <i>Ustvari poročilo KT</i>, se ob karti
						ustvari še PDF s pregledom poti, višinskim profilom, časovnico s časi hoje in kartico za
						vsako točko (koordinate, nadmorska višina in izrez okolice).
					</p>
				</div>

				<div>
					<h4 class="h4">Večlistna karta</h4>
					<p>
						Če proga ne gre na en list, v odseku <i>Postavitev</i> klikni <i>Dodaj list</i>. Nov
						list je kopija izbranega, postavljen vzhodno od njega z okoli 1 cm prekrivanja. Karta
						ima lahko največ 5 listov in se ustvari kot en PDF z eno stranjo za vsak list.
					</p>
					<p class="mt-2">
						Med listi preklapljaš z zavihki <i>List 1</i>, <i>List 2</i> …, vsi odseki nato kažejo in
						urejajo izbrani list. Na zemljevidu so vsi listi označeni s številko, okvirji neizbranih
						so črtkani, premikaš pa samo izbranega.
					</p>
					<p class="mt-2">
						List 1 je osnova: ostali listi sledijo njegovim nastavitvam (<iconify-icon
							class="align-middle"
							icon="mdi:link-variant"
						></iconify-icon>), dokler na njih česa ne spremeniš. Klik na
						<iconify-icon class="align-middle" icon="mdi:restore"></iconify-icon> vrne vrednost
						lista 1, klik na
						<iconify-icon class="align-middle" icon="mdi:arrow-collapse-left"></iconify-icon> pa
						vrednost lista prenese na list 1. Na listu 1 so z
						<iconify-icon class="align-middle" icon="mdi:pencil"></iconify-icon> označene nastavitve,
						ki jih ima kak drug list drugačne.
					</p>
					<p class="mt-2">
						Kontrolne točke so skupne vsem listom. Predogled pokaže vse liste skupaj, zato progo
						vrišeš čez vse naenkrat. V <i>Nastavitvah KT</i> za vsak list izbereš, kateri del proge se
						nariše na njem (npr. START–KT6 na listu 1 in KT6–FINISH na listu 2). Ime, vrsto in barvo
						točke lahko spremeniš samo na enem listu, npr. da je točka, kjer se karta zamenja, na listu
						2 START. Točke, ki se na izbranem listu ne narišejo, so v predogledu in seznamu bledejše.
						Izvoz v JSON shrani točke vseh listov.
					</p>
					<p class="mt-2">
						Vsak list ima nad merilom oznako <i>List 1/2</i>, ki jo izklopiš z
						<i>Oštevilči liste</i>.
					</p>
				</div>

				<div>
					<h4 class="h4">Reambulacija</h4>
					<p>
						Če želiš karto popraviti ali dopolniti (npr. nove poti), prenesi reambulacijske sloje,
						nanje nariši popravke v urejevalniku slik in jih naloži nazaj. Podrobna navodila so v
						odseku <i>Reambulacija</i>.
					</p>
				</div>

				<div>
					<h4 class="h4">Ustvarjena karta</h4>
					<p>
						Na strani karte jo preneseš kot PDF, pripravljen za tisk v izbrani velikosti (tiskaj v
						merilu 100 %, brez prilagajanja strani). PDF je georeferenciran, zato ga lahko odpreš v
						QGIS ali v GPS aplikaciji na telefonu in na njem vidiš svoj položaj. Tam so tudi
						poročilo kontrolnih točk (če ga ob ustvarjanju nisi vklopil, ga lahko ustvariš tam),
						povzetek nastavitev in povezava, ki jo lahko deliš. PDF karte hranimo 6 mesecev, nato
						ostanejo le nastavitve in predogled. Karto lahko takrat na isti povezavi ustvariš znova,
						a bo narejena iz trenutnih podatkov in se lahko nekoliko razlikuje, zato si PDF raje
						shrani.
					</p>
				</div>

				<p>
					Vsak odsek nastavitev razširiš ali skriješ s klikom na njegov naslov, tako kot ta
					navodila.
				</p>

				<div>
					<h4 class="h4">Pogoji uporabe</h4>
					<p>
						Ustvarjene karte lahko prosto uporabljaš, tiskaš in deliš, ne smeš pa odstraniti ali
						spremeniti navedbe virov in avtorstva na karti.
					</p>
					<p class="mt-2">
						Orodje in karte so na voljo brez kakršnega koli jamstva. Za točnost, popolnost in
						aktualnost podatkov ne odgovarjamo, prav tako ne za škodo, ki bi nastala zaradi njihove
						uporabe. Na terenu se ne zanašaj samo na karto.
					</p>
				</div>
			</div>
		</svelte:fragment>
	</AccordionItem>
</Accordion>
