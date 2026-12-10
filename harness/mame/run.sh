#!/bin/sh
cd "$(dirname "$0")"
M=/Applications/Ample.app/Contents/MacOS/mame64; R="$HOME/Library/Application Support/Ample/roms"
# $1: a 256-byte Egret PRAM file; set byte $8A |= $05 for 32-bit addressing.
pram=$1
for v in orig patched; do
  rm -rf snap_$v nv_$v; mkdir -p snap_$v nv_$v/maclc3; cp $pram nv_$v/maclc3/egret
  ( timeout 600 $M maclc3 -rompath "$R" -ramsize 8M -hard $v.hd -video none -sound none -nothrottle -skip_gameinfo \
      -nvram_directory nv_$v -cfg_directory cfg_$v -snapshot_directory snap_$v -autoboot_script snap.lua > log_$v.txt 2>&1 ) &
done
wait
