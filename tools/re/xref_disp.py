"""Instructions in .text that write to [reg + DISP]. usage: xref_disp.py 0xDISP"""
import sys, struct
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import natives as N, capstone
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
disp = int(sys.argv[1], 16)
pat = struct.pack('<I', disp)
d = N.data
text_lo, text_hi = None, None
for nm, va_, vs_, ro_, rs_ in N.secs:
    if nm == ".text":
        text_lo, text_hi = ro_, ro_ + rs_
seen = set()
i = d.find(pat, text_lo)
while 0 <= i < text_hi:
    for back in range(2, 9):
        st = i - back
        insns = list(md.disasm(d[st:i + 4 + 4], N.off2va(st), 1))
        if not insns: continue
        ins = insns[0]
        if ins.size in (back + 4, back + 5, back + 8) and f'{disp:#x}]' in ins.op_str:
            if ins.address in seen: break
            seen.add(ins.address)
            ops = ins.op_str
            first = ops.split(',')[0]
            if f'{disp:#x}]' in first and ins.mnemonic not in ('cmp', 'test', 'comiss', 'ucomiss'):
                print(f'{ins.address:x}: {ins.mnemonic} {ops}')
            break
    i = d.find(pat, i + 1)
