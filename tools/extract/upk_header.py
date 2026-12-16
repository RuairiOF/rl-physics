import struct, sys
def rd(f, fmt):
    return struct.unpack('<' + fmt, f.read(struct.calcsize('<' + fmt)))
def fstr(f):
    (n,) = rd(f, 'i')
    if n == 0: return ''
    if n < 0:
        return f.read(-n * 2).decode('utf-16-le').rstrip('\0')
    return f.read(n).decode('latin-1').rstrip('\0')
def summary(path):
    with open(path, 'rb') as f:
        tag, fv, lv, hdr = rd(f, 'IHHi')
        folder = fstr(f)
        flags, ncount, noff, ecount, eoff, icount, ioff, doff = rd(f, 'Iiiiiiii')
        ie_off, ig_cnt, eg_cnt, thumb = rd(f, 'iiii')
        guid = f.read(16)
        (gcount,) = rd(f, 'i')
        gens = [rd(f, 'iii') for _ in range(gcount)]
        engine, cooker, comp = rd(f, 'III')
        (ccount,) = rd(f, 'i')
        chunks = [rd(f, 'iiii') for _ in range(ccount)]
        (src,) = rd(f, 'I')
        (nadd,) = rd(f, 'i')
        add = [fstr(f) for _ in range(nadd)]
        (ntex,) = rd(f, 'i')
        tail_pos = f.tell()
        rest = f.read(64)
        return dict(tag=hex(tag), fv=fv, lv=lv, hdr=hdr, folder=folder, flags=hex(flags), names=(ncount, noff), exports=(ecount, eoff), imports=(icount, ioff), depends=doff, ie=(ie_off, ig_cnt, eg_cnt), thumb=thumb, gens=gens[:3], engine=engine, cooker=cooker, comp=comp, chunks=chunks, src=hex(src), add=add, ntex=ntex, tail_pos=tail_pos, tail=rest[:32].hex())
for p in sys.argv[1:]:
    print(p.split('/')[-1], summary(p))
