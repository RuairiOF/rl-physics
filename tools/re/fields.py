"""Property exports of a class, in export order. usage: fields.py PACKAGE CLASS"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'extract'))
import rlupk
keys = rlupk.load_keys()
p = rlupk.Package(sys.argv[1], keys)
cls = sys.argv[2]
for i, e in enumerate(p.exports):
    fn = p.full_name(i + 1)
    if fn.startswith(cls + '.') and fn.count('.') == cls.count('.') + 1:
        cn = p.class_name(e)
        if cn.endswith('Property'):
            print(fn.split('.')[-1], cn)
