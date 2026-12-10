#!/bin/sh
# Usage: run.sh orig|patched|APP.bin 24|32 [shots] [iie-snow args, e.g. --type '420:PRINT 6*7\n']
# Boots ../mame/sys753.hd (any System 7.5.x HFS image) in Snow with an Apple IIe
# Card and the given IIe Startup in Startup Items. Build first: cargo build -r
# Environment: MODEL (LCII), ROM (that model's ROM), RAM_MB (10),
# IIE_DISK (a 5.25" image for the card's drive 1), IIE_SNOW (the harness binary).
set -e
cd "$(dirname "$0")"
v=$1 mode=$2 shots=${3:-60,120,180}; shift 2; [ $# -gt 0 ] && shift
case $v in orig) app="../../orig/IIe Startup 2.2.2d1.bin";; patched) app="../../out/IIe Startup 2.2.2d1 32-bit.bin";;
  *) app="$v";; esac
run=runs/${MODEL:-LCII}-$(basename "$v" .bin)-$mode; rm -rf "$run"; mkdir -p "$run"
cp -c ../mame/sys753.hd "$run/disk.hd"
hmount "$run/disk.hd" >/dev/null
hmkdir ":System Folder:Startup Items"
hcopy -m "$app" ":System Folder:Startup Items:IIe Startup"
humount
cp ../mame/egret-${mode}bit.pram "$run/egret.pram"
${IIE_SNOW:-target/release/iie-snow} --rom "${ROM:?set ROM to the Mac ROM}" --model "${MODEL:-LCII}" --ram-mb "${RAM_MB:-10}" \
  --hd "$run/disk.hd" --pram "$run/egret.pram" ${IIE_DISK:+--iie-disk "$IIE_DISK"} --shots "$shots" --out "$run" "$@" 2>&1 | tee "$run/log.txt" | grep -v "^\s*$" | tail -15
