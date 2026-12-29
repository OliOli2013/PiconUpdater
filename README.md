# PiconUpdater 2.1.0 for Enigma2

**PiconUpdater** is a rebuilt Enigma2 picon browser, updater and installer by **Paweł Pawełek**. It combines complete picon packs with an optional, independent channel-by-channel review.

## Picony z bazy AIO • wersja 2.1.0

1. Żółtym przyciskiem w głównym oknie ustaw docelowy nośnik. Otwórz **MENU → Baza AIO • uzupełnij lub wymień wybrane picony**. Wybierz bukiet TV lub wszystkie bukiety. Wybierz wszystkie kraje albo ogranicz dopasowanie do polskich stacji.
2. Niebieskim przełącz filtr między wszystkimi dopasowaniami, brakami i istniejącymi piconami SRP w wybranym katalogu. Zatrzymaj kursor na stacji, aby pobrać prawdziwy podgląd. Przy kolejnych dostępnych wariantach żółty zmienia propozycję przed zaznaczeniem.
3. **OK** zaznacza lub odznacza obejrzany picon. Zielony wyświetla łączną liczbę uzupełnień i wymian, także tych ukrytych bieżącym filtrem. Dopiero potwierdzenie zapisuje dokładnie obejrzane PNG 220 × 132 z zachowaniem proporcji i kolorów. Czerwony pozwala zrezygnować.
4. Starsze grafiki zastąpionych plików trafiają do katalogu z datą w `.picon.aio-backups` obok katalogu `picon` na tym samym nośniku. Lokalizację zobaczysz po zapisie. W razie potrzeby skopiuj wybrane PNG z kopii do katalogu piconów. Pełna instalacja paczki w głównym oknie nadal wymienia cały zestaw.

Tryb AIO wymaga Pillow (zależnie od obrazu `python3-pillow` lub `python3-pil`) i połączenia HTTPS. Pełne paczki działają bez Pillow. Obsługiwane są rastrowe PNG, JPEG i WebP dostępne w danej kompilacji Pillow. Wtyczka omija grafiki puste i monochromatyczne, nierozpoznane, zamknięte i niejednoznaczne stacje, wspólne zerowe referencje oraz dowiązania poza wybranym katalogiem. Lista dopasowań oznacza dostępność adresu w katalogu. Dopiero podgląd potwierdza pobranie obrazu.

Nazwy pochodzą z opisów bukietów lub lamedb /4/ i /5/. Dla nowego bukietu AIO wtyczka sprawdza jego sumę SHA-256 przed użyciem identyfikatorów wariantów z towarzyszącego pliku `.tv.aio.json`. Kody krajów w nawiasach kwadratowych pomagają odróżniać stacje. Wtyczka pobiera indeks i dopasowuje nazwy lokalnie, bez wysyłania list, adresów strumieni ani danych logowania.

## Main functions

- dynamic detection of current `picons/picons` releases;
- labels for **NEW**, **UPDATE**, **INSTALLED** and **LATEST** packages;
- filters for picon naming type (**SRP**, **UTF8 SNP**, legacy **SNP**, AIO IPTV), **concrete satellite**, package/scope, canvas size, logo area, dark/light logo and background;
- deterministic per-satellite SRP installation (for example 13.0E, 19.2E, 23.5E or 28.2E) by filtering Enigma2 service-reference namespaces inside the upstream package;
- currently published FULL packages and dedicated channel-list releases such as 13E/19E/23E/28E when available upstream;
- Flash / USB / HDD / other `/media` targets;
- update-safe installation: the full replacement is staged and verified on the destination filesystem before switching directories;
- for a concrete SRP satellite, only matching service-reference picons are dereferenced and installed — the huge shared `logos/` tree and unrelated satellites are skipped;
- support for official picons `logos/` + symlink/hardlink structure when installing a whole package;
- `.ipk` and `.tar.xz` sources;
- GitHub catalog cache and offline fallback metadata;
- SHA256 verification when a GitHub release asset exposes a digest;
- project QR code and AIO-style footer/UI.

## Installation — Enigma2 with Python 3

The installer requires Python 3. The GitHub release named `v1.0-iptv` contains the IPTV picon archive, not an installer for the PiconUpdater plugin. Install the plugin using the command below.

```sh
wget -qO - https://raw.githubusercontent.com/OliOli2013/PiconUpdater/main/installer.sh | /bin/sh
```

The public command, package name `enigma2-plugin-extensions-piconupdater`, plugin directory `Extensions/PiconUpdater`, and repository path remain compatible with existing installers and other Enigma2 plugins.

Before installing a replacement picon set, back up any custom logos in the selected destination. Allow room for both sets. A successful replacement replaces all PNGs in that location. Non-PNG files are retained. The installer requires a valid clock and CA certificates. Restart the GUI when ready.

## Controls

- **OK / Green** — install selected picon set
- **Yellow** — filters, concrete satellite and install location
- **Blue** — force refresh of the GitHub catalog
- **Menu** — tools, plugin update/reinstall, QR, cache and picon cleanup
- **INFO / 0** — project website QR code
- **Red / Exit** — close

Project website: https://aio-iptv-projekt.pages.dev/

Author: **Paweł Pawełek**
