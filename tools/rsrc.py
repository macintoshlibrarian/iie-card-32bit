import struct
import sys


def load(path):
    """-> the resource fork of a MacBinary file, or the whole file as a bare fork."""
    raw = open(path, "rb").read()
    if raw[:1] == b"\0" and 1 <= raw[1] <= 63 and len(raw) > 128:
        dlen, rlen = struct.unpack(">LL", raw[83:91])
        roff = 128 + (dlen + 127) // 128 * 128
        if rlen and roff + rlen <= len(raw):
            return raw[roff:roff + rlen]
    return raw


def resources(path):
    """-> [(type, id, attrs, name|None, data)] in map order."""
    fork = load(path)
    data_off, map_off, _, map_len = struct.unpack(">LLLL", fork[:16])
    m = fork[map_off:map_off + map_len]
    tlo, nlo = struct.unpack(">HH", m[24:28])
    tl = m[tlo:]
    out = []
    for i in range(struct.unpack(">H", tl[:2])[0] + 1):
        rtype, count, ref = struct.unpack(">4sHH", tl[2 + 8 * i:10 + 8 * i])
        for j in range(count + 1):
            r = tl[ref + 12 * j:ref + 12 * j + 12]
            rid, noff = struct.unpack(">hh", r[:4])
            at = data_off + int.from_bytes(r[5:8], "big")
            data = fork[at + 4:at + 4 + struct.unpack(">L", fork[at:at + 4])[0]]
            name = None
            if noff != -1:
                np = map_off + nlo + noff
                name = fork[np + 1:np + 1 + fork[np]]
            out.append((rtype, rid, r[4], name, data))
    return out


if __name__ == '__main__':
    for p in sys.argv[1:]:
        print('==', p)
        for t, rid, a, name, d in resources(p):
            print(f"  {t.decode('mac_roman')!r:8} {rid:6d} attr={a:02x} len={len(d):7d} {name.decode('mac_roman') if name else ''}")
