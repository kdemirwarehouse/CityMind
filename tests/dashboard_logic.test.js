const test = require("node:test");
const assert = require("node:assert");
const { DENSITY_CLASSES, density, densityClass, totals } = require("../dashboard/logic.js");

test("yoğunluk araç/km olarak hesaplanır", () => {
  assert.strictEqual(density(3, 150), 20);
});

test("sınıf sınırları alt değere dahildir", () => {
  assert.strictEqual(densityClass(0), DENSITY_CLASSES[0]);
  assert.strictEqual(densityClass(14.9), DENSITY_CLASSES[0]);
  assert.strictEqual(densityClass(15), DENSITY_CLASSES[1]);
  assert.strictEqual(densityClass(500), DENSITY_CLASSES[3]);
});

test("göstergeler araç sayısıyla ağırlıklı hız verir", () => {
  const metrics = [{ vehicle_count: 3, avg_speed_kmh: 20 }, { vehicle_count: 1, avg_speed_kmh: 60 }];
  assert.deepStrictEqual(totals(metrics), { segments: 2, vehicles: 4, speed: 30 });
  assert.deepStrictEqual(totals([]), { segments: 0, vehicles: 0, speed: null });
});

test("replayFrames groups traffic events by time", () => {
  const { replayFrames } = require("../dashboard/logic.js");
  const line = (timestamp, sensor_type = "traffic") => JSON.stringify({ timestamp, sensor_type });
  const text = [line("2026-12-22T09:00:20Z"), line("2026-12-22T09:00:10Z"), line("2026-12-22T09:00:10Z"),
    line("2026-12-22T09:00:05Z", "energy"), ""].join("\r\n");
  const frames = replayFrames(text);
  assert.deepStrictEqual(frames.map((f) => [f.timestamp, f.items.length]),
    [["2026-12-22T09:00:10Z", 2], ["2026-12-22T09:00:20Z", 1]]);
});
