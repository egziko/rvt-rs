//! Stage all artifacts before installing any final name; IFC is installed last.
//! Not a multi-file filesystem transaction: process death or rollback failure
//! can leave backups/staged files. Use an isolated, trusted job directory.
use anyhow::{Result, anyhow, bail};
use std::{fs::{self, File, Metadata, OpenOptions}, io::{self, Write}, path::{Path, PathBuf}};

#[derive(Debug)]
pub(super) struct ArtifactPaths {
    pub(super) final_path: PathBuf,
    partial: PathBuf,
    previous: PathBuf,
    original: Option<Metadata>,
}
fn suffix(path: &Path, suffix: &str) -> PathBuf {
    let mut name = path.as_os_str().to_owned();
    name.push(suffix);
    PathBuf::from(name)
}
fn metadata_optional(path: &Path) -> io::Result<Option<Metadata>> {
    match fs::symlink_metadata(path) {
        Ok(meta) => Ok(Some(meta)),
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(None),
        Err(e) => Err(e),
    }
}
fn is_regular(meta: &Metadata) -> bool {
    meta.file_type().is_file() && !meta.file_type().is_symlink()
}
fn same_identity(a: &Metadata, b: &Metadata) -> bool {
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        a.dev() == b.dev() && a.ino() == b.ino()
    }
    #[cfg(not(unix))]
    {
        // Best effort identity; a trusted job directory remains required.
        a.file_type() == b.file_type() && a.len() == b.len()
            && a.modified().ok() == b.modified().ok() && a.created().ok() == b.created().ok()
    }
}
fn unchanged(a: &Metadata, b: &Metadata) -> bool {
    same_identity(a, b) && a.len() == b.len() && a.modified().ok() == b.modified().ok()
}
impl ArtifactPaths {
    pub(super) fn new(path: &Path) -> Result<Self> {
        let parent = path.parent().ok_or_else(|| anyhow!("output must have a filename"))?;
        let parent = fs::canonicalize(if parent.as_os_str().is_empty() { Path::new(".") } else { parent })?;
        let name = path.file_name().ok_or_else(|| anyhow!("output must have a filename"))?;
        let final_path = parent.join(name);
        let original = metadata_optional(&final_path)?;
        if original.as_ref().is_some_and(|m| !is_regular(m)) {
            bail!("output must be an ordinary file, not a directory, special file, or symbolic link: {}", final_path.display());
        }
        let partial = suffix(&final_path, ".partial");
        let previous = suffix(&final_path, ".previous");
        for scratch in [&partial, &previous] {
            if metadata_optional(scratch)?.is_some() {
                bail!("output scratch path already exists; choose an unused path: {}", scratch.display());
            }
        }
        Ok(Self { final_path, partial, previous, original })
    }

    #[cfg(feature = "unstable-research")]
    pub(super) fn require_fresh(&self) -> Result<()> {
        if self.original.is_some() || metadata_optional(&self.final_path)?.is_some() {
            bail!("terrain review requires fresh output paths: {}", self.final_path.display());
        }
        Ok(())
    }
}
/// Check all final and scratch names together regardless of selected flags.
/// Destination parents are canonicalized even for names not yet created.
pub(super) fn check_paths(input: &Path, outputs: &[&ArtifactPaths]) -> Result<()> {
    let mut seen = vec![input];
    for output in outputs {
        for path in [&output.final_path, &output.partial, &output.previous] {
            for other in &seen {
                if path == *other || rvt::cli::same_file(path, other) {
                    bail!("input, IFC, sidecars and scratch files require distinct paths: {} conflicts with {}", path.display(), other.display());
                }
            }
            seen.push(path);
        }
    }
    Ok(())
}
fn remove_if_owned(path: &Path, identity: &Metadata) -> Result<()> {
    match metadata_optional(path)? {
        None => Ok(()),
        Some(meta) if same_identity(&meta, identity) => Ok(fs::remove_file(path)?),
        Some(_) => bail!("output path identity changed; not removing {}", path.display()),
    }
}
struct Staged<'a> {
    paths: &'a ArtifactPaths,
    file: File,
    backup: Option<Metadata>,
    installed: bool,
    retain_backup: bool,
}
impl Staged<'_> {
    fn prepare_backup(&mut self) -> Result<()> {
        match (&self.paths.original, metadata_optional(&self.paths.final_path)?) {
            (None, None) => Ok(()),
            (Some(original), Some(current)) if is_regular(&current) && unchanged(original, &current) => {
                // No-replace backup. If hard links are unsupported, refuse
                // before any final file changes, rather than risk data loss.
                fs::hard_link(&self.paths.final_path, &self.paths.previous)?;
                let backup = fs::symlink_metadata(&self.paths.previous)?;
                self.backup = Some(backup.clone());
                if !is_regular(&backup) || !same_identity(&current, &backup) {
                    bail!("output identity changed during backup: {}", self.paths.final_path.display());
                }
                Ok(())
            }
            _ => bail!("output changed after preflight: {}", self.paths.final_path.display()),
        }
    }
    fn install(&mut self) -> Result<()> {
        let scratch = fs::symlink_metadata(&self.paths.partial)?;
        if !is_regular(&scratch) || !same_identity(&scratch, &self.file.metadata()?) {
            bail!("output scratch changed: {}", self.paths.partial.display());
        }
        match (&self.paths.original, metadata_optional(&self.paths.final_path)?) {
            (None, None) => {}
            (Some(original), Some(current)) if is_regular(&current) && unchanged(original, &current) => {}
            _ => bail!("output changed before publication: {}", self.paths.final_path.display()),
        }
        if self.paths.original.is_some() {
            // Existing destination was checked and backed up above. Trusted
            // output directories must have no concurrent path mutations.
            fs::rename(&self.paths.partial, &self.paths.final_path)?;
        } else {
            // An absent destination gets a no-replace installation even if
            // another writer appears after the metadata check. Keep our
            // scratch link until Drop; it is also useful during rollback.
            fs::hard_link(&self.paths.partial, &self.paths.final_path)?;
        }
        self.installed = true;
        Ok(())
    }
    fn rollback(&mut self) -> Result<()> {
        self.retain_backup = true;
        let final_meta = fs::symlink_metadata(&self.paths.final_path)?;
        if !is_regular(&final_meta) || !same_identity(&final_meta, &self.file.metadata()?) {
            bail!("output changed during rollback; retaining previous file where available");
        }
        if let Some(backup) = &self.backup {
            let actual = fs::symlink_metadata(&self.paths.previous)?;
            if !is_regular(&actual) || !same_identity(&actual, backup) {
                bail!("previous output changed during rollback; retaining files");
            }
            fs::rename(&self.paths.previous, &self.paths.final_path)?;
            self.backup = None;
        } else {
            fs::remove_file(&self.paths.final_path)?;
        }
        self.installed = false;
        self.retain_backup = false;
        Ok(())
    }
}
impl Drop for Staged<'_> {
    fn drop(&mut self) {
        if let Ok(meta) = self.file.metadata() {
            if let Err(e) = remove_if_owned(&self.paths.partial, &meta) {
                if self.installed {
                    let _ = writeln!(io::stderr().lock(), "rvt-ifc: warning: could not clean output scratch: {e}");
                }
            }
        }
        if !self.retain_backup {
            if let Some(backup) = &self.backup {
                // A committed output is not a failed exit just because an
                // operator must inspect leftover backup cleanup.
                if let Err(e) = remove_if_owned(&self.paths.previous, backup) {
                    let _ = writeln!(io::stderr().lock(), "rvt-ifc: warning: could not clean previous output: {e}");
                }
            }
        }
    }
}
#[derive(Default)]
pub(super) struct ArtifactBatch<'a> { staged: Vec<Staged<'a>> }
impl<'a> ArtifactBatch<'a> {
    pub(super) fn stage<T>(&mut self, paths: &'a ArtifactPaths, write: impl FnOnce(&mut File) -> Result<T>) -> Result<T> {
        let mut options = OpenOptions::new();
        options.write(true).create_new(true);
        // A private mode must apply at creation, not after writing bytes.
        // Fresh Unix outputs stay private; an existing output retains its
        // prior permissions after its replacement has been written.
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            options.mode(0o600);
        }
        let file = options.open(&paths.partial)?;
        // Ownership guard begins only after successful exclusive creation.
        let mut staged = Staged { paths, file, backup: None, installed: false, retain_backup: false };
        let result = write(&mut staged.file)?;
        staged.file.flush()?;
        // Preserve permissions of previously existing outputs; diagnostics
        // used to be written in place and must not become more permissive.
        if let Some(original) = &paths.original {
            staged.file.set_permissions(original.permissions())?;
        }
        staged.file.sync_all()?;
        self.staged.push(staged);
        Ok(result)
    }
    pub(super) fn stage_bytes(&mut self, paths: &'a ArtifactPaths, bytes: &[u8]) -> Result<()> {
        self.stage(paths, |file| { file.write_all(bytes)?; Ok(()) })
    }
    /// All requested bytes and backups must succeed before publication. IFC
    /// is installed last. Attempt rollback after an install error; retain old
    /// backups if rollback fails. This cannot guarantee cross-file atomicity.
    pub(super) fn commit(mut self, commit_marker: &ArtifactPaths) -> Result<()> {
        let marker = self.staged.iter().position(|s| s.paths.final_path == commit_marker.final_path)
            .ok_or_else(|| anyhow!("missing staged output commit marker"))?;
        let final_stage = self.staged.remove(marker);
        self.staged.push(final_stage);
        for stage in &mut self.staged { stage.prepare_backup()?; }
        for i in 0..self.staged.len() {
            if let Err(error) = self.staged[i].install() {
                let mut rollback_failed = false;
                for stage in self.staged[..i].iter_mut().rev() {
                    if let Err(e) = stage.rollback() {
                        let _ = writeln!(io::stderr().lock(), "rvt-ifc: error: output rollback failed, retained prior file if available: {e}");
                        rollback_failed = true;
                    }
                }
                if rollback_failed { return Err(error.context("artifact publication failed; rollback incomplete; inspect output backups")); }
                return Err(error.context("artifact publication failed; prior outputs restored"));
            }
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{SystemTime, UNIX_EPOCH};

    struct TestDir(PathBuf);
    impl TestDir {
        fn new() -> Self {
            let nonce = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos();
            let dir = std::env::temp_dir().join(format!("rvt-output-batch-{}-{nonce}", std::process::id()));
            fs::create_dir(&dir).unwrap();
            Self(dir)
        }
    }
    impl Drop for TestDir {
        fn drop(&mut self) { let _ = fs::remove_dir_all(&self.0); }
    }

    #[cfg(feature = "unstable-research")]
    #[test]
    fn review_fresh_paths_refuse_existing_and_late_artifacts() {
        let d = TestDir::new();
        let path = d.0.join("out.ifc");
        let fresh = ArtifactPaths::new(&path).unwrap();
        fresh.require_fresh().unwrap();
        fs::write(&path, b"late untouched").unwrap();
        assert!(fresh.require_fresh().is_err());
        let existing = ArtifactPaths::new(&path).unwrap();
        assert!(existing.require_fresh().is_err());
        assert_eq!(fs::read(&path).unwrap(), b"late untouched");
    }

    #[test]
    fn final_and_scratch_aliases_refuse_before_writes() {
        let d = TestDir::new();
        let input = d.0.join("input.rvt");
        fs::write(&input, b"source").unwrap();
        let ifc = ArtifactPaths::new(&d.0.join("model.ifc")).unwrap();
        let alias = ArtifactPaths::new(&d.0.join("./model.ifc")).unwrap();
        assert!(check_paths(&input, &[&ifc, &alias]).is_err());
        let scratch = ArtifactPaths::new(&d.0.join("model.ifc.partial")).unwrap();
        assert!(check_paths(&input, &[&ifc, &scratch]).is_err());
        let backup = ArtifactPaths::new(&d.0.join("model.ifc.previous")).unwrap();
        assert!(check_paths(&input, &[&ifc, &backup]).is_err());
        let source_alias = ArtifactPaths::new(&input).unwrap();
        assert!(check_paths(&input, &[&ifc, &source_alias]).is_err());
        assert_eq!(fs::read(&input).unwrap(), b"source");
        assert!(!ifc.final_path.exists());
    }

    #[cfg(unix)]
    #[test]
    fn symlinks_and_existing_hard_link_alias_refuse() {
        use std::os::unix::fs::symlink;
        let d = TestDir::new();
        let input = d.0.join("input.rvt");
        fs::write(&input, b"source").unwrap();
        let out = d.0.join("model.ifc");
        let partial = suffix(&out, ".partial");
        symlink(&input, &partial).unwrap();
        assert!(ArtifactPaths::new(&out).is_err());
        assert_eq!(fs::read(&input).unwrap(), b"source");
        fs::remove_file(&partial).unwrap();
        symlink(&input, &out).unwrap();
        assert!(ArtifactPaths::new(&out).is_err());
        fs::remove_file(&out).unwrap();
        fs::hard_link(&input, &out).unwrap();
        let output = ArtifactPaths::new(&out).unwrap();
        assert!(check_paths(&input, &[&output]).is_err());
    }

    #[test]
    fn existing_artifacts_untouched_on_staging_failure() {
        let d = TestDir::new();
        let ifc_file = d.0.join("out.ifc");
        let diag_file = d.0.join("out.json");
        fs::write(&ifc_file, b"previous ifc").unwrap();
        fs::write(&diag_file, b"previous diagnostics").unwrap();
        let ifc = ArtifactPaths::new(&ifc_file).unwrap();
        let diag = ArtifactPaths::new(&diag_file).unwrap();
        {
            let mut batch = ArtifactBatch::default();
            batch.stage_bytes(&ifc, b"new ifc").unwrap();
            let result = batch.stage(&diag, |file| {
                file.write_all(b"partial diagnostics")?;
                Err::<(), _>(anyhow!("simulated sidecar I/O failure"))
            });
            assert!(result.is_err());
        }
        assert_eq!(fs::read(&ifc_file).unwrap(), b"previous ifc");
        assert_eq!(fs::read(&diag_file).unwrap(), b"previous diagnostics");
        assert!(!ifc.partial.exists());
        assert!(!diag.partial.exists());
        assert!(!ifc.previous.exists());
        assert!(!diag.previous.exists());
    }

    #[test]
    fn exclusive_create_collision_does_not_remove_unowned_file() {
        let d = TestDir::new();
        let ifc = ArtifactPaths::new(&d.0.join("model.ifc")).unwrap();
        fs::write(&ifc.partial, b"late file").unwrap();
        let mut batch = ArtifactBatch::default();
        assert!(batch.stage_bytes(&ifc, b"new").is_err());
        drop(batch);
        assert_eq!(fs::read(&ifc.partial).unwrap(), b"late file");
        assert!(!ifc.final_path.exists());
    }

    #[cfg(unix)]
    #[test]
    fn rollback_restores_sidecars_when_ifc_install_refuses() {
        let d = TestDir::new();
        let ifc_file = d.0.join("out.ifc");
        let diag_file = d.0.join("out.json");
        fs::write(&ifc_file, b"old ifc").unwrap();
        fs::write(&diag_file, b"old diag").unwrap();
        let ifc = ArtifactPaths::new(&ifc_file).unwrap();
        let diag = ArtifactPaths::new(&diag_file).unwrap();
        let mut batch = ArtifactBatch::default();
        batch.stage_bytes(&ifc, b"new ifc").unwrap();
        batch.stage_bytes(&diag, b"new diag").unwrap();
        // Replace IFC scratch after staging. Sidecar install comes first;
        // commit must restore it when IFC scratch identity check refuses.
        fs::remove_file(&ifc.partial).unwrap();
        fs::write(&ifc.partial, b"unowned late scratch").unwrap();
        assert!(batch.commit(&ifc).is_err());
        assert_eq!(fs::read(&ifc_file).unwrap(), b"old ifc");
        assert_eq!(fs::read(&diag_file).unwrap(), b"old diag");
        assert_eq!(fs::read(&ifc.partial).unwrap(), b"unowned late scratch");
        assert!(!diag.partial.exists());
        assert!(!ifc.previous.exists());
        assert!(!diag.previous.exists());
    }

    #[test]
    fn late_final_collision_preserves_existing_files() {
        let d = TestDir::new();
        let ifc = ArtifactPaths::new(&d.0.join("model.ifc")).unwrap();
        let sidecar = ArtifactPaths::new(&d.0.join("model.json")).unwrap();
        let mut batch = ArtifactBatch::default();
        batch.stage_bytes(&ifc, b"ours").unwrap();
        batch.stage_bytes(&sidecar, b"ours sidecar").unwrap();
        fs::write(&ifc.final_path, b"other writer").unwrap();
        assert!(batch.commit(&ifc).is_err());
        assert_eq!(fs::read(&ifc.final_path).unwrap(), b"other writer");
        assert!(!sidecar.final_path.exists());
        assert!(!ifc.partial.exists());
        assert!(!sidecar.partial.exists());
    }

    #[cfg(unix)]
    #[test]
    fn stage_is_private_during_write_and_keeps_restrictive_final_mode() {
        use std::os::unix::fs::PermissionsExt;
        let d = TestDir::new();
        let path = d.0.join("out.ifc");
        fs::write(&path, b"old").unwrap();
        fs::set_permissions(&path, fs::Permissions::from_mode(0o600)).unwrap();
        let existing = ArtifactPaths::new(&path).unwrap();
        let fresh = ArtifactPaths::new(&d.0.join("new.json")).unwrap();
        let mut batch = ArtifactBatch::default();
        for artifact in [&existing, &fresh] {
            batch.stage(artifact, |file| {
                assert_eq!(file.metadata()?.permissions().mode() & 0o077, 0);
                assert_eq!(fs::metadata(&artifact.partial)?.permissions().mode() & 0o077, 0);
                file.write_all(b"private bytes")?;
                Ok(())
            }).unwrap();
        }
        batch.commit(&existing).unwrap();
        assert_eq!(fs::metadata(&path).unwrap().permissions().mode() & 0o777, 0o600);
        assert_eq!(fs::metadata(&fresh.final_path).unwrap().permissions().mode() & 0o077, 0);
        assert_eq!(fs::read(&path).unwrap(), b"private bytes");
        assert_eq!(fs::read(&fresh.final_path).unwrap(), b"private bytes");
    }

    #[test]
    fn successful_overwrite_and_creation_commit_all_bytes() {
        let d = TestDir::new();
        let ifc_file = d.0.join("out.ifc");
        let diag_file = d.0.join("out.json");
        fs::write(&ifc_file, b"old ifc").unwrap();
        let ifc = ArtifactPaths::new(&ifc_file).unwrap();
        let diag = ArtifactPaths::new(&diag_file).unwrap();
        let mut batch = ArtifactBatch::default();
        batch.stage_bytes(&ifc, b"new ifc").unwrap();
        batch.stage_bytes(&diag, b"new diagnostics").unwrap();
        batch.commit(&ifc).unwrap();
        assert_eq!(fs::read(&ifc_file).unwrap(), b"new ifc");
        assert_eq!(fs::read(&diag_file).unwrap(), b"new diagnostics");
        assert!(!ifc.previous.exists());
        assert!(!diag.previous.exists());
        assert!(!ifc.partial.exists());
        assert!(!diag.partial.exists());
    }
}
