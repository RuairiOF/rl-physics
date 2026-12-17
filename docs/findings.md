# Findings

How the car rules in this repository were taken from the game, and where they differ from RocketSim.

Game build examined: `++Prime+Update61-CL-537469` (Epic, Windows x64). Addresses below are virtual addresses in that build's `RocketLeague.exe`.

## Method

1. **Packages.** The cooked packages (`TAGame/CookedPCConsole/*.upk`) are UE3 packages, file version 868, licensee 34. The header from the name table onwards is AES-256-ECB encrypted, and the body is split into zlib chunks. `tools/extract/rlupk.py` reads them; `find_key.py` recovers the key from the executable.
2. **Data.** Class defaults (`Default__*`) and archetypes were dumped with `tools/extract/dump.py`. The car is `Archetypes.Car.Car_Default` in `GameInfo_Soccar_SF.upk`. Its six components (`Archetypes.CarComponents.*`) and the profile defaults are in `TAGame.upk`. Every value used is listed with its source in `data/game-values.json`.
3. **Script.** UnrealScript bytecode was decompiled with `tools/extract/ue3script.py`. This build moves some opcodes from their UE3 numbers; the table in the script has the build's numbers. `SetDodgeSettings`, `HasDodgeInput`, `OnJumpPressed`, `SetVehicleInput`, `PlayerMove` and `ApplyAirPitchSafety` are script.
4. **Native code.** The physics steps are native. Exec thunks were found through the `GNatives` table and the name strings, then followed into the vtables of each component class. Functions were disassembled with capstone (`tools/re/natives.py`, `tools/re/ann.py`). Field offsets were matched to properties by export order (`tools/re/fields.py`) and by the writes found with `tools/re/xref_disp.py`.
5. **Check.** Every rule was rebuilt in the C++ core as the `GAME_V1` revision and pinned by a test (`tests/test_mechanics.py`). The hitboxes are the `GAME_V2` revision. The `ROCKETSIM` revision is checked against upstream RocketSim, state for state, over 43 scenarios.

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

## Hitboxes

**How many.** Seven, not three: six shared hitbox types and one that only the Psyclops uses. Each is a `HandlingPreset_TA`, and a body picks one through `ProductAsset_Body_TA.HandlingPreset`. The six shared presets are in `Startup.upk` (`HandlingPresets.Presets.*`); the Psyclops has its own in `body_tritip_SF.upk`. These are the same seven RocketSim has. One more body, the Batmobile (2016), has no preset and a physics asset of its own, but its box is the Plank's and its wheels come out within 0.0001 uu of the Plank's, so it drives as a Plank.

| Type | Game preset | Bodies | Some of them |
|---|---|---|---|
| Octane | `Presets.Octane` | 47 | Octane, Octane ZSR, Fennec, Takumi, Backfire, Gizmo, Road Hog, Scarab, Zippy, Jackal, Dingo, Twinzer, Harbinger |
| Dominus | `Presets.MuscleCar` | 82 | Dominus, Dominus GT, Aftershock, Hotshot, Nemesis, Ronin, Maverick, Batmobile (1989), Batmobile (2022), Lightning McQueen |
| Plank | `Presets.Plank` | 11, plus the Batmobile (2016) | Paladin, Mantis, Centio, Artemis, Sentinel, Twin Mill III, Formula 1 2022 |
| Breakout | `Presets.LongCar` | 37 | Breakout, Breakout Type-S, Animus GP, Samurai, Komodo, Cyclone, Nexus, Diesel, Ace |
| Hybrid | `Presets.Hybrid` | 24 | Venom, Endo, X-Devil, Jäger 619, Esper, Nimbus, Insidio, Tygris, R3MX, Primo |
| Merc | `Presets.Merc` | 14 | Merc, Battle Bus, Nomad, Stampede, The Mystery Machine |
| Psyclops | `body_tritip.Body_Tritip_Handling` | 1 | Psyclops |

Counts are bodies with a display name in `Products.int`; six more development and test bodies are listed in `data/hitboxes.json` with the full lists. The Fennec (`body_grain`) points at `HandlingPresets.Presets.Octane`. Eleven bodies could not be read because their packages need content keys the client gets from the server, so their hitboxes are not known from the files: Porsche Cayenne Turbo Electric, Cadillac CT5-V Blackwing, GMC Sierra 2500 AT4X, Dodge Viper GTS-R, Maserati Stradale, Gummi Ship, Nissan GT-R Nismo, Jeep Wrangler JK, Chrysler Pacifica, Mercedes-Benz 190E Evo II and Mona Car. The mystery and drop items are bodies too, but they borrow `Body_Octane.Body_Octane_Physics` and are shop previews, not cars.

**Where the numbers are.** A preset holds a physics asset with one box (`RB_BodySetup.AggGeom.BoxElems[0]`: size `X`, `Y`, `Z` and transform `TM`) and two axles (`WheelRadius`, `LocalRestPosition`, `WheelWidth`). What a preset leaves out comes from `Default__HandlingPreset_TA` in `TAGame.upk`; the Octane preset, for example, sets only its back wheel position. `CarMeshComponentBase_TA.GetPhysicsAsset` returns the preset's physics asset when the body has a preset. `VehicleSim_TA.SetupPresetAxle` and `SetupWheelPreset` take the wheel radius and rest position from the preset and negate Y for the left wheel. The body's own `HandlingPresetXOffset` and `HandlingPresetZOffset` only move the visible mesh (`CarMeshComponentBase_TA.InitBodyAsset`, suspension offset at `0x140e943b0`), and the wheel width is visual, so every body on a preset has exactly that preset's hitbox. The suspension itself (stiffness 500, compression 25, relaxation 40, travel 12, raise 2.5) is the same on every car. `tools/extract/hitboxes.py` reads all of this and writes `data/hitboxes.json`.

**What the simulation makes of them.** Followed through the native code, all in 32-bit floats:

1. Box. `FKAggregateGeom::InstanceNovodexGeom` (`0x140978720`) gives the PhysX box half extents of `0.02 x X / 2 + 0.025` (`0x140978e5a`, constant at `0x141a484f0`): every axis gains 2.5 uu. The PhysX to Bullet conversion (`0x140416920`, box case `0x140416b67`) turns that into a `btBoxShape` inside a compound shape, placed at the `TM` translation.
2. Margin. The game's `btBoxShape` constructor (`0x140281de0`) first lowers the margin to 0.1 x the smallest half extent, then subtracts it from the half extents. The box's outer size is therefore the full padded size.
3. Inertia. Taken from the compound shape (`btCompoundShape::calculateLocalInertia`, `0x14028a430`): the box formula on the compound's bounding box, which is the box itself. The centre of mass stays at the body origin.
4. Wheels. `UWheel_TA::Init` (`0x140ed1d20`) puts each suspension ray start at (rest X, rest Y, box centre Z), clamped to the box less 2 uu, which no preset reaches. Bullet gets a rest length of `(box centre Z - rest Z) x 0.02`, the radius `x 0.02` and a travel of 12 uu. RocketSim's `suspensionRestLength` is that rest length plus the 12 uu travel.
5. `GetLocalCollisionExtent`. The vehicle stores `X / 2 + 1.25` at `+0x884` and the `TM` translation at `+0x878` (`0x140ee7540`): the padded half size.

In RocketSim's terms: `hitboxSize` = asset box + 2.5, `hitboxPosOffset` = `TM` translation, `connectionPointOffset` = (rest X, rest Y, `TM` Z), `suspensionRestLength` = `TM` Z - rest Z + 12.

| Type | Box (L x W x H) | Box offset (x, z) | Front radius, rest length, wheel (x, y) | Back radius, rest length, wheel (x, y) |
|---|---|---|---|---|
| Octane | 120.5074 x 86.6994 x 38.6591 | 13.8757, 20.755 | 12.5, 38.755, (51.25, 25.9) | 15, 37.055, (-33.75, 29.5) |
| Dominus | 130.4268 x 85.78 x 33.8 | 9, 15.75 | 12, 33.95, (50.3, 31.1) | 13.5, 33.85, (-34.75, 33) |
| Plank | 131.3198 x 87.1704 x 31.8944 | 9.0086, 12.0942 | 12.5, 31.9242, (49.97, 27.7999) | 17, 27.9242, (-35.43, 20.28) |
| Breakout | 133.9924 x 83.021 x 32.8 | 12.5, 11.75 | 13.5, 29.7, (51.5, 26.67) | 15, 29.66, (-35.75, 35) |
| Hybrid | 129.5192 x 84.6879 x 36.6591 | 13.8757, 20.755 | 12.5, 38.755, (51.25, 25.9) | 15, 37.055, (-34, 29.5) |
| Merc | 123.2202 x 79.2103 x 44.1591 | 11.3757, 21.505 | 15, 39.505, (51.25, 25.9) | 15, 39.105, (-33.75, 29.5) |
| Psyclops | 120.5074 x 86.6994 x 38.6591 | 13.8757, 15.005 | 12.5, 33.005, (51.25, 5) | 15, 31.305, (-34.25, 29.5) |

The wheel Z is the box offset Z on every type. The raw asset numbers, the Bullet values and every float are in `data/hitboxes.json`.

**Against RocketSim's table.**

- For the six shared types RocketSim's numbers are the game's, rounded: box sizes within 0.0004 uu, offsets within 0.00004, wheel positions within 0.0001, rest lengths within 0.00002 (one exception below). RocketSim is right that the sizes usually quoted (Octane 118.01 x 84.20 x 36.16) are not the simulated ones: they are the raw asset boxes, 2.5 uu short on each axis. Its explanation is not: `GetLocalCollisionExtent` is not larger than the simulated box, it is half of it, and half of RocketSim's own numbers.
- Breakout back rest length: 29.666 in RocketSim, 29.66 in the game (rest Z -5.91), 0.006 uu.
- Psyclops: the game gives it the Octane's asset box, where RocketSim adds 0.134 uu to each axis. Its box offset Z and wheel Z are 15.005 (RocketSim 15) and its rest lengths 33.005 and 31.305 (33 and 31.3). Its back wheels sit at x -34.25, not -33.75: the Psyclops preset leaves the back axle at the class default, where the Octane preset moves it.

**The box as Bullet builds it.** Bullet 3.24, which RocketSim uses, subtracts its default 0.04 margin from the half extents and only then lowers the margin to 0.1 x the smallest half extent. Whenever that is below 0.04 (a box under 80 uu on its smallest axis), the box comes out smaller than its nominal size by `2 x (0.04 - 0.1 x smallest half extent) / 0.02` uu on every axis. The game's older Bullet lowers the margin first, so it builds the full box. RocketSim's inertia comes from the smaller box.

| Type | Game box (as built) | RocketSim box (as built) | Smaller by | Inertia, game | Inertia, RocketSim |
|---|---|---|---|---|---|
| Octane | 120.507 x 86.699 x 38.659 | 120.373 x 86.565 x 38.525 | 0.134 | 54.07, 96.10, 132.23 | 53.87, 95.84, 131.90 |
| Dominus | 130.427 x 85.780 x 33.800 | 129.807 x 85.160 x 33.180 | 0.620 | 51.00, 108.92, 146.22 | 50.12, 107.70, 144.61 |
| Plank | 131.320 x 87.170 x 31.894 | 130.509 x 86.360 x 31.084 | 0.811 | 51.70, 109.57, 149.06 | 50.55, 107.99, 146.94 |
| Breakout | 133.992 x 83.021 x 32.800 | 133.272 x 82.301 x 32.080 | 0.720 | 47.81, 114.18, 149.08 | 46.82, 112.74, 147.21 |
| Hybrid | 129.519 x 84.688 x 36.659 | 129.185 x 84.354 x 36.325 | 0.334 | 51.10, 108.71, 143.68 | 50.61, 108.05, 142.83 |
| Merc | 123.220 x 79.210 x 44.159 | 123.220 x 79.210 x 44.159 | 0 | 49.35, 102.80, 128.74 | 49.35, 102.80, 128.74 |
| Psyclops | 120.507 x 86.699 x 38.659 | 120.520 x 86.713 x 38.672 | -0.013 | 54.07, 96.10, 132.23 | 54.09, 96.12, 132.27 |

Inertia is in Bullet units (mass 180) about the roll, pitch and yaw axes. RocketSim's comment that its sizes reproduce the game's inertia holds only up to these differences, which reach 2.2 % on the Plank. The 0.134 uu RocketSim adds to the Psyclops is the amount Bullet 3.24 takes off an Octane-sized box, so RocketSim's built Psyclops box is 0.013 uu over the game's while its built Octane box is 0.134 uu under.

**`GAME_V2`.** `PhysicsRevision::GAME_V2` is `GAME_V1` plus the game's hitboxes:

- `CAR_CONFIG_GAME_OCTANE` to `CAR_CONFIG_GAME_PSYCLOPS` hold the game's values. A car added with one of RocketSim's seven presets is switched to the game's numbers for that type when it is set up (`ApplyGameHitbox`, which keeps the player settings); any other config is left alone. Set the revision before adding cars.
- The box is built with the game's margin order, and the inertia is taken from the compound shape.
- `Arena::Clone` copies the mutator config for a `GAME_V2` arena before it adds the cars. For the older revisions it still does not copy it, as before (see open edges).
- Each table value is the float that makes `Car::_BulletSetup` hand Bullet exactly the game's numbers. The tests check the half extents, margin, box offset, wheel positions, radii and inertia against `data/hitboxes.json`. Three rest lengths cannot be hit exactly through RocketSim's `(rest - 12) x 0.02` and are one float step (about 1e-7 uu) off: the Octane and Hybrid front and the Dominus back.

`LATEST` stays `GAME_V1`. `ROCKETSIM` and `GAME_V1` are unchanged: the tests run every scenario on every RocketSim preset under both and compare each printed tick with the harness built from the commit before `GAME_V2` (`make -C tests/native baseline`).

**Presets no body uses.** Ten more presets exist in `Startup.upk`. Each has the wheels of one of the seven types and only a different box position: `Octane_Skunkz`, `Hybrid_Skunkz`, `LongCar_aa`, `LongCar_hero`, `LongCar_Pete`, `LongCar_smoke`, `Merc_Tomato`, `Pixie` and `Plank_Cured`, plus `body_longboi.Presets.Octane_Lemonade` with a larger box (145.09 x 86.20 x 40.16). No readable body points at them. Most match a body that now uses the shared preset and moves its mesh instead, by the amount the variant moved the box: `LongCar_aa`'s box is 7.75 uu behind `LongCar`'s, and the Ace (`body_aa`) uses `LongCar` with `HandlingPresetXOffset` 7.75. The same holds for Primo (`Hybrid_Skunkz`, 6.5), Lightning McQueen (`Pixie`, 6.75), Formula 1 2022 (`Plank_Cured`, -12.5), The Incredibile (`LongCar_hero`, -5), the Fast & Furious Mazda RX-7 (`LongCar_Pete`, 3.25) and the 1966 Cadillac DeVille (`LongCar_smoke`, 10.25). Since the mesh offset is visual, these cars have the shared preset's hitbox.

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
- `UWheel_TA::Init` also stores `((Z / 2 - 1) x 0.02)^2` per wheel (`[wheel info + 0x54]`, `0x140ed2473`). What reads it was not traced; RocketSim has nothing like it.
- The Psyclops body adds `Archetypes.Mutators.Mutator_Robin`, with its own air control, jump, double jump and flip components. They were not decoded; RocketSim's three-wheel handling for the Psyclops is kept in every revision.
- Eleven bodies are in packages this key list cannot open (listed under Hitboxes), so their presets are unknown.
- `Arena::Clone` (upstream code) never copied the mutator config, so a clone of a `ROCKETSIM` arena, or of one with changed mutators, runs `LATEST` with the defaults. Left as it is so those revisions do not change; `GAME_V2` clones copy it.
- The PhysX to Bullet conversion (`0x140416920`) also builds spheres, with a 0.04 offset of its own. The ball's radius was not checked in this pass.
