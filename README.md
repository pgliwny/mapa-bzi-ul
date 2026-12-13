# Mapa błękitno-zielonej infrastruktury UŁ – instrukcja krok po kroku

```
mapa-bzi-ul/
├── slowniki.json                  ← wydziały, typy obiektów, stany, kolory (jedno źródło prawdy)
├── skrypty/
│   ├── 01_utworz_projekt.py       ← tworzy GeoPackage + projekt QGIS/QField z formularzami
│   └── 02_eksportuj_na_www.py     ← eksport do GeoJSON + zmniejszanie zdjęć
├── projekt/                       ← (powstaje po kroku 1) bzi_ul.gpkg, bzi_ul.qgz, DCIM/
└── docs/                          ← strona www (GitHub Pages publikuje ten folder)
    ├── index.html, style.css, app.js
    ├── data/*.geojson             ← te pliki otwierasz też w QGIS
    └── foto/                      ← zdjęcia gotowe do sieci (bez EXIF/GPS)
```

**Przepływ danych:** QField (teren) ⇄ QFieldCloud ⇄ QGIS (`projekt/bzi_ul.gpkg`) → skrypt 02 → `docs/` → GitHub Pages.

Wymagania: QGIS 3.34 LTR lub nowszy (skrypty testowane na 3.34), telefon z aplikacją **QField**, konto na **app.qfield.cloud**, konto **GitHub**.

---

## Krok 1. Utwórz projekt

1. Rozpakuj archiwum, np. do `Dokumenty/mapa-bzi-ul`.
2. Otwórz QGIS → **Wtyczki → Konsola Pythona** → ikona **Pokaż edytor** (notes z ołówkiem).
3. **Otwórz skrypt** → `skrypty/01_utworz_projekt.py` → **Uruchom skrypt** (zielony trójkąt).
   Jeśli pojawi się okno wyboru folderu, wskaż `mapa-bzi-ul`.
4. Na pytanie „Otworzyć teraz?” odpowiedz **Tak**.

Powinieneś zobaczyć trzy warstwy (punkty, linie, poligony), podkład OSM i wyłączoną ortofotomapę Geoportalu oraz 8 obiektów z nazwą `[PRZYKŁAD]` przy WFiIS i Wydziale Biologii. Ich położenie jest orientacyjne – służą do testów.

**Sprawdź formularz:** zaznacz `BZI – punkty` → **Przełącz tryb edycji** (ołówek) → **Dodaj punkt** → kliknij na mapie. Formularz ma trzy zakładki:

- **Obiekt** – typ i wydział są wymagane; kategoria (zielona/błękitna) ustawia się sama po wybraniu typu (ręcznie tylko dla „Inny obiekt”).
- **Zdjęcia** – do trzech zdjęć.
- **Metadane** – autor, daty i powierzchnia/długość wyliczają się automatycznie.

Zapisz edycję (ikona dyskietki), żeby zobaczyć, jak działa formularz. Ten testowy obiekt możesz potem usunąć.

## Krok 2. Dostosuj słowniki (opcjonalnie, w każdej chwili)

Edytuj `slowniki.json` (np. w VS Code): dopisz typ obiektu, zmień kolor kategorii, a później dodaj kolejne wydziały:

```json
{"kod": "WCh", "nazwa": "Wydział Chemii"}
```

Potem uruchom ponownie **01** (dane w GeoPackage zostają nietknięte, odświeżają się tylko formularze i styl), a następnie **02**.

> Kodów wydziałów i nazw typów nie zmieniaj, jeśli obiekty już ich używają. W bazie zapisywany jest kod lub nazwa, więc po zmianie stare obiekty „wypadną” z listy. Nowe wartości dopisuj.

## Krok 3. Zobacz stronę lokalnie

1. Uruchom `skrypty/02_eksportuj_na_www.py` tak samo jak skrypt 01. W konsoli zobaczysz liczbę obiektów i zdjęć.
2. W terminalu:
   ```bash
   cd mapa-bzi-ul/docs
   python -m http.server 8000
   ```
3. Otwórz http://localhost:8000.

Strona **nie zadziała** po dwukliku w `index.html`, bo przeglądarka blokuje wczytywanie plików GeoJSON przez `file://`. Potrzebny jest serwer, choćby ten jednolinijkowy.

## Krok 4. Opublikuj w GitHub Pages

1. Na GitHubie utwórz repozytorium, np. `mapa-bzi-ul` (publiczne; Pages w darmowym planie wymaga publicznego repo).
2. Wypchnij cały folder `mapa-bzi-ul`. Plik `.gitignore` sam wyklucza `projekt/`, czyli GeoPackage i oryginalne zdjęcia z GPS i danymi autorów.
   ```bash
   cd mapa-bzi-ul
   git init && git add . && git commit -m "Mapa BZI: start"
   git branch -M main
   git remote add origin https://github.com/<login>/mapa-bzi-ul.git
   git push -u origin main
   ```
3. W repozytorium: **Settings → Pages → Source: Deploy from a branch → Branch: `main`, folder: `/docs`** → Save.
4. Po 1–2 minutach mapa będzie dostępna pod adresem `https://<login>.github.io/mapa-bzi-ul/`.

Każdy obiekt ma własny link (`…/#obiekt=<uuid>`), który pojawia się w pasku adresu po kliknięciu. Możesz go wkleić np. do raportu.

## Krok 5. Praca w terenie: QField + QFieldCloud

1. W QGIS: **Wtyczki → Zarządzaj i instaluj** → zainstaluj **QFieldSync**.
2. Załóż konto na https://app.qfield.cloud i zaloguj się we wtyczce (panel QFieldCloud / QFieldSync).
3. Mając otwarty `projekt/bzi_ul.qgz`, utwórz we wtyczce nowy projekt QFieldCloud z bieżącego projektu. Jako lokalny folder projektu najlepiej wskaż `mapa-bzi-ul/projekt`.
   Jeśli wtyczka wymusi inny folder, wpisz go w `KATALOG_PROJEKTU` na początku skryptu 02.
4. We **Właściwościach projektu → QField** sprawdź, czy trzy warstwy BZI mają akcję **Edycja offline**. Podkłady mogą zostać bez zmian; działają, gdy telefon ma internet.
5. Na telefonie: QField → **QFieldCloud projects** → zaloguj się → pobierz `bzi_ul`.
6. Współpracowników dodajesz na app.qfield.cloud → projekt → **Collaborators** (rola *editor*). Każdy potrzebuje własnego darmowego konta.

**Test w terenie:** dodaj punkt, zrób zdjęcie w zakładce *Zdjęcia* (trafi do `DCIM/`), zapisz i wyślij zmiany ikoną chmurki w QField.

## Krok 6. Cykl aktualizacji (to będziesz robić regularnie)

1. **Teren:** zbieranie danych w QField i synchronizacja (chmurka).
2. **QGIS:** QFieldSync → **Synchronizuj**. Zmiany z telefonów trafiają do lokalnego `bzi_ul.gpkg`. Obiekty poprawiane w QGIS również wysyłasz tą samą synchronizacją.
3. **Eksport:** uruchom skrypt **02**.
4. **Publikacja:**
   ```bash
   git add docs && git commit -m "Aktualizacja danych" && git push
   ```
   Strona odświeży się po około minucie.

## Krok 7. Usuń obiekty przykładowe

Gdy pojawią się prawdziwe dane: na każdej warstwie **Zaznacz obiekty wyrażeniem** → `"nazwa" LIKE '[PRZYKŁAD]%'` → w trybie edycji **Usuń zaznaczone**. Następnie usuń `projekt/DCIM/przyklad_zbiornik.jpg`, zsynchronizuj i uruchom 02. Zdjęcia usuniętych obiektów skrypt sam sprząta z `docs/foto`.

---

## Dobrze wiedzieć

- **GeoPackage jest źródłem prawdy.** GeoJSON w `docs/data` to eksport. Możesz go otworzyć w QGIS (przeciągnij plik na mapę), ale poprawki nanoś w GeoPackage, bo przy następnym eksporcie plik zostanie nadpisany.
- **Nie trzymaj `bzi_ul.gpkg` na OneDrive/Dropbox** do wspólnej edycji. Kilka osób zapisujących ten sam plik SQLite może go uszkodzić. Od łączenia zmian jest QFieldCloud.
- **Kopia zapasowa:** co jakiś czas skopiuj `projekt/` (np. na dysk uczelniany). Repozytorium celowo go nie zawiera.
- **Prywatność:** skrypt 02 usuwa EXIF (w tym GPS i model telefonu) ze zdjęć publikowanych w sieci. Nie publikuje też pola `autor` (`PUBLIKUJ_AUTORA = False`). Unikaj zdjęć z rozpoznawalnymi twarzami i tablicami rejestracyjnymi.
- **Obiekty zlikwidowane** zostają w bazie jako historia, ale nie trafiają na stronę (`POMIJAJ_STANY` w skrypcie 02).
- **Ponowne uruchomienie 01** nadpisuje `bzi_ul.qgz`, bo tak do formularzy trafiają nowe słowniki. Jeśli zmieniałeś styl ręcznie w QGIS, zapisz go wcześniej (Właściwości warstwy → Styl → Zapisz styl). Po zmianie projektu zsynchronizuj go przez QFieldSync, żeby telefony dostały nowe formularze.
- **Układy współrzędnych:** praca w EPSG:2180 (metry, poprawne powierzchnie), publikacja w EPSG:4326 (wymóg GeoJSON RFC 7946).
- **Nowe pole w danych** (np. `gatunek`): dopisz je w funkcji `schemat_pol()` w skrypcie 01 i uruchom go. Istniejące warstwy dostaną brakującą kolumnę, a eksport 02 przeniesie ją na stronę automatycznie.

## Problemy

| Objaw | Przyczyna i rozwiązanie |
|---|---|
| Strona pusta, komunikat o danych | Otwarto `index.html` z dysku. Użyj `python -m http.server` albo adresu GitHub Pages. |
| Brak ortofotomapy w projekcie | Przy uruchomieniu 01 nie było internetu. Uruchom 01 ponownie, gdy połączenie wróci. |
| „brak pliku zdjęcia” w konsoli 02 | Zdjęcie nie dotarło z telefonu. Zsynchronizuj QField i QFieldSync, sprawdź folder `DCIM/`. |
| Obiekt nie widać na stronie | Brak geometrii, stan „Zlikwidowany” albo wyłączony filtr. Kliknij „Pokaż wszystkie obiekty”. |
| Nowy wydział nie pojawia się w QField | Po zmianie `slowniki.json` uruchom 01 i zsynchronizuj projekt przez QFieldSync. |
