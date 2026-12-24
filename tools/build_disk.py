"""Build the patched 1.44 MB disk from the Asimov archive's "Apple IIe Card.zip".

Usage: python3 tools/build_disk.py "Apple IIe Card.zip" [OUT.dsk]

Needs hfsutils (brew install hfsutils). The disk gets one folder per version,
each holding the patched IIe Startup with PRODOS and BASIC.SYSTEM beside it,
plus Apple's ProDOS File System extension and disk/Read Me.txt.
"""
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import patch32

VERSIONS = {
    "2.2.2d1": "Apple IIe Card Disk 2.2.2d1.2mg",
    "2.2.1": "Apple IIe Card 2.2.1.2mg",
}
PRODOS_FROM = "Apple IIe Card 2.2.1.2mg"
PRODOS_FILES = ["PRODOS", "BASIC.SYSTEM"]
EXTENSION = "ProDOS File System"
READ_ME = Path(__file__).parent.parent / "disk" / "Read Me.txt"


def hfs(*cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)


def raw_from_2mg(src, dst):
    data = src.read_bytes()
    if data[:4] != b"2IMG":
        sys.exit(f"{src.name}: not a 2mg image")
    off, length = struct.unpack("<II", data[24:32])
    dst.write_bytes(data[off:off + length])


def main(zip_path, out_path="out/IIe Startup 32-bit.dsk"):
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        with zipfile.ZipFile(zip_path) as z:
            missing = {*VERSIONS.values()} - set(z.namelist())
            if missing:
                sys.exit(f"{zip_path}: missing {', '.join(sorted(missing))}")
            z.extractall(tmp, members=VERSIONS.values())

        apps = {}
        for version, image in VERSIONS.items():
            disk = tmp / f"{version}.hfs"
            raw_from_2mg(tmp / image, disk)
            hfs("hmount", str(disk))
            original = tmp / f"IIe Startup {version}.bin"
            hfs("hcopy", "-m", ":IIe Startup", str(original))
            if image == PRODOS_FROM:
                for name in PRODOS_FILES:
                    hfs("hcopy", "-m", f":{name}", str(tmp / f"{name}.bin"))
                hfs("hcopy", "-m", f":System Folder:{EXTENSION}", str(tmp / f"{EXTENSION}.bin"))
            hfs("humount")
            print(f"== {version}")
            apps[version] = tmp / f"IIe Startup {version} 32-bit.bin"
            patch32.main(str(original), str(apps[version]))

        out.write_bytes(bytes(1440 * 1024))
        hfs("hformat", "-l", "IIe 32-bit", str(out))
        for version, app in apps.items():
            folder = f":{version} 32-bit"
            hfs("hmkdir", folder)
            hfs("hcopy", "-m", str(app), f"{folder}:IIe Startup")
            for name in PRODOS_FILES:
                hfs("hcopy", "-m", str(tmp / f"{name}.bin"), f"{folder}:{name}")
        hfs("hcopy", "-m", str(tmp / f"{EXTENSION}.bin"), f":{EXTENSION}")
        hfs("hcopy", "-t", str(READ_ME), ":Read Me")
        hfs("hattrib", "-t", "ttro", "-c", "ttxt", ":Read Me")
        hfs("humount")
    print(f"wrote {out}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
