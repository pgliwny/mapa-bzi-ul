"""
02_eksportuj_na_www.py
======================
Eksportuje dane z projekt/bzi_ul.gpkg do folderu docs/ (mapa internetowa).

Jak uruchomić (w QGIS):
    Konsola Pythona > Pokaż edytor > Otwórz skrypt > ten plik > Uruchom skrypt
    (najpierw zapisz/zakończ edycję warstw i zsynchronizuj QFieldCloud).

Wynik:
    docs/data/bzi_punkty.geojson, bzi_linie.geojson, bzi_poligony.geojson  (EPSG:4326, RFC 7946)
    docs/data/slowniki.json, docs/data/meta.json
    docs/foto/<uuid>_<n>.jpg      – zdjęcia zmniejszone do 1600 px, bez metadanych EXIF (w tym GPS)
    docs/foto/min/<uuid>_<n>.jpg  – miniatury 480 px do okienek na mapie

Pliki GeoJSON można też otworzyć bezpośrednio w QGIS (przeciągnij na mapę).
"""

import json
import shutil
from pathlib import Path

from qgis.core import (
    NULL,
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsProject,
    QgsVectorLayer,
)
from qgis.PyQt.QtCore import QDate, QDateTime, Qt
from qgis.PyQt.QtGui import QImageReader

# --------------------------------------------------------------------------------------
# Ustawienia
# --------------------------------------------------------------------------------------
NAZWA_PROJEKTU = "bzi_ul"
# Jeśli QFieldSync trzyma zsynchronizowaną kopię projektu w innym folderze niż mapa-bzi-ul/projekt,
# wpisz go tutaj, np. r"C:\Users\pawel\QField\cloud\bzi_ul". None = domyślny folder projekt/.
KATALOG_PROJEKTU = None
WARSTWY = ["bzi_punkty", "bzi_linie", "bzi_poligony"]
POLA_ZDJEC = ["zdjecie_1", "zdjecie_2", "zdjecie_3"]
DUZE_PX = 1600
MINI_PX = 480
JAKOSC_JPG = 82
PUBLIKUJ_AUTORA = False             # imię/login osoby dodającej – domyślnie nie trafia do sieci
POMIJAJ_STANY = ["Zlikwidowany"]    # obiekty w tych stanach nie trafiają na mapę www
PRECYZJA = 6                        # miejsca po przecinku (~0,1 m)


def katalog_glowny() -> Path:
    try:
        return Path(__file__).resolve().parent.parent
    except NameError:
        from qgis.PyQt.QtWidgets import QFileDialog
        d = QFileDialog.getExistingDirectory(None, "Wskaż folder mapa-bzi-ul")
        if not d:
            raise RuntimeError("Nie wybrano folderu – przerwano.")
        return Path(d)


def na_json(v):
    """Wartość atrybutu QGIS -> typ zgodny z JSON."""
    if v is None or v == NULL:
        return None
    if isinstance(v, QDateTime):
        return v.toString(Qt.ISODate) if v.isValid() else None
    if isinstance(v, QDate):
        return v.toString(Qt.ISODate) if v.isValid() else None
    return v


def zmniejsz(src: Path, cel: Path, maks: int) -> bool:
    """Skaluje zdjęcie z uwzględnieniem orientacji EXIF; zapis bez metadanych."""
    if cel.exists() and cel.stat().st_mtime >= src.stat().st_mtime:
        return True
    czytnik = QImageReader(str(src))
    czytnik.setAutoTransform(True)
    img = czytnik.read()
    if img.isNull():
        print(f"  ! nie można odczytać zdjęcia {src}: {czytnik.errorString()}")
        return False
    if img.width() > maks or img.height() > maks:
        img = img.scaled(maks, maks, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    cel.parent.mkdir(parents=True, exist_ok=True)
    return img.save(str(cel), "JPG", JAKOSC_JPG)


def main():
    kat = katalog_glowny()
    kat_proj = Path(KATALOG_PROJEKTU) if KATALOG_PROJEKTU else kat / "projekt"
    gpkg = kat_proj / f"{NAZWA_PROJEKTU}.gpkg"
    web = kat / "docs"
    kat_data = web / "data"
    kat_foto = web / "foto"
    kat_data.mkdir(parents=True, exist_ok=True)
    (kat_foto / "min").mkdir(parents=True, exist_ok=True)
    if not gpkg.exists():
        raise RuntimeError(f"Brak {gpkg} – najpierw uruchom 01_utworz_projekt.py")

    wgs84 = QgsCoordinateReferenceSystem("EPSG:4326")
    uzyte_foto = set()
    lacznie = 0
    ostrzezenia = []

    for nazwa in WARSTWY:
        w = QgsVectorLayer(f"{gpkg}|layername={nazwa}", nazwa, "ogr")
        if not w.isValid():
            print(f"  ! pomijam {nazwa} (nie można wczytać)")
            continue
        tr = QgsCoordinateTransform(w.crs(), wgs84, QgsProject.instance())
        cechy = []
        for f in w.getFeatures():
            g = f.geometry()
            if g is None or g.isEmpty():
                ostrzezenia.append(f"{nazwa}: obiekt fid={f.id()} bez geometrii – pominięty")
                continue
            if f["stan"] in POMIJAJ_STANY:
                continue
            g.transform(tr)
            uid = f["uuid"] if f["uuid"] not in (None, NULL) else f"{nazwa}-{f.id()}"

            wl = {}
            for pole in w.fields().names():
                if pole in POLA_ZDJEC or pole == "fid":
                    continue
                if pole == "autor" and not PUBLIKUJ_AUTORA:
                    continue
                wl[pole] = na_json(f[pole])
            wl["uuid"] = uid

            zdjecia = []
            for n, pole in enumerate(POLA_ZDJEC, start=1):
                sciezka = na_json(f[pole]) if pole in w.fields().names() else None
                if not sciezka:
                    continue
                src = Path(sciezka)
                if not src.is_absolute():
                    src = kat_proj / src
                if not src.exists():
                    ostrzezenia.append(f"{nazwa}: brak pliku zdjęcia {sciezka} ({wl.get('nazwa')})")
                    continue
                plik = f"{uid}_{n}.jpg"
                if zmniejsz(src, kat_foto / plik, DUZE_PX) and zmniejsz(src, kat_foto / "min" / plik, MINI_PX):
                    zdjecia.append({"duze": f"foto/{plik}", "miniatura": f"foto/min/{plik}"})
                    uzyte_foto.add(plik)
            wl["zdjecia"] = zdjecia

            cechy.append({
                "type": "Feature",
                "id": uid,
                "geometry": json.loads(g.asJson(PRECYZJA)),
                "properties": wl,
            })

        fc = {"type": "FeatureCollection", "name": nazwa, "features": cechy}
        (kat_data / f"{nazwa}.geojson").write_text(
            json.dumps(fc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"  {nazwa}: {len(cechy)} obiektów")
        lacznie += len(cechy)

    # sprzątanie zdjęć usuniętych obiektów
    for p in list(kat_foto.glob("*.jpg")) + list((kat_foto / "min").glob("*.jpg")):
        if p.name not in uzyte_foto:
            p.unlink()

    shutil.copyfile(kat / "slowniki.json", kat_data / "slowniki.json")
    (kat_data / "meta.json").write_text(json.dumps({
        "wygenerowano": QDateTime.currentDateTime().toString(Qt.ISODate),
        "liczba_obiektow": lacznie,
    }, ensure_ascii=False), encoding="utf-8")

    for o in ostrzezenia:
        print("  !", o)
    print(f"Gotowe: {lacznie} obiektów, {len(uzyte_foto)} zdjęć -> {web}")


if QgsApplication.instance() is None:
    _app = QgsApplication([], False)
    _app.initQgis()
    main()
else:
    main()
