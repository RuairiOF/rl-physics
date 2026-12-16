// node --test input/rlinput.test.ts   (Node 23.6 or later runs TypeScript directly)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { deadzoneAxis, deadzoneStick, scaleInput, mapControls, cleanCarSettings, hasDodgeInput, quantise, dequantise, DEFAULT_STICK, type DeviceState } from './rlinput.ts';

const near = (a: number, b: number, e = 1e-6) => assert.ok(Math.abs(a - b) < e, `${a} != ${b}`);
const D = Math.SQRT1_2;
const idle: DeviceState = {
  stickX: 0, stickY: 0, throttleTrigger: 0, reverseTrigger: 0, forward: false, reverse: false, left: false, right: false,
  jump: false, boost: false, powerslide: false, airRoll: false, airRollLeft: false, airRollRight: false, keyboard: false,
};

test('per-axis deadzone cuts and rescales like UE3', () => {
  near(deadzoneAxis(0.2, 0.2), 0);
  near(deadzoneAxis(0.6, 0.2), 0.5);
  near(deadzoneAxis(-1, 0.2), -1);
  near(deadzoneAxis(0.3, 0), 0.3);
});

test('cross: a full diagonal on a round gate reads about 0.63 per axis at 0.2', () => {
  const [x, y] = deadzoneStick(D, -D, 0.2, 'cross');
  near(x, (D - 0.2) / 0.8); near(y, -(D - 0.2) / 0.8);
  assert.deepEqual(deadzoneStick(0.15, -0.9, 0.2, 'cross')[0], 0);
});

test('square: full pushes reach 1 on the major axis and (1, 1) on the diagonal', () => {
  const [x, y] = deadzoneStick(D, D, 0.2, 'square');
  near(x, 1); near(y, 1);
  const [a, b] = deadzoneStick(0.5, -Math.sqrt(3) / 2, 0.2, 'square');
  near(b, -1); near(a, 1 / Math.sqrt(3));
  assert.deepEqual(deadzoneStick(0.1, 0.1, 0.2, 'square'), [0, 0]);
});

test('circle: radial, clamped to the unit circle', () => {
  const [x, y] = deadzoneStick(D, D, 0.2, 'circle');
  near(x, D); near(y, D);
  const [p, q] = deadzoneStick(0.6, 0, 0.2, 'circle');
  near(p, 0.5); near(q, 0);
});

test('sensitivity helper: multiply and clamp, digital at 10', () => {
  near(scaleInput(0.3, 2), 0.6);
  near(scaleInput(0.6, 2), 1);
  near(scaleInput(-0.3, 10), -1);
  near(scaleInput(0, 10), 0);
  near(scaleInput(0.3, 9.9995), 1);
});

test('keyboard bindings: W is throttle and nose-down pitch; air pitch safety only on keyboard', () => {
  const k = mapControls({ ...idle, forward: true, keyboard: true });
  assert.equal(k.throttle, 1); assert.equal(k.pitch, -1); assert.equal(k.airPitchSafety, true);
  assert.equal(mapControls({ ...idle, forward: true }).airPitchSafety, false);
  assert.equal(mapControls({ ...idle, forward: true, keyboard: true }, { ...DEFAULT_STICK, airPitchSafety: false }).airPitchSafety, false);
});

test('air roll moves steer onto roll; directional roll keeps yaw', () => {
  const free = mapControls({ ...idle, right: true, airRoll: true });
  assert.equal(free.roll, 1); assert.equal(free.yaw, 0); assert.equal(free.steer, 1);
  const dir = mapControls({ ...idle, left: true, airRollRight: true });
  assert.equal(dir.roll, 1); assert.equal(dir.yaw, -1);
});

test('triggers use a 0.1 deadzone; the stick wins over keys when outside its deadzone', () => {
  near(mapControls({ ...idle, throttleTrigger: 0.55 }).throttle, 0.5);
  assert.equal(mapControls({ ...idle, throttleTrigger: 0.05 }).throttle, 0);
  near(mapControls({ ...idle, right: true, stickX: -0.6 }).steer, -0.5);
  assert.equal(mapControls({ ...idle, right: true, stickX: -0.1 }).steer, 1);
});

test('dodge input is the sum of the three axes', () => {
  assert.equal(hasDodgeInput(-0.5, 0.3, 0, 0.8), true);
  assert.equal(hasDodgeInput(-0.5, 0.2, 0, 0.8), false);
});

test('car settings are clamped to the game ranges', () => {
  assert.deepEqual(cleanCarSettings(null), { dodgeDeadzone: 0.8, steeringSensitivity: 1, aerialSensitivity: 1 });
  assert.deepEqual(cleanCarSettings({ dodgeDeadzone: 0.05, steeringSensitivity: 12, aerialSensitivity: 2.345 }),
    { dodgeDeadzone: 0.1, steeringSensitivity: 10, aerialSensitivity: 2.35 });
});

test('byte quantisation round trip', () => {
  assert.equal(quantise(1), 127); assert.equal(quantise(-1.2), -127);
  assert.equal(dequantise(-128), -1); near(dequantise(64), 64 / 127);
});
