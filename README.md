# IIe Startup, 32-bit addressing

Patches Apple's IIe Startup (the Mac side of the Apple IIe Card for LC-family
Macs) so it runs with 32-bit addressing on. Versions 2.2.1 and 2.2.2d1 are
supported. The patched app passes its startup checks in a 32-bit System 7.5.3
under MAME. It has not yet run against a real card.

## Use it

```
python3 tools/patch32.py "orig/IIe Startup 2.2.2d1.bin" "out/IIe Startup 2.2.2d1 32-bit.bin"
```

Input and output are MacBinary. `out/IIe Startup 32-bit.dsk` is a 1.44 MB HFS
disk holding both patched versions, each named `IIe Startup` in its own
folder. Keep PRODOS and BASIC.SYSTEM next to the app as usual.

## What the patch changes

Every patch site is found by byte signature and must match exactly once, so an
unknown build is refused instead of patched blindly. Each resource keeps its
size, and the output differs from the input in 26 bytes. `CODE 1` is not
touched.

1. **The addressing gate.** `CODE 2` (Init) calls `Gestalt('addr')`. When bit 0
   (32-bit addressing) is set, it raises fatal string 46, "To use the Apple IIe
   Card, you must turn 32-bit addressing off". One `beq.b` becomes `bra.b`.
2. **The 68030-class card base.** On LC-family Macs without a 68020 (LC II,
   LC III, Color Classic and similar; the check is `SysEnvirons` processor and
   `Gestalt('sltc')`), Init replaces the card base the Slot Manager found
   (`$FEE00000`) with `$50FC0000`. It then hooks `SwapMMUMode` so VIA2 PB3,
   the connector's `/FC3` line, tracks the addressing mode. The card answers at
   `$FC0000` only in the 24-bit map. In the 32-bit map it answers in slot E's
   space, where its register block repeats every 1 MB because it decodes only
   A19 to A0 (Macintosh LC Developer Note "Addressing guidelines"; Snow's
   `core/src/mac/maclc/pds_iie/mod.rs`). So when `MMU32Bit` is set, the patch
   keeps `$FEE00000` and installs no hook. The original two instructions now
   sit in the unreachable `Fatal(46)` call and run only in 24-bit mode.
3. **SIZE -1.** Sets `is32BitCompatible` (flags `$5840` to `$58C0`).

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

- `harness/mame/` boots a cloned System 7.5.3 disk on MAME `maclc3` with
  IIe Startup in Startup Items. A Lua script reads `MMU32Bit` and takes
  screenshots. With PRAM `$8A |= $05` (32-bit), `MMU32Bit` reads 1. The
  original then shows the 32-bit alert (`out/mame-lc3-32bit-original.png`),
  and the patched app gets past the gate to "You must have an Apple IIe Card
  installed" (`out/mame-lc3-32bit-patched.png`). MAME has no IIe Card device,
  so this is as far as an emulator can go.

## Real hardware test plan

The remaining risk is hardware. Apple may have gated 32-bit mode because of
something on the card itself, which no static analysis can rule out.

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
5. Test one 68020 LC and one 68030 or later LC-family Mac. Change 2 only
   affects the second.

## Layout

- `orig/` holds the source archives and the extracted MacBinary files.
- `out/` holds the patched apps, the floppy image and the A/B screenshots.
- `tools/patch32.py` is the patcher.
- `tools/disasm68k.py` and `tools/jumptable.py` turn resources into listings.
- `harness/mame/` holds the MAME A/B boot (`mkdisks.sh`, `run.sh`, `snap.lua`).
