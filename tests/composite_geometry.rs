use knotoid::composite::{certified_composite, FactorData};
use knotoid::GaussCode;
use std::path::PathBuf;

fn repository_file(relative: &str) -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join(relative)
}

#[test]
fn independently_verified_planar_products_recover_both_factors() {
    let data = FactorData::load(repository_file("tests/fixtures/composite_factors.tsv")).unwrap();
    let mut rows = include_str!("fixtures/composite_cases.tsv").lines();
    let header = rows.next().unwrap();
    assert!(header.starts_with("kind\tstart\tend\tsource_code\t"));
    let mut seen_prefix = false;
    let mut seen_internal = false;
    for line in rows {
        let f: Vec<_> = line.split('\t').collect();
        assert_eq!(f.len(), 12);
        let kind = f[0];
        let start: usize = f[1].parse().unwrap();
        let end: usize = f[2].parse().unwrap();
        let source = GaussCode::parse(&format!("{}\t{}\t{}", f[3], f[4], f[5]));
        let witness = certified_composite(&source, &data)
            .unwrap()
            .unwrap_or_else(|| panic!("missing certified {kind} witness for {line}"));
        assert_eq!(witness.kind, kind);
        assert_eq!((witness.cut_start, witness.cut_end), (start, end));
        assert_eq!(witness.factor_a.format(), format!("{}\t{}\t{}", f[6], f[7], f[8]));
        assert_eq!(witness.factor_b.format(), format!("{}\t{}\t{}", f[9], f[10], f[11]));
        seen_prefix |= kind == "closed_prefix";
        seen_internal |= kind == "internal_block";
    }
    assert!(seen_prefix, "fixture set must exercise a closed prefix split");
    assert!(seen_internal, "fixture set must exercise an internal block split");
}

#[test]
fn trivial_factor_values_do_not_certify_the_known_false_positive() {
    let factors = FactorData::parse(format!(
        "#schema=knotoid-factor-invariants-v1\n#source_sha256={}\n#max_crossings=1\ngauss_code\tcrossing_signs\texterior_arcs\tloop_arrow_key\tdbc_key\n1 -1\t+\t0 1 2\t1=1/1\tv^1=1/1\n",
        "0".repeat(64)
    ))
    .unwrap();
    let false_positive = GaussCode::parse(
        "-1 -2 2 3 -3 1\t-+-\t0 1 2 3 4 5 6",
    );
    assert_eq!(certified_composite(&false_positive, &factors).unwrap(), None);
}
