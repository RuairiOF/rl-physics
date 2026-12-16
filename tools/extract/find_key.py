"""Scan RocketLeague.exe for a 32-byte AES-256 key that decrypts a package's encrypted header.
Test: the first decrypted block of the name table must start with a small int32 length + ASCII."""
import sys, struct
from Crypto.Cipher import AES
exe = open(sys.argv[1], 'rb').read()
pkg = open(sys.argv[2], 'rb').read()
noff = struct.unpack_from('<i', pkg, 29)[0]  # NameOffset (after Tag,FV,LV,HdrSize,FString 'None'(4+5),Flags,NameCount)
blk = pkg[noff:noff + 16]
print('name offset', noff, 'block', blk.hex(), flush=True)
def plausible(p):
    L = struct.unpack_from('<i', p, 0)[0]
    if not (2 <= L <= 64): return False
    n = min(L - 1, 12)
    s = p[4:4 + n]
    if not all(32 <= c < 127 for c in s): return False
    if L - 1 < 12 and p[4 + L - 1] != 0: return False
    return True
step = int(sys.argv[3]) if len(sys.argv) > 3 else 1
hits = 0
for i in range(0, len(exe) - 32, step):
    k = exe[i:i + 32]
    if k.count(0) > 8: continue
    p = AES.new(k, AES.MODE_ECB).decrypt(blk)
    if plausible(p):
        print('HIT offset', i, 'key', k.hex(), 'plain', p, flush=True)
        hits += 1
        if hits > 5: break
    if i % 4000000 == 0: print('..', i, flush=True)
print('done', hits)
