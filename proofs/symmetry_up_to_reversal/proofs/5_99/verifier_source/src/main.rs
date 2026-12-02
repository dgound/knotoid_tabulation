//! CLI entry. For now: `knotoid dump <corpus>` emits one JSON record per line
//! matching the Python equivalence harness, so Rust output can be diffed
//! field-by-field against the py2 reference.

mod checkpoint;
mod classification;
mod consolidation;
mod prepare;

use knotoid::*;
use std::ffi::OsStr;
use std::io::{BufRead, BufReader, Write};

fn esc(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\t' => out.push_str("\\t"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            c if (c as u32) < 0x20 => out.push_str(&format!("\\u{:04x}", c as u32)),
            c => out.push(c),
        }
    }
    out
}

fn jlist(v: &[i32]) -> String {
    let parts: Vec<String> = v.iter().map(|x| x.to_string()).collect();
    format!("[{}]", parts.join(","))
}

fn jgcode(gc: &GaussCode) -> String {
    format!(
        "[{},{},{}]",
        jlist(&gc.crossings),
        jlist(&gc.signs),
        jlist(&gc.endpoints)
    )
}

fn jpd(pd: &[[i32; 4]]) -> String {
    let rows: Vec<String> = pd
        .iter()
        .map(|r| format!("[{},{},{},{}]", r[0], r[1], r[2], r[3]))
        .collect();
    format!("[{}]", rows.join(","))
}

fn jregion(r: &Region) -> String {
    let cells: Vec<String> = r.iter().map(|&(a, s)| format!("[{},{}]", a, s)).collect();
    format!("[{}]", cells.join(","))
}

fn jregions(rs: &[Region]) -> String {
    let parts: Vec<String> = rs.iter().map(jregion).collect();
    format!("[{}]", parts.join(","))
}

fn dump(corpus: &str) {
    let f = std::fs::File::open(corpus).expect("open corpus");
    let reader = BufReader::new(f);
    let stdout = std::io::stdout();
    let mut out = std::io::BufWriter::new(stdout.lock());
    let mut idx = 0;
    for line in reader.lines() {
        let line = line.unwrap();
        if line.trim().is_empty() {
            continue;
        }
        let gc = GaussCode::parse(&line);
        let pd = build_pd(&gc);
        let regs = regions(&pd);

        let mut fields: Vec<String> = Vec::new();
        fields.push(format!("\"gcodestr\":\"{}\"", esc(&line)));
        fields.push(format!("\"gcode\":{}", jgcode(&gc)));
        fields.push(format!("\"roundtrip\":\"{}\"", esc(&gc.format())));
        fields.push(format!("\"pd\":{}", jpd(&pd)));
        fields.push(format!("\"regions\":{}", jregions(&regs)));
        fields.push(format!("\"mirror\":{}", jgcode(&mirror(&gc))));
        fields.push(format!("\"change_sign\":{}", jgcode(&change_sign(&gc))));
        fields.push(format!("\"reverse\":{}", jgcode(&reverse_direction(&gc))));
        fields.push(format!("\"mir_sym\":{}", jgcode(&mir_sym(&gc))));
        fields.push(format!(
            "\"sign_outside\":{}",
            jregion(&sign_outside(&gc, &regs))
        ));
        fields.push(format!("\"cmp_self\":{}", compare_gc(&gc, &gc)));
        fields.push(format!("\"cmp_mirror\":{}", compare_gc(&gc, &mirror(&gc))));
        fields.push(format!(
            "\"cmp_reverse\":{}",
            compare_gc(&gc, &reverse_direction(&gc))
        ));

        // ---- Phase 2a: move discovery / R1 removal / composite ----
        let r1 = search_r1(&gc, &regs); // numeric-sorted (used by remove_R1_all)
                                        // The harness canonicalizes a set by sorting on each element's JSON
                                        // string, so the search_R1 field must be string-sorted to match.
        let mut r1_str = r1.clone();
        r1_str.sort_by(|a, b| a.to_string().cmp(&b.to_string()));
        fields.push(format!("\"search_R1\":{}", jlist(&r1_str)));
        let r2 = search_r2(&gc, &r1, &regs);
        fields.push(format!("\"search_R2\":{}", jpd(&r2)));
        // remove_R1_all: [[loop, result_gc], ...] over sorted R1 loops
        let mut rr1: Vec<String> = Vec::new();
        for &lp in &r1 {
            rr1.push(format!("[{},{}]", lp, jgcode(&remove_r1(&gc, lp))));
        }
        fields.push(format!("\"remove_R1_all\":[{}]", rr1.join(",")));
        fields.push(format!(
            "\"is_composite\":{}",
            if is_composite(&gc, &regs) {
                "true"
            } else {
                "false"
            }
        ));

        // ---- Phase 2b: remove_R2, add_R1 ----
        let out_reg = sign_outside(&gc, &regs);
        let mut rr2: Vec<String> = Vec::new();
        for x in &r2 {
            let res = remove_r2(&gc, x, &regs, &out_reg);
            rr2.push(format!(
                "[[{},{},{},{}],{}]",
                x[0],
                x[1],
                x[2],
                x[3],
                jgcode(&res)
            ));
        }
        fields.push(format!("\"remove_R2_all\":[{}]", rr2.join(",")));

        let mut ar1: Vec<String> = Vec::new();
        for arc in [0, 1] {
            for sgn in [1, -1] {
                for ov in [0, 1] {
                    let res = add_r1(&gc, &regs, (arc, 1), sgn, ov);
                    ar1.push(format!("[{},{},{},{}]", arc, sgn, ov, jgcode(&res)));
                }
            }
        }
        fields.push(format!("\"add_R1_samples\":[{}]", ar1.join(",")));

        // ---- Phase 2c: find_R3, apply_R3 ----
        let (cr, tri) = find_r3(&gc, &regs);
        let cr_json: Vec<String> = cr
            .iter()
            .map(|temp| {
                let pairs: Vec<String> = temp
                    .iter()
                    .map(|p| format!("[{},{}]", p[0], p[1]))
                    .collect();
                format!("[{}]", pairs.join(","))
            })
            .collect();
        fields.push(format!(
            "\"find_R3\":[[{}],{}]",
            cr_json.join(","),
            jregions(&tri)
        ));
        let mut ar3: Vec<String> = Vec::new();
        for i in 0..cr.len() {
            let res = apply_r3(&gc, &cr[i], &tri[i], &regs);
            ar3.push(format!("[{},{}]", i, jgcode(&res)));
        }
        fields.push(format!("\"apply_R3_all\":[{}]", ar3.join(",")));

        // ---- Phase 3: add_R2 ----
        let out_reg2 = sign_outside(&gc, &regs);
        let mut combos: Vec<((i32, i32), (i32, i32))> = Vec::new();
        for x in &regs {
            for i in 0..x.len() {
                for j in (i + 1)..x.len() {
                    if x[i].0 != x[j].0 || x[i].1 != x[j].1 {
                        combos.push((x[i], x[j]));
                    }
                }
            }
        }
        let mut ar2: Vec<String> = Vec::new();
        for (c0, c1) in &combos {
            for over in [0, 1] {
                for region in [0, 1] {
                    let res = add_r2(&gc, &out_reg2, c0.0, c0.1, c1.0, c1.1, over, region);
                    ar2.push(format!(
                        "[{},{},{},{},{},{},{}]",
                        c0.0,
                        c0.1,
                        c1.0,
                        c1.1,
                        over,
                        region,
                        jgcode(&res)
                    ));
                }
            }
        }
        fields.push(format!("\"add_R2_samples\":[{}]", ar2.join(",")));

        writeln!(out, "{{\"i\":{},\"r\":{{{}}}}}", idx, fields.join(",")).unwrap();
        idx += 1;
    }
}

// ---- Phase 5: classification (part_tree + round loop) ----

fn parse_line(line: &str) -> Option<(String, String, String)> {
    let cols: Vec<&str> = line.split('\t').collect();
    if cols.len() == 6 {
        let gc = cols[0..3].join("\t");
        let p = format!("{}|{}", cols[3], cols[4]);
        Some((gc, p, cols[5].to_string()))
    } else if cols.len() == 5 {
        let gc = cols[0..3].join("\t");
        Some((gc, cols[3].to_string(), cols[4].to_string()))
    } else {
        None
    }
}

fn configured_worker_count(value: Option<&OsStr>, available_cores: usize) -> Result<usize, String> {
    match value {
        None => Ok(available_cores.saturating_sub(2).max(1)),
        Some(value) => {
            let text = value
                .to_str()
                .ok_or_else(|| "RAYON_NUM_THREADS must be a positive Unicode integer".to_string())?;
            let count = text
                .parse::<usize>()
                .map_err(|_| "RAYON_NUM_THREADS must be a positive integer".to_string())?;
            if count == 0 {
                return Err("RAYON_NUM_THREADS must be greater than zero".to_string());
            }
            Ok(count)
        }
    }
}

fn main() {
    // Honor an explicit Rayon worker count for bounded runs. If unset, retain
    // the historical (available cores - 2) policy.
    let cores = std::thread::available_parallelism()
        .map(|n| n.get())
        .unwrap_or(4);
    let threads = match configured_worker_count(std::env::var_os("RAYON_NUM_THREADS").as_deref(), cores) {
        Ok(count) => count,
        Err(err) => {
            eprintln!("error: {err}");
            std::process::exit(2);
        }
    };
    if let Err(err) = rayon::ThreadPoolBuilder::new()
        .num_threads(threads)
        .build_global()
    {
        eprintln!("error: could not initialize Rayon with {threads} threads: {err}");
        std::process::exit(2);
    }
    let actual_threads = rayon::current_num_threads();
    eprintln!("Parallelism: {actual_threads} threads ({cores} available cores)");

    let args: Vec<String> = std::env::args().collect();
    match args.get(1).map(|s| s.as_str()) {
        Some("dump") => {
            let corpus = args.get(2).expect("usage: knotoid dump <corpus>");
            dump(corpus);
        }
        Some("prepare") => {
            if let Err(e) = prepare::run(&args[1..]) {
                eprintln!("error: {e}");
                std::process::exit(2);
            }
        }
        Some("classify") | Some("classifydet") => {
            if let Err(e) = classification::run(&args[1..]) {
                eprintln!("error: {e}");
                std::process::exit(2);
            }
        }
        Some("isprime") => {
            // isprime <file> <depth> <trials>: for each 5-col line, run is_prime
            // <trials> times with varying seeds; print "<status> <true_count>/<trials> <gcstr>"
            let path = args.get(2).expect("file");
            let depth: i32 = args.get(3).expect("depth").parse().unwrap();
            let trials: u64 = args.get(4).map(|s| s.parse().unwrap()).unwrap_or(20);
            let text = std::fs::read_to_string(path).expect("read");
            for line in text.lines() {
                let (gc, _p, status) = match parse_line(line) {
                    Some(t) => t,
                    None => continue,
                };
                let g = GaussCode::parse(&gc);
                let mut t = 0;
                for s in 0..trials {
                    let mut rng = Rng::new(1000 + s);
                    if is_prime(&g, 5, depth, &mut rng, false) {
                        t += 1;
                    }
                }
                println!("{}\tno_reduction_found={}/{}\t{}", status, t, trials, gc);
            }
        }
        Some("isprimedet") => {
            // isprimedet <file> <max_extra> <max_nodes>
            let path = args.get(2).expect("file");
            let max_extra: usize = args.get(3).map(|s| s.parse().unwrap()).unwrap_or(0);
            let max_nodes: usize = args.get(4).map(|s| s.parse().unwrap()).unwrap_or(200000);
            let text = std::fs::read_to_string(path).expect("read");
            for line in text.lines() {
                let (gc, _p, status) = match parse_line(line) {
                    Some(t) => t,
                    None => continue,
                };
                let g = GaussCode::parse(&gc);
                let result = search_deterministic(&g, max_extra, max_nodes, false, None);
                println!("{}\t{:?}\t{}", status, result.outcome, gc);
            }
        }
        _ => {
            eprintln!("usage: knotoid dump <corpus> | prepare <six-column-input.tsv> <output-dir> | classify <file> <depth> <crossings> [seed] [--complete-through N] [--rules-budget N] [--rules-only] | classifydet <file> <extra> <nodes> [inv] [--complete-through N] | isprime <file> <depth> <trials> | isprimedet <file> <max_extra> <max_nodes>");
            std::process::exit(2);
        }
    }
}

#[cfg(test)]
mod worker_count_tests {
    use super::configured_worker_count;
    use std::ffi::OsStr;

    #[test]
    fn explicit_rayon_thread_count_is_validated_and_default_is_preserved() {
        assert_eq!(configured_worker_count(None, 16), Ok(14));
        assert_eq!(configured_worker_count(Some(OsStr::new("1")), 16), Ok(1));
        assert!(configured_worker_count(Some(OsStr::new("0")), 16).is_err());
        assert!(configured_worker_count(Some(OsStr::new("invalid")), 16).is_err());
    }
}
