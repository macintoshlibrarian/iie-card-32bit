//! Boots an LC-family Mac with an Apple IIe Card in Snow, headless, and saves screenshots.

use std::fs;
use std::path::PathBuf;

use anyhow::{Context, Result, bail};
use clap::Parser;
use log::info;

use snow_core::devices::{
    DeviceConfig, DeviceModel, FunctionConfig, HardDiskConfig, bus_id,
};
use snow_core::emulator::comm::{EmulatorCommand, EmulatorEvent, EmulatorSpeed};
use snow_core::emulator::{Emulator, MachineConfig};
use snow_core::mac::MacModel;
use snow_core::mac::maclc::pds_iie::IieCardSettings;
use snow_core::keymap::{KeyEvent, Keymap};
use snow_core::tickable::Tickable;

const CYCLES_PER_SECOND: f64 = 15_667_200.0;

#[derive(Parser)]
struct Args {
    /// The Mac's ROM
    #[arg(long)]
    rom: PathBuf,
    #[arg(long, default_value = "LCII")]
    model: MacModel,
    #[arg(long, default_value_t = 10)]
    ram_mb: usize,
    /// The SCSI hard disk image, at ID 0
    #[arg(long)]
    hd: PathBuf,
    /// The PRAM file: read at start, kept up to date
    #[arg(long)]
    pram: PathBuf,
    /// A 5.25" image for the Apple IIe Card's drive 1
    #[arg(long)]
    iie_disk: Option<PathBuf>,
    /// A 3.5" image for the Mac's floppy drive, inserted at --floppy-at
    #[arg(long)]
    floppy: Option<PathBuf>,
    /// Emulated seconds at which to insert --floppy
    #[arg(long, default_value_t = 100.0)]
    floppy_at: f64,
    /// Emulated seconds at which to save a screenshot; the run ends after the last
    #[arg(long, value_delimiter = ',', default_values_t = [60.0, 120.0])]
    shots: Vec<f64>,
    /// Keys to type, as SECONDS:TEXT; `\n` is Return. Repeatable.
    #[arg(long = "type")]
    typing: Vec<String>,
    #[arg(long)]
    out: PathBuf,
}

const SHIFT: u8 = 0x38;

/// The Apple Extended Keyboard scancode of a character, and whether it needs Shift
fn scancode(c: char) -> Option<(u8, bool)> {
    const PLAIN: &str = "asdfhgzxcv\0bqweryt123465=97-80]ou[ip\0lj'k;\\,/nm.";
    const SHIFTED: &str = "ASDFHGZXCV\0BQWERYT!@#$^%+(&_*)}OU{IP\0LJ\"K:|<?NM>";
    let pos = |set: &str| set.chars().position(|x| x == c && x != '\0').map(|p| p as u8);
    match c {
        '\n' => Some((0x24, false)),
        ' ' => Some((0x31, false)),
        _ => pos(SHIFTED).map(|p| (p, true)).or_else(|| pos(PLAIN).map(|p| (p, false))),
    }
}

/// Key events at their times in emulated seconds
fn key_script(typing: &[String]) -> Result<Vec<(f64, KeyEvent)>> {
    const STEP: f64 = 0.08;
    let mut out = vec![];
    for spec in typing {
        let (at, text) = spec.split_once(':').context("--type wants SECONDS:TEXT")?;
        let mut t: f64 = at.parse()?;
        for c in text.replace("\\n", "\n").chars() {
            let (code, shift) = scancode(c).with_context(|| format!("no key for {c:?}"))?;
            let mut keys = vec![code];
            if shift {
                keys.insert(0, SHIFT);
            }
            for &k in &keys {
                out.push((t, KeyEvent::KeyDown(k, Keymap::Universal)));
                t += STEP;
            }
            for &k in keys.iter().rev() {
                out.push((t, KeyEvent::KeyUp(k, Keymap::Universal)));
                t += STEP;
            }
        }
    }
    out.sort_by(|a, b| a.0.total_cmp(&b.0));
    Ok(out)
}

fn save_png(path: &PathBuf, width: u16, height: u16, rgba: &[u8]) -> Result<()> {
    let mut enc = png::Encoder::new(fs::File::create(path)?, width.into(), height.into());
    enc.set_color(png::ColorType::Rgba);
    enc.set_depth(png::BitDepth::Eight);
    enc.write_header()?.write_image_data(rgba)?;
    Ok(())
}

fn main() -> Result<()> {
    env_logger::Builder::from_default_env().filter_level(log::LevelFilter::Info).init();
    let args = Args::parse();
    fs::create_dir_all(&args.out)?;

    let rom = fs::read(&args.rom)?;
    if !args.model.is_valid_rom(&rom) {
        bail!("{} is not a ROM of the {}", args.rom.display(), args.model);
    }
    let mut machine = MachineConfig::new(&rom, args.model);
    machine.ram_size = Some(args.ram_mb * 1024 * 1024);

    let devices = vec![
        DeviceConfig {
            bus: bus_id::SCSI.into(),
            slot: "0".into(),
            model: Some(DeviceModel::ScsiHardDisk),
            rom: None,
            function: FunctionConfig::HardDisk(HardDiskConfig { media: Some(args.hd.clone()) }),
        },
        DeviceConfig {
            bus: bus_id::PDS_LC.into(),
            slot: "0".into(),
            model: Some(DeviceModel::AppleIIePdsCard),
            rom: None,
            function: FunctionConfig::AppleIIeCard(IieCardSettings::default()),
        },
    ];
    let (mut emulator, displays, refused) = Emulator::new(&machine, devices)?;
    for r in &refused {
        bail!("{} #{}: {}", r.config.bus, r.config.slot, r.reason);
    }
    emulator.persist_pram(&args.pram);
    let frames = displays.into_iter().next().context("no display")?.receiver;
    let cmd = emulator.create_cmd_sender();
    let events = emulator.create_event_recv();

    if let Some(disk) = &args.iie_disk {
        cmd.send(EmulatorCommand::LoadMedia(bus_id::IIE_DISK.into(), "1".into(), disk.clone(), false))?;
    }
    cmd.send(EmulatorCommand::Run)?;
    cmd.send(EmulatorCommand::SetSpeed(EmulatorSpeed::Uncapped))?;

    let mut keys = key_script(&args.typing)?.into_iter().peekable();
    let mut shots = args.shots.clone();
    shots.sort_by(f64::total_cmp);
    let mut floppy = args.floppy.clone();
    let mut next = 0;
    let mut last = None;
    while next < shots.len() {
        emulator.tick(1, ())?;
        if let Some(buf) = frames.lock().unwrap().take() {
            last = Some(buf);
        }
        while let Ok(event) = events.try_recv() {
            match event {
                EmulatorEvent::Status(s) if !s.running && s.cycles > 100 => bail!("emulator stopped"),
                EmulatorEvent::Status(_) => {}
                e => info!("event: {e}"),
            }
        }
        let secs = emulator.get_cycles() as f64 / CYCLES_PER_SECOND;
        if secs >= args.floppy_at
            && let Some(image) = floppy.take()
        {
            cmd.send(EmulatorCommand::LoadMedia(bus_id::SWIM.into(), "1".into(), image, false))?;
        }
        while let Some((_, key)) = keys.next_if(|(at, _)| *at <= secs) {
            cmd.send(EmulatorCommand::KeyEvent(key))?;
        }
        if secs >= shots[next] {
            let buf = last.as_ref().context("no frame yet")?;
            let path = args.out.join(format!("{:04}s.png", shots[next] as u32));
            save_png(&path, buf.width(), buf.height(), buf.as_ref())?;
            info!("t={:.0}s saved {}", secs, path.display());
            next += 1;
        }
    }
    Ok(())
}
