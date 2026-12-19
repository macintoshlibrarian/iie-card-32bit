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


def asm(*lines):
    """Machine code from (hex, comment) pairs."""
    return b"".join(h_bytes(code) for code, _ in lines)


ANY16 = b"(?:..)"
WORD = b"(..)"


def patch_init(raw, res):
    # Init: Gestalt('addr', &resp); if (!err && (resp & 1)) Fatal(46)
    # "To use the Apple IIe Card, you must turn 32-bit addressing off".
    gate = find_one(raw, res, h("2f3c61646472486e") + ANY16 + h("4ead") + ANY16 + h("4a5f66167001c0ae") +
                    ANY16 + b"(" + h("670e") + b")", "addressing gate")
    bra = res.start + gate.start(1)
    raw[bra] = 0x60  # beq.b -> bra.b: never raise fatal error 46

    # Init then picks the card base. On an LC with a 68020 it keeps the Slot
    # Manager's $FEE00000 and installs no hook. On the other machines without
    # NuBus it takes $50FC0000 and installs the SwapMMUMode hook.
    # $50FC0000 reaches the card only in the 24-bit map, so in 32-bit mode keep
    # $FEE00000, and install the hook on every machine.
    base = find_one(raw, res,
                    b"(" + h("7000302d") + WORD + h("7213b28066087003b06d") + WORD + h("66267000302d") + ANY16 +
                    h("7213b2806726") + b")" + b".{26}" + h("2b7c50fc0000") + ANY16 + h("4ead") + ANY16,
                    "base selection")
    machine, processor = base.group(2).hex(), base.group(3).hex()
    code = asm(
        ("4a380cb2", "tst.b  MMU32Bit"),
        ("663c", "bne.b  install the hook, keep $FEE00000"),
        ("0c6d0013" + machine, "cmpi.w #19,machine(a5)     ; from here, as before"),
        ("6612", "bne.b  check 'sltc'"),
        ("7003", "moveq  #3,d0"),
        ("b06d" + processor, "cmp.w  processor(a5),d0"),
        ("6624", "bne.b  take $50FC0000 and install the hook"),
        ("602e", "bra.b  done"),
        ("4e71" * 4, "nop"))
    assert len(code) == len(base.group(1))
    at = res.start + base.start()
    raw[at:at + len(code)] = code
    return [(bra, "beq.b -> bra.b skips fatal error 46 (32-bit addressing on)"),
            (at, "32-bit mode keeps $FEE00000 and installs the SwapMMUMode hook")]


def patch_hook(raw, res):
    # The card shows its registers only while /FC3 (slot pin C31) is low, and
    # its declaration ROM while it is high. VIA2 port B bit 3 drives /FC3.
    # Apple's hook makes the bit follow MMU32Bit. Keep that when the app starts
    # in 24-bit mode; when it starts in 32-bit mode, hold the bit clear.
    # The routine that removes the hook follows this code and is not changed:
    # it restores the vectors from "saved" and sets the bit.
    old = asm(
        ("00000000", "saved: dc.l 0"),
        ("40e7 007c0700", "hook: move.w sr,-(sp); ori.w #$700,sr"),
        ("207afff4 4e90", "movea.l saved(pc),a0; jsr (a0)"),
        ("20780cec", "movea.l VIA2,a0"),
        ("0c3800000cb2 6706", "cmpi.b #0,MMU32Bit; beq.b"),
        ("08d00003 6004", "bset   #3,(a0); bra.b"),
        ("08900003", "bclr   #3,(a0)"),
        ("46df 4e75", "move.w (sp)+,sr; rts"),
        ("4e560000", "install: link a6,#0"),
        ("20780574 43faffcc 2288", "saved = SwapMMUMode trap address"),
        ("40e7 007c0700", "move.w sr,-(sp); ori.w #$700,sr"),
        ("41faffc4 21c80574 21c80dbc", "set the trap address and the $DBC vector"),
        ("20780cec 08900003", "movea.l VIA2,a0; bclr #3,(a0)"),
        ("46df 4e5e 4e75", "move.w (sp)+,sr; unlk a6; rts"))
    new = asm(
        ("00000000", "00 saved:   dc.l   0"),
        ("40e7", "04 hook:    move.w sr,-(sp)"),
        ("007c0700", "06          ori.w  #$700,sr"),
        ("207afff4", "0a          movea.l saved(pc),a0"),
        ("4e90", "0e          jsr    (a0)"),
        ("20780cec", "10 set_fc3: movea.l VIA2,a0"),
        ("08900003", "14          bclr   #3,(a0)"),
        ("12380cb2", "18          move.b MMU32Bit,d1"),
        ("c23a0034", "1c          and.b  follow(pc),d1"),
        ("6704", "20          beq.b  1f"),
        ("08d00003", "22          bset   #3,(a0)"),
        ("46df", "26 1:       move.w (sp)+,sr"),
        ("4e75", "28          rts"),
        ("20780574", "2a install: movea.l $574,a0             ; SwapMMUMode trap address"),
        ("43faffd0", "2e          lea    saved(pc),a1"),
        ("2288", "32          move.l a0,(a1)"),
        ("4a380cb2", "34          tst.b  MMU32Bit"),
        ("57e90052", "38          seq    follow-saved(a1)    ; $FF: started in 24-bit mode"),
        ("40e7", "3c          move.w sr,-(sp)"),
        ("007c0700", "3e          ori.w  #$700,sr"),
        ("41faffc0", "42          lea    hook(pc),a0"),
        ("21c80574", "46          move.l a0,$574"),
        ("21c80dbc", "4a          move.l a0,$DBC"),
        ("60c0", "4e          bra.b  set_fc3"),
        ("0000", "50"),
        ("00", "52 follow:  dc.b   0"))
    install = h_bytes("4e56000020780574")
    assert len(new) <= len(old) and old.index(install) == 0x2A  # the jump table points at install
    at = res.start + find_one(raw, res, re.escape(old), "SwapMMUMode hook").start()
    raw[at:at + len(old)] = new.ljust(len(old), b"\0")
    return [(at, "SwapMMUMode hook holds VIA2 PB3 (/FC3) clear when started in 32-bit mode")]


def patch_size_flags(raw, res):
    if res.length != 10:
        sys.exit(f"SIZE -1 has unexpected length {res.length}")
    flags = struct.unpack(">H", raw[res.start:res.start + 2])[0]
    raw[res.start:res.start + 2] = struct.pack(">H", flags | 0x0080)
    return [(res.start, f"SIZE flags {flags:#06x} -> {flags | 0x0080:#06x} (is32BitCompatible)")]


PATCHES = [
    (b"CODE", 1, patch_hook),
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
