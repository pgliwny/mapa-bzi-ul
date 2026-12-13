/* Mapa błękitno-zielonej infrastruktury UŁ
 * Dane: data/*.geojson (eksport skryptem 02_eksportuj_na_www.py), słowniki: data/slowniki.json
 */
(() => {
  "use strict";

  const PLIKI = ["data/bzi_poligony.geojson", "data/bzi_linie.geojson", "data/bzi_punkty.geojson"];
  const START = { centrum: [51.7775, 19.4855], zoom: 16 };

  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const liczba = (x, jedn) => x == null ? "" :
    `${Number(x).toLocaleString("pl-PL", { maximumFractionDigits: 1 })} ${jedn}`;
  const odmiana = (n, jeden, kilka, wiele) => {
    if (n === 1) return jeden;
    const d = n % 10, s = n % 100;
    return d >= 2 && d <= 4 && (s < 12 || s > 14) ? kilka : wiele;
  };

  // ---------- mapa ----------
  const mapa = L.map("mapa", { zoomControl: true, preferCanvas: false })
    .setView(START.centrum, START.zoom);

  const osm = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 20, maxNativeZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(mapa);
  const orto = L.tileLayer.wms("https://mapy.geoportal.gov.pl/wss/service/PZGIK/ORTO/WMS/StandardResolution", {
    layers: "Raster", format: "image/jpeg", transparent: false, maxZoom: 20,
    attribution: 'Ortofotomapa &copy; <a href="https://www.geoportal.gov.pl">GUGiK</a>',
  });
  L.control.layers({ "Mapa (OSM)": osm, "Ortofotomapa": orto }, null, { position: "topright" }).addTo(mapa);
  L.control.scale({ imperial: false }).addTo(mapa);

  const grupa = L.featureGroup().addTo(mapa);

  // ---------- stan ----------
  let SL = null;
  const obiekty = [];              // { f, warstwa, szukaj }
  const wybrane = { wydzialy: new Set(), typy: new Set(), tekst: "" };

  const kolorKat = (kod) => SL.kategorie.find((k) => k.kod === kod)?.kolor ?? "#888888";
  const nazwaWydz = (kod) => SL.wydzialy.find((w) => w.kod === kod)?.nazwa ?? kod ?? "—";
  const nazwaKat = (kod) => SL.kategorie.find((k) => k.kod === kod)?.nazwa ?? "Nieokreślona";

  function komunikat(tekst) {
    const el = $("#komunikat");
    el.hidden = !tekst;
    el.textContent = tekst || "";
  }

  // ---------- dymek ----------
  function dymek(p) {
    const zdj = p.zdjecia || [];
    const foto = zdj.length
      ? `<a href="${esc(zdj[0].duze)}" target="_blank" rel="noopener"><img class="dymek__foto" src="${esc(zdj[0].miniatura)}" alt="Zdjęcie: ${esc(p.nazwa || p.typ)}" loading="lazy"></a>`
      : "";
    const galeria = zdj.length > 1
      ? `<div class="dymek__galeria">${zdj.slice(1).map((z, i) =>
          `<a href="${esc(z.duze)}" target="_blank" rel="noopener"><img src="${esc(z.miniatura)}" alt="Zdjęcie ${i + 2}" loading="lazy"></a>`).join("")}</div>`
      : "";
    const miara = p.powierzchnia_m2 != null ? ["Powierzchnia", liczba(p.powierzchnia_m2, "m²")]
      : p.dlugosc_m != null ? ["Długość", liczba(p.dlugosc_m, "m")] : null;
    const wiersze = [
      ["Wydział", nazwaWydz(p.wydzial)],
      ["Stan", p.stan],
      miara,
      ["Dodano", p.data_dodania ? p.data_dodania.slice(0, 10) : null],
    ].filter((w) => w && w[1]);
    return `<div class="dymek">${foto}${galeria}
      <div class="dymek__tresc">
        <span class="dymek__typ" style="background:${kolorKat(p.kategoria)}">${esc(p.typ || "Obiekt")}</span>
        <h3>${esc(p.nazwa || p.typ || "Bez nazwy")}</h3>
        ${p.opis ? `<p>${esc(p.opis)}</p>` : ""}
        <dl>${wiersze.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
      </div></div>`;
  }

  function styl(f) {
    const c = kolorKat(f.properties.kategoria);
    const t = f.geometry.type;
    if (t.includes("Polygon")) return { color: c, weight: 2, fillColor: c, fillOpacity: 0.32 };
    return { color: c, weight: 5, opacity: 0.9, lineCap: "round" };
  }

  // ---------- filtry ----------
  function pasuje(o) {
    const p = o.f.properties;
    return wybrane.wydzialy.has(p.wydzial ?? "")
      && wybrane.typy.has(p.typ ?? "")
      && (!wybrane.tekst || o.szukaj.includes(wybrane.tekst));
  }

  function opcja(nazwa, wartosc, n, kolor, zbior) {
    const id = `o-${Math.random().toString(36).slice(2, 9)}`;
    const el = document.createElement("label");
    el.className = "opcja";
    el.htmlFor = id;
    el.innerHTML = `<input type="checkbox" id="${id}" checked>
      ${kolor ? `<span class="opcja__znak" style="background:${kolor}"></span>` : ""}
      <span class="opcja__nazwa">${esc(nazwa)}</span><span class="opcja__n">${n}</span>`;
    el.querySelector("input").addEventListener("change", (e) => {
      e.target.checked ? zbior.add(wartosc) : zbior.delete(wartosc);
      odswiez();
    });
    return el;
  }

  function zbudujFiltry() {
    const licz = (klucz) => obiekty.reduce((m, o) => {
      const v = o.f.properties[klucz] ?? "";
      m.set(v, (m.get(v) || 0) + 1);
      return m;
    }, new Map());

    // wydziały: najpierw ze słownika, potem ewentualne nieznane kody z danych
    const nW = licz("wydzial");
    const kody = [...SL.wydzialy.map((w) => w.kod), ...[...nW.keys()].filter((k) => !SL.wydzialy.some((w) => w.kod === k))];
    const boxW = $("#f-wydzialy");
    boxW.innerHTML = "";
    kody.forEach((k) => {
      wybrane.wydzialy.add(k);
      boxW.appendChild(opcja(k ? nazwaWydz(k) : "Bez przypisania", k, nW.get(k) || 0, null, wybrane.wydzialy));
    });

    // typy: tylko te, które występują w danych, pogrupowane wg kategorii
    const nT = licz("typ");
    const boxT = $("#f-typy");
    boxT.innerHTML = "";
    const grupy = [...SL.kategorie.map((k) => k.kod), null];
    grupy.forEach((kat) => {
      const typy = [...nT.keys()].filter((t) => {
        const o = obiekty.find((x) => (x.f.properties.typ ?? "") === t && (x.f.properties.kategoria ?? null) === kat);
        return !!o;
      });
      if (!typy.length) return;
      const h = document.createElement("h3");
      h.textContent = nazwaKat(kat);
      boxT.appendChild(h);
      typy.sort((a, b) => a.localeCompare(b, "pl")).forEach((t) => {
        wybrane.typy.add(t);
        boxT.appendChild(opcja(t || "Bez typu", t, nT.get(t), kolorKat(kat), wybrane.typy));
      });
    });
  }

  // ---------- widok ----------
  function odswiez() {
    grupa.clearLayers();
    const widoczne = obiekty.filter(pasuje);
    widoczne.forEach((o) => grupa.addLayer(o.warstwa));

    // bilans
    const nZ = widoczne.filter((o) => o.f.properties.kategoria === "zielona").length;
    const nN = widoczne.filter((o) => o.f.properties.kategoria === "niebieska").length;
    const pasek = $("#pasek");
    pasek.innerHTML = `
      <div class="bilans__segment bilans__segment--zielona" data-n="${nZ}" style="flex-grow:${nZ}; background:${kolorKat("zielona")}"></div>
      <div class="bilans__segment bilans__segment--niebieska" data-n="${nN}" style="flex-grow:${nN}; background:${kolorKat("niebieska")}"></div>`;
    pasek.setAttribute("aria-label", `${nZ} obiektów zielonych, ${nN} błękitnych`);
    $("#bilans-opis").innerHTML =
      `<span><b>${nZ}</b> ${odmiana(nZ, "zielony", "zielone", "zielonych")}</span><span><b>${nN}</b> ${odmiana(nN, "błękitny", "błękitne", "błękitnych")}</span>`;

    // lista
    $("#lista-naglowek").textContent = `Obiekty na mapie: ${widoczne.length}`;
    $("#przelacz").textContent = `Filtry i lista (${widoczne.length})`;
    const ul = $("#lista");
    ul.innerHTML = "";
    if (!widoczne.length) {
      ul.innerHTML = `<li class="lista__pusto">Żaden obiekt nie spełnia wybranych warunków. Zaznacz więcej wydziałów lub rodzajów.</li>`;
      return;
    }
    widoczne
      .slice()
      .sort((a, b) => (a.f.properties.nazwa || "").localeCompare(b.f.properties.nazwa || "", "pl"))
      .forEach((o) => {
        const p = o.f.properties;
        const li = document.createElement("li");
        li.innerHTML = `<button type="button">
          <span class="lista__kropka" style="background:${kolorKat(p.kategoria)}"></span>
          <span class="lista__nazwa">${esc(p.nazwa || p.typ || "Bez nazwy")}</span>
          <span class="lista__wydz">${esc(p.wydzial || "")}</span>
          <span class="lista__typ">${esc(p.typ || "")}</span></button>`;
        li.querySelector("button").addEventListener("click", () => pokaz(o));
        ul.appendChild(li);
      });
  }

  function pokaz(o, bezAnimacji = false) {
    const w = o.warstwa;
    const opcje = bezAnimacji ? { animate: false } : {};
    if (w.getBounds) mapa.fitBounds(w.getBounds(), { maxZoom: 19, padding: [40, 40], ...opcje });
    else mapa.setView(w.getLatLng(), Math.max(mapa.getZoom(), 18), opcje);
    zamknijPanel();
    setTimeout(() => w.openPopup(), bezAnimacji ? 0 : 350);
  }

  // ---------- panel na telefonie ----------
  const panel = $("#panel");
  function otworzPanel() { panel.classList.add("otwarty"); $("#przelacz").setAttribute("aria-expanded", "true"); }
  function zamknijPanel() { panel.classList.remove("otwarty"); $("#przelacz").setAttribute("aria-expanded", "false"); }
  $("#przelacz").addEventListener("click", otworzPanel);
  $("#zamknij").addEventListener("click", zamknijPanel);

  $("#szukaj").addEventListener("input", (e) => {
    wybrane.tekst = e.target.value.trim().toLocaleLowerCase("pl");
    odswiez();
  });
  $("#reset").addEventListener("click", () => {
    $("#szukaj").value = "";
    wybrane.tekst = "";
    zbudujFiltry();
    odswiez();
  });

  // ---------- wczytanie danych ----------
  async function pobierz(url) {
    const r = await fetch(url, { cache: "no-cache" });
    if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
    return r.json();
  }

  async function start() {
    try {
      SL = await pobierz("data/slowniki.json");
    } catch (e) {
      komunikat("Nie udało się wczytać danych. Uruchom skrypt eksportu i otwórz stronę przez serwer (np. python -m http.server), a nie bezpośrednio z pliku.");
      console.error(e);
      return;
    }
    const kolekcje = await Promise.allSettled(PLIKI.map(pobierz));
    kolekcje.forEach((k, i) => {
      if (k.status !== "fulfilled") { console.warn("Brak pliku", PLIKI[i]); return; }
      L.geoJSON(k.value, {
        style: styl,
        pointToLayer: (f, ll) => L.circleMarker(ll, {
          radius: 7, color: "#ffffff", weight: 2, fillColor: kolorKat(f.properties.kategoria), fillOpacity: 1,
        }),
        onEachFeature: (f, warstwa) => {
          const p = f.properties;
          warstwa.bindPopup(() => dymek(p), { maxWidth: 300, minWidth: 280 });
          warstwa.on("popupopen", () => history.replaceState(null, "", `#obiekt=${encodeURIComponent(p.uuid)}`));
          warstwa.on("popupclose", () => history.replaceState(null, "", location.pathname + location.search));
          obiekty.push({
            f, warstwa,
            szukaj: [p.nazwa, p.opis, p.typ].filter(Boolean).join(" ").toLocaleLowerCase("pl"),
          });
        },
      });
    });

    try {
      const meta = await pobierz("data/meta.json");
      $("#aktualizacja").textContent = `Dane zaktualizowano ${new Date(meta.wygenerowano).toLocaleDateString("pl-PL", { day: "numeric", month: "long", year: "numeric" })}.`;
    } catch { /* brak meta.json nie jest błędem */ }

    if (!obiekty.length) {
      komunikat("Na mapie nie ma jeszcze żadnych obiektów. Dodaj je w QGIS lub QField i ponownie uruchom eksport.");
    }
    zbudujFiltry();
    odswiez();

    const hash = decodeURIComponent(location.hash.replace(/^#obiekt=/, ""));
    const cel = hash && obiekty.find((o) => o.f.properties.uuid === hash);
    if (cel) pokaz(cel, true);
    else if (obiekty.length) mapa.fitBounds(grupa.getBounds(), { padding: [30, 30], maxZoom: 18 });
  }

  start();
})();
