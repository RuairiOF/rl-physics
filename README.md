# rl-physics

Rocket League car physics with the rules taken from the game's own code and data.

The core is a fork of [RocketSim](https://github.com/ZealanL/RocketSim) with a second rule set, `GAME_V1`. That revision changes the dodge, air control, boost, sensitivity and keyboard pitch-safety rules to follow the decompiled game: the UnrealScript in `TAGame.upk`, the native component code in `RocketLeague.exe`, and the values in the car and component archetypes. Alongside it are the game's controller handling as a TypeScript module, every value with its source, the extraction tools, and tests that pin each rule.

What changes with `GAME_V1`, in short:

- The dodge torque starts on the dodge tick and runs 79 ticks.
- The flip cancel is ignored for the first 0.041 s, and a perfect cancel needs the full pitch axis.
- The dodge direction is normalised with no stall zone, and the torque is rounded to whole numbers.
- Yaw and roll keep working during a dodge. Pitch stays locked for 0.3 s after it ends.
- Air boost no longer counts the throttle twice. Boost drains at 0.333 of a tank per second.
- Steering and aerial sensitivity use the game's helper; 10 makes the axis digital.
- The keyboard air pitch safety: driving off a ramp with W held does not pitch the nose down.

`GAME_V2` is `GAME_V1` plus the car hitboxes exactly as the game builds them (below). It is not `LATEST` yet.

[docs/findings.md](docs/findings.md) has each rule with the game's code address, RocketSim's version, and what was left alone and why.

## Hitboxes

The game has seven hitbox types: six shared handling presets and one of the Psyclops' own. A body on a preset has exactly that preset's hitbox (its mesh offsets are visual). The Batmobile (2016) has its own physics asset with the Plank's numbers. Sizes in uu, as the game simulates them:

| Type | Box (L x W x H) | Some of its bodies | RocketSim's table |
|---|---|---|---|
| Octane | 120.51 x 86.70 x 38.66 | Octane, Fennec, Takumi, Dingo, Gizmo | the same, rounded |
| Dominus | 130.43 x 85.78 x 33.80 | Dominus, Aftershock, Nemesis, Batmobile (1989) | the same |
| Plank | 131.32 x 87.17 x 31.89 | Paladin, Mantis, Centio, Batmobile (2016) | the same |
| Breakout | 133.99 x 83.02 x 32.80 | Breakout, Animus GP, Samurai, Komodo | back rest length 29.666, game 29.66 |
| Hybrid | 129.52 x 84.69 x 36.66 | Venom, Endo, X-Devil, Jäger 619 | the same |
| Merc | 123.22 x 79.21 x 44.16 | Merc, Battle Bus, Nomad, Stampede | the same |
| Psyclops | 120.51 x 86.70 x 38.66 | Psyclops | box 0.134 larger per axis, offset 15 (game 15.005), back wheels at -33.75 (game -34.25) |

Bullet 3.24 builds RocketSim's boxes up to 0.81 uu smaller than this on each axis, because it takes the default margin off before lowering it; the game's Bullet does not. `GAME_V2` builds them at full size and takes the inertia as the game does. Wheels, offsets, rest lengths, the full body lists and every source are in [docs/findings.md](docs/findings.md#hitboxes) and `data/hitboxes.json`.

## Layout

| Path | Contents |
|---|---|
| `core/` | C++20 library (RocketSim fork, Bullet 3.24). `core/UPSTREAM` lists every change. |
| `input/rlinput.ts` | The game's input handling: per-axis deadzone, Square and Circle options, trigger deadzone, bindings, air roll, dodge threshold, setting ranges and defaults. |
| `data/game-values.json` | Every value used, with package, object and property, or executable address. |
| `data/hitboxes.json` | The seven hitbox types: raw asset numbers, simulation and Bullet values, RocketSim's values, the bodies on each. |
| `docs/findings.md` | Method, rules, differences from RocketSim, open edges. |
| `tools/` | Package reader, property dumper, UnrealScript decompiler, native code helpers. |
| `tests/` | Native scenario harness and the mechanic tests. |

## Use

Pick the rule set on the arena. `LATEST` is `GAME_V1` today. Pin the revision when you store replays, because `LATEST` will move as rules are refined. With `GAME_V2`, set the revision before adding cars: a car added with one of the seven presets (`CAR_CONFIG_OCTANE` and so on) is switched to the game's hitbox numbers for its type.

```cpp
#include "RocketSim.h"
using namespace RocketSim;

RocketSim::Init("collision_meshes");   // dumped arena meshes, see below
Arena* arena = Arena::Create(GameMode::SOCCAR);
arena->SetMutatorConfig(MutatorConfig(GameMode::SOCCAR, PhysicsRevision::GAME_V1));

CarConfig cfg = CAR_CONFIG_OCTANE;
cfg.dodgeDeadzone = 0.8f;          // the game's player default
cfg.airControlSensitivity = 1.f;   // 1 to 10
cfg.steeringSensitivity = 1.f;     // 1 to 10
Car* car = arena->AddCar(Team::BLUE, cfg);

car->controls.airPitchSafety = true;   // keyboard player
```

`PhysicsRevision::ROCKETSIM` is upstream RocketSim. The tests compare it with upstream on every tick of every scenario.

Collision meshes for the standard arenas are not included. RocketSim's README explains how to dump them; `GameMode::THE_VOID` needs none.

The input module has no dependencies and no DOM access:

```ts
import { mapControls, DEFAULT_STICK, cleanCarSettings } from './input/rlinput.ts';

const controls = mapControls(device, { ...DEFAULT_STICK, shape: 'cross' });
// controls.throttle, steer, pitch, yaw, roll, jump, boost, handbrake, airPitchSafety
const settings = cleanCarSettings({ dodgeDeadzone: 0.7 });   // clamped to the game's slider ranges
```

Send the controls unscaled and pass the sensitivities to the car. Dodges read the raw stick, so values scaled by sensitivity would change the dodge direction and threshold.

To build on it elsewhere, copy `core/src`, `core/libsrc` and `input/rlinput.ts` and keep the commit you copied next to them. A recorded run replays exactly only with the same revision and the same three car settings (dodge deadzone, aerial and steering sensitivity), so store both with every replay. A new rule set goes in as a new revision; existing revisions never change.

## Build and test

```sh
cmake -S core -B build && cmake --build build        # static library

make -C tests/native harness -j8                      # scenario harness
make -C tests/native upstream RS=../RocketSim -j8     # optional: the same harness on upstream
make -C tests/native baseline -j8                     # optional: the harness from before GAME_V2
python3 tests/test_mechanics.py
node --test input/rlinput.test.ts                     # Node 23.6 or later
```

## Licence

MIT. The core keeps RocketSim's MIT notice (`core/LICENSE-RocketSim`) and Bullet's zlib licence.
