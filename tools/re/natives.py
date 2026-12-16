"""Locate UE3 native exec functions in RocketLeague.exe via the GNatives name table and disassemble them.
usage: natives.py NAME_SUBSTRING [--dis N]"""
import sys, struct, re, pefile, capstone
import os
EXE = os.environ.get('RL_EXE') or os.path.join(os.environ['RL_GAME_DIR'], 'Binaries', 'Win64', 'RocketLeague.exe')
pe = pefile.PE(EXE, fast_load=True)
data = open(EXE, 'rb').read()
base = pe.OPTIONAL_HEADER.ImageBase
secs = [(s.Name.rstrip(b'\0').decode(), s.VirtualAddress, s.Misc_VirtualSize, s.PointerToRawData, s.SizeOfRawData) for s in pe.sections]
def off2va(o):
    for n, va, vs, ro, rs in secs:
        if ro <= o < ro + rs: return base + va + (o - ro)
def va2off(v):
    r = v - base
    for n, va, vs, ro, rs in secs:
        if va <= r < va + rs: return ro + (r - va)
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64); md.detail = False

def find_native(name):
    out = []
    for m in re.finditer(re.escape(name.encode()) + b'\0', data):
        sva = off2va(m.start())
        # pointer to string in tables
        for pm in re.finditer(re.escape(struct.pack('<Q', sva)), data):
            fp = struct.unpack_from('<Q', data, pm.start() + 8)[0]
            out.append((name, hex(sva), hex(off2va(pm.start())), hex(fp)))
    return out

def dis(va, n=80):
    o = va2off(va)
    code = data[o:o + n * 15]
    lines = []
    for i, ins in enumerate(md.disasm(code, va)):
        lines.append(f'{ins.address:x}: {ins.mnemonic} {ins.op_str}')
        if len(lines) >= n or (ins.mnemonic == 'int3' and len(lines) > 3): break
    return lines

if __name__ == '__main__':
    pat = sys.argv[1]
    names = sorted(set(m.group(0).decode() for m in re.finditer(rb'[A-Z][A-Za-z0-9_]*exec[A-Za-z0-9_]+', data) if pat.encode() in m.group(0)))
    for nm in names[:40]:
        for r in find_native(nm):
            print(r)
            if '--dis' in sys.argv:
                for l in dis(int(r[3], 16), int(sys.argv[sys.argv.index('--dis') + 1])): print('   ', l)

def xrefs_lea(target_va, start=None, end=None):
    """Find RIP-relative references (lea/mov) to target_va in .text by scanning disp32 patterns."""
    t = [s for s in secs if s[0] == '.text'][0]
    ro, rs = t[3], t[4]
    tb = base + t[1]
    hits = []
    blob = data[ro:ro + rs]
    # scan every position for disp32 such that next_ip + disp = target, for 7-byte lea/mov (48 8d 05..)
    import numpy as np
    arr = np.frombuffer(blob[:len(blob) - 4], dtype=np.uint8)
    for k in range(3, 4):
        pass
    disp = np.frombuffer(blob, dtype='<i4', count=(len(blob) - 3) // 4 * 4 // 4)
    return hits

def find_rip_refs(target_va, insn_len_list=(7, 8, 6, 9)):
    t = [s for s in secs if s[0] == '.text'][0]
    ro, rs = t[3], t[4]
    tb = base + t[1]
    blob = data[ro:ro + rs]
    import numpy as np
    out = []
    b = np.frombuffer(blob, dtype=np.uint8)
    # disp32 at position p means: instruction end = p + 4 + (bytes after disp, 0 for lea/mov)
    d = (b[:-3].astype(np.int64) | (b[1:-2].astype(np.int64) << 8) | (b[2:-1].astype(np.int64) << 16) | (b[3:].astype(np.int64) << 24))
    d = np.where(d >= 2**31, d - 2**32, d)
    pos = np.arange(len(d), dtype=np.int64)
    va_end = tb + pos + 4
    m = np.nonzero(va_end + d == target_va)[0]
    for p in m:
        out.append(tb + int(p))
    return out
