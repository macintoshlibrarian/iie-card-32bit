import sys, capstone
sys.path.insert(0, 'tools')
from rsrc import resources

def disasm(data, base=0):
    md = capstone.Cs(capstone.CS_ARCH_M68K, capstone.CS_MODE_M68K_020)
    md.skipdata = True
    for ins in md.disasm(data, base):
        yield ins

if __name__ == '__main__':
    path, types, outdir = sys.argv[1], sys.argv[2].encode().split(b','), sys.argv[3]
    import os; os.makedirs(outdir, exist_ok=True)
    for t, rid, a, name, d in resources(path):
        if t not in types: continue
        skip = 4 if (t == b'CODE' and rid != 0) else 0
        fn = f"{outdir}/{t.decode().strip()}_{rid}.s"
        with open(fn, 'w') as f:
            f.write(f"; {t.decode()} {rid} {name.decode('mac_roman') if name else ''} len={len(d)}\n")
            if skip: f.write(f"; header {d[:4].hex()}\n")
            for ins in disasm(d[skip:], skip):
                f.write(f"{ins.address:06x}  {ins.bytes.hex():20s} {ins.mnemonic} {ins.op_str}\n")
        print(fn)
