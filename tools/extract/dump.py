"""Readable dump of UE3 tagged properties from Rocket League packages.
usage: dump.py PACKAGE PREFIX [--all]   (prints every export whose full name starts with PREFIX)
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rlupk

KEYS = None  # $RL_KEYS
SKIP = ('Audio', 'FX', 'Mesh', 'Light', 'Particle', 'Sound', 'Decal', 'Anim', 'Material', 'Ak', 'Nameplate',
        'Replay', 'Trajectory', 'PTD', 'PitchTek', 'Loader', 'Indicator', 'Shake', 'Throttle', 'WheelSpeed',
        'Explosion', 'Parameter', 'Group')

def fmt(p, v, ind):
    pad = '  ' * ind
    if isinstance(v, list) and v and isinstance(v[0], tuple) and len(v[0]) == 4:
        lines = []
        for n, t, a, x in v:
            lines.append(f'{pad}{n}' + (f'[{a}]' if a else '') + ' = ' + fmt(p, x, ind + 1).lstrip())
        return '\n' + '\n'.join(lines)
    if isinstance(v, list) and v and isinstance(v[0], list):
        out = []
        for k, el in enumerate(v):
            out.append(f'{pad}- [{k}]' + fmt(p, el, ind + 1))
        return '\n' + '\n'.join(out)
    if isinstance(v, tuple) and v and v[0] == 'array4':
        ints, fl = v[1], v[2]
        objs = [p.full_name(i) if -len(p.imports) <= i <= len(p.exports) and i != 0 else None for i in ints]
        if all(objs): return '[' + ', '.join(objs) + ']'
        return 'floats ' + repr([round(f, 6) for f in fl]) + ' ints ' + repr(ints)
    if isinstance(v, tuple) and v and v[0] in ('array', 'raw'):
        b = v[2] if v[0] == 'array' else v[1]
        if isinstance(b, str): b = bytes.fromhex(b)
        return f'{v[0]} n={v[1] if v[0]=="array" else len(b)} hex={b[:96].hex()}' + ('...' if len(b) > 96 else '')
    if isinstance(v, float): return repr(round(v, 7))
    return repr(v)

def main():
    path, prefix = sys.argv[1], sys.argv[2]
    allc = '--all' in sys.argv
    exact = '--exact' in sys.argv
    p = rlupk.Package(path, rlupk.load_keys(KEYS))
    for i, e in enumerate(p.exports):
        fn = p.full_name(i + 1)
        if exact and fn != prefix: continue
        if not fn.startswith(prefix): continue
        cn = p.class_name(e)
        if not allc and any(s in cn for s in SKIP): continue
        try:
            props = p.props(e); tail = len(p.export_data(e)) - p._last_end
        except Exception as ex:
            print(f'## {fn} [{cn}] ERR {ex!r}'); continue
        arch = p.full_name(e['archetype']) if e['archetype'] else ''
        print(f'## {fn}  [{cn}] size={e["size"]}' + (f' arch={arch}' if arch else '') + (f' tail={tail}' if tail else ''))
        print(fmt(p, props, 1).lstrip('\n') if props else '  (no props)')

if __name__ == '__main__':
    main()
