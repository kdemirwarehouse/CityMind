// Kayıtlı ambulans koşusunu sunucu API'si olmadan oynatır (ADR-0012).
(function () {
  "use strict";
  const { density, densityClass } = CityLogic;
  const PLAY_MS = 150;
  const LIGHT_COLORS = { G: "#1a9850", g: "#1a9850", y: "#f4b400", r: "#d73027" };
  const ROWS = [
    ["ambulance_s", "Ambulans varışı (s)"],
    ["ambulance_waiting_s", "Ambulans beklemesi (s)"],
    ["others_waiting_s", "Diğer araç beklemesi (s)"],
    ["mean_queue", "Ortalama duran araç"],
  ];
  const $ = (id) => document.getElementById(id);

  const map = L.map("map", { preferCanvas: true }).setView([38.675, 39.19], 14);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    className: "base-tiles",
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
  }).addTo(map);
  const layer = L.layerGroup();
  let data = null;
  let timer = null;

  const method = () => ($("smart").checked ? "acik" : "kapali");

  function fillTable(table, values) {
    const row = (cells, tag) => {
      const tr = document.createElement("tr");
      cells.forEach((text, i) => {
        const cell = document.createElement(tag);
        cell.textContent = text;
        if (i && (i === 1 ? "kapali" : "acik") === method()) cell.className = "chosen";
        tr.append(cell);
      });
      return tr;
    };
    table.replaceChildren(row(["", "Kapalı", "Açık"], "th"), ...ROWS.map(([key, label]) =>
      row([label, values.kapali[key].toFixed(1), values.acik[key].toFixed(1)], "td")));
  }

  function draw() {
    const run = data.runs[method()];
    const frame = run.frames[Number($("timeline").value)];
    layer.clearLayers();
    for (const [edge, count] of Object.entries(frame.edges)) {
      const color = densityClass(density(count, data.lengths[edge])).color;
      L.polyline(data.roads[edge], { color, weight: 5 }).addTo(layer);
    }
    for (const [light, point] of Object.entries(data.lights)) {
      // Ambulans geçtikten sonra ışığın rengi kayıtta yoktur; gri gösterilir.
      const color = LIGHT_COLORS[frame.lights[light]] || "#999999";
      L.circleMarker(point, { radius: 7, color: "#ffffff", weight: 2, fillColor: color, fillOpacity: 1 }).addTo(layer);
    }
    if (frame.ambulance) {
      L.circleMarker(frame.ambulance, { radius: 10, color: "#ffffff", weight: 3, fillColor: "#6a4ce2", fillOpacity: 1 })
        .bindTooltip("Ambulans", { permanent: true, direction: "top" })
        .addTo(layer);
    }
    const since = frame.t - data.depart_s;
    let state = `yolda ${since} s`;
    if (since < 0) state = `${-since} s sonra yola çıkacak`;
    else if (since >= run.ambulance_s) state = `vardı: ${run.ambulance_s.toFixed(0)} s`;
    $("frame-time").textContent = `Ambulans ${state}`;
  }

  function stop() {
    clearInterval(timer);
    timer = null;
    $("play").textContent = "Oynat";
  }

  $("play").addEventListener("click", () => {
    if (timer) return stop();
    const timeline = $("timeline");
    if (timeline.value === timeline.max) timeline.value = 0;
    $("play").textContent = "Durdur";
    timer = setInterval(() => {
      timeline.value = Number(timeline.value) + 1;
      draw();
      if (timeline.value === timeline.max) stop();
    }, PLAY_MS);
  });
  $("timeline").addEventListener("input", () => {
    stop();
    draw();
  });
  // Anahtar aynı anı koruyarak diğer koşuya geçer.
  $("smart").addEventListener("change", () => {
    $("smart-state").textContent = $("smart").checked ? "açık" : "kapalı";
    if (!data) return;
    fillTable($("this-run"), data.runs);
    if (data.average) fillTable($("average"), data.average);
    draw();
  });

  fetch("data/ambulans.json")
    .then((response) => {
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.json();
    })
    .then((loaded) => {
      data = loaded;
      $("trip").textContent = `${data.origin} → ${data.destination}`;
      const route = data.route.map((edge) => data.roads[edge]);
      L.polyline(route, { color: "#6a4ce2", weight: 3, dashArray: "6 8" }).addTo(map);
      map.fitBounds(L.polyline(route).getBounds(), { padding: [30, 30], animate: false });
      layer.addTo(map);
      $("timeline").max = data.runs.kapali.frames.length - 1;
      for (const id of ["play", "timeline"]) $(id).disabled = false;
      $("average-title").textContent = `${data.seeds} tohum ortalaması (${data.profile})`;
      $("status").textContent = `Profil ${data.profile}, tohum ${data.seed}. © OpenStreetMap contributors.`;
      $("smart").dispatchEvent(new Event("change"));
    })
    .catch((error) => {
      $("status").textContent = `Kayıt açılamadı: ${error.message}`;
      $("status").className = "error";
    });
})();
