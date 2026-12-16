"""Disassembler for Rocket League's UnrealScript bytecode (UE3 v868, licensee 34).
RL shuffles part of the opcode table per build; TOKENS below is the map inferred for
++Prime+Update61-CL-537469 from the bytecode itself (see docs). Natives >= 0x70 are standard."""
import struct, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rlupk

# name -> opcode (this build)
TOK = {
    'LocalVariable': 0x2B, 'InstanceVariable': 0x01, 'DefaultVariable': 0x02, 'StateVariable': 0x03,
    'Return': 0x04, 'Switch': 0x05, 'Jump': 0x06, 'JumpIfNot': 0x07, 'Stop': 0x08, 'Assert': 0x09,
    'Case': 0x0A, 'Nothing': 0x0B, 'LabelTable': 0x0C, 'GotoLabel': 0x0D, 'EatReturnValue': 0x0E,
    'Let': 0x0F, 'DynArrayElement': 0x10, 'New': 0x11, 'ClassContext': 0x12, 'MetaCast': 0x13,
    'LetBool': 0x14, 'EndParmValue': 0x15, 'EndFunctionParms': 0x16, 'Self': 0x17, 'Skip': 0x18,
    'Context': 0x19, 'ArrayElement': 0x1A, 'VirtualFunction': 0x1B, 'FinalFunction': 0x1C,
    'IntConst': 0x1D, 'FloatConst': 0x1E, 'StringConst': 0x1F, 'ObjectConst': 0x20, 'NameConst': 0x21,
    'RotationConst': 0x22, 'VectorConst': 0x23, 'ByteConst': 0x24, 'IntZero': 0x25, 'IntOne': 0x26,
    'True': 0x27, 'False': 0x28, 'NativeParm': 0x29, 'NoObject': 0x2A, 'IntConstByte': 0x2C,
    'BoolVariable': 0x2D, 'DynamicCast': 0x2E, 'Iterator': 0x2F, 'IteratorPop': 0x30, 'IteratorNext': 0x31,
    'StructCmpEq': 0x32, 'StructCmpNe': 0x33, 'UnicodeStringConst': 0x34, 'StructMember': 0x35,
    'DynArrayLength': 0x36, 'GlobalFunction': 0x37, 'PrimitiveCast': 0x38, 'DynArrayInsert': 0x39,
    'ReturnNothing': 0x3A, 'EqualEqual_DelDel': 0x3B, 'NotEqual_DelDel': 0x3C, 'EqualEqual_DelFunc': 0x3D,
    'NotEqual_DelFunc': 0x3E, 'EmptyDelegate': 0x3F, 'DynArrayRemove': 0x40, 'DebugInfo': 0x41,
    'DelegateFunction': 0x42, 'DelegateProperty': 0x43, 'LetDelegate': 0x52, 'Conditional': 0x45,
    'DynArrayFind': 0x46, 'DynArrayFindStruct': 0x47, 'EmptyParmValue': 0x48, 'InstanceDelegate': 0x49,
    'DefaultParmValue': 0x4A, 'LocalOutVariable': 0x4B, 'InterfaceContext': 0x51, 'InterfaceCast': 0x44,
    'EndOfScript': 0x4C, 'DynArrayAdd': 0x54, 'DynArrayAddItem': 0x55, 'DynArrayRemoveItem': 0x56,
    'DynArrayOp': 0x57, 'DynArrayIterator': 0x58, 'DynArraySort': 0x59, 'FilterEditorOnly': 0x5A,
    'Prefix00': 0x00, 'Prefix5E': 0x5E,
}

class Disasm:
    def __init__(self, pkg, natives, tok=None):
        self.p = pkg; self.nat = natives
        self.tok = dict(tok or TOK)
        self.op = {v: k for k, v in self.tok.items()}

    def ref(self, v):
        if v == 0: return 'None'
        try: return self.p.full_name(v)
        except Exception: return f'<ref {v}>'

    def short(self, v):
        n = self.ref(v)
        return n.split('.')[-1]

    def script(self, e):
        d = self.p.export_data(e)
        bss, dss = struct.unpack_from('<ii', d, 40)
        return d[48:48 + dss]

    def run(self, s):
        self.s = s; self.i = 0; out = []
        while self.i < len(s):
            at = self.i
            x = self.expr()
            out.append((at, x))
            if x == 'EndOfScript': break
        return out

    def u8(self): v = self.s[self.i]; self.i += 1; return v
    def u16(self): v = struct.unpack_from('<H', self.s, self.i)[0]; self.i += 2; return v
    def i32(self): v = struct.unpack_from('<i', self.s, self.i)[0]; self.i += 4; return v
    def f32(self): v = struct.unpack_from('<f', self.s, self.i)[0]; self.i += 4; return v
    def name(self): i = self.i32(); n = self.i32(); nm = self.p.names[i] if 0 <= i < len(self.p.names) else f'<name {i}>'; return nm if n == 0 else f'{nm}_{n-1}'
    def obj(self): return self.ref(self.i32())

    def params(self):
        a = []
        while True:
            if self.s[self.i] == self.tok['EndFunctionParms']: self.i += 1; break
            a.append(self.expr())
        return a

    def expr(self):
        t = self.u8()
        if t >= 0x70 or 0x60 <= t <= 0x6F:
            if t < 0x70: idx = ((t - 0x60) << 8) + self.u8()
            else: idx = t
            nm = self.nat.get(idx, f'native{idx}')
            args = self.params()
            return f'{nm}(' + ', '.join(args) + ')'
        k = self.op.get(t)
        if k is None: raise ValueError(f'unknown token {t:#x} at {self.i-1}')
        m = getattr(self, 'x_' + k, None)
        if m is None: raise ValueError(f'unhandled {k} at {self.i-1}')
        return m()

    # variables
    def x_LocalVariable(self): return self.short(self.i32())
    def x_InstanceVariable(self): return self.short(self.i32())
    def x_DefaultVariable(self): return 'default.' + self.short(self.i32())
    def x_StateVariable(self): return self.short(self.i32())
    def x_LocalOutVariable(self): return self.short(self.i32())
    def x_NativeParm(self): return 'nativeparm ' + self.short(self.i32())
    def x_BoolVariable(self): return self.expr()
    def x_Prefix00(self): return self.expr()
    def x_Prefix5E(self): return self.expr()
    def x_Return(self): return 'return ' + self.expr()
    def x_ReturnNothing(self): return 'ReturnValue(' + self.short(self.i32()) + ')'
    def x_Nothing(self): return '-'
    def x_EndOfScript(self): return 'EndOfScript'
    def x_Stop(self): return 'stop'
    def x_Let(self): a = self.expr(); b = self.expr(); return f'{a} = {b}'
    def x_LetBool(self): a = self.expr(); b = self.expr(); return f'{a} = {b}'
    def x_LetDelegate(self): a = self.expr(); b = self.expr(); return f'{a} = {b}'
    def x_Jump(self): return f'goto {self.u16():#x}'
    def x_JumpIfNot(self): o = self.u16(); c = self.expr(); return f'if !({c}) goto {o:#x}'
    def x_Switch(self): p = self.short(self.i32()); sz = self.u8(); return f'switch ({self.expr()})'
    def x_Case(self):
        o = self.u16()
        if o == 0xFFFF: return 'default:'
        return f'case {self.expr()}: (next {o:#x})'
    def x_Assert(self): ln = self.u16(); b = self.u8(); return f'assert({self.expr()})'
    def x_Skip(self): self.u16(); return self.expr()
    def x_EatReturnValue(self): self.i32(); return self.expr()
    def x_Self(self): return 'self'
    def x_NoObject(self): return 'None'
    def x_IntZero(self): return '0'
    def x_IntOne(self): return '1'
    def x_True(self): return 'true'
    def x_False(self): return 'false'
    def x_EmptyDelegate(self): return 'EmptyDelegate'
    def x_EmptyParmValue(self): return '<empty>'
    def x_IteratorPop(self): return 'IteratorPop'
    def x_IteratorNext(self): return 'IteratorNext'
    def x_IntConst(self): return str(self.i32())
    def x_IntConstByte(self): return str(self.u8())
    def x_ByteConst(self): return str(self.u8())
    def x_FloatConst(self): return repr(round(self.f32(), 7))
    def x_StringConst(self):
        j = self.s.index(0, self.i); v = self.s[self.i:j].decode('latin1'); self.i = j + 1; return repr(v)
    def x_UnicodeStringConst(self):
        j = self.i
        while self.s[j:j + 2] != b'\0\0': j += 2
        v = self.s[self.i:j].decode('utf-16le'); self.i = j + 2; return repr(v)
    def x_ObjectConst(self): return self.ref(self.i32())
    def x_NameConst(self): return "'" + self.name() + "'"
    def x_RotationConst(self): return 'rot(%d,%d,%d)' % (self.i32(), self.i32(), self.i32())
    def x_VectorConst(self): return 'vect(%g,%g,%g)' % (self.f32(), self.f32(), self.f32())
    def x_Context(self):
        flag = self.u8(); o = self.expr(); self.u16(); self.i32(); self.u8(); c = self.expr(); return f'{o}.{c}'
    def x_ClassContext(self):
        flag = self.u8(); o = self.expr(); self.u16(); self.i32(); self.u8(); c = self.expr(); return f'{o}.static.{c}'
    def x_InterfaceContext(self): return self.expr()
    def x_StructMember(self):
        m = self.short(self.i32()); self.i32(); self.u8(); self.u8(); o = self.expr(); return f'{o}.{m}'
    def x_ArrayElement(self): i = self.expr(); a = self.expr(); return f'{a}[{i}]'
    def x_DynArrayElement(self): i = self.expr(); a = self.expr(); return f'{a}[{i}]'
    def x_DynArrayLength(self): return self.expr() + '.Length'
    def x_VirtualFunction(self): n = self.name(); return f'{n}(' + ', '.join(self.params()) + ')'
    def x_GlobalFunction(self): n = self.name(); return f'global.{n}(' + ', '.join(self.params()) + ')'
    def x_FinalFunction(self): n = self.short(self.i32()); return f'{n}(' + ', '.join(self.params()) + ')'
    def x_DelegateFunction(self): self.u8(); self.i32(); n = self.name(); return f'{n}(' + ', '.join(self.params()) + ')'
    def x_DelegateProperty(self): n = self.name(); self.i32(); return n
    def x_InstanceDelegate(self): return self.name()
    def x_PrimitiveCast(self): c = self.u8(); return f'cast{c:#x}({self.expr()})'
    def x_DynamicCast(self): c = self.short(self.i32()); return f'{c}({self.expr()})'
    def x_MetaCast(self): c = self.short(self.i32()); return f'class<{c}>({self.expr()})'
    def x_InterfaceCast(self): c = self.short(self.i32()); return f'{c}({self.expr()})'
    def x_StructCmpEq(self): self.i32(); a = self.expr(); b = self.expr(); return f'({a} == {b})'
    def x_StructCmpNe(self): self.i32(); a = self.expr(); b = self.expr(); return f'({a} != {b})'
    def x_EqualEqual_DelDel(self): a = self.expr(); b = self.expr(); self.params(); return f'({a} == {b})'
    def x_NotEqual_DelDel(self): a = self.expr(); b = self.expr(); self.params(); return f'({a} != {b})'
    def x_EqualEqual_DelFunc(self): a = self.expr(); b = self.expr(); self.params(); return f'({a} == {b})'
    def x_NotEqual_DelFunc(self): a = self.expr(); b = self.expr(); self.params(); return f'({a} != {b})'
    def x_Conditional(self):
        c = self.expr(); self.u16(); a = self.expr(); self.u16(); b = self.expr(); return f'({c} ? {a} : {b})'
    def x_New(self):
        a = [self.expr() for _ in range(5)]; return 'new(' + ', '.join(a) + ')'
    def x_Iterator(self): e = self.expr(); self.u16(); return f'foreach {e}'
    def x_DynArrayIterator(self):
        a = self.expr(); it = self.expr(); hi = self.u8(); ix = self.expr(); self.u16(); return f'foreach {a}({it}, {ix})'
    def x_DynArrayFind(self): a = self.expr(); self.u16(); v = self.expr(); self.params(); return f'{a}.Find({v})'
    def x_DynArrayFindStruct(self): a = self.expr(); self.u16(); n = self.expr(); v = self.expr(); self.params(); return f'{a}.Find({n}, {v})'
    def x_DynArrayAdd(self): a = self.expr(); self.u16(); n = self.expr(); self.params(); return f'{a}.Add({n})'
    def x_DynArrayAddItem(self): a = self.expr(); self.u16(); n = self.expr(); self.params(); return f'{a}.AddItem({n})'
    def x_DynArrayRemoveItem(self): a = self.expr(); self.u16(); n = self.expr(); self.params(); return f'{a}.RemoveItem({n})'
    def x_DynArrayInsertItem(self): a = self.expr(); self.u16(); i = self.expr(); n = self.expr(); self.params(); return f'{a}.InsertItem({i}, {n})'
    def x_DynArrayInsert(self): a = self.expr(); i = self.expr(); n = self.expr(); self.params(); return f'{a}.Insert({i}, {n})'
    def x_DynArrayRemove(self): a = self.expr(); i = self.expr(); n = self.expr(); self.params(); return f'{a}.Remove({i}, {n})'
    def x_DynArraySort(self): a = self.expr(); self.u16(); d = self.expr(); self.params(); return f'{a}.Sort({d})'
    def x_DefaultParmValue(self):
        self.u16(); v = []
        while self.s[self.i] != self.tok['EndParmValue']: v.append(self.expr())
        self.i += 1; return 'default ' + '; '.join(v)
    def x_EndParmValue(self): return '<endparm>'
    def x_GotoLabel(self): return 'goto ' + self.expr()
    def x_LabelTable(self):
        labs = []
        while True:
            n = self.name(); o = struct.unpack_from('<I', self.s, self.i)[0]; self.i += 4
            if n == 'None': break
            labs.append((n, o))
        return f'labels {labs}'
    def x_DynArrayOp(self):
        sub = self.u8()
        if sub == 0x00:  # element
            self.u8(); i = self.expr(); a = self.expr(); return f'{a}[{i}]'
        if sub == 0x01: return self.expr() + '.Length'
        if sub == 0x03:  # remove(index, count)
            a = self.expr(); i = self.expr(); n = self.expr(); rest = self.params(); return f'{a}.Remove({i}, {n})'
        if sub == 0x05:  # find struct
            a = self.expr(); self.u8(); self.u16(); n = self.expr(); v = self.expr(); self.params(); return f'{a}.Find({n}, {v})'
        if sub == 0x04:  # find
            a = self.expr(); self.u8(); self.u16(); v = self.expr(); self.params(); return f'{a}.Find({v})'
        if sub == 0x02:  # add item / add
            a = self.expr(); self.u8(); self.u16(); v = self.expr(); self.params(); return f'{a}.AddItem({v})'
        raise ValueError(f'dynarray sub {sub:#x} at {self.i-2}')
    def x_FilterEditorOnly(self): self.u16(); return self.expr()
    def x_DebugInfo(self): self.i32(); self.i32(); self.i32(); self.u8(); return '<debug>'


def load_natives(paths, keys):
    nat = {}
    for path in paths:
        p = rlupk.Package(path, keys)
        for i, e in enumerate(p.exports):
            if p.class_name(e) != 'Function': continue
            d = p.export_data(e)
            bss, dss = struct.unpack_from('<ii', d, 40)
            t = d[48 + dss:]
            inat = struct.unpack_from('<H', t, 0)[0]
            if inat: nat.setdefault(inat, e['name'])
    return nat


if __name__ == '__main__':
    import re
    cooked = os.path.join(os.environ['RL_GAME_DIR'], 'TAGame', 'CookedPCConsole')
    keys = rlupk.load_keys()
    nat = load_natives([f'{cooked}/Core.upk', f'{cooked}/Engine.upk'], keys)
    p = rlupk.Package(sys.argv[1], keys)
    D = Disasm(p, nat)
    pat = re.compile(sys.argv[2])
    if sys.argv[2] == '--stats':
        ok = bad = 0; errs = {}
        for i, e in enumerate(p.exports):
            if p.class_name(e) != 'Function': continue
            s = D.script(e)
            if not s: continue
            try:
                r = D.run(s)
                if r[-1][1] == 'EndOfScript' and D.i == len(s): ok += 1
                else: bad += 1; errs.setdefault('noend', []).append(p.full_name(i + 1))
            except Exception as ex:
                bad += 1; k = str(ex).split(' at ')[0]; errs.setdefault(k, []).append(p.full_name(i + 1))
        print('ok', ok, 'bad', bad)
        for k, v in sorted(errs.items(), key=lambda kv: -len(kv[1]))[:25]: print(len(v), k, v[:3])
        sys.exit()
    for i, e in enumerate(p.exports):
        fn = p.full_name(i + 1)
        if p.class_name(e) != 'Function' or not pat.search(fn): continue
        s = D.script(e)
        print(f'== {fn} ({len(s)} bytes)')
        try:
            for at, x in D.run(s): print(f'  {at:4d}: {x}')
        except Exception as ex:
            print('  !!', ex, s[D.i - 1:D.i + 24].hex())
