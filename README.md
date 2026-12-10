# IIe Startup, 32-bit addressing

Patches Apple's IIe Startup (the Mac side of the Apple IIe Card for LC-family
Macs) so it runs with 32-bit addressing on. Versions 2.2.1 and 2.2.2d1 are
supported. In Snow, which emulates the card, the patched app runs the IIe with
32-bit addressing on, on an LC II (10 MB) and an LC III (12 MB). It has not yet
run against a real card.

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
2. **One address that exists only in 24-bit mode.** This is the real problem,
   and it concerns where the hardware places the card, not memory. On the
   68030-based LC models (LC II, LC III, Color Classic and similar), the app
   talks to the card through a small window at `$FC0000`. That window exists
   only in the 24-bit address map. With 32-bit addressing on, the same address
   points at the Mac's own I/O chips, so the app can't find the card; the LC III
   then stops with error #10019. The card also answers at its normal slot
   address, `$FEE00000`, in both modes, and the original 68020 LC already uses
   it. The patch makes the 68030 machines use that address whenever 32-bit
   addressing is on.

So the fix changes where the card is found, not how memory is handled. That is
why it is only 26 bytes, and why 24-bit mode behaves exactly as before.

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
   Without this change the LC III fails in 32-bit mode with fatal error
   #10019; the LC II happens to survive, because its V8 decodes A23 to A0
   either way.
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

- `out/` holds the A/B screenshots, and the built disk once you run `build_disk.py`.
- `tools/build_disk.py` builds the patched disk from the Asimov zip.
- `tools/patch32.py` is the patcher.
- `tools/disasm68k.py` and `tools/jumptable.py` turn resources into listings.
- `harness/snow/` holds the Snow harness (`src/main.rs`, `run.sh`).
- `harness/mame/` holds the MAME A/B boot (`mkdisks.sh`, `run.sh`, `snap.lua`).
