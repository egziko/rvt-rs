//! `rvt-views` — list a project's views, sheets and the viewports placed on
//! them, as JSON.
//!
//! Reads the same native records the viewer and the probes read (#1117):
//! every `DBView*` record, the `Viewer` each names, and every `Viewport`
//! record. A placed viewport's sheet and view are the ids its record names;
//! its `centre` is `m_offset + m_scale * crop centre`, the rule measured on
//! one viewport against `Viewport.GetBoxCenter()` (#1117). See
//! `docs/views.md` for what is and is not measured.
//!
//! Uses the stable default-feature `rvt::views` API. Existing unversioned
//! stdout remains compatible; the opt-in versioned output supplies units,
//! native reader diagnostics and explicit limitations, not plotted graphics.

#[path = "../allocator.rs"]
mod allocator;

use clap::Parser;
use rvt::RevitFile;
use std::io::Write;
use std::path::PathBuf;

#[derive(Parser, Debug)]
#[command(
    name = "rvt-views",
    version,
    about = "List views, sheets and placed viewports as JSON",
    after_help = "Examples:\n  \
        rvt-views model.rvt\n  \
        rvt-views large.rvt --large-model --versioned > views.json\n  \
        rvt-views model.rvt --output views.json"
)]
struct Cli {
    /// Path to a `.rvt` / `.rfa` / `.rte` / `.rft` file.
    file: PathBuf,

    /// Open with the large-model limits (`rvt-ifc --large-model`'s).
    #[arg(long)]
    large_model: bool,

    /// Emit the stable schema-versioned catalog instead of legacy stdout JSON.
    #[arg(long)]
    versioned: bool,

    /// Write the versioned JSON sidecar to a NEW file (never overwrite).
    /// Implies --versioned; stdout is not used.
    #[arg(short, long)]
    output: Option<PathBuf>,
}

fn main() -> std::process::ExitCode {
    rvt::cli::exit_quietly_on_broken_pipe();
    match run(Cli::parse()) {
        Ok(()) => std::process::ExitCode::SUCCESS,
        Err(error) => {
            eprintln!("error: {error}");
            std::process::ExitCode::from(1)
        }
    }
}

fn run(cli: Cli) -> anyhow::Result<()> {
    let mut file = RevitFile::open_with_limits(
        &cli.file,
        rvt::cli::open_limits(None, None, cli.large_model),
    )?;
    if let Some(output) = cli.output {
        anyhow::ensure!(
            !rvt::cli::same_file(&output, &cli.file),
            "refusing to overwrite the RVT input"
        );
        let report = rvt::views::ViewCatalogReport::read(&mut file)?;
        let mut bytes = serde_json::to_vec_pretty(&report)?;
        bytes.push(b'\n');
        // Exclusive creation also rejects existing symlinks and hardlinks.
        let mut destination = std::fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(&output)
            .map_err(|e| anyhow::anyhow!("create {}: {e}", output.display()))?;
        destination
            .write_all(&bytes)
            .map_err(|e| anyhow::anyhow!("write {}: {e}", output.display()))?;
        destination.flush()?;
    } else if cli.versioned {
        let report = rvt::views::ViewCatalogReport::read(&mut file)?;
        println!("{}", serde_json::to_string_pretty(&report)?);
    } else {
        let catalog = rvt::views::ViewCatalog::read(&mut file)?;
        println!("{}", serde_json::to_string_pretty(&catalog)?);
    }
    Ok(())
}
