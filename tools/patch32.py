"""Make IIe Startup (Apple IIe Card for the Mac LC) run with 32-bit addressing on.

Usage: python3 tools/patch32.py IN.bin OUT.bin     (MacBinary in, MacBinary out)

Every patch is located by a byte signature inside a named resource and must
match exactly once, so the tool works on 2.2.1 and 2.2.2d1 and refuses
anything else instead of guessing.
"""
import re
import struct
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Resource:
    type: bytes
    id: int
    start: int  # file offset of the resource data (after its length word)
    length: int


def macbinary_resources(raw):
    dlen, rlen = struct.unpack(">LL", raw[83:91])
    fork = 128 + (dlen + 127) // 128 * 128
    data_off, map_off = struct.unpack(">LL", raw[fork:fork + 8])
    m = fork + map_off
    tl = m + struct.unpack(">H", raw[m + 24:m + 26])[0]
    for i in range(struct.unpack(">H", raw[tl:tl + 2])[0] + 1):
        rtype, count, ref = struct.unpack(">4sHH", raw[tl + 2 + 8 * i:tl + 10 + 8 * i])
        for j in range(count + 1):
            r = tl + ref + 12 * j
            rid = struct.unpack(">h", raw[r:r + 2])[0]
            at = fork + data_off + int.from_bytes(raw[r + 5:r + 8], "big")
            yield Resource(rtype, rid, at + 4, struct.unpack(">L", raw[at:at + 4])[0])


def find_one(raw, res, pattern, what):
    hits = [m for m in re.finditer(pattern, raw[res.start:res.start + res.length], re.S)]
    if len(hits) != 1:
        sys.exit(f"{what}: expected 1 match in {res.type.decode()} {res.id}, found {len(hits)}")
    return hits[0]


def h_bytes(s):
    return bytes.fromhex(s)


def h(s):
    return re.escape(h_bytes(s))


ANY16 = b"(?:..)"


def patch_init(raw, res):
    # Init: Gestalt('addr', &resp); if (!err && (resp & 1)) Fatal(46)
    # "To use the Apple IIe Card, you must turn 32-bit addressing off".
    gate = find_one(raw, res, h("2f3c61646472486e") + ANY16 + h("4ead") + ANY16 + h("4a5f66167001c0ae") +
                    ANY16 + b"(" + h("670e") + b")(" + h("70012f00722e2f014ead") + ANY16 + h("504f") + b")",
                    "addressing gate")
    # On 68030-class LCs, Init replaces the Slot Manager's card base with
    # $50FC0000 and installs the SwapMMUMode hook that drives VIA2 PB3 (/FC3).
    # The card answers at $FC0000 only in the 24-bit map; in the 32-bit map it
    # answers at $FEE00000, which is what the Slot Manager search already gave.
    over = find_one(raw, res, h("2b7c50fc0000") + b"(..)" + h("4ead") + b"(..)", "base override")

    bra = res.start + gate.start(1)
    raw[bra] = 0x60  # beq.b -> bra.b: never raise fatal error 46

    helper = res.start + gate.start(2)  # the Fatal(46) call, now unreachable
    code = (h_bytes("2b7c50fc0000") + over.group(1) +   # move.l #$50FC0000,base(a5)
            h_bytes("4eed") + over.group(2) +            # jmp    InstallHook(a5)
            h_bytes("4e71"))
    assert len(code) == len(gate.group(2))
    raw[helper:helper + len(code)] = code

    at = res.start + over.start()
    jsr_at = at + 6
    block = (h_bytes("4a380cb2"            # tst.b  MMU32Bit
                     "6606")               # bne.b  past the block: 32-bit keeps $FEE00000, no hook
             + h_bytes("4eba") + struct.pack(">h", helper - (jsr_at + 2))  # jsr helper
             + h_bytes("4e71"))
    assert len(block) == over.end() - over.start()
    raw[at:at + len(block)] = block
    return [(bra, "beq.b -> bra.b skips fatal error 46 (32-bit addressing on)"),
            (at, f"$50FC0000 base and PB3 hook only in 24-bit mode (helper at +{helper - res.start:#x})")]


def patch_size_flags(raw, res):
    if res.length != 10:
        sys.exit(f"SIZE -1 has unexpected length {res.length}")
    flags = struct.unpack(">H", raw[res.start:res.start + 2])[0]
    raw[res.start:res.start + 2] = struct.pack(">H", flags | 0x0080)
    return [(res.start, f"SIZE flags {flags:#06x} -> {flags | 0x0080:#06x} (is32BitCompatible)")]


PATCHES = [
    (b"CODE", 2, patch_init),
    (b"SIZE", -1, patch_size_flags),
]


def main(src, dst):
    raw = bytearray(open(src, "rb").read())
    if raw[65:73] != b"APPLpdos":
        sys.exit(f"{src}: not IIe Startup (type/creator {bytes(raw[65:73])!r})")
    by_key = {(r.type, r.id): r for r in macbinary_resources(raw)}
    for rtype, rid, fn in PATCHES:
        res = by_key[(rtype, rid)]
        for at, note in fn(raw, res):
            print(f"{rtype.decode()} {rid:>2} +{at - res.start:#07x}  {note}")
    open(dst, "wb").write(raw)


if __name__ == "__main__":
    main(*sys.argv[1:3])
