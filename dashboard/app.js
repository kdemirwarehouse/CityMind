(function () {
  "use strict";
  const { DENSITY_CLASSES, density, densityClass, totals, replayFrames } = CityLogic;
  const REFRESH_MS = 2000;
  const PLAY_MS = 500;
  const $ = (id) => document.getElementById(id);

  const map = L.map("map", { preferCanvas: true }).setView([38.6725, 39.193], 14);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    className: "base-tiles",
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
  }).addTo(map);
  const activeLayer = L.layerGroup().addTo(map);
  const alertLayer = L.layerGroup().addTo(map);
  let roads = new Map();
  let fitted = false;
  let frames = null; // doluysa tekrar oynatma açık, canlı veri çizilmez
  let playTimer = null;

  function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  // Leaflet'e metin yerine düğüm verilir; sunucudan gelen değerler HTML olarak yorumlanmaz.
  function lines(...texts) {
    const box = element("div");
    texts.forEach((text) => box.append(element("div", text)));
    return box;
  }

  async function getJson(path) {
    const response = await fetch(path, { cache: "no-store" });
    if (!response.ok) {
      const body = await response.json().catch(() => null);
      throw new Error(body?.error?.message ?? `HTTP ${response.status}`);
    }
    return response.json();
  }

  async function loadRoads() {
    if (roads.size) return;
    const data = await getJson("/api/v1/map/roads");
    roads = new Map(data.features.map((feature) => [feature.properties.sensor_id, feature]));
  }

  function drawTraffic(traffic) {
    activeLayer.clearLayers();
    const drawn = traffic.items
      .filter((item) => roads.has(item.sensor_id) && item.metrics.vehicle_count > 0)
      .map((item) => {
        const road = roads.get(item.sensor_id);
        return { item, road, value: density(item.metrics.vehicle_count, road.properties.length_m) };
      })
      // Yoğun parça üstte kalsın (iki yönlü yollarda çizgiler çakışır).
      .sort((a, b) => a.value - b.value);
    for (const { item, road, value } of drawn) {
      const points = road.geometry.coordinates.map(([lon, lat]) => [lat, lon]);
      L.polyline(points, { color: densityClass(value).color, weight: 7, opacity: 0.95 })
        .bindTooltip(lines(
          `${value.toFixed(1)} araç/km (${item.metrics.vehicle_count} araç)`,
          `Hız ${item.metrics.avg_speed_kmh.toFixed(1)} km/sa`,
        ))
        .addTo(activeLayer);
    }
    if (!fitted && drawn.length) {
      // Yalnızca ilk veride: sonrasında kullanıcının yakınlaştırması korunur.
      map.fitBounds(L.featureGroup(activeLayer.getLayers()).getBounds(), { padding: [30, 30] });
      fitted = true;
    }
    const summary = totals(drawn.map(({ item }) => item.metrics));
    $("sensors").textContent = summary.segments;
    $("vehicles").textContent = summary.vehicles;
    $("speed").textContent = summary.speed === null ? "–" : summary.speed.toFixed(1);
  }

  function drawAlerts(alerts) {
    alertLayer.clearLayers();
    const list = $("alerts");
    list.replaceChildren();
    for (const { anomaly, location } of alerts.items) {
      const point = [location.lat, location.lon];
      const title = `! ${anomaly.severity} · ${anomaly.metric_name} = ${anomaly.value}`;
      L.circleMarker(point, { radius: 9, color: "#ffffff", weight: 2, fillColor: "#6a4ce2", fillOpacity: 1 })
        .bindTooltip(lines(title, anomaly.reason))
        .addTo(alertLayer);
      const button = element("button", title);
      button.title = `${anomaly.sensor_id}: ${anomaly.reason}`;
      button.addEventListener("click", () => map.setView(point, 16));
      const row = element("li");
      row.append(button);
      list.append(row);
    }
    if (!alerts.count) list.append(element("li", "Anomali uyarısı yok.", "empty"));
    $("alert-count").textContent = alerts.count;
  }

  for (const item of DENSITY_CLASSES) {
    const swatch = element("i");
    swatch.style.background = item.color;
    const row = element("li");
    row.append(swatch, element("span", item.label));
    $("legend").append(row);
  }

  function stop() {
    clearInterval(playTimer);
    playTimer = null;
    $("play").textContent = "Oynat";
  }

  function showFrame(index) {
    $("timeline").value = index;
    drawTraffic(frames[index]);
    $("frame-time").textContent = `${index + 1}/${frames.length} · ${frames[index].timestamp}`;
  }

  // İlk karede tek araç olabilir; görünüm koşunun tamamında geçen yollara göre ayarlanır.
  function fitRun() {
    const points = frames
      .flatMap((frame) => frame.items)
      .filter((item) => roads.has(item.sensor_id) && item.metrics.vehicle_count > 0)
      .flatMap((item) => roads.get(item.sensor_id).geometry.coordinates.map(([lon, lat]) => [lat, lon]));
    if (!points.length) return;
    map.fitBounds(L.latLngBounds(points), { padding: [30, 30], animate: false });
    fitted = true;
  }

  $("run-file").addEventListener("change", async ({ target }) => {
    const file = target.files[0];
    if (!file) return;
    stop();
    try {
      await loadRoads();
      const loaded = replayFrames(await file.text());
      if (!loaded.length) throw new Error("Dosyada trafik olayı yok.");
      frames = loaded;
    } catch (error) {
      $("status").textContent = `Koşu açılamadı: ${error.message}`;
      $("status").className = "error";
      return;
    }
    $("timeline").max = frames.length - 1;
    for (const id of ["play", "timeline", "live"]) $(id).disabled = false;
    alertLayer.clearLayers();
    $("alerts").replaceChildren(element("li", "Tekrar oynatmada anomali gösterilmez.", "empty"));
    $("alert-count").textContent = "–";
    $("status").textContent = `Tekrar oynatma: ${file.name}`;
    $("status").className = "";
    fitRun();
    showFrame(0);
  });

  $("play").addEventListener("click", () => {
    if (playTimer) return stop();
    // Sondaysa baştan başla.
    if (Number($("timeline").value) === frames.length - 1) showFrame(0);
    $("play").textContent = "Durdur";
    playTimer = setInterval(() => {
      const next = Number($("timeline").value) + 1;
      if (next < frames.length) showFrame(next);
      if (next >= frames.length - 1) stop();
    }, PLAY_MS);
  });

  $("timeline").addEventListener("input", () => {
    stop();
    showFrame(Number($("timeline").value));
  });

  $("live").addEventListener("click", () => {
    stop();
    frames = null;
    $("run-file").value = "";
    $("frame-time").textContent = "";
    for (const id of ["play", "timeline", "live"]) $(id).disabled = true;
    $("status").textContent = "Canlı veri bekleniyor…";
  });

  async function refresh() {
    if (frames) return setTimeout(refresh, REFRESH_MS);
    try {
      await loadRoads();
      const [traffic, alerts] = await Promise.all([
        getJson("/api/v1/map/traffic"),
        getJson("/api/v1/map/alerts"),
      ]);
      if (frames) return setTimeout(refresh, REFRESH_MS); // yanıt beklenirken dosya açıldı
      drawTraffic(traffic);
      drawAlerts(alerts);
      $("status").textContent = traffic.latest_timestamp
        ? `Son veri zamanı (simülasyon): ${traffic.latest_timestamp}`
        : "Henüz trafik verisi yok.";
      $("status").className = "";
    } catch (error) {
      $("status").textContent = `Veri alınamadı: ${error.message}`;
      $("status").className = "error";
    }
    setTimeout(refresh, REFRESH_MS);
  }

  refresh();
})();
