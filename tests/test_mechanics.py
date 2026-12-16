"""Checks each rule taken from the game's code against the native harness.

    make -C tests/native harness                      # required
    make -C tests/native upstream RS=../RocketSim     # optional, enables the bit-for-bit check
    python3 tests/test_mechanics.py

Times are in ticks (120 Hz). The harness prints the state before each tick's controls.
"""
import csv, io, math, os, subprocess, sys, glob

HERE = os.path.dirname(os.path.abspath(__file__))
HARNESS = os.path.join(HERE, 'native', 'harness')
UPSTREAM = os.path.join(HERE, 'native', 'harness-upstream')
sys.path.insert(0, os.path.join(HERE, 'scenarios'))
import gen  # noqa: E402

DT = 1 / 120


def run(lines, harness=HARNESS):
    out = subprocess.run([harness], input='\n'.join(lines) + '\n', capture_output=True, text=True, check=True).stdout
    return [{k: float(v) for k, v in r.items()} for r in csv.DictReader(io.StringIO(out))]


def scenario(state, controls, revision=1, **settings):
    lines = [f'revision {revision}', 'preset 0', 'ground 1']
    for k, v in settings.items():
        lines.append(f'{k} {v}')
    lines += ['carpos %g %g %g' % state['pos'], 'carvel %g %g %g' % state['vel'], 'carang %g %g %g' % state['angvel'],
              'carrot %g %g %g' % state['rot'], 'boost %g' % state['boost'], 'onground %d' % state['onground'],
              f'ticks {len(controls)}']
    lines += [' '.join(str(x) for x in c) for c in controls]
    return lines


def w(r):
    return math.sqrt(r['wx'] ** 2 + r['wy'] ** 2 + r['wz'] ** 2)


c, seq, N = gen.c, gen.seq, gen.N
JUMP_TO_DODGE = [(3, c(jump=1)), (8, N)]  # jump, release, then the dodge press lands on tick 11
DODGE_TICK = 11

failures = []


def check(name, ok, detail=''):
    print(('ok    ' if ok else 'FAIL  ') + name + (f'  ({detail})' if detail else ''))
    if not ok:
        failures.append(name)


def flip(kw, after, revision=1, state=gen.GROUND, **settings):
    ctl = seq(*JUMP_TO_DODGE, (1, c(jump=1, **kw)), *after)
    return run(scenario(state, ctl, revision, **settings))


# 1. The legacy revision is upstream RocketSim, bit for bit (printed state on every tick)
if os.path.exists(UPSTREAM):
    bad = []
    for name in gen.S:
        st, ctl = gen.S[name]
        a = subprocess.run([HARNESS], input='\n'.join(scenario(st, ctl, 0)) + '\n', capture_output=True, text=True).stdout
        b = subprocess.run([UPSTREAM], input='\n'.join(scenario(st, ctl, 0)) + '\n', capture_output=True, text=True).stdout
        if a != b:
            bad.append(name)
    check('ROCKETSIM revision matches upstream on all scenarios', not bad, ', '.join(bad))
else:
    print('skip  upstream comparison (build tests/native/harness-upstream)')

# 2. The dodge torque starts on the dodge tick (ApplyForces(0) applies impulse and torque)
r = flip(dict(pitch=-1), [(20, c(pitch=-1))])
check('flip torque starts on the dodge tick', abs(w(r[DODGE_TICK + 1]) - 224 / 120) < 0.15, f'{w(r[DODGE_TICK + 1]):.3f} rad/s')
r0 = flip(dict(pitch=-1), [(20, c(pitch=-1))], revision=0)
check('  (RocketSim starts it a tick later)', w(r0[DODGE_TICK + 1]) < 0.3, f'{w(r0[DODGE_TICK + 1]):.3f} rad/s')

# 3. The dodge runs 79 ticks. It ends when its timer passes 0.65 s, and the float timer
#    after 78 ticks is 0.6499997, so tick 79 (timer 0.6583) is the first one it is off for.
r = run(scenario(gen.AIR, seq((1, c(jump=1, pitch=-1)), (120, N))))
n = sum(1 for x in r if x['isFlipping'] == 1)
check('dodge stays on for 79 ticks', n == 79, f'{n} ticks')

# 4. Flip cancel is ignored for the first 5 torque ticks (MinDodgeTorqueTime 0.041 s)
r = run(scenario(gen.AIR, seq((1, c(jump=1, pitch=-1)), (30, c(pitch=1)))))
peak = max(w(x) for x in r[:12])
check('no cancel before 0.041 s', peak > 5.4, f'peak {peak:.2f} rad/s')
r0 = run(scenario(gen.AIR, seq((1, c(jump=1, pitch=-1)), (30, c(pitch=1))), revision=0))
check('  (RocketSim cancels from its first torque tick)', max(w(x) for x in r0[:12]) < 0.5)

# 5. A perfect cancel needs the full pitch axis: a diagonal at 0.707 leaves 29 % of the pitch torque
full = run(scenario(gen.AIR, seq((1, c(jump=1, pitch=-1)), (6, c(pitch=-1)), (30, c(pitch=1)))))
diag = run(scenario(gen.AIR, seq((1, c(jump=1, pitch=-1)), (6, c(pitch=-1)), (30, c(pitch=0.7071, yaw=0.7071)))))
check('full pull-back cancels harder than a 0.707 diagonal', abs(full[30]['wy']) < abs(diag[30]['wy']) - 1,
      f"wy {full[30]['wy']:.2f} vs {diag[30]['wy']:.2f}")

# 6. Yaw and roll keep working during a dodge (air control has no dodge check except the pitch lock)
r = run(scenario(gen.AIR, seq((1, c(jump=1, pitch=-1)), (40, c(pitch=-1, roll=1)))))
r0 = run(scenario(gen.AIR, seq((1, c(jump=1, pitch=-1)), (40, c(pitch=-1, roll=1))), revision=0))
roll = abs(r[30]['wx'] * r[30]['fx'] + r[30]['wy'] * r[30]['fy'] + r[30]['wz'] * r[30]['fz'])
roll0 = abs(r0[30]['wx'] * r0[30]['fx'] + r0[30]['wy'] * r0[30]['fy'] + r0[30]['wz'] * r0[30]['fz'])
check('air roll works during a flip', roll > 0.5 and roll0 < 0.05, f'roll rate {roll:.2f} vs RocketSim {roll0:.2f}')

# 7. Pitch stays locked for 0.3 s after the dodge ends (78 dodge ticks, then 36 locked ticks)
def pitch_rate(x):
    rx = x['uy'] * x['fz'] - x['uz'] * x['fy']
    ry = x['uz'] * x['fx'] - x['ux'] * x['fz']
    rz = x['ux'] * x['fy'] - x['uy'] * x['fx']
    return abs(x['wx'] * rx + x['wy'] * ry + x['wz'] * rz)
r = run(scenario(gen.AIR, seq((1, c(jump=1, roll=1)), (77, N), (80, c(pitch=1)))))
locked = max(pitch_rate(x) for x in r[79:114])
free = pitch_rate(r[134])
check('pitch locked 0.3 s after a flip, then free', locked < 0.05 and free > 0.5, f'locked {locked:.3f}, after {free:.2f} rad/s')

# 8. Stall: yaw and air roll cancel, so the dodge has no direction. It still uses the flip,
#    but adds no torque and no impulse. Yaw and roll air control carry on as without the press.
held = c(yaw=1, roll=-1)
st = run(scenario(gen.AIR, seq((1, c(jump=1, yaw=1, roll=-1)), (40, held))))
no = run(scenario(gen.AIR, seq((41, held))))
dw = max(abs(a[k] - b[k]) for a, b in zip(st, no) for k in ('wx', 'wy', 'wz', 'vx', 'vy'))
check('stall uses the flip but adds no torque or impulse', st[2]['hasFlipped'] == 1 and dw < 1e-4, f'max difference {dw:.2e}')

# 9. The dodge direction is normalised, so small leftover inputs still give a full flip
r = run(scenario(gen.AIR, seq((1, c(jump=1, pitch=-0.05, yaw=0.95, roll=-1)), (10, N))))
r0 = run(scenario(gen.AIR, seq((1, c(jump=1, pitch=-0.05, yaw=0.95, roll=-1)), (10, N)), revision=0))
check('near-stall input still flips (Normal, no 0.1 stall zone)', w(r[8]) > 5 and w(r0[8]) < 1,
      f'{w(r[8]):.2f} vs RocketSim {w(r0[8]):.2f} rad/s')

# 10. Boost: 0.333 of a tank per second, consumed from the tick after it starts
r = run(scenario(gen.GROUND, seq((121, c(boost=1)))))
expect = 100 - 33.3 * 120 / 120
check('boost uses 33.3 per second', abs(r[121]['boost'] - expect) < 0.05, f"{r[121]['boost']:.3f} (expected {expect:.3f})")

# 11. In the air, boost plus throttle back is still full boost plus full air throttle
def accel(revision, throttle):
    rr = run(scenario(gen.AIR, seq((30, c(boost=1, throttle=throttle))), revision))
    return (rr[30]['vx'] - rr[20]['vx']) / (10 * DT)
a1, a0 = accel(1, -1), accel(0, -1)
check('air boost ignores the throttle input', abs(a1 - (178500 + 12000) / 180) < 2, f'{a1:.1f} uu/s^2 vs RocketSim {a0:.1f}')

# 12. Aerial sensitivity 10 makes the axis digital; dodges still read the raw stick
r10 = run(scenario(gen.AIR, seq((30, c(pitch=0.3))), airsens=10))
r1 = run(scenario(gen.AIR, seq((30, c(pitch=0.3))), airsens=1))
check('aerial sensitivity 10 is digital', abs(r10[29]['wy']) > 3 * abs(r1[29]['wy']), f"{r10[29]['wy']:.2f} vs {r1[29]['wy']:.2f}")

# 13. Steering sensitivity scales ground steer, clamped at full lock
s2 = run(scenario(gen.moving(1000), seq((60, c(throttle=1, steer=0.5))), steersens=2))
s1 = run(scenario(gen.moving(1000), seq((60, c(throttle=1, steer=1)))))
check('steering sensitivity 2 at half stick equals full lock', abs(s2[60]['y'] - s1[60]['y']) < 1e-3)

# 14. Keyboard air pitch safety: driving off the ground with W held (throttle and nose-down pitch)
#     does not pitch the car down until W is released. A dodge still reads the held pitch.
W = (1, 0, -1, 0, 0, 0, 0, 0)
def kb(ctl, safety=1):
    return [tuple(x) + (safety,) for x in ctl]
up = seq((1, c(throttle=1, pitch=-1, jump=1)), (40, c(throttle=1, pitch=-1)))
on = run(scenario(gen.GROUND, kb(up)))
off = run(scenario(gen.GROUND, kb(up, 0)))
check('keyboard air pitch safety holds the nose up', abs(on[35]['wy']) < 0.05 and abs(off[35]['wy']) > 1,
      f"wy {on[35]['wy']:.2f} with the safety, {off[35]['wy']:.2f} without")
rel = seq((1, c(throttle=1, pitch=-1, jump=1)), (20, c(throttle=1, pitch=-1)), (1, N), (20, c(throttle=1, pitch=-1)))
r = run(scenario(gen.GROUND, kb(rel)))
check('  released once, W pitches again', abs(r[40]['wy']) > 1, f"wy {r[40]['wy']:.2f}")
fl = seq((3, c(throttle=1, pitch=-1, jump=1)), (8, c(throttle=1, pitch=-1)), (1, c(throttle=1, pitch=-1, jump=1)), (20, c(throttle=1, pitch=-1)))
r = run(scenario(gen.GROUND, kb(fl)))
check('  a dodge with W held is still a front flip', r[20]['isFlipping'] == 1 and abs(r[20]['wy']) > 5, f"wy {r[20]['wy']:.2f}")

print()
print('all passed' if not failures else f'{len(failures)} failed: ' + ', '.join(failures))
sys.exit(1 if failures else 0)
