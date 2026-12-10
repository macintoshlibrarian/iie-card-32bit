#!/bin/sh
set -e
cd "$(dirname "$0")"
# Needs sys753.hd here: any bootable System 7.5.x HFS disk image.
for v in orig patched; do
  case $v in orig) src="../../orig/IIe Startup 2.2.2d1.bin";; patched) src="../../out/IIe Startup 2.2.2d1 32-bit.bin";; esac
  rm -f $v.hd; cp -c sys753.hd $v.hd
  hmount $v.hd >/dev/null
  hmkdir ":System Folder:Startup Items"
  hcopy -m "$src" ":System Folder:Startup Items:IIe Startup"
  humount
done
