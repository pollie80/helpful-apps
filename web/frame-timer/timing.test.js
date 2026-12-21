const test = require('node:test');
const assert = require('node:assert');
const T = require('./timing.js');
const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} != ${b}`);
const at = (n, fps) => Array.from({ length: n }, (_, i) => i / fps);

test('constant 240 fps', () => {
  const m = T.measure(at(240, 240), 24, 72);
  near(m.seconds, 0.2); assert.equal(m.frames, 48); near(m.error, 1 / 240);
});
test('capture rate overrides slowed file timestamps', () => {
  const m = T.measure(at(300, 30), 0, 240, 240);
  near(m.seconds, 1); near(m.error, 1 / 240);
});
test('variable frame rate uses real timestamps', () => {
  const ts = [5, 5.004, 5.008, 5.028, 5.032];
  near(T.measure(ts, 0, 3).seconds, 0.028); near(T.measure(ts, 0, 3).error, 0.02);
  assert.ok(T.isVariable(ts));
});
test('millisecond rounding is neither variable nor the wrong rate', () => {
  const ts = at(481, 240).map(t => Math.round(t * 1000) / 1000);
  assert.ok(!T.isVariable(ts)); near(T.fps(ts), 240);
});
test('B before A is negative', () => near(T.measure(at(100, 100), 50, 25).seconds, -0.25));
test('indexAt finds every frame', () => {
  const ts = at(500, 240).map(t => t + 3);
  for (const r of [undefined, 960]) ts.forEach((_, i) => assert.equal(T.indexAt(ts, T.time(ts, i, r), r), i));
  assert.equal(T.indexAt(ts, 99), 499);
});
test('stopwatch holds before the start and after the end', () => {
  const ts = at(480, 240);
  assert.deepEqual([0, 24, 48, 72, 400].map(i => T.clock(T.elapsed(ts, 24, 72, i))), ['0.000', '0.000', '0.100', '0.200', '0.200']);
  assert.equal(T.clock(T.elapsed(at(300, 30), 0, 240, 240, 240)), '1.000');
});
test('clock rolls over to minutes', () => {
  assert.equal(T.clock(59.9996), '1:00.000'); assert.equal(T.clock(65.4321), '1:05.432');
});
