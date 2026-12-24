// Ekrandan bağımsız hesaplar. Tarayıcıda CityLogic, testte CommonJS modülüdür.
(function (root) {
  "use strict";

  // Alt sınıra göre artan sırada; tek renk ailesi, açıktan koyuya.
  const DENSITY_CLASSES = [
    { from: 0, label: "15'ten az", color: "#fd8d3c" },
    { from: 15, label: "15 – 30", color: "#e6550d" },
    { from: 30, label: "30 – 60", color: "#bd0026" },
    { from: 60, label: "60 ve üzeri", color: "#67000d" },
  ];

  // ADR-0007: araç / km, şerit sayısı hesaba katılmaz.
  function density(vehicleCount, lengthM) {
    return (1000 * vehicleCount) / lengthM;
  }

  function densityClass(value) {
    return DENSITY_CLASSES.reduce((found, item) => (value >= item.from ? item : found));
  }

  // Göstergeler yalnızca haritada çizilen ölçümlerden gelir. Hız araç sayısıyla ağırlıklıdır.
  function totals(metrics) {
    const vehicles = metrics.reduce((sum, m) => sum + m.vehicle_count, 0);
    const distance = metrics.reduce((sum, m) => sum + m.vehicle_count * m.avg_speed_kmh, 0);
    return { segments: metrics.length, vehicles, speed: vehicles ? distance / vehicles : null };
  }

  const api = { DENSITY_CLASSES, density, densityClass, totals };
  if (typeof module !== "undefined") module.exports = api;
  else root.CityLogic = api;
})(this);
