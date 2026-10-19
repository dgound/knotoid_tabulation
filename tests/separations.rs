use knotoid::{separations::load_separations, GaussCode};
use std::fs;
use std::path::PathBuf;
use std::sync::atomic::{AtomicUsize, Ordering};

static NEXT: AtomicUsize = AtomicUsize::new(0);

fn write_sidecar(body: &str) -> PathBuf {
    let path = std::env::temp_dir().join(format!(
        "knotoid-separations-{}-{}.tsv",
        std::process::id(),
        NEXT.fetch_add(1, Ordering::Relaxed)
    ));
    fs::write(&path, body).unwrap();
    path
}

fn header() -> String {
    format!(
        "#schema=knotoid-separations-v1\n#symmetry_images=8\n#report_sha256={}\n#manifest_sha256={}\n#source_identity={}\nleft_row\tright_row\tleft_gauss\tleft_signs\tleft_exterior\tright_gauss\tright_signs\tright_exterior\tevidence_id\n",
        "a".repeat(64), "b".repeat(64), "c".repeat(64)
    )
}

fn row(left: usize, right: usize, evidence: &str) -> String {
    format!("{left}\t{right}\t1 -1\t+\t0 2\t1 -1\t-\t0 2\t{evidence}\n")
}

fn source_rows() -> Vec<GaussCode> {
    vec![
        GaussCode::parse("1 -1\t+\t0 2"),
        GaussCode::parse("1 -1\t-\t0 2"),
    ]
}

fn rejects(text: String, sources: &[GaussCode]) {
    let path = write_sidecar(&text);
    assert!(load_separations(&path, sources).is_err());
    let _ = fs::remove_file(path);
}

#[test]
fn accepts_exact_bound_pair_and_metadata() {
    let path = write_sidecar(&(header() + &row(1, 2, "report:1:2")));
    let parsed = load_separations(&path, &source_rows()).unwrap();
    assert_eq!(parsed.symmetry_images, 8);
    assert_eq!(parsed.entries.len(), 1);
    assert_eq!(parsed.entries[0].left_row, 1);
    assert_eq!(parsed.entries[0].evidence_id, "report:1:2");
    let _ = fs::remove_file(path);
}

#[test]
fn rejects_missing_symmetry_image_scope() {
    let text = header().replace("symmetry_images=8", "symmetry_images=7") + &row(1, 2, "e");
    rejects(text, &source_rows());
}

#[test]
fn rejects_changed_source_triple_and_malformed_code_without_parsing() {
    let text = header() + "1\t2\tnonsense\t+\t0 2\t1 -1\t+\t0 2\te\n";
    rejects(text, &source_rows());
}

#[test]
fn rejects_self_negative_and_out_of_bounds_rows() {
    rejects(header() + &row(1, 1, "e"), &source_rows());
    rejects(header() + &row(0, 2, "e"), &source_rows());
    rejects(header() + &row(1, 3, "e"), &source_rows());
}

#[test]
fn rejects_duplicate_pairs_in_either_order() {
    let text = header() + &row(1, 2, "first") + &row(2, 1, "second");
    rejects(text, &source_rows());
}

#[test]
fn rejects_stale_or_invalid_metadata() {
    let stale = header().replace(&"a".repeat(64), &"z".repeat(64)) + &row(1, 2, "e");
    rejects(stale, &source_rows());
    let missing = header().replace("#manifest_sha256", "#unsupported=x\n#manifest_sha256");
    rejects(missing + &row(1, 2, "e"), &source_rows());
}
