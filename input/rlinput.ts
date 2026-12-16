// Rocket League's controller handling, taken from the game's settings, config and scripts.
//
// What the game does with a controller each frame:
//   1. Deadzones, per key: the stick axes use the player's controller deadzone, the triggers 0.1
//      (TAGame/Config/DefaultInput.ini, GamepadDeadzones). Each axis is cut and rescaled on its own
//      (UE3 axis code at 0x1409d78ce), which gives the cross-shaped dead area players call "Cross".
//   2. Bindings: throttle from the triggers (or W/S), steer and yaw from stick X (or A/D), pitch
//      from stick Y (or W/S). Holding air roll moves the steer axis onto roll and zeroes yaw. Air
//      roll left/right set roll to -1/+1 and leave yaw on the stick.
//   3. PlayerController_TA.PlayerMove takes the dodge axes from these values: DodgeForward = -pitch,
//      DodgeRight = yaw. On keyboard it then runs the air pitch safety (see airPitchSafety below).
//   4. Sensitivities are applied by the car itself: steering sensitivity in VehicleSim, aerial
//      sensitivity in the air control component. They are settings that travel with the controls,
//      never pre-multiplied into them, because dodges read the unscaled stick.
//
// Everything here is plain arithmetic with no DOM access, so it runs the same in a browser, a
// worker or Node.

/** Settings the car reads (CarConfig in the C++ core). Store them with any recorded run. */
export interface CarSettings {
  /** Dodge deadzone: |pitch| + |yaw| + |roll| must reach this for a jump in the air to dodge. */
  dodgeDeadzone: number;
  /** Ground steering sensitivity, 1 to 10. */
  steeringSensitivity: number;
  /** Aerial sensitivity, 1 to 10. 10 makes the air axes digital. */
  aerialSensitivity: number;
}

/** Defaults a new player gets (Default__ProfileGamepadSave_TA in TAGame.upk). */
export const GAME_DEFAULTS = {
  controllerDeadzone: 0.2,
  dodgeDeadzone: 0.8,
  steeringSensitivity: 1,
  aerialSensitivity: 1,
  triggerDeadzone: 0.1,
  /** Default__ProfilePCSave_TA.bAirPitchSafetyEnabled */
  airPitchSafety: true,
} as const;

/** Slider ranges in the game's settings menu (Default__GFxData_Settings_TA), all in steps of 0.01. */
export const SETTING_LIMITS = {
  controllerDeadzone: [0, 0.75],
  dodgeDeadzone: [0.1, 1],
  steeringSensitivity: [1, 10],
  aerialSensitivity: [1, 10],
  keyboardAxisBlend: [0, 0.25],
} as const;

/** Sensitivities at or above this make an axis digital (third argument of the helper at 0x1403a05b0). */
export const SENSITIVITY_MAX = 10;

/**
 * Stick deadzone shapes.
 *  - cross: the game's own handling. Each axis is cut and rescaled separately, so a push close to
 *    one axis snaps the other to zero, and a full diagonal on a round gate reads about 0.71 per axis.
 *  - square: the round gate is stretched onto a square, so a full push anywhere within 45 degrees of
 *    an axis reads 1.0 on that axis and a full diagonal reads (1, 1). Steam Input offers this as
 *    "Square". It makes full flip cancels much easier: a cancel needs the pitch axis at exactly 1.
 *  - circle: radial deadzone, rescaled along the push direction and clamped to the unit circle.
 */
export type DeadzoneShape = 'cross' | 'square' | 'circle';

export const clamp = (v: number, lo: number, hi: number): number => (v < lo ? lo : v > hi ? hi : v);

/** One axis through a deadzone with rescale, as UE3 does it (0x1409d78ce):
 *  v > 0 ? max(0, v - dz) : -max(0, -v - dz), then divided by (1 - dz). */
export function deadzoneAxis(v: number, dz: number): number {
  if (!(dz > 0) || !(dz < 1)) return clamp(v, -1, 1);
  const out = v > 0 ? Math.max(0, v - dz) : -Math.max(0, -v - dz);
  return clamp(out / (1 - dz), -1, 1);
}

/** The left stick (raw, -1 to 1 per axis) through a deadzone of the given shape. */
export function deadzoneStick(x: number, y: number, dz: number, shape: DeadzoneShape = 'cross'): [number, number] {
  x = clamp(x, -1, 1);
  y = clamp(y, -1, 1);
  if (shape === 'cross') return [deadzoneAxis(x, dz), deadzoneAxis(y, dz)];
  const r = Math.min(1, Math.hypot(x, y));
  if (r <= dz || r === 0) return [0, 0];
  const k = (r - dz) / (1 - dz) / r;
  if (shape === 'circle') {
    const m = Math.hypot(x, y);
    return [clamp((x / m) * r * k, -1, 1), clamp((y / m) * r * k, -1, 1)];
  }
  // square: stretch so the larger axis carries the full radius, then rescale the live range
  const m = Math.max(Math.abs(x), Math.abs(y));
  return [clamp((x / m) * r * k, -1, 1), clamp((y / m) * r * k, -1, 1)];
}

/** The game's sensitivity helper (0x1403a05b0). Sensitivities at the maximum (within 0.001) turn
 *  the axis digital; otherwise the value is multiplied and clamped. The C++ core applies this
 *  itself; it is here for previews and tests. */
export function scaleInput(v: number, sensitivity: number, max = SENSITIVITY_MAX): number {
  if (sensitivity > max || Math.abs(sensitivity - max) < 0.001) v = v > 0 ? 1 : v < 0 ? -1 : 0;
  v *= sensitivity;
  return v < -1 ? -1 : Math.min(v, 1);
}

/** Whether a jump in the air dodges (Car_TA.HasDodgeInput): |DodgeForward| + |DodgeRight| + |Roll| >= deadzone. */
export function hasDodgeInput(pitch: number, yaw: number, roll: number, dodgeDeadzone: number): boolean {
  return Math.abs(pitch) + Math.abs(yaw) + Math.abs(roll) >= dodgeDeadzone;
}

/** Raw device state for one tick. Analogue values are raw (before any deadzone). */
export interface DeviceState {
  /** Left stick, raw. y is positive when pulled back (browser Gamepad API convention, axis 1). */
  stickX: number;
  stickY: number;
  /** Triggers, raw 0 to 1 (right is throttle, left is reverse). */
  throttleTrigger: number;
  reverseTrigger: number;
  /** Keyboard (or any digital) driving keys. */
  forward: boolean;
  reverse: boolean;
  left: boolean;
  right: boolean;
  jump: boolean;
  boost: boolean;
  powerslide: boolean;
  /** Free air roll: steer moves onto roll while held. */
  airRoll: boolean;
  airRollLeft: boolean;
  airRollRight: boolean;
  /** True when the player is on keyboard and mouse this tick (the game checks this every frame). */
  keyboard: boolean;
}

export interface StickSettings {
  controllerDeadzone: number;
  shape: DeadzoneShape;
  /** Optional, not in the game: flips the stick's pitch for air control and dodges alike. */
  invertPitch: boolean;
  /** The game's "air pitch safety" for keyboard, on by default. */
  airPitchSafety: boolean;
}

export const DEFAULT_STICK: StickSettings = {
  controllerDeadzone: GAME_DEFAULTS.controllerDeadzone,
  shape: 'cross',
  invertPitch: false,
  airPitchSafety: GAME_DEFAULTS.airPitchSafety,
};

/** Controls for the car, before sensitivities (CarControls in the C++ core). */
export interface CarInput {
  throttle: number;
  steer: number;
  pitch: number;
  yaw: number;
  roll: number;
  jump: boolean;
  boost: boolean;
  handbrake: boolean;
  /** Ask the car to run the keyboard air pitch safety on this tick. */
  airPitchSafety: boolean;
}

/**
 * One tick of device state to car controls, following the game's bindings. Keyboard keys win
 * over a centred stick; a stick or trigger outside its deadzone wins over the keys.
 */
export function mapControls(d: DeviceState, s: StickSettings = DEFAULT_STICK): CarInput {
  let throttle = (d.forward ? 1 : 0) - (d.reverse ? 1 : 0);
  let steer = (d.right ? 1 : 0) - (d.left ? 1 : 0);
  // W is both throttle and nose-down pitch on keyboard (PitchDown = W, PitchUp = S)
  let pitch = (d.reverse ? 1 : 0) - (d.forward ? 1 : 0);

  const trig = deadzoneAxis(d.throttleTrigger, GAME_DEFAULTS.triggerDeadzone) - deadzoneAxis(d.reverseTrigger, GAME_DEFAULTS.triggerDeadzone);
  if (trig !== 0) throttle = clamp(trig, -1, 1);

  const [sx, sy] = deadzoneStick(d.stickX, d.stickY, s.controllerDeadzone, s.shape);
  if (sx !== 0) steer = sx;
  if (sy !== 0) pitch = s.invertPitch ? -sy : sy;

  let yaw = steer, roll = 0;
  if (d.airRoll) { roll = steer; yaw = 0; }
  if (d.airRollLeft || d.airRollRight) roll = (d.airRollRight ? 1 : 0) - (d.airRollLeft ? 1 : 0);

  return {
    throttle, steer, pitch, yaw, roll,
    jump: d.jump, boost: d.boost, handbrake: d.powerslide,
    airPitchSafety: d.keyboard && s.airPitchSafety,
  };
}

/** Values the C++ core accepts for the car settings: clamped to the game's slider ranges. */
export function cleanCarSettings(raw: Partial<CarSettings> | null | undefined): CarSettings {
  const num = (v: unknown, d: number, [lo, hi]: readonly [number, number]) =>
    typeof v === 'number' && Number.isFinite(v) ? clamp(Math.round(v * 100) / 100, lo, hi) : d;
  return {
    dodgeDeadzone: num(raw?.dodgeDeadzone, GAME_DEFAULTS.dodgeDeadzone, SETTING_LIMITS.dodgeDeadzone),
    steeringSensitivity: num(raw?.steeringSensitivity, GAME_DEFAULTS.steeringSensitivity, SETTING_LIMITS.steeringSensitivity),
    aerialSensitivity: num(raw?.aerialSensitivity, GAME_DEFAULTS.aerialSensitivity, SETTING_LIMITS.aerialSensitivity),
  };
}

/** Analogue value to the signed byte used by compact input records (round to 1/127). */
export const quantise = (v: number): number => clamp(Math.round(v * 127), -127, 127);
/** Inverse of quantise, the way the core reads it: -127 and below is exactly -1. */
export const dequantise = (b: number): number => (b <= -127 ? -1 : b / 127);
