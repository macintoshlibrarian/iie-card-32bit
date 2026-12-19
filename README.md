# IIe Startup, 32-bit addressing

Patches Apple's IIe Startup (the Mac side of the Apple IIe Card for LC-family
Macs) so it runs with 32-bit addressing on. Versions 2.2.1 and 2.2.2d1 are
supported. Tested on an LC III and an LC475 with the patched 2.2.2d1, and
with other models in Snow.

![One boot of an emulated LC III: the Memory control panel shows 32-bit addressing on, then the Apple IIe Card runs typed Applesoft](out/proof-32bit-lc3.png)

## Why it needed 24-bit mode

It is an addressing-mode problem, but not the usual memory problem. Most
classic Mac software that broke in 32-bit mode kept flags in the top byte of
memory pointers. The hardware ignored that byte in 24-bit mode, and in 32-bit
mode it became part of the address. IIe Startup doesn't do that. It manages
memory the way Apple recommended, and the card runs on its own 256 KB of RAM,
not the Mac's.

Two things stopped it:

1. **A deliberate refusal.** At launch the app asks the system whether 32-bit
   addressing is on and quits if it is. This check guards nothing by itself.
2. **A signal that hides the card's registers.** This is the real problem, and
   it concerns the hardware, not memory. The slot's `/FC3` line tells the card
   which memory map is in use. Measured on a real LC III, the card shows its
   registers only while `/FC3` is low (24-bit). While it is high (32-bit), every
   slot address tried reads the card's 128-byte declaration ROM, and writes do
   nothing. So the app can't find its card at any address; 2.2.2d1 then stops
   with error #10019, and 2.2.1 says the card is defective.

`/FC3` is under software control, through bit 3 of VIA2 port B via the chipset.

The VIA bit tells the chipset whether the mac is in 24 or 32-bit mode which in
turn toggles the `/FC3` line on the PDS slot. So far the only effect we know
of this bit on the chipset itself is that V8 will ignore address bit 31 in
24-bit mode. It doesn't seem to even do that on Sonora and later. It can also
change what addresses the card answers to on the slot, but we have no clear
evidence here of whether this is something the chipset or the card does.

This bit is normally driven by the ROM SwapMMUMode on the LC since it has no MMU.
On 68030 and 68040 machines however, the ROM leaves it set always.

The Apple IIe Startup application hacks around this by installing a patch to
SwapMMUMode, to force it to set the VIA bit based on the MMU mode on all
machines other than the LC. This makes the card work in 24-bit mode on LC II
and later.

This patch forces it low at all times while the app runs with 32-bit addressing on
instead. On the LC III and LC 475, we observed that nothing changes in the RAM,
ROM and video addresses tested, including RAM above 14 MB. Started in 24-bit mode,
the app behaves as before.

## Use it

The repo holds no Apple software. Download `Apple IIe Card.zip` from the
Asimov archive
(https://mirrors.apple2.org.za/ftp.apple.asimov.net/images/hardware/processor/Apple%20IIe%20Card.zip),
install hfsutils (`brew install hfsutils`), and run:

```
python3 tools/build_disk.py "Apple IIe Card.zip"
```

That writes `out/IIe Startup 32-bit.dsk`, a 1.44 MB HFS disk with one folder per
version (2.2.2d1 and 2.2.1). Each folder holds the patched `IIe Startup` with
PRODOS and BASIC.SYSTEM beside it, as the app expects. Copy a folder to your
hard disk.

To patch a copy of IIe Startup you already have, as a MacBinary file:

```
python3 tools/patch32.py "IIe Startup.bin" "IIe Startup 32-bit.bin"
```

## What the patch changes

Every patch site is found by byte signature and must match exactly once, so an
unknown build is refused instead of patched blindly. Each resource keeps its
size, and the output differs from the input in 88 bytes.

1. **The addressing gate.** `CODE 2` (Init) calls `Gestalt('addr')`. When bit 0
   (32-bit addressing) is set, it raises fatal string 46, "To use the Apple IIe
   Card, you must turn 32-bit addressing off". One `beq.b` becomes `bra.b`.
2. **The card base.** On LC-family Macs without a 68020 (LC II, LC III, Color
   Classic and similar; the check is `SysEnvirons` processor and
   `Gestalt('sltc')`), Init replaces the card base the Slot Manager found
   (`$FEE00000`) with `$50FC0000`, which reaches the card only in the 24-bit
   map, and hooks `SwapMMUMode`. When `MMU32Bit` is set, the patched Init keeps
   `$FEE00000` and installs the hook on every machine, the 68020 LC included.
3. **The `SwapMMUMode` hook.** In `CODE 1`, Apple's hook calls the original
   routine, then makes VIA2 PB3 (`/FC3`) follow `MMU32Bit`. The patched hook does
   the same if the app started in 24-bit mode. If it started in 32-bit mode, it
   always leaves the bit clear. Quitting still removes the hook and sets the bit.
4. **SIZE -1.** Sets `is32BitCompatible` (flags `$5840` to `$58C0`).

## What the audit found clean

- **Card base addresses.** Both are 32-bit physical addresses that also work in
  24-bit mode. `$FEE00000` comes from a Slot Manager `sNextTypesRsrc` search,
  with a fallback for machine type 19. `$50FC0000` is used on the non-68020
  path. The VIA2 address `$50F26000` is likewise a 32-bit physical address.
- **Memory Manager.** There are no master-pointer flag pokes, no `$00FFFFFF`
  masks, no `StripAddress` and no `Translate24To32`. Handles are locked with
  `HLock`/`HUnlock`, plus one `HGetState`/`HSetState` pair.
- **Mac RAM.** The card runs on its own 256 KB of RAM. It halts the 65C02 on I/O
  and display writes, and IIe Startup services the trap (Apple II TN
  AIIE.010). The Memory Expansion Card emulation uses an ordinary or temporary
  handle. Nothing suggests the card masters the bus into Mac memory.

Not audited: the ProDOS File System INIT and the `.PAP` DRVR.

## How it was verified

- **Real LC III** (36 MB, System 7.1, Virtual Memory off). The patched 2.2.2d1
  reaches the Applesoft prompt with 32-bit addressing on, and the beep works.
- **Snow with the card obeying `/FC3`.** Stock Snow ignores `/FC3`, so it also ran
  the earlier version of this patch, which failed on real Macs. With `/FC3`
  modelled, that version gives the same two errors as real hardware, and this one
  reaches the prompt in 32-bit mode on the LC, LC II and LC III, for both app
  versions. The results and screenshots below are from stock Snow and the earlier
  version.
- **Snow** (`harness/snow/`). A small `snow_core` program boots System 7.5.3
  from SCSI with IIe Startup in Startup Items and a IIe Card in the PDS slot,
  saves screenshots at set emulated seconds, and can type into the Mac
  (`--type 420:PRINT 6*7\n`). Snow commit `85608d80`.

  | Machine, mode | Original | Gate removed only | Patched |
  | --- | --- | --- | --- |
  | LC II 10 MB, 24-bit | IIe runs | | |
  | LC II 10 MB, 32-bit | 32-bit alert | IIe runs | IIe runs |
  | LC III 12 MB, 24-bit | IIe runs | | |
  | LC III 12 MB, 32-bit | 32-bit alert (`out/snow-lc3-32bit-original.png`) | fatal error #10019 (`out/snow-lc3-32bit-gateonly.png`) | IIe runs (`out/snow-lc3-32bit-patched-typing.png`) |

  "IIe runs" means the Applesoft prompt, typed lines that execute
  (`PRINT 6*7`, a `FOR` loop), and on the LC II a DOS 3.3 boot from the card's
  5.25" drive. On the LC II, every IIe screen of the patched app in 32-bit mode
  matched the original in 24-bit mode byte for byte, apart from the cursor
  blink. Two things fail the same way in both modes, so they are not caused by
  the patch: the hi-res screen stays black, and the DOS 3.3 System Master stops
  after its banner.
- **MAME** (`harness/mame/`). MAME has no IIe Card, so it shows only that the
  gate is gone. With PRAM `$8A |= $05`, `MMU32Bit` reads 1. The original shows
  the 32-bit alert (`out/mame-lc3-32bit-original.png`), and the patched app
  goes on to "You must have an Apple IIe Card installed"
  (`out/mame-lc3-32bit-patched.png`).

## Real hardware test plan

Snow models the card from documentation and testing, not from its schematics,
so a real card is still the final word.

On the LC and LC II, PB3 does more than drive `/FC3`: while it is clear, the V8
chip ignores A31. Normal RAM, ROM and I/O addresses don't change, but a 32-bit
slot address such as `$FE000000` then reaches RAM. This is untested on a real
machine, so save your work first.

1. Use a supported Mac, System 7.1 to 7.5.5, with 8 MB of RAM or less first
   and Virtual Memory off. The trap handlers run at interrupt time, and a VM
   page fault there could hang the machine.
2. Boot with 32-bit addressing off and run the patched app. Confirm it behaves
   like the original.
3. Turn 32-bit addressing on, restart, and run it. Test a ProDOS boot, text and
   hires screens, keyboard, mouse card, 5.25" drive, and the option panel
   (Control-Command-Esc). Quit, then confirm the Mac is still stable.
4. Repeat on more than 8 MB of RAM. Memory above 8 MB is only reachable in
   32-bit mode, which makes it the case most likely to expose a hidden 24-bit
   assumption.
5. Test a 68020 LC and an LC II. Don't try 68040 machines such as the LC 475 yet:
   what that VIA2 bit does there has not been checked.

## Layout

- `out/` holds the A/B screenshots, and the built disk once you run `build_disk.py`.
- `tools/build_disk.py` builds the patched disk from the Asimov zip.
- `tools/patch32.py` is the patcher.
- `tools/disasm68k.py` and `tools/jumptable.py` turn resources into listings.
- `harness/snow/` holds the Snow harness (`src/main.rs`, `run.sh`).
- `harness/mame/` holds the MAME A/B boot (`mkdisks.sh`, `run.sh`, `snap.lua`).
