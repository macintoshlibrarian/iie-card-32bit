import sys, struct
sys.path.insert(0, 'tools')
from rsrc import resources

def jump_table(path):
    code0 = next(d for t, i, a, n, d in resources(path) if t == b'CODE' and i == 0)
    above, below, jtsize, jtoff = struct.unpack('>LLLL', code0[:16])
    out = {}
    for k in range(jtsize // 8):
        e = code0[16 + 8 * k:24 + 8 * k]
        off, op, seg, trap = struct.unpack('>HHHH', e)
        if op == 0x3F3C and trap == 0xA9F0:
            out[jtoff + 8 * k + 2] = (seg, off + 4)
    return out

if __name__ == '__main__':
    for a5off, (seg, addr) in sorted(jump_table(sys.argv[1]).items()):
        print(f"jsr ${a5off:x}(a5) -> CODE {seg} ${addr:x}")
