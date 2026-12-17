"""Rocket League UE3 package reader: AES-ECB header decryption, zlib chunk decompression,
name/import/export tables and tagged-property parsing. Python 3 + pycryptodome."""
import struct, zlib, io, os
from Crypto.Cipher import AES

TAG = 0x9E2A83C1
# Since 2024-25 builds each FCompressedChunkInfo carries 12 extra bytes (36 bytes per entry)
CHUNK_EXTRA = 12

class R:
    def __init__(self, b, pos=0): self.b, self.p = b, pos
    def u8(self): v = self.b[self.p]; self.p += 1; return v
    def i32(self): v = struct.unpack_from('<i', self.b, self.p)[0]; self.p += 4; return v
    def u32(self): v = struct.unpack_from('<I', self.b, self.p)[0]; self.p += 4; return v
    def i64(self): v = struct.unpack_from('<q', self.b, self.p)[0]; self.p += 8; return v
    def u64(self): v = struct.unpack_from('<Q', self.b, self.p)[0]; self.p += 8; return v
    def f32(self): v = struct.unpack_from('<f', self.b, self.p)[0]; self.p += 4; return v
    def raw(self, n): v = self.b[self.p:self.p + n]; self.p += n; return v
    def fstr(self):
        n = self.i32()
        if n == 0: return ''
        if n < 0: return self.raw(-n * 2).decode('utf-16-le').rstrip('\0')
        return self.raw(n).decode('latin-1').rstrip('\0')

def read_summary(r):
    s = {}
    s['tag'] = r.u32(); s['fv'] = struct.unpack_from('<H', r.b, r.p)[0]; s['lv'] = struct.unpack_from('<H', r.b, r.p + 2)[0]; r.p += 4
    s['hdr'] = r.i32(); s['folder'] = r.fstr(); s['flags'] = r.u32()
    s['nameCount'], s['nameOffset'] = r.i32(), r.i32()
    s['exportCount'], s['exportOffset'] = r.i32(), r.i32()
    s['importCount'], s['importOffset'] = r.i32(), r.i32()
    s['dependsOffset'] = r.i32()
    s['ieGuidsOffset'], s['importGuids'], s['exportGuids'], s['thumbs'] = r.i32(), r.i32(), r.i32(), r.i32()
    s['guid'] = r.raw(16)
    n = r.i32(); s['gens'] = [(r.i32(), r.i32(), r.i32()) for _ in range(n)]
    s['engine'], s['cooker'], s['compFlags'] = r.u32(), r.u32(), r.u32()
    n = r.i32(); s['chunksPlain'] = [(r.i32(), r.i32(), r.i32(), r.i32()) for _ in range(n)]
    s['source'] = r.u32()
    n = r.i32(); s['additional'] = [r.fstr() for _ in range(n)]
    n = r.i32()
    tex = []
    for _ in range(n):
        sx, sy, nm, fmt, cf = r.i32(), r.i32(), r.i32(), r.i32(), r.u32()
        k = r.i32(); idx = [r.i32() for _ in range(k)]
        tex.append((sx, sy, nm, fmt, cf, idx))
    s['texAlloc'] = tex
    s['garbage'], s['chunkInfoOffset'], s['lastBlock'] = r.i32(), r.i32(), r.i32()
    s['summaryEnd'] = r.p
    return s

def decrypt_header(data, s, key):
    enc_size = s['hdr'] - s['garbage'] - s['nameOffset']
    enc_size = (enc_size + 15) & ~15
    enc = data[s['nameOffset']:s['nameOffset'] + enc_size]
    return AES.new(key, AES.MODE_ECB).decrypt(enc)

def read_chunk_infos(dec, off):
    r = R(dec, off)
    n = r.i32()
    if not (0 < n < 100000): return None
    out = []
    for _ in range(n):
        uo, us, co, cs = r.i64(), r.i32(), r.i64(), r.i32()
        r.raw(CHUNK_EXTRA)
        out.append((uo, us, co, cs))
    return out

def try_key(data, s, key):
    off = s['chunkInfoOffset']
    bo = off % 16
    probe = data[s['nameOffset'] + off - bo:s['nameOffset'] + off - bo + 32]
    if len(probe) != 32: return None
    v = AES.new(key, AES.MODE_ECB).decrypt(probe)[bo:]
    n, first = struct.unpack_from('<ii', v, 0)
    if n < 1 or first != s['dependsOffset']: return None
    dec = decrypt_header(data, s, key)
    infos = read_chunk_infos(dec, off)
    if not infos: return None
    return dec, infos

def decompress_chunk(data, co):
    r = R(data, co)
    tag = r.u32(); bs = r.i32(); csz = r.i32(); usz = r.i32()
    assert tag == TAG, hex(tag)
    nblk = (usz + bs - 1) // bs
    blocks = [(r.i32(), r.i32()) for _ in range(nblk)]
    out = bytearray()
    for c, u in blocks:
        out += zlib.decompress(r.raw(c))
    assert len(out) == usz
    return bytes(out)

class Package:
    def __init__(self, path, keys):
        data = open(path, 'rb').read()
        self.path = path
        s = read_summary(R(data))
        self.s = s
        res = None
        for k in keys:
            res = try_key(data, s, k)
            if res: self.key = k; break
        if not res: raise ValueError('no key decrypts ' + path)
        dec, infos = res
        self.infos = infos
        # logical (decompressed) buffer
        total = max(uo + us for uo, us, co, cs in infos)
        buf = bytearray(max(total, s['hdr']))
        buf[:s['nameOffset']] = data[:s['nameOffset']]
        buf[s['nameOffset']:s['nameOffset'] + len(dec)] = dec[:len(buf) - s['nameOffset']]
        for uo, us, co, cs in infos:
            buf[uo:uo + us] = decompress_chunk(data, co)
        self.buf = bytes(buf)
        self._tables()

    def _tables(self):
        s, b = self.s, self.buf
        r = R(b, s['nameOffset'])
        self.names = []
        for _ in range(s['nameCount']):
            self.names.append(r.fstr()); r.u64()
        r = R(b, s['importOffset'])
        self.imports = []
        for _ in range(s['importCount']):
            cp = self.fname(r); cn = self.fname(r); outer = r.i32(); on = self.fname(r)
            self.imports.append(dict(classPackage=cp, className=cn, outer=outer, name=on))
        r = R(b, s['exportOffset'])
        self.exports = []
        for _ in range(s['exportCount']):
            e = {}
            e['class'] = r.i32(); e['super'] = r.i32(); e['outer'] = r.i32(); e['name'] = self.fname(r)
            e['archetype'] = r.i32(); e['objFlags'] = r.u64(); e['size'] = r.i32(); e['offset'] = r.i64()
            e['exportFlags'] = r.i32()
            n = r.i32(); r.p += 4 * n
            e['guid'] = r.raw(16); e['pkgFlags'] = r.i32()
            self.exports.append(e)

    def fname(self, r):
        i = r.i32(); n = r.i32()
        nm = self.names[i] if 0 <= i < len(self.names) else f'<bad{i}>'
        return nm if n == 0 else f'{nm}_{n - 1}'

    def obj_name(self, idx):
        if idx > 0: return self.exports[idx - 1]['name']
        if idx < 0: return self.imports[-idx - 1]['name']
        return 'None'

    def class_name(self, e):
        return self.obj_name(e['class']) if e['class'] else 'Class'

    def full_name(self, idx):
        parts = []
        while idx:
            if idx > 0:
                e = self.exports[idx - 1]; parts.append(e['name']); idx = e['outer']
            else:
                im = self.imports[-idx - 1]; parts.append(im['name']); idx = im['outer']
        return '.'.join(reversed(parts))

    def export_data(self, e):
        return self.buf[e['offset']:e['offset'] + e['size']]

    PROP_TYPES = {'StructProperty', 'BoolProperty', 'ByteProperty', 'FloatProperty', 'IntProperty', 'NameProperty',
                  'ObjectProperty', 'ComponentProperty', 'ClassProperty', 'InterfaceProperty', 'StrProperty',
                  'ArrayProperty', 'DelegateProperty', 'QWordProperty', 'MapProperty'}

    def _looks_like_tag(self, d, p):
        if p + 8 > len(d): return False
        i, n = struct.unpack_from('<ii', d, p)
        if not (0 <= i < len(self.names)) or n < 0 or n > 64: return False
        if self.names[i] == 'None': return True
        if p + 16 > len(d): return False
        t, tn = struct.unpack_from('<ii', d, p + 8)
        return 0 <= t < len(self.names) and tn == 0 and self.names[t] in self.PROP_TYPES

    def prop_start(self, e):
        """Components carry TemplateOwnerClass (+ TemplateName if a template) before NetIndex."""
        d = self.export_data(e)
        for st in (4, 8, 16, 12, 0, 20, 24):
            if self._looks_like_tag(d, st):
                try:
                    r = R(d, st); self._props(r, len(d))
                    return st
                except Exception:
                    continue
        return 4

    def props(self, e, start=None):
        """Parse UE3 tagged properties of an export. Returns list of (name, type, arrayIndex, value)."""
        d = self.export_data(e)
        st = self.prop_start(e) if start is None else start
        r = R(d, st)
        out = self._props(r, len(d))
        self._last_end = r.p
        return out

    def tail(self, e):
        """Bytes left after the tagged properties (native serialised data)."""
        d = self.export_data(e); self.props(e)
        return d[self._last_end:]

    def _props(self, r, end):
        out = []
        while r.p + 8 <= end:
            name = self.fname(r)
            if name == 'None': break
            typ = self.fname(r); size = r.i32(); aidx = r.i32()
            if typ == 'StructProperty':
                sname = self.fname(r); vstart = r.p
                val = self._struct(sname, r, size)
                r.p = vstart + size
                out.append((name, f'Struct<{sname}>', aidx, val)); continue
            if typ == 'BoolProperty':
                out.append((name, typ, aidx, bool(r.u8()))); continue
            if typ == 'ByteProperty':
                enum = self.fname(r); vstart = r.p
                if size == 8: val = f'{enum}::{self.fname(r)}'
                else: val = r.u8()
                r.p = vstart + size
                out.append((name, typ, aidx, val)); continue
            vstart = r.p
            if typ == 'FloatProperty': val = r.f32()
            elif typ == 'IntProperty': val = r.i32()
            elif typ == 'NameProperty': val = self.fname(r)
            elif typ in ('ObjectProperty', 'ComponentProperty', 'ClassProperty', 'InterfaceProperty'):
                val = self.full_name(r.i32())
            elif typ == 'StrProperty': val = r.fstr()
            elif typ == 'ArrayProperty': val = self._array(r, size)
            else: val = ('raw', r.raw(size))
            r.p = vstart + size
            out.append((name, typ, aidx, val))
        return out

    def _array(self, r, size):
        n = r.i32(); body = r.raw(size - 4)
        if n == 0: return []
        # tagged struct elements?
        if self._looks_like_tag(body, 0):
            try:
                sub = R(body, 0); els = []
                for _ in range(n):
                    els.append(self._props(sub, len(body)))
                if sub.p == len(body): return els
            except Exception:
                pass
        if len(body) == 4 * n:
            ints = list(struct.unpack_from('<%di' % n, body, 0))
            fl = list(struct.unpack_from('<%df' % n, body, 0))
            return ('array4', ints, fl)
        if len(body) == 8 * n:
            return ('array8', [self.fname(R(body, 8 * k)) for k in range(n)])
        return ('array', n, body)

    def _struct(self, sname, r, size):
        if sname == 'Vector' and size == 12: return struct.unpack_from('<fff', r.b, r.p)
        if sname == 'Rotator' and size == 12: return struct.unpack_from('<iii', r.b, r.p)
        if sname == 'Vector2D' and size == 8: return struct.unpack_from('<ff', r.b, r.p)
        if sname in ('Color',) and size == 4: return tuple(r.b[r.p:r.p + 4])
        if sname in ('LinearColor',) and size == 16: return struct.unpack_from('<ffff', r.b, r.p)
        if sname in ('Guid',) and size == 16: return r.b[r.p:r.p + 16].hex()
        if sname in ('Quat', 'Plane') and size == 16: return struct.unpack_from('<ffff', r.b, r.p)
        # FMatrix is serialised natively as four rows of four floats, but this build writes each row
        # W first (W, X, Y, Z). Returned as the usual (X, Y, Z, W) rows, translation in the last row.
        if sname == 'Matrix' and size == 64:
            m = struct.unpack_from('<16f', r.b, r.p)
            return tuple(m[i + 1:i + 4] + m[i:i + 1] for i in range(0, 16, 4))
        # tagged struct (UE3 serializes most structs as tagged properties)
        sub = R(r.b, r.p)
        try:
            return self._props(sub, r.p + size)
        except Exception as ex:
            return ('raw', r.b[r.p:r.p + size].hex())


def load_keys(path=None):
    """AES keys for the package headers, one base64 key per line. The path defaults to $RL_KEYS.
    find_key.py recovers the key from RocketLeague.exe; community key lists also work."""
    import base64
    path = path or os.environ.get('RL_KEYS')
    if not path:
        raise SystemExit('set RL_KEYS to a key file (one base64 AES-256 key per line); see tools/README.md')
    keys = []
    for line in open(path):
        line = line.strip()
        if line:
            k = base64.b64decode(line)
            if len(k) == 32: keys.append(k)
    return keys
