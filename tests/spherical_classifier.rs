use knotoid::{sphere, GaussCode};
use std::{fs, path::PathBuf, process::{Command, Output}, sync::atomic::{AtomicU64, Ordering}};

static NEXT: AtomicU64 = AtomicU64::new(0);
struct Case { dir: PathBuf, input: PathBuf, output: PathBuf, checkpoint: PathBuf }
impl Case {
    fn new(input: &str) -> Self {
        let dir = std::env::temp_dir().join(format!("knotoid-sphere-classifier-{}-{}", std::process::id(), NEXT.fetch_add(1, Ordering::Relaxed)));
        fs::create_dir_all(&dir).unwrap();
        let input_path = dir.join("input.tsv");
        fs::write(&input_path, input).unwrap();
        Self { input: input_path, output: dir.join("out.tsv"), checkpoint: dir.join("state.bin"), dir }
    }
    fn run(&self, extra: &[&str]) -> Output {
        Command::new(env!("CARGO_BIN_EXE_knotoid"))
            .args(["classify", self.input.to_str().unwrap(), "0", "6", "1", "--max-rounds", "0", "--checkpoint", self.checkpoint.to_str().unwrap(), "--output", self.output.to_str().unwrap()])
            .args(extra).output().unwrap()
    }
    fn report(&self) -> String { fs::read_to_string(format!("{}.consolidation.tsv", self.output.display())).unwrap() }
}
impl Drop for Case { fn drop(&mut self) { let _ = fs::remove_dir_all(&self.dir); } }

#[test]
fn spherical_mode_merges_distinct_exterior_choices_but_plane_keeps_them_separate() {
    let source = "-1 1\t-\t1\tA\tcandidate_prime\n-1 1\t-\t0 1 2\tA\tcandidate_prime\n";
    let sphere_case = Case::new(source);
    let sphere_result = sphere_case.run(&["--sphere", "--complete-through", "6"]);
    assert!(sphere_result.status.success(), "{}", String::from_utf8_lossy(&sphere_result.stderr));
    assert!(sphere_case.report().contains("#classes=1;"));
    assert!(sphere_case.report().contains("#topology=sphere; endpoints_are_auxiliary_tail_region_arcs"));

    let plane_case = Case::new(source);
    let plane_result = plane_case.run(&["--complete-through", "6"]);
    assert!(plane_result.status.success(), "{}", String::from_utf8_lossy(&plane_result.stderr));
    assert!(plane_case.report().contains("#classes=2;"));
}

#[test]
fn equal_supplied_arrow_partition_does_not_join_distinct_spherical_orbits() {
    let a = GaussCode { crossings: Vec::new(), signs: Vec::new(), endpoints: vec![0] };
    let b = GaussCode::parse("-1 2 1 -2\t--\t0");
    sphere::validate(&b).unwrap();
    assert_ne!(sphere::canonical(&a), sphere::canonical(&b));
    let images = sphere::symmetry_images(&b, true);
    assert_eq!(images.len(), 8);
    assert!(images.iter().all(|(_, g)| *g == sphere::canonical(g)));
    assert_ne!(
        sphere::symmetry_images(&a, true).into_iter().map(|(_, g)| g).collect::<Vec<_>>(),
        sphere::symmetry_images(&b, true).into_iter().map(|(_, g)| g).collect::<Vec<_>>(),
    );
    // The same supplied arrow-polynomial key is only a screening bucket. No
    // invariant match may stand in for an exact orbit or move connection.
    let input = "empty_diagram\t\tA\tcandidate_prime\n-1 2 1 -2\t--\tA\tcandidate_prime\n";
    let case = Case::new(input);
    let result = case.run(&["--sphere", "--complete-through", "6"]);
    assert!(result.status.success(), "{}", String::from_utf8_lossy(&result.stderr));
    assert!(case.report().contains("#classes=2;"));
}

#[test]
fn spherical_empty_class_is_not_prime_and_does_not_suppress_nonempty_competitor_search() {
    let input = "empty_diagram\t\tA\tcandidate_prime\n-1 1\t-\tA\tcandidate_prime\n";
    let case = Case::new(input);
    let result = case.run(&["--sphere"]);
    assert!(result.status.success(), "{}", String::from_utf8_lossy(&result.stderr));
    let classified = fs::read_to_string(&case.output).unwrap();
    let rows: Vec<_> = classified.lines().collect();
    assert!(rows[0].ends_with("\tnot_prime"), "{}", rows[0]);
    assert!(rows[1].ends_with("\tcandidate_prime"), "{}", rows[1]);
    assert!(String::from_utf8_lossy(&result.stderr).contains("active_candidate_prime_classes=1"));
}

#[test]
fn spherical_checkpoint_is_topology_pinned_and_planar_options_are_rejected() {
    // Five-column legacy input is shared by the two modes so this reaches the
    // settings comparison rather than failing input-byte validation.
    let case = Case::new("-1 1\t-\t0\tA\tcandidate_prime\n");
    let first = case.run(&["--sphere", "--complete-through", "1"]);
    assert!(first.status.success(), "{}", String::from_utf8_lossy(&first.stderr));
    let resume = case.run(&["--resume"]);
    assert!(!resume.status.success());
    assert!(String::from_utf8_lossy(&resume.stderr).contains("resume settings or pinned sidecar bytes differ"), "{}", String::from_utf8_lossy(&resume.stderr));

    let affine = Case::new("empty_diagram\t\tA\tcandidate_prime\n");
    let rejected = affine.run(&["--sphere", "--affine-max-size", "2"]);
    assert!(!rejected.status.success());
    assert!(String::from_utf8_lossy(&rejected.stderr).contains("--affine-max-size is planar"));
}

#[test]
fn sphere_factor_sidecar_can_be_attached_and_complete_witness_survives_resume() {
    let source = "-1 2 1 -2 -3 4 3 -4\t----\tA\tcandidate_prime\n";
    let case = Case::new(source);
    let first = case.run(&["--sphere"]);
    assert!(first.status.success(), "{}", String::from_utf8_lossy(&first.stderr));
    let sidecar = case.dir.join("sphere-factors.tsv");
    fs::write(&sidecar, format!("#schema=knotoid-sphere-factor-invariants-v1\n#source_sha256={}\n#max_crossings=6\ngauss_code\tcrossing_signs\tarrow_orbit_key\n-1 2 1 -2\t--\tL1^1=1/1\n", "a".repeat(64))).unwrap();
    let attach = case.run(&["--sphere", "--resume", "--attach-sphere-factors", "--sphere-factor-invariants", sidecar.to_str().unwrap()]);
    assert!(attach.status.success(), "{}", String::from_utf8_lossy(&attach.stderr));
    let checkpoint = fs::read(&case.checkpoint).unwrap();
    let checkpoint_text = String::from_utf8_lossy(&checkpoint);
    let marker = "sphere_certified_composite_v1=positive";
    let witness_prefix = "sphere_composite_witness_v1=";
    assert!(checkpoint_text.contains(marker));
    let witness = checkpoint_text.split(';').map(str::trim).find(|token| token.starts_with(witness_prefix)).expect("complete sphere witness token");
    assert!(witness.contains(":source=") && witness.contains(":a=") && witness.contains(":b=") && witness.contains(":akey=") && witness.contains(":bkey="), "{witness}");
    let resumed = case.run(&["--sphere", "--resume", "--sphere-factor-invariants", sidecar.to_str().unwrap()]);
    assert!(resumed.status.success(), "{}", String::from_utf8_lossy(&resumed.stderr));
    let after = String::from_utf8_lossy(&fs::read(&case.checkpoint).unwrap()).into_owned();
    assert!(after.contains(witness));
    fs::write(&sidecar, format!("#schema=knotoid-sphere-factor-invariants-v1\n#source_sha256={}\n#max_crossings=6\ngauss_code\tcrossing_signs\tarrow_orbit_key\n-1 2 1 -2\t--\t1=1/1\n", "b".repeat(64))).unwrap();
    let changed = case.run(&["--sphere", "--resume", "--sphere-factor-invariants", sidecar.to_str().unwrap()]);
    assert!(!changed.status.success());
    assert!(String::from_utf8_lossy(&changed.stderr).contains("resume settings or pinned sidecar bytes differ"));
    let wrong_mode = case.run(&["--sphere-factor-invariants", sidecar.to_str().unwrap()]);
    assert!(!wrong_mode.status.success());
    assert!(String::from_utf8_lossy(&wrong_mode.stderr).contains("requires --sphere"));

    let merged = Case::new("-1 2 1 -2 -3 4 3 -4\t----\tA\tcandidate_prime\n-1 2 1 -2 -3 4 3 -4\t----\tB\tcandidate_prime\n");
    let merged_sidecar = merged.dir.join("sphere-factors.tsv");
    fs::write(&merged_sidecar, format!("#schema=knotoid-sphere-factor-invariants-v1\n#source_sha256={}\n#max_crossings=6\ngauss_code\tcrossing_signs\tarrow_orbit_key\n-1 2 1 -2\t--\tL1^1=1/1\n", "a".repeat(64))).unwrap();
    let merge_result = merged.run(&["--sphere", "--sphere-factor-invariants", merged_sidecar.to_str().unwrap()]);
    assert!(merge_result.status.success(), "{}", String::from_utf8_lossy(&merge_result.stderr));
    let merged_checkpoint = String::from_utf8_lossy(&fs::read(&merged.checkpoint).unwrap()).into_owned();
    assert!(merged_checkpoint.matches(marker).count() >= 2);
    assert!(merged_checkpoint.matches(witness).count() >= 2, "complete witness should reach both merged members");
}
