import sys, struct
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import natives as N, capstone
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
def annotate(start, n, stop_ret=True):
    o = N.va2off(start)
    out = []
    for ins in md.disasm(N.data[o:o + n * 15], start):
        s = f'{ins.address:x}: {ins.mnemonic} {ins.op_str}'
        if 'rip +' in ins.op_str or 'rip -' in ins.op_str:
            try:
                part = ins.op_str.split('rip ')[1].split(']')[0]
                disp = int(part.replace(' ', ''), 16)
                tgt = ins.address + ins.size + disp
                v = struct.unpack_from('<f', N.data, N.va2off(tgt))[0]
                s += f'    ; [{tgt:x}] = {v:g}'
            except Exception: pass
        out.append(s)
        if len(out) >= n or ins.mnemonic == 'int3' or (stop_ret and ins.mnemonic == 'ret' and len(out) > 30): break
    return out
if __name__ == '__main__':
    for l in annotate(int(sys.argv[1], 16), int(sys.argv[2]), '--noret' not in sys.argv): print(l)
