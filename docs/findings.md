# Findings

How the car rules in this repository were taken from the game, and where they differ from RocketSim.

Game build examined: `++Prime+Update61-CL-537469` (Epic, Windows x64). Addresses below are virtual addresses in that build's `RocketLeague.exe`.

## Method

1. **Packages.** The cooked packages (`TAGame/CookedPCConsole/*.upk`) are UE3 packages, file version 868, licensee 34. The header from the name table onwards is AES-256-ECB encrypted, and the body is split into zlib chunks. `tools/extract/rlupk.py` reads them; `find_key.py` recovers the key from the executable.
2. **Data.** Class defaults (`Default__*`) and archetypes were dumped with `tools/extract/dump.py`. The car is `Archetypes.Car.Car_Default` in `GameInfo_Soccar_SF.upk`. Its six components (`Archetypes.CarComponents.*`) and the profile defaults are in `TAGame.upk`. Every value used is listed with its source in `data/game-values.json`.
3. **Script.** UnrealScript bytecode was decompiled with `tools/extract/ue3script.py`. This build moves some opcodes from their UE3 numbers; the table in the script has the build's numbers. `SetDodgeSettings`, `HasDodgeInput`, `OnJumpPressed`, `SetVehicleInput`, `PlayerMove` and `ApplyAirPitchSafety` are script.
4. **Native code.** The physics steps are native. Exec thunks were found through the `GNatives` table and the name strings, then followed into the vtables of each component class. Functions were disassembled with capstone (`tools/re/natives.py`, `tools/re/ann.py`). Field offsets were matched to properties by export order (`tools/re/fields.py`) and by the writes found with `tools/re/xref_disp.py`.
5. **Check.** Every rule was rebuilt in the C++ core as the `GAME_V1` revision and pinned by a test (`tests/test_mechanics.py`). The `ROCKETSIM` revision is checked against upstream RocketSim, state for state, over 43 scenarios.

The game was not run. Two things follow from that. Timing on the boundary between ground and air (for example which tick first counts as airborne) keeps RocketSim's choices. Bullet is a different build from the game's physics, so contact results are not bit-identical with the game even where the rules match.

## How a car tick runs in the game

`Car_TA.SetVehicleInput` (script) runs first. If the car is on the ground and the boost component accepts the drive, it sets throttle to 1. It then copies the input and calls `OnJumpPressed` or `OnJumpReleased` when the jump button changes.

Then the components step in archetype order: AirControl, Boost, Jump, DoubleJump, Dodge, FlipCar (loop at `0x140eec3b0`). For each component:

1. `PrePhysicsStep(dt)` (vtable slot `0x6a0`) decides whether it stays active.
2. If active, `ApplyForces(t)` (slot `0x6a8`) runs with the component's timer.
3. Every component's timer then advances by `dt`.

`SetActive` (`0x140f008e0`) resets the timer whenever the state changes. While a component is active the timer is its active time; while inactive it is the time since it stopped.

Two consequences matter:

- Air control steps before boost, so the air throttle sees the boost state of the previous tick.
- A component activated by `OnJumpPressed` gets `ApplyForces(0)` on the same tick.

## Dodge

| Rule | Game | RocketSim |
|---|---|---|
| First torque tick | The activation tick: `ApplyForces(0)` applies the impulse and the torque (`0x140e7d6c0`). | The tick after. |
| Length | Active while the float timer is not past 0.65 s. 78 x (1/120) sums to 0.6499997 in single precision, so the dodge runs 79 ticks. | Same 0.65 s; 78 torque ticks because the first is late. |
| Direction | `Normal(DodgeForward, DodgeRight + Roll)` (`SetDodgeSettings`). Any non-zero input gives a full-strength dodge. | Zeroed when both components are under 0.1 (a 0.1 stall zone), otherwise normalised. |
| Torque | `Torque.Y = Round(224 dir.X)`, `Torque.X = Round(260 * -dir.Y)`: whole numbers. | Not rounded. |
| Cancel | From 0.041 s (`MinDodgeTorqueTime`): pitch torque x `1 - clamp(DodgeForward, 0, 1)` on a backflip, x `1 + clamp(DodgeForward, -1, 0)` on a front flip (`0x140e80260`). | From the first torque tick, x `1 - |pitch|` when the signs match. |
| Impulse | Components with `|c| <= 0.1` dropped, then the RLUtilities formula with 90000 / 96000 and the 1.9 / 2.5 speed scales (`0x140ebb090`). | Same formula, components dropped at `< 0.1`. |
| Air control during the dodge | Yaw, roll and damping keep working. Only pitch is locked. | Off, except while cancelling or stalling. |
| Pitch lock after the dodge | Until the dodge has been inactive for 0.3 s, measured by the component's own timer, so it survives a landing. | 0.3 s, cleared on landing. |
| Second-jump window | `min(jump, dodge, double jump inactive time) <= 1.25` (`IsWithinDodgeTimeWindow`). | `airTimeSinceJump < 1.25`, counted a tick ahead. |
| Z damping | From 0.15 s, while falling or before 0.21 s: velocity change of `-vz x 0.35`. | Same rule as `vz *= 0.65`, but its timer is advanced before the check, so it starts a tick earlier. |

The cancel gate explains why a flip cancel pressed in the first five ticks of a dodge has no effect in the game. The full-axis requirement explains why a diagonal cancel on a round stick gate leaves about 29 % of the pitch torque. A diagonal reads 0.71 per axis, and the cancel scales by the forward axis alone.

## Air control

`CarComponent_AirControl_TA` is active only when no wheel touches anything (`0x140eeaf70`). `ApplyForces` (`0x140e7c3e0`):

- `torque = AirTorque (130, 95, 400) x input x 2pi/65536 x 1000`
- `damping = AirDamping (30, 20, 50) x (1 - |pitch|, 1 - |yaw|, 1) x angular velocity`

Both go through `AddTorque` mode 5 (`0x140992800`), which multiplies by the inertia tensor so the values act as angular accelerations. Each is applied only if a component reaches 1e-4. RocketSim's constants match the scaled values.

The input is passed through the sensitivity helper first (aerial sensitivity, see below).

Air throttle is `12000 x (boost active ? 1 : throttle)`, applied only while air control is active. RocketSim adds the throttle on top of an air boost constant that already includes it. As a result its air boost is 1125 uu/s^2 with throttle held and 991.7 with throttle back. The game gives 991.67 + 66.67 = 1058.33 in both cases, and RocketSim also uses its air value when one or two wheels touch.

## Boost

`CarComponent_Boost_TA` (`0x140eeb250`, `0x140e7d5b0`):

- Consumption is 0.333 of a tank per second, starting the tick after activation. RocketSim uses 1/3 from the activation tick.
- The force is `BoostForce 178500` (991.67 uu/s^2 for 180 kg) on the ground and in the air alike.
- Boost stops when empty, or when released after `MinBoostTime` 0.1 s.

## Jump

`MinJumpTime` 0.0249, `JumpForceTime` 0.2, impulse 52500, force 262500 (`0x140eeb550`). Releasing jump sets `bDeactivate`, and the jump ends once past the minimum time. RocketSim scales the held force by 0.62, a measured value. Nothing in the component's code shows that factor, but the held force may be scaled elsewhere, so it is kept.

## Input

From `PlayerController_TA.PlayerMove`, `ApplyAirPitchSafety`, `TAGame/Config/DefaultInput.ini` and the profile defaults:

- **Deadzone.** Per key, so per stick axis. The formula is UE3's (`0x1409d78ce`): `v > 0 ? max(0, v - dz) : -max(0, -v - dz)`, divided by `1 - dz`. The controller deadzone defaults to 0.2 (`Default__ProfileGamepadSave_TA`); the triggers use 0.1. A per-axis deadzone gives a cross-shaped dead area, which is what players call "Cross". Steam Input's "Square" option is a different mapping applied before the game sees the stick.
- **Dodge axes.** `DodgeForward = -Pitch` and `DodgeRight = Yaw`, taken before the air pitch safety. A jump in the air dodges when `|DodgeForward| + |DodgeRight| + |Roll| >= threshold` (`HasDodgeInput`). The player default is 0.8. 0.5 is the class default and the value RocketSim uses.
- **Air roll.** Holding air roll moves the steer axis to roll and sets yaw to 0. Directional air roll sets roll to +1 or -1 and leaves yaw alone, so air roll right plus stick left makes a stall.
- **Air pitch safety.** On by default for keyboard and mouse, never for a gamepad. Until the player releases nose-down pitch or rolls once in the air, nose-down pitch reads 0; the latch resets on the ground. Driving off a ramp with W held therefore does not pitch the car down. Dodges still read the held pitch.
- **Sensitivities.** Steering sensitivity (VehicleSim) and aerial sensitivity (air control) both go through the helper at `0x1403a05b0`. At 10, within 0.001, the value becomes its sign; otherwise it is multiplied and clamped to [-1, 1]. Dodges read the unscaled stick. Settings range from 1 to 10.

`input/rlinput.ts` implements all of this except the sensitivities and the pitch safety, which need car state and live in the C++ core.

## Fixed upstream bug

`Arena::SetMutatorConfig` passed the ball mass to the car's `setMassProps`. Changing a car mutator therefore gave every car the ball's mass. It now passes the car mass.

## Not changed

- **Ground handling.** The archetype holds `SteerAngleCurve` (35 degrees at rest down to 2 at 3000 uu/s) with `bUseAckermannSteering`. RocketSim uses one angle for both front wheels. That angle matches the mean of the inner and outer Ackermann angles for the Octane's wheelbase (85.5) and track (51.8) to four figures: 30.59 against 30.57 degrees at rest, and 18.30 against 18.29 at 500 uu/s. So RocketSim measured the average, not the per-wheel angles. Per-wheel steering needs the native steering code decoded and checked first.
- **Drive torque curve.** The archetype has `{-1400: 0.1, 0: 1, 1400: 0.1}`. RocketSim's measured `{0: 1, 1400: 0.1, 1410: 0}` reproduces the 1410 uu/s throttle cap, which comes from somewhere the curve alone does not show.
- **Jump hold factor 0.62**, as above.

## Open edges

- Air control while the turtle recovery (FlipCar) is active is still skipped, as in RocketSim.
- The double jump component's inactive time is approximated by the air time since the jump.
- `ApplyTorqueForces` divides by a value at `[[car+0x438]+0x238]`, taken to be time dilation (1 in normal play).
- `IsOnGround` in the input phase reads the contacts the game had before the step. Here it reads the contacts after the wheel traces of the same tick, as in RocketSim.
