"""Car hitboxes from the game files, written as JSON (data/hitboxes.json).

    python3 extract/hitboxes.py > ../data/hitboxes.json

Reads TAGame.upk (class defaults), Startup.upk (the shared HandlingPreset_TA objects and their
physics assets), every body_*_SF.upk (each car body and which preset it uses) and Coalesced_INT.bin
(the bodies' display names). Needs RL_GAME_DIR and RL_KEYS, see tools/README.md.

The simulation numbers follow the game's native code (addresses in RocketLeague.exe, build
++Prime+Update61-CL-537469), all in 32-bit floats as the game computes them:

  box half extent  FKAggregateGeom::InstanceNovodexGeom (0x140978e5a): 0.02 X / 2 + 0.025, then the
                   PhysX to Bullet conversion (0x140416b67): x 50 x 0.02. So the box is 2.5 uu longer
                   than the asset's on every axis.
  box margin       btBoxShape constructor (0x140281de0): margin = min(0.04, 0.1 x smallest half extent),
                   set before the implicit half extents (half - margin), so the outer box is the full box.
  box offset       the box's TM translation, 0.02 x t, x 50 x 0.02.
  wheels           UWheel_TA::Init (0x140ed1d20): ray start = (rest X, rest Y, box centre Z), clamped to
                   the box less 2 uu (never reached), Bullet rest length = (box centre Z - rest Z) x 0.02,
                   radius x 0.02, suspension travel 12 uu. RocketSim's suspensionRestLength adds the 12 back.
  inertia          btCompoundShape::calculateLocalInertia (0x14028a430): the box inertia of the compound's
                   bounding box, mass / 12 x (b^2 + c^2).
"""
import json, os, re, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rlupk  # noqa: E402

BUILD = '++Prime+Update61-CL-537469'

# Shared presets, the name RocketSim gives each and its config.
TYPES = [
    ('Octane', 'HandlingPresets.Presets.Octane', 'OCTANE'),
    ('Dominus', 'HandlingPresets.Presets.MuscleCar', 'DOMINUS'),
    ('Plank', 'HandlingPresets.Presets.Plank', 'PLANK'),
    ('Breakout', 'HandlingPresets.Presets.LongCar', 'BREAKOUT'),
    ('Hybrid', 'HandlingPresets.Presets.Hybrid', 'HYBRID'),
    ('Merc', 'HandlingPresets.Presets.Merc', 'MERC'),
    ('Psyclops', 'body_tritip.Body_Tritip_Handling', 'PSYCLOPS'),
]

# RocketSim's table (core/src/Sim/Car/CarConfig/CarConfig.cpp, upstream c2baacb), as float32 literals.
ROCKETSIM = {
    'OCTANE': dict(size=(120.507, 86.6994, 38.6591), off=(13.8757, 0, 20.755), fr=12.5, br=15, fsus=38.755, bsus=37.055, fc=(51.25, 25.90, 20.755), bc=(-33.75, 29.50, 20.755)),
    'DOMINUS': dict(size=(130.427, 85.7799, 33.8), off=(9, 0, 15.75), fr=12, br=13.5, fsus=33.95, bsus=33.85, fc=(50.30, 31.10, 15.75), bc=(-34.75, 33.00, 15.75)),
    'PLANK': dict(size=(131.32, 87.1704, 31.8944), off=(9.00857, 0, 12.0942), fr=12.5, br=17, fsus=31.9242, bsus=27.9242, fc=(49.97, 27.80, 12.0942), bc=(-35.43, 20.28, 12.0942)),
    'BREAKOUT': dict(size=(133.992, 83.021, 32.8), off=(12.5, 0, 11.75), fr=13.5, br=15, fsus=29.7, bsus=29.666, fc=(51.50, 26.67, 11.75), bc=(-35.75, 35.00, 11.75)),
    'HYBRID': dict(size=(129.519, 84.6879, 36.6591), off=(13.8757, 0, 20.755), fr=12.5, br=15, fsus=38.755, bsus=37.055, fc=(51.25, 25.90, 20.755), bc=(-34.00, 29.50, 20.755)),
    'MERC': dict(size=(123.22, 79.2103, 44.1591), off=(11.3757, 0, 21.505), fr=15, br=15, fsus=39.505, bsus=39.105, fc=(51.25, 25.90, 21.505), bc=(-33.75, 29.50, 21.505)),
    'PSYCLOPS': dict(size=('120.507+0.134', '86.6994+0.134', '38.6591+0.134'), off=(13.8757, 0, 15.0), fr=12.5, br=15, fsus=33.0, bsus=31.3, fc=(51.25, 5.0, 15.0), bc=(-33.75, 29.50, 15.0)),
}


def f(x):
    """Round to a 32-bit float. Sums and products of two floats are exact in a double, so rounding
    each step once gives the float result."""
    return struct.unpack('<f', struct.pack('<f', x))[0]


def lit(v):
    """A C++ float literal, including RocketSim's 'a+b' sums done in float."""
    if isinstance(v, str):
        a, b = v.split('+')
        return f(f(float(a)) + f(float(b)))
    return f(v)


S, HALF, PAD, N2U, TRAVEL, CAR_MASS = f(0.02), 0.5, f(0.025), 50.0, 12.0, 180.0


def game_half(x):
    return f(f(f(f(f(S * f(x)) * HALF) + PAD) * N2U) * S)


def game_off(t):
    return f(f(f(S * f(t)) * N2U) * S)


def game_box(half):
    """Implicit half extents, margin and outer half extents as the game's btBoxShape builds them."""
    m = f(f(0.1) * min(half))
    m = m if m < f(0.04) else f(0.04)
    imp = [f(h - m) for h in half]
    return imp, m, [f(i + m) for i in imp]


def bullet324_box(half):
    """The same for Bullet 3.24 (RocketSim): the default 0.04 comes off before the margin is lowered."""
    imp = [f(h - f(0.04)) for h in half]
    m = f(f(0.1) * min(half))
    m = m if m < f(0.04) else f(0.04)
    return imp, m, [f(i + m) for i in imp]


def inertia(outer_half):
    l = [2 * h for h in outer_half]
    return [CAR_MASS / 12 * (l[1] ** 2 + l[2] ** 2), CAR_MASS / 12 * (l[0] ** 2 + l[2] ** 2), CAR_MASS / 12 * (l[0] ** 2 + l[1] ** 2)]


def r6(x):
    return round(x, 6)


def load_labels(game, keys):
    """Display names: Products.int inside Coalesced_INT.bin, section = product asset name, key Label."""
    from Crypto.Cipher import AES
    data = open(os.path.join(game, 'TAGame', 'CookedPCConsole', 'Coalesced_INT.bin'), 'rb').read()
    for k in keys:
        pt = AES.new(k, AES.MODE_ECB).decrypt(data[:len(data) // 16 * 16])
        try:
            return _parse_coalesced(pt)
        except Exception:
            continue
    raise SystemExit('no key in RL_KEYS decrypts Coalesced_INT.bin')


def _parse_coalesced(pt):
    p = [0]

    def i32():
        v = struct.unpack_from('<i', pt, p[0])[0]; p[0] += 4; return v

    def fstr():
        n = i32()
        if n == 0: return ''
        if n < 0:
            s = pt[p[0]:p[0] - 2 * n].decode('utf-16-le'); p[0] += -2 * n
        else:
            if n > 1 << 20: raise ValueError('bad string')
            s = pt[p[0]:p[0] + n].decode('latin-1'); p[0] += n
        return s.rstrip('\0')
    nf = i32()
    if not 0 < nf < 100000: raise ValueError('bad file count')
    labels = {}
    for _ in range(nf):
        fn = fstr(); ns = i32()
        for _ in range(ns):
            sn = fstr(); nk = i32()
            for _ in range(nk):
                k, v = fstr(), fstr()
                if fn.endswith('Products.int') and k == 'Label':
                    labels[sn.lower()] = v
    if not labels: raise ValueError('no Products.int')
    return labels


def merged(default, props):
    """A struct property over its default (the archetype is the class default object for all of these)."""
    out = dict(default)
    for n, t, a, v in props or []:
        out[n] = v
    return out


def struct_props(props, name):
    for n, t, a, v in props:
        if n == name and a == 0: return v
    return None


def box_of(setup_props):
    agg = dict((n, v) for n, t, a, v in setup_props)['AggGeom']
    elems = dict((n, v) for n, t, a, v in agg)
    if set(elems) - {'BoxElems'}: raise ValueError('more than a box: %s' % sorted(elems))
    boxes = elems['BoxElems']
    if len(boxes) != 1: raise ValueError('%d boxes' % len(boxes))
    e = dict((n, v) for n, t, a, v in boxes[0])
    tm = e['TM']   # rows (X, Y, Z, W); the translation is the last row
    rot = [list(row[0:3]) for row in tm[:3]]
    if rot != [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]: raise ValueError('rotated box')
    return [e['X'], e['Y'], e['Z']], list(tm[3][0:3])


def skeleton(pkg, export):
    """RefSkeleton of a SkeletalMesh: after the tagged properties come Bounds (28 bytes), Materials,
    Origin, RotOrigin, then the bones: Name, Flags, Quat, Position, NumChildren, ParentIndex, Colour."""
    t = pkg.tail(export)
    r = rlupk.R(t, 28)
    n = r.i32(); r.p += 4 * n + 24
    bones = []
    for _ in range(r.i32()):
        name = pkg.fname(r); r.u32()
        quat = struct.unpack_from('<4f', t, r.p); r.p += 16
        pos = struct.unpack_from('<3f', t, r.p); r.p += 12
        r.i32(); parent = r.i32(); r.u32()
        bones.append((name, quat, pos, parent))
    return bones


def bone_position(bones, name):
    """Mesh-space reference position. Only handles chains without rotation, which is all the wheel
    bones this is used for; anything else raises."""
    idx = [b[0] for b in bones].index(name)
    pos = [0.0, 0.0, 0.0]
    while True:
        nm, q, p, parent = bones[idx]
        pos = [f(a + b) for a, b in zip(pos, p)]
        if idx == 0 or parent == idx: break
        pq = bones[parent][1]
        if abs(abs(pq[3]) - 1) > 1e-6: raise ValueError('rotated parent ' + bones[parent][0])
        idx = parent
    return pos


def app_round_2(x):
    """UWheel_TA::Init rounds bone-placed wheels to 0.01: appRound(x x 100) / 100, appRound = (cvt(2x + 0.5)) >> 1."""
    n = round(f(f(f(x * 100.0) * 2) + 0.5)) >> 1
    return f(f(n) / 100.0)


def simulate(box, tm, front, back):
    """The numbers the simulation runs on, in uu and in Bullet units."""
    half = [game_half(x) for x in box]
    imp, margin, outer = game_box(half)
    cz = f(tm[2])
    wheels = {}
    for key, ax in (('front', front), ('back', back)):
        rest = [f(v) for v in ax['rest']]
        hx, hy = f(f(f(box[0]) * HALF) - 2), f(f(f(box[1]) * HALF) - 2)
        cx = min(max(rest[0], f(f(tm[0]) - hx)), f(f(tm[0]) + hx))
        cy = min(max(rest[1], f(f(tm[1]) - hy)), f(f(tm[1]) + hy))
        restlen = f(cz - rest[2])
        wheels[key] = dict(
            sim=dict(wheelRadius=f(ax['radius']), suspensionRestLength=f(restlen + TRAVEL), connectionPointOffset=[cx, abs(cy), cz]),
            bullet=dict(radius=f(f(ax['radius']) * S), restLength=f(restlen * S), connectionPoint=[f(cx * S), f(abs(cy) * S), f(cz * S)]),
            clamped=(cx != rest[0] or cy != rest[1]))
    return dict(
        simulation=dict(hitboxSize=[f(f(x) + 2.5) for x in box], hitboxPosOffset=[f(v) for v in tm],
                        frontWheels=wheels['front']['sim'], backWheels=wheels['back']['sim']),
        bullet=dict(halfExtents=half, implicitHalfExtents=imp, margin=margin, outerSize=[r6(2 * h / 0.02) for h in outer],
                    childOffset=[game_off(v) for v in tm], frontWheels=wheels['front']['bullet'], backWheels=wheels['back']['bullet'],
                    localInertia=[r6(v) for v in inertia(outer)]),
        clamped=wheels['front']['clamped'] or wheels['back']['clamped'])


def rocketsim_values(key):
    rs = ROCKETSIM[key]
    size = [lit(v) for v in rs['size']]
    half = [f(f(s * S) * HALF) for s in size]
    imp, m, outer = bullet324_box(half)
    return dict(
        hitboxSize=size, hitboxPosOffset=[lit(v) for v in rs['off']],
        frontWheels=dict(wheelRadius=lit(rs['fr']), suspensionRestLength=lit(rs['fsus']), connectionPointOffset=[lit(v) for v in rs['fc']]),
        backWheels=dict(wheelRadius=lit(rs['br']), suspensionRestLength=lit(rs['bsus']), connectionPointOffset=[lit(v) for v in rs['bc']]),
        bulletOuterSize=[r6(2 * h / 0.02) for h in outer], localInertia=[r6(v) for v in inertia(outer)])


def differences(sim, bullet, rs, tol=0.001):
    out = []

    def cmp(field, g, r):
        if isinstance(g, list):
            for i, (a, b) in enumerate(zip(g, r)):
                cmp(f'{field}.{"xyz"[i]}', a, b)
            return
        if abs(g - r) > tol:
            out.append(dict(field=field, game=r6(g), rocketsim=r6(r), difference=r6(r - g)))
    cmp('hitboxSize', sim['hitboxSize'], rs['hitboxSize'])
    cmp('hitboxPosOffset', sim['hitboxPosOffset'], rs['hitboxPosOffset'])
    for w in ('frontWheels', 'backWheels'):
        for k in ('wheelRadius', 'suspensionRestLength', 'connectionPointOffset'):
            cmp(f'{w}.{k}', sim[w][k], rs[w][k])
    cmp('collisionBox', bullet['outerSize'], rs['bulletOuterSize'])
    return out


def main():
    game = os.environ.get('RL_GAME_DIR') or sys.exit('set RL_GAME_DIR')
    keys = rlupk.load_keys()
    cooked = os.path.join(game, 'TAGame', 'CookedPCConsole')
    body_files = sorted(n for n in os.listdir(cooked)
                        if re.match(r'(?i)^body_.*_sf\.upk$', n) and not re.search(r'(?i)_t_sf\.upk$', n))
    labels = load_labels(game, keys)

    objs = {}       # full name -> (package file, class, props, export index)
    unreadable = []
    for fn in ['TAGame.upk', 'Startup.upk'] + body_files:
        try:
            p = rlupk.Package(os.path.join(cooked, fn), keys)
        except ValueError:
            unreadable.append(fn); continue
        for i, e in enumerate(p.exports):
            cn = p.class_name(e)
            if cn not in ('ProductAsset_Body_TA', 'HandlingPreset_TA', 'RB_BodySetup', 'SkeletalMesh'): continue
            full = p.full_name(i + 1)
            if full in objs and not fn.lower().startswith('body_'): continue
            objs[full] = (fn, cn, None if cn == 'SkeletalMesh' else p.props(e), i)
        print(fn, file=sys.stderr)

    setup_names = {}

    def setup_of(physics_asset):
        found = [(k, o) for k, o in objs.items() if o[1] == 'RB_BodySetup' and k.startswith(physics_asset + '.')]
        if len(found) != 1: raise ValueError(f'{physics_asset}: {len(found)} body setups')
        setup_names[physics_asset] = found[0][0]
        return box_of(found[0][1][2])

    dflt = objs['Default__HandlingPreset_TA'][2]
    dF, dB = merged({}, struct_props(dflt, 'FrontAxle')), merged({}, struct_props(dflt, 'BackAxle'))
    dbody = objs['Default__ProductAsset_Body_TA'][2]
    dbF, dbB = merged({}, struct_props(dbody, 'FrontAxle')), merged({}, struct_props(dbody, 'BackAxle'))

    presets = {}
    for name, (fn, cn, props, e) in objs.items():
        if cn != 'HandlingPreset_TA' or name.startswith('Default__'): continue
        fa, ba = merged(dF, struct_props(props, 'FrontAxle')), merged(dB, struct_props(props, 'BackAxle'))
        pa = struct_props(props, 'PhysAsset')
        box, tm = setup_of(pa)
        own = {ax: {n for n, t, a, v in struct_props(props, ax) or []} for ax in ('FrontAxle', 'BackAxle')}
        def axle(m, ax):
            return dict(radius=m['WheelRadius'], rest=list(m['LocalRestPosition']), width=m['WheelWidth'],
                        fromClassDefault=sorted(k for k in ('WheelRadius', 'LocalRestPosition', 'WheelWidth') if k not in own[ax]))
        presets[name] = dict(package=fn, physicsAsset=pa, bodySetup=setup_names[pa], box=box, boxOffset=tm,
                             front=axle(fa, 'FrontAxle'), back=axle(ba, 'BackAxle'))

    bodies, no_preset = {}, []
    for name, (fn, cn, props, e) in objs.items():
        if cn != 'ProductAsset_Body_TA' or name.startswith('Default__') or name.startswith('ProductSlots.'): continue
        short = name.split('.')[-1]
        pv = dict((n, v) for n, t, a, v in props if a == 0)
        entry = dict(asset=short, name=labels.get(short.lower()))
        if pv.get('HandlingPreset'):
            bodies.setdefault(pv['HandlingPreset'], {})[short] = entry
        else:
            no_preset.append((name, fn, pv, entry))

    out = dict(
        build=BUILD,
        about='Car hitboxes read from the game files. Sizes and positions in uu; "bullet" values in Bullet units (0.02 uu). '
              'docs/findings.md, "Hitboxes", explains each step.',
        formula=dict(
            hitboxSize='box X, Y, Z + 2.5 (InstanceNovodexGeom pads each half extent by 0.025 PhysX units = 1.25 uu, 0x140978e5a)',
            hitboxPosOffset='the box TM translation',
            connectionPointOffset='LocalRestPosition X and Y, Z = box centre Z (UWheel_TA::Init, 0x140ed1d20)',
            suspensionRestLength='box centre Z - LocalRestPosition Z + 12; Bullet rest length = (box centre Z - rest Z) x 0.02',
            wheelRadius='the axle WheelRadius',
            boxMargin='min(0.04, 0.1 x smallest half extent), set before the implicit half extents (btBoxShape, 0x140281de0)',
            localInertia='mass / 12 x (b^2 + c^2) of the outer box (btCompoundShape::calculateLocalInertia, 0x14028a430), mass 180'),
        types=[], sameAsType=[], placeholders=[], unusedPresets=[], unreadableBodies=[], unreadableOtherPackages=0)

    used = set(bodies)
    known = {p for _, p, _ in TYPES}
    if used - known: raise SystemExit('presets in use that this tool does not know: %s' % sorted(used - known))
    for tname, pname, key in TYPES:
        pr = presets[pname]
        sim = simulate(pr['box'], pr['boxOffset'], pr['front'], pr['back'])
        rs = rocketsim_values(key)
        out['types'].append(dict(
            type=tname, preset=pname, package=pr['package'], physicsAsset=pr['physicsAsset'], bodySetup=pr['bodySetup'],
            rocketsimConfig='CAR_CONFIG_' + key, gameConfig='CAR_CONFIG_GAME_' + key, threeWheels=key == 'PSYCLOPS',
            asset=dict(box=pr['box'], boxOffset=pr['boxOffset'], front=pr['front'], back=pr['back']),
            simulation=sim['simulation'], bullet=sim['bullet'], rayStartClamped=sim['clamped'], rocketsim=rs,
            differences=differences(sim['simulation'], sim['bullet'], rs),
            bodies=sorted(bodies.get(pname, {}).values(), key=lambda b: ((b['name'] or '~' + b['asset']).lower(), b['asset']))))

    for name, fn, pv, entry in no_preset:
        pa = pv.get('PhysicsAsset')
        rec = dict(entry, physicsAsset=pa)
        mesh = pv.get('Mesh')
        if not pa or pa.split('.')[0].lower() != name.split('.')[0].lower() or mesh not in objs:
            # Shop and drop previews (mystery items, drops) borrow another body's physics asset
            out['placeholders'].append(rec)
            continue
        # Bone-placed wheels (UWheel_TA::Init with PhysicsBoneName set): bone position + axle offset, rounded to 0.01
        box, tm = setup_of(pa)
        pk = rlupk.Package(os.path.join(cooked, fn), keys)
        bones = skeleton(pk, pk.exports[objs[mesh][3]])
        axles = {}
        for key, dflt_ax, which in (('front', dbF, 'FrontAxle'), ('back', dbB, 'BackAxle')):
            ax = merged(dflt_ax, pv.get(which))
            right = dict((n, v) for n, t, a, v in ax.get('RightWheel', []))['BoneName']
            bp = bone_position(bones, right)
            rest = [app_round_2(f(bp[0] + f(ax['WheelOffsetForward']))), app_round_2(f(bp[1] + f(ax['WheelOffsetSide']))), app_round_2(bp[2])]
            axles[key] = dict(radius=ax['WheelRadius'], rest=rest, bone=right, bonePosition=[r6(v) for v in bp],
                              boneOffset=[ax['WheelOffsetForward'], ax['WheelOffsetSide'], 0.0], width=ax['WheelWidth'])
        sim = simulate(box, tm, axles['front'], axles['back'])
        match = None
        for t in out['types']:
            if t['asset']['box'] == box and t['asset']['boxOffset'] == tm and t['asset']['front']['radius'] == axles['front']['radius'] \
                    and t['asset']['back']['radius'] == axles['back']['radius']:
                match = t
        rec.update(geometry=dict(box=box, boxOffset=tm, front=axles['front'], back=axles['back']),
                   simulation=sim['simulation'], bullet=sim['bullet'])
        if match:
            d = []
            for w in ('frontWheels', 'backWheels'):
                for i, (a, b) in enumerate(zip(sim['simulation'][w]['connectionPointOffset'], match['simulation'][w]['connectionPointOffset'])):
                    if a != b: d.append(dict(field=f'{w}.connectionPointOffset.{"xyz"[i]}', body=r6(a), type=r6(b), difference=r6(a - b)))
            rec.update(type=match['type'], differencesFromType=d)
        out['sameAsType'].append(rec)

    for pname, pr in sorted(presets.items()):
        if pname in used: continue
        wheels = lambda a: (a['radius'], a['rest'], a['width'])
        same = [t['type'] for t in out['types'] if wheels(t['asset']['front']) == wheels(pr['front']) and wheels(t['asset']['back']) == wheels(pr['back'])]
        out['unusedPresets'].append(dict(preset=pname, package=pr['package'], box=pr['box'], boxOffset=pr['boxOffset'],
                                         wheelsAs=same[0] if same else None, front=pr['front'], back=pr['back']))

    for fn in unreadable:   # content keys these packages need are not in the key list
        name = labels.get(re.sub(r'(?i)_sf\.upk$', '', fn).lower())
        if name: out['unreadableBodies'].append(dict(package=fn, name=name))
        else: out['unreadableOtherPackages'] += 1

    json.dump(out, sys.stdout, indent=1, ensure_ascii=False)
    sys.stdout.write('\n')


if __name__ == '__main__':
    main()
