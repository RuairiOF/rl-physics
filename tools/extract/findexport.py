"""Find which packages define an export (or name). usage: findexport.py NAME FILE..."""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rlupk
keys = rlupk.load_keys()
target = sys.argv[1]
for f in sys.argv[2:]:
    try:
        data = open(f, 'rb').read()
        if target.encode() not in data and os.path.getsize(f) < 0:  # names are encrypted/compressed, can't prefilter
            continue
        p = rlupk.Package(f, keys)
    except Exception as ex:
        print('ERR', os.path.basename(f), ex); continue
    if target not in p.names: continue
    hits = [p.full_name(i + 1) + ' [' + p.class_name(e) + ']' for i, e in enumerate(p.exports) if e['name'] == target]
    print(os.path.basename(f), 'name present;', 'exports:', hits[:5], flush=True)
