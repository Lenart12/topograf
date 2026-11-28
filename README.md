# Topograf

![Topograf](/res/topograf.png)

#### Preizkusite na: [https://topograf.scuke.si](https://topograf.scuke.si)

## Kaj je Topograf?

Topograf je uporabniku prijazno orodje za ustvarjanje lepih topografskih zemljevidov. Ne glede na to, ali načrtujete pohod, orientacijsko tekmovanje, poučujete vrisovanje ali vas le zanima raziskovanje terena, Topograf omogoča enostavno ustvarjanje profesionalnih kart s prilagodljivimi funkcijami.

### Primer zemljevida

![Vzorčni zemljevid](/res/created_preview.png)

## Kako začeti

1. Obiščite [topograf.scuke.si](https://topograf.scuke.si)
2. Izberite območje, ki vas zanima na zemljevidu
3. Prilagodite nastavitve zemljevida (stil mreže, oznake, itd.)
4. Ustvarite in prenesite svoj osebni topografski zemljevid

## Funkcije

- **Interaktivna izbira območja**: Izberite točno tisto območje, ki ga želite izrisati
- **Prilagodljiv naslov**: Dodajte naslov in opis svojemu zemljevidu
- **Prilagodljive mreže**: Dodajte koordinatne mreže v različnih koordinatnih sistemih
- **Oznake kontrolnih točk**: Poudarite specifične lokacije z lastnimi oznakami
- **Postavitev označb**: Naslov, merilo in viri pod karto ali v okvirju na karti, ki zapolni celo stran
- **Izvoz v PDF**: Prenesite visokokakovostne zemljevide, pripravljene za tiskanje (A5, A4, A3 ali po meri do 100 cm). PDF je georeferenciran, zato ga lahko odprete v QGIS ali v GPS aplikaciji na telefonu in na njem vidite svoj položaj
- **Poročilo kontrolnih točk** (izbirno): Ločen PDF s pregledom poti in povezavo do karte, višinskim profilom in časovnico (razdalje, vzponi, časi hoje) ter kartico za vsako točko s koordinatami (D96/TM in WGS84), nadmorsko višino in pobližano sliko lokacije. Besedilo v PDF je mogoče označiti in iskati. Poročilo lahko dodate tudi kasneje, na strani že ustvarjene karte.

## Kako deluje

Topograf združuje geografske podatke z vašimi nastavitvami za ustvarjanje podrobnih zemljevidov. Sistem obdeluje vaše izbire s pomočjo dveh glavnih komponent:

Osrednji sistem za generiranje zemljevidov poskrbi za vse tehnične podrobnosti namesto vas - od obdelave geografskih podatkov do risanja končnega zemljevida z vsemi izbranimi funkcijami.

### Spletni vmesnik

Uporabniku prijazen spletni vmesnik vam omogoča:
- Določitev mej zemljevida
- Predogled zemljevida pred ustvarjanjem
- Prilagajanje funkcij in videza zemljevida
- Dostop in prenos ustvarjenih zemljevidov (karte hranimo 6 mesecev, nato jih lahko na isti povezavi ustvarite znova)

### Tiskanje

Zemljevide lahko natisnete na formatu A5, A4, A3 ali na papirju po meri, pri tisku bodite pozorni na nastavitve tiskalnika (npr. prilagoditev velikosti zemljevida). Velikost strani naj bo nastavljena na 100% in brez obrezovanja.

### Inštalacija
Za lokalno inštalacijo Topografa potrebujete Node.js 20+, npm in [uv](https://docs.astral.sh/uv/). Uporabite naslednje ukaze za namestitev in zagon aplikacije:

```bash
# Frontend+Backend
npm install # Install dependencies
npm run build # Build server

# Create map
cd create_map # Go to create_map folder
uv sync # Create .venv and install requirements
cd ..

cp .env.template .env # Copy .env template to .env
nano .env # Edit .env file with your settings

# Run server
node build
```

### Potrebni rasterski sloji

Za pravilno delovanje Topografa potrebujete rasterske sloje, ki jih lahko prenesete [tukaj](https://drive.google.com/drive/folders/1am-GfSFqO4bFyvkq0LJMC5hzDUnihQVu?usp=drive_link).