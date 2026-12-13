"""
01_utworz_projekt.py
====================
Tworzy (lub aktualizuje) projekt QGIS/QField mapy błękitno-zielonej infrastruktury UŁ.

Jak uruchomić (w QGIS):
    Wtyczki > Konsola Pythona > ikona "Pokaż edytor" > "Otwórz skrypt" > ten plik > "Uruchom skrypt"

Co robi:
    * projekt/bzi_ul.gpkg  – GeoPackage z trzema warstwami (punkty, linie, poligony), EPSG:2180.
      Jeśli plik już istnieje, DANE NIE SĄ RUSZANE – dopisywane są tylko brakujące pola.
    * projekt/bzi_ul.qgz   – projekt z formularzami (listy wyboru, zdjęcia, pola automatyczne),
      stylem, podkładami (OSM + ortofotomapa Geoportalu). Ten plik jest nadpisywany przy każdym
      uruchomieniu – dzięki temu zmiany w slowniki.json trafiają do formularzy.
    * przy pierwszym uruchomieniu dodaje kilka obiektów przykładowych oznaczonych [PRZYKŁAD].

Skrypt działa też poza QGIS (python3 z zainstalowanym PyQGIS), np. do testów.
"""

import json
from pathlib import Path

from qgis.core import (
    NULL,
    QgsApplication,
    QgsAttributeEditorContainer,
    QgsAttributeEditorField,
    QgsCategorizedSymbolRenderer,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsCoordinateTransformContext,
    QgsDefaultValue,
    QgsEditFormConfig,
    QgsEditorWidgetSetup,
    QgsFeature,
    QgsField,
    QgsFieldConstraints,
    QgsFields,
    QgsFillSymbol,
    QgsGeometry,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsPointXY,
    QgsProject,
    QgsRasterLayer,
    QgsRectangle,
    QgsReferencedRectangle,
    QgsRendererCategory,
    QgsVectorFileWriter,
    QgsVectorLayer,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QDateTime, Qt, QVariant
from qgis.PyQt.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter

# --------------------------------------------------------------------------------------
# Ustawienia
# --------------------------------------------------------------------------------------
NAZWA_PROJEKTU = "bzi_ul"
TYTUL_PROJEKTU = "Błękitno-zielona infrastruktura UŁ"
EPSG_ROBOCZY = "EPSG:2180"          # PUWG 1992 – metry, poprawne powierzchnie
DODAJ_PRZYKLADY = True              # tylko przy pierwszym utworzeniu GeoPackage

# zasięg startowy (WGS84): kampus przy ul. Pomorskiej / Banacha
ZASIEG_WGS84 = (19.4740, 51.7735, 19.4950, 51.7810)

WARSTWY = {
    # klucz geometrii w slowniki.json : (nazwa warstwy w gpkg, alias w QGIS, typ WKB)
    "punkt":   ("bzi_punkty",   "BZI – punkty",   QgsWkbTypes.Point),
    "linia":   ("bzi_linie",    "BZI – linie",    QgsWkbTypes.LineString),
    "poligon": ("bzi_poligony", "BZI – poligony", QgsWkbTypes.Polygon),
}

ORTO_URI = (
    "contextualWMSLegend=0&crs=EPSG:2180&dpiMode=7&featureCount=10&format=image/jpeg"
    "&layers=Raster&styles=&url=https://mapy.geoportal.gov.pl/wss/service/PZGIK/ORTO/WMS/StandardResolution"
)
OSM_URI = "type=xyz&url=https://tile.openstreetmap.org/{z}/{x}/{y}.png&zmax=19&zmin=0"


# --------------------------------------------------------------------------------------
# Pomocnicze
# --------------------------------------------------------------------------------------
def katalog_glowny() -> Path:
    """Folder mapa-bzi-ul (rodzic folderu 'skrypty')."""
    try:
        return Path(__file__).resolve().parent.parent
    except NameError:  # konsola QGIS nie zawsze ustawia __file__
        from qgis.PyQt.QtWidgets import QFileDialog
        d = QFileDialog.getExistingDirectory(None, "Wskaż folder mapa-bzi-ul")
        if not d:
            raise RuntimeError("Nie wybrano folderu – przerwano.")
        return Path(d)


def schemat_pol(geom_klucz):
    """Lista pól: (nazwa, typ QVariant, alias)."""
    pola = [
        ("uuid",        QVariant.String,   "Identyfikator"),
        ("nazwa",       QVariant.String,   "Nazwa"),
        ("typ",         QVariant.String,   "Typ obiektu"),
        ("kategoria",   QVariant.String,   "Kategoria"),
        ("wydzial",     QVariant.String,   "Wydział"),
        ("stan",        QVariant.String,   "Stan"),
        ("opis",        QVariant.String,   "Opis"),
        ("zdjecie_1",   QVariant.String,   "Zdjęcie 1"),
        ("zdjecie_2",   QVariant.String,   "Zdjęcie 2"),
        ("zdjecie_3",   QVariant.String,   "Zdjęcie 3"),
        ("autor",       QVariant.String,   "Dodał(a)"),
        ("data_dodania", QVariant.DateTime, "Data dodania"),
        ("data_zmiany", QVariant.DateTime, "Ostatnia zmiana"),
    ]
    if geom_klucz == "poligon":
        pola.append(("powierzchnia_m2", QVariant.Double, "Powierzchnia [m²]"))
    if geom_klucz == "linia":
        pola.append(("dlugosc_m", QVariant.Double, "Długość [m]"))
    return pola


def sql_str(s):
    return "'" + str(s).replace("'", "''") + "'"


def ustaw_kontener(kontener, jako_zakladka):
    """Zgodność z różnymi wersjami QGIS (3.28 – 3.40)."""
    try:
        from qgis.core import Qgis
        kontener.setType(Qgis.AttributeEditorContainerType.Tab if jako_zakladka
                         else Qgis.AttributeEditorContainerType.GroupBox)
    except Exception:
        kontener.setIsGroupBox(not jako_zakladka)


def ustaw_uklad_drag_and_drop(cfg):
    try:
        from qgis.core import Qgis
        cfg.setLayout(Qgis.AttributeFormLayout.DragAndDrop)
    except Exception:
        cfg.setLayout(QgsEditFormConfig.TabLayout)


# --------------------------------------------------------------------------------------
# GeoPackage
# --------------------------------------------------------------------------------------
def utworz_lub_uzupelnij_gpkg(gpkg: Path, crs):
    nowy = not gpkg.exists()
    for i, (klucz, (nazwa, _alias, wkb)) in enumerate(WARSTWY.items()):
        uri = f"{gpkg}|layername={nazwa}"
        warstwa = QgsVectorLayer(uri, nazwa, "ogr") if gpkg.exists() else None
        if warstwa is None or not warstwa.isValid():
            pola = QgsFields()
            for n, t, _ in schemat_pol(klucz):
                pola.append(QgsField(n, t))
            opt = QgsVectorFileWriter.SaveVectorOptions()
            opt.driverName = "GPKG"
            opt.layerName = nazwa
            opt.fileEncoding = "UTF-8"
            opt.actionOnExistingFile = (QgsVectorFileWriter.CreateOrOverwriteLayer if gpkg.exists()
                                        else QgsVectorFileWriter.CreateOrOverwriteFile)
            w = QgsVectorFileWriter.create(str(gpkg), pola, wkb, crs,
                                           QgsCoordinateTransformContext(), opt)
            if w.hasError() != QgsVectorFileWriter.NoError:
                raise RuntimeError(f"Nie udało się utworzyć warstwy {nazwa}: {w.errorMessage()}")
            del w
            print(f"  + utworzono warstwę {nazwa}")
        else:
            istniejace = set(warstwa.fields().names())
            brak = [QgsField(n, t) for n, t, _ in schemat_pol(klucz) if n not in istniejace]
            if brak:
                warstwa.dataProvider().addAttributes(brak)
                print(f"  + {nazwa}: dopisano pola {[f.name() for f in brak]}")
    return nowy


# --------------------------------------------------------------------------------------
# Formularze i styl
# --------------------------------------------------------------------------------------
def konfiguruj_warstwe(warstwa, geom_klucz, sl):
    typy = [t for t in sl["typy"] if geom_klucz in t["geometria"]]
    kategorie = sl["kategorie"]
    idx = warstwa.fields().indexOf

    # aliasy
    for n, _t, alias in schemat_pol(geom_klucz):
        if idx(n) >= 0:
            warstwa.setFieldAlias(idx(n), alias)

    # widgety
    def vmap(pary):
        return QgsEditorWidgetSetup("ValueMap", {"map": [{etykieta: wartosc} for etykieta, wartosc in pary]})

    zdjecie = QgsEditorWidgetSetup("ExternalResource", {
        "DocumentViewer": 1,            # podgląd obrazu
        "DocumentViewerHeight": 0,
        "DocumentViewerWidth": 0,
        "FileWidget": True,
        "FileWidgetButton": True,
        "FileWidgetFilter": "Obrazy (*.jpg *.jpeg *.png *.webp *.JPG *.JPEG)",
        "RelativeStorage": 1,           # ścieżki względem projektu (QField: DCIM/...)
        "StorageMode": 0,
        "UseLink": True,
        "FullUrl": True,
    })
    data = QgsEditorWidgetSetup("DateTime", {
        "allow_null": True, "calendar_popup": True, "field_iso_format": True,
        "display_format": "yyyy-MM-dd HH:mm", "field_format": "yyyy-MM-ddTHH:mm:ss",
    })

    warstwa.setEditorWidgetSetup(idx("uuid"), QgsEditorWidgetSetup("Hidden", {}))
    warstwa.setEditorWidgetSetup(idx("typ"), vmap([(t["nazwa"], t["nazwa"]) for t in typy]))
    warstwa.setEditorWidgetSetup(idx("kategoria"), vmap([(k["nazwa"], k["kod"]) for k in kategorie]))
    warstwa.setEditorWidgetSetup(idx("wydzial"), vmap([(w["nazwa"], w["kod"]) for w in sl["wydzialy"]]))
    warstwa.setEditorWidgetSetup(idx("stan"), vmap([(s, s) for s in sl["stany"]]))
    warstwa.setEditorWidgetSetup(idx("opis"), QgsEditorWidgetSetup("TextEdit", {"IsMultiline": True, "UseHtml": False}))
    for n in ("zdjecie_1", "zdjecie_2", "zdjecie_3"):
        warstwa.setEditorWidgetSetup(idx(n), zdjecie)
    for n in ("data_dodania", "data_zmiany"):
        warstwa.setEditorWidgetSetup(idx(n), data)

    # wartości domyślne / wyliczane
    przypadki = []
    for k in kategorie:
        nazwy = [sql_str(t["nazwa"]) for t in typy if t["kategoria"] == k["kod"]]
        if nazwy:
            przypadki.append(f"WHEN \"typ\" IN ({', '.join(nazwy)}) THEN {sql_str(k['kod'])}")
    wyr_kategoria = "CASE " + " ".join(przypadki) + " ELSE \"kategoria\" END"

    domyslne = {
        "uuid": ("uuid('WithoutBraces')", False),
        "kategoria": (wyr_kategoria, True),   # przelicza się po wyborze typu
        "stan": (sql_str(sl["stany"][0]), False),
        "autor": ("coalesce(@cloud_username, @user_full_name, @user_account_name)", False),
        "data_dodania": ("now()", False),
        "data_zmiany": ("now()", True),
        "powierzchnia_m2": ("round(area(@geometry), 1)", True),
        "dlugosc_m": ("round(length(@geometry), 1)", True),
    }
    if len(sl["wydzialy"]) == 1:
        domyslne["wydzial"] = (sql_str(sl["wydzialy"][0]["kod"]), False)
    for n, (wyr, przy_zmianie) in domyslne.items():
        if idx(n) >= 0:
            warstwa.setDefaultValueDefinition(idx(n), QgsDefaultValue(wyr, przy_zmianie))

    # wymagane pola
    for n in ("typ", "wydzial"):
        warstwa.setFieldConstraint(idx(n), QgsFieldConstraints.ConstraintNotNull,
                                   QgsFieldConstraints.ConstraintStrengthHard)
    warstwa.setConstraintExpression(idx("kategoria"), "\"kategoria\" IS NOT NULL",
                                    "Wybierz kategorię (dla typu 'Inny obiekt' ręcznie).")

    # układ formularza: zakładki
    cfg = warstwa.editFormConfig()
    ustaw_uklad_drag_and_drop(cfg)
    korzen = cfg.invisibleRootContainer()
    korzen.clear()
    zakladki = [
        ("Obiekt", ["nazwa", "typ", "kategoria", "wydzial", "stan", "opis"]),
        ("Zdjęcia", ["zdjecie_1", "zdjecie_2", "zdjecie_3"]),
        ("Metadane", ["autor", "data_dodania", "data_zmiany", "powierzchnia_m2", "dlugosc_m"]),
    ]
    for tytul, pola in zakladki:
        kont = QgsAttributeEditorContainer(tytul, korzen)
        ustaw_kontener(kont, jako_zakladka=True)
        kont.setColumnCount(1)
        for n in pola:
            if idx(n) >= 0:
                kont.addChildElement(QgsAttributeEditorField(n, idx(n), kont))
        korzen.addChildElement(kont)
    for n in ("uuid", "autor", "data_dodania", "data_zmiany", "powierzchnia_m2", "dlugosc_m"):
        if idx(n) >= 0:
            cfg.setReadOnly(idx(n), True)
    warstwa.setEditFormConfig(cfg)

    warstwa.setDisplayExpression("coalesce(\"nazwa\", \"typ\")")

    # styl: kolor wg kategorii
    def symbol(kolor):
        c = QColor(kolor)
        if geom_klucz == "punkt":
            return QgsMarkerSymbol.createSimple({"name": "circle", "color": c.name(), "size": "3.2",
                                                 "outline_color": "255,255,255,255", "outline_width": "0.5"})
        if geom_klucz == "linia":
            return QgsLineSymbol.createSimple({"color": c.name(), "width": "1.2", "capstyle": "round"})
        return QgsFillSymbol.createSimple({"color": f"{c.red()},{c.green()},{c.blue()},90",
                                           "outline_color": c.name(), "outline_width": "0.5"})

    kat = [QgsRendererCategory(k["kod"], symbol(k["kolor"]), k["nazwa"]) for k in kategorie]
    kat.append(QgsRendererCategory("", symbol("#888888"), "Nieokreślona"))
    warstwa.setRenderer(QgsCategorizedSymbolRenderer("kategoria", kat))


# --------------------------------------------------------------------------------------
# Przykłady
# --------------------------------------------------------------------------------------
def zdjecie_przykladowe(sciezka: Path, podpis: str):
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    img = QImage(1200, 900, QImage.Format_RGB32)
    p = QPainter(img)
    g = QLinearGradient(0, 0, 0, 900)
    g.setColorAt(0, QColor("#bcd9e8"))
    g.setColorAt(0.6, QColor("#7fb07a"))
    g.setColorAt(1, QColor("#3f7d3a"))
    p.fillRect(img.rect(), g)
    p.setPen(QColor("white"))
    f = QFont()
    f.setPixelSize(56)
    p.setFont(f)
    p.drawText(img.rect(), Qt.AlignCenter, podpis)
    p.end()
    img.save(str(sciezka), "JPG", 85)


def dodaj_przyklady(gpkg: Path, katalog_projektu: Path, crs):
    tr = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"), crs, QgsProject.instance())
    teraz = QDateTime.currentDateTime()

    def pkt(lon, lat):
        return QgsPointXY(lon, lat)

    zdj = "DCIM/przyklad_zbiornik.jpg"
    zdjecie_przykladowe(katalog_projektu / zdj, "Zdjęcie przykładowe")

    obiekty = {
        "punkt": [
            dict(g=QgsGeometry.fromPointXY(pkt(19.49030, 51.77905)), nazwa="[PRZYKŁAD] Lipa przy wejściu",
                 typ="Drzewo", kategoria="zielona", wydzial="WFiIS"),
            dict(g=QgsGeometry.fromPointXY(pkt(19.49115, 51.77845)), nazwa="[PRZYKŁAD] Budka dla sikor",
                 typ="Budka lęgowa", kategoria="zielona", wydzial="WFiIS"),
            dict(g=QgsGeometry.fromPointXY(pkt(19.48985, 51.77852)), nazwa="[PRZYKŁAD] Zbiornik na deszczówkę",
                 typ="Zbiornik na deszczówkę", kategoria="niebieska", wydzial="WFiIS",
                 opis="Zbiera wodę z dachu; używana do podlewania rabat.", zdjecie_1=zdj),
            dict(g=QgsGeometry.fromPointXY(pkt(19.48720, 51.77830)), nazwa="[PRZYKŁAD] Poidło dla ptaków",
                 typ="Poidło dla ptaków i owadów", kategoria="niebieska", wydzial="WBiOŚ"),
        ],
        "linia": [
            dict(g=QgsGeometry.fromPolylineXY([pkt(19.48900, 51.77945), pkt(19.49060, 51.77938),
                                               pkt(19.49200, 51.77932)]),
                 nazwa="[PRZYKŁAD] Szpaler wzdłuż Pomorskiej", typ="Szpaler drzew",
                 kategoria="zielona", wydzial="WFiIS"),
        ],
        "poligon": [
            dict(g=QgsGeometry.fromPolygonXY([[pkt(19.49040, 51.77860), pkt(19.49100, 51.77860),
                                               pkt(19.49100, 51.77885), pkt(19.49040, 51.77885)]]),
                 nazwa="[PRZYKŁAD] Trawnik przed budynkiem", typ="Trawnik",
                 kategoria="zielona", wydzial="WFiIS"),
            dict(g=QgsGeometry.fromPolygonXY([[pkt(19.47850, 51.77600), pkt(19.47950, 51.77600),
                                               pkt(19.47950, 51.77640), pkt(19.47850, 51.77640)]]),
                 nazwa="[PRZYKŁAD] Łąka kwietna", typ="Łąka kwietna", kategoria="zielona",
                 wydzial="WBiOŚ", opis="Wysiew mieszanki rodzimych gatunków."),
            dict(g=QgsGeometry.fromPolygonXY([[pkt(19.47980, 51.77515), pkt(19.48020, 51.77510),
                                               pkt(19.48035, 51.77530), pkt(19.47995, 51.77540)]]),
                 nazwa="[PRZYKŁAD] Ogród deszczowy", typ="Ogród deszczowy", kategoria="niebieska",
                 wydzial="WBiOŚ", stan="Planowany"),
        ],
    }

    import uuid as uuidlib
    for klucz, lista in obiekty.items():
        nazwa_w = WARSTWY[klucz][0]
        w = QgsVectorLayer(f"{gpkg}|layername={nazwa_w}", nazwa_w, "ogr")
        feats = []
        for o in lista:
            f = QgsFeature(w.fields())
            g = QgsGeometry(o.pop("g"))
            g.transform(tr)
            f.setGeometry(g)
            f["uuid"] = str(uuidlib.uuid4())
            f["stan"] = o.pop("stan", "Istniejący – dobry")
            f["autor"] = "przykład"
            f["data_dodania"] = teraz
            f["data_zmiany"] = teraz
            for k, v in o.items():
                f[k] = v
            if klucz == "poligon":
                f["powierzchnia_m2"] = round(g.area(), 1)
            if klucz == "linia":
                f["dlugosc_m"] = round(g.length(), 1)
            feats.append(f)
        ok, _ = w.dataProvider().addFeatures(feats)
        print(f"  + {nazwa_w}: {len(feats)} obiektów przykładowych" + ("" if ok else " (BŁĄD)"))


# --------------------------------------------------------------------------------------
# Główna procedura
# --------------------------------------------------------------------------------------
def main():
    kat = katalog_glowny()
    sl = json.loads((kat / "slowniki.json").read_text(encoding="utf-8"))
    kat_proj = kat / "projekt"
    kat_proj.mkdir(exist_ok=True)
    (kat_proj / "DCIM").mkdir(exist_ok=True)
    gpkg = kat_proj / f"{NAZWA_PROJEKTU}.gpkg"
    qgz = kat_proj / f"{NAZWA_PROJEKTU}.qgz"
    crs = QgsCoordinateReferenceSystem(EPSG_ROBOCZY)

    print(f"Folder: {kat}")
    nowy = utworz_lub_uzupelnij_gpkg(gpkg, crs)
    if nowy and DODAJ_PRZYKLADY:
        dodaj_przyklady(gpkg, kat_proj, crs)

    proj = QgsProject()          # osobny obiekt – nie niszczy projektu otwartego w QGIS
    proj.setFileName(str(qgz))
    proj.setTitle(TYTUL_PROJEKTU)
    proj.setCrs(crs)
    proj.writeEntryBool("Paths", "/Absolute", False)

    drzewo = proj.layerTreeRoot()
    # kolejność w legendzie: punkty na górze, podkłady na dole
    for klucz in ("punkt", "linia", "poligon"):
        nazwa_w, alias, _ = WARSTWY[klucz]
        w = QgsVectorLayer(f"{gpkg}|layername={nazwa_w}", alias, "ogr")
        if not w.isValid():
            raise RuntimeError(f"Nie można wczytać warstwy {nazwa_w}")
        konfiguruj_warstwe(w, klucz, sl)
        proj.addMapLayer(w, False)
        drzewo.addLayer(w)

    for uri, nazwa, widoczna in ((ORTO_URI, "Ortofotomapa (Geoportal)", False),
                                 (OSM_URI, "OpenStreetMap", True)):
        r = QgsRasterLayer(uri, nazwa, "wms")
        if not r.isValid():
            print(f"  ! nie wczytano podkładu '{nazwa}' (brak internetu?) – pomijam")
            continue
        proj.addMapLayer(r, False)
        drzewo.addLayer(r).setItemVisibilityChecked(widoczna)

    tr = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"), crs, proj)
    zasieg = tr.transformBoundingBox(QgsRectangle(*ZASIEG_WGS84))
    proj.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(zasieg, crs))

    if not proj.write():
        raise RuntimeError("Nie udało się zapisać projektu")
    print(f"Zapisano projekt: {qgz}")
    return qgz


if QgsApplication.instance() is None:        # uruchomienie poza QGIS (testy)
    _app = QgsApplication([], True)
    _app.initQgis()
    main()
else:
    _sciezka = main()
    try:
        from qgis.utils import iface
        from qgis.PyQt.QtWidgets import QMessageBox
        if iface and QMessageBox.question(
                iface.mainWindow(), "Projekt gotowy",
                f"Zapisano:\n{_sciezka}\n\nOtworzyć go teraz? (bieżący projekt zostanie zamknięty)"
        ) == QMessageBox.Yes:
            QgsProject.instance().read(str(_sciezka))
    except ImportError:
        pass
