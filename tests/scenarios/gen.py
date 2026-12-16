"""Named mechanic scenarios as per-tick control lists (120 Hz).
Each control: (throttle, steer, pitch, yaw, roll, jump, boost, handbrake).
Initial state: dict(pos, vel, angvel, rot=(yaw,pitch,roll), boost, onground)."""
N = (0, 0, 0, 0, 0, 0, 0, 0)

def c(throttle=0, steer=0, pitch=0, yaw=0, roll=0, jump=0, boost=0, handbrake=0):
    return (throttle, steer, pitch, yaw, roll, jump, boost, handbrake)

def seq(*parts):
    out = []
    for n, ctl in parts:
        out += [ctl] * n
    return out

GROUND = dict(pos=(0, 0, 17.01), vel=(0, 0, 0), angvel=(0, 0, 0), rot=(0, 0, 0), boost=100, onground=1)
def moving(v):
    return dict(GROUND, vel=(v, 0, 0))
AIR = dict(pos=(0, 0, 1500), vel=(0, 0, 0), angvel=(0, 0, 0), rot=(0, 0, 0), boost=100, onground=0)

S = {}
S['throttle_from_rest'] = (dict(GROUND, boost=0), seq((360, c(throttle=1))))
S['boost_from_rest'] = (GROUND, seq((360, c(throttle=1, boost=1))))
S['coast_from_1400'] = (moving(1400), seq((360, N)))
S['brake_from_1400'] = (moving(1400), seq((240, c(throttle=-1))))
S['reverse_from_rest'] = (GROUND, seq((360, c(throttle=-1))))
for v in (500, 1000, 1400):
    S[f'steer_full_{v}'] = (moving(v), seq((240, c(throttle=1 if v < 1410 else 1, steer=1))))
S['steer_full_2300'] = (moving(2300), seq((240, c(throttle=1, steer=1, boost=1))))
S['powerslide_1400'] = (moving(1400), seq((240, c(throttle=1, steer=1, handbrake=1))))
S['jump_tap'] = (GROUND, seq((1, c(jump=1)), (180, N)))
S['jump_hold_6'] = (GROUND, seq((6, c(jump=1)), (180, N)))
S['jump_hold_max'] = (GROUND, seq((40, c(jump=1)), (160, N)))
S['double_jump'] = (GROUND, seq((24, c(jump=1)), (12, N), (2, c(jump=1)), (200, N)))
for name, kw in (('forward', dict(pitch=-1)), ('back', dict(pitch=1)), ('left', dict(yaw=-1)), ('right', dict(yaw=1)),
                 ('diag_fl', dict(pitch=-1, yaw=-1)), ('diag_fr_half', dict(pitch=-0.7071, yaw=0.7071))):
    S[f'dodge_{name}_rest'] = (GROUND, seq((3, c(jump=1)), (8, N), (2, c(jump=1, **kw)), (150, c(**kw))))
    S[f'dodge_{name}_1400'] = (moving(1400), seq((3, c(jump=1, throttle=1)), (8, c(throttle=1)), (2, c(jump=1, throttle=1, **kw)), (150, c(throttle=1, **kw))))
for delay in (2, 5, 10, 20):
    S[f'backflip_cancel_after_{delay}'] = (GROUND, seq((3, c(jump=1)), (8, N), (2, c(jump=1, pitch=1)), (delay, c(pitch=1)), (150, c(pitch=-1))))
    S[f'backflip_cancel_diag_after_{delay}'] = (GROUND, seq((3, c(jump=1)), (8, N), (2, c(jump=1, pitch=1)), (delay, c(pitch=1)), (150, c(pitch=-0.7071, yaw=0.7071))))
S['air_pitch'] = (AIR, seq((120, c(pitch=1)), (60, N)))
S['air_yaw'] = (AIR, seq((120, c(yaw=1)), (60, N)))
S['air_roll'] = (AIR, seq((120, c(roll=1)), (60, N)))
S['air_boost'] = (AIR, seq((120, c(boost=1)), (60, N)))
S['air_throttle'] = (AIR, seq((120, c(throttle=1)), (60, N)))
S['speedflip_kickoff'] = (dict(GROUND, rot=(0, 0, 0)), seq((50, c(throttle=1, boost=1, steer=-0.3)),
    (4, c(throttle=1, boost=1, jump=1, pitch=-1)), (6, c(throttle=1, boost=1, pitch=-1)),
    (2, c(throttle=1, boost=1, jump=1, pitch=-1, yaw=-1)), (40, c(throttle=1, boost=1, pitch=1, roll=1)), (120, c(throttle=1, boost=1))))
S['half_flip'] = (moving(-800) | dict(), seq((4, c(throttle=-1, jump=1)), (8, c(throttle=-1)), (2, c(throttle=-1, jump=1, pitch=1)),
    (10, c(throttle=-1, pitch=1)), (60, c(throttle=1, pitch=-1, roll=1)), (100, c(throttle=1))))
S['wavedash'] = (moving(1000), seq((6, c(throttle=1, jump=1)), (30, c(throttle=1, pitch=1)), (40, c(throttle=1, pitch=-0.4)), (2, c(throttle=1, jump=1, pitch=-1)), (120, c(throttle=1))))
S['maktuf_motion'] = (GROUND, seq((3, c(jump=1)), (6, N), (2, c(jump=1, pitch=1, yaw=0.3)), (6, c(pitch=1)), (10, c(pitch=-0.7071, yaw=0.7071)), (8, c(pitch=-0.7071, roll=1)), (100, N)))

def write(name, path):
    st, ctl = S[name]
    with open(path, 'w') as f:
        f.write('preset 0\nground 1\n')
        f.write('carpos %g %g %g\ncarvel %g %g %g\ncarang %g %g %g\n' % (*st['pos'], *st['vel'], *st['angvel']))
        f.write('carrot %g %g %g\nboost %g\nonground %d\n' % (*st['rot'], st['boost'], st['onground']))
        f.write(f'ticks {len(ctl)}\n')
        for t in ctl:
            f.write(' '.join(str(x) for x in t) + '\n')

if __name__ == '__main__':
    import sys, os
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    for n in S:
        write(n, os.path.join(out, n + '.txt'))
    print(len(S), 'scenarios')
