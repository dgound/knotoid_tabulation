use knotoid::{sphere, GaussCode};
use rayon::prelude::*;
use std::collections::HashMap;
use std::env;
use std::fs::{self, File};
use std::io::{BufRead, BufReader, BufWriter, Write};
use std::path::PathBuf;

const BATCH: usize = 4096;

fn parse_sphere_line(line: &str) -> Result<GaussCode, String> {
    let fields = line.trim_end_matches(['\r', '\n']).split('\t').collect::<Vec<_>>();
    if fields.len() != 2 { return Err(format!("expected two tab-separated fields, got {}", fields.len())); }
    let crossings = fields[0].split_whitespace().map(|s| s.parse::<i32>().map_err(|e| e.to_string())).collect::<Result<Vec<_>,_>>()?;
    let signs = fields[1].chars().map(|c| match c { '+' => Ok(1), '-' => Ok(-1), _ => Err(format!("invalid crossing sign {c:?}")) }).collect::<Result<Vec<_>,_>>()?;
    let gc = GaussCode { crossings, signs, endpoints: vec![] };
    sphere::validate(&gc)?;
    Ok(gc)
}

fn code_key(gc: &GaussCode) -> String {
    let visits = gc.crossings.iter().map(i32::to_string).collect::<Vec<_>>().join(" ");
    let signs = gc.signs.iter().map(|&s| if s == 1 { '+' } else { '-' }).collect::<String>();
    format!("{visits}\t{signs}")
}

fn code_fields(gc: &GaussCode) -> (String, String, String) {
    let visits = gc.crossings.iter().map(i32::to_string).collect::<Vec<_>>().join(" ");
    let signs = gc.signs.iter().map(|&s| if s == 1 { '+' } else { '-' }).collect::<String>();
    let tail = gc.endpoints.iter().map(i32::to_string).collect::<Vec<_>>().join(" ");
    (visits, signs, tail)
}

fn trace_reduction(gc: &GaussCode) -> Result<(GaussCode, Vec<String>), String> {
    let mut current = sphere::canonical(gc);
    let mut trace = Vec::new();
    loop {
        let before = current.crossings.len();
        if let Some(label) = sphere::search_r1(&current).into_iter().min() {
            current = sphere::apply_move(&current, &sphere::Move::RemoveR1(label));
            if current.crossings.len() >= before { return Err("R1 did not lower crossing count".into()); }
            trace.push(format!("r1:{label}"));
            continue;
        }
        if let Some(site) = sphere::search_r2(&current).into_iter().min() {
            current = sphere::apply_move(&current, &sphere::Move::RemoveR2(site));
            if current.crossings.len() >= before { return Err("R2 did not lower crossing count".into()); }
            trace.push(format!("r2:{},{},{},{}", site[0], site[1], site[2], site[3]));
            continue;
        }
        break;
    }
    Ok((current, trace))
}

fn least_symmetry(gc: &GaussCode) -> (&'static str, GaussCode) {
    let mut images = sphere::symmetry_images(gc, true).into_iter();
    let mut best = images.next().expect("identity image");
    for candidate in images {
        if sphere::compare(&candidate.1, &best.1) == 1 { best = candidate; }
    }
    best
}

fn replay(raw: &GaussCode, trace: &str) -> Result<GaussCode, String> {
    let mut current = sphere::canonical(raw);
    let steps = trace.split(';').collect::<Vec<_>>();
    if steps.is_empty() || !steps.last().unwrap().starts_with("sym:") || steps.iter().filter(|s| s.starts_with("sym:")).count() != 1 {
        return Err("trace must end with exactly one symmetry step".into());
    }
    for step in &steps[..steps.len() - 1] {
        if let Some(label) = step.strip_prefix("r1:") {
            let label = label.parse().map_err(|e: std::num::ParseIntError| e.to_string())?;
            if !sphere::search_r1(&current).contains(&label) { return Err(format!("illegal R1 trace label {label}")); }
            current = sphere::apply_move(&current, &sphere::Move::RemoveR1(label));
        } else if let Some(site) = step.strip_prefix("r2:") {
            let values = site.split(',').map(|s| s.parse::<i32>().map_err(|e| e.to_string())).collect::<Result<Vec<_>,_>>()?;
            if values.len() != 4 { return Err("R2 trace site must have four entries".into()); }
            let site = [values[0], values[1], values[2], values[3]];
            if !sphere::search_r2(&current).contains(&site) { return Err(format!("illegal R2 trace site {site:?}")); }
            current = sphere::apply_move(&current, &sphere::Move::RemoveR2(site));
        } else { return Err(format!("unknown reduction trace step {step}")); }
    }
    let sym = steps.last().unwrap().strip_prefix("sym:").unwrap();
    sphere::symmetry_images(&current, true).into_iter().find(|(name, _)| *name == sym).map(|(_, gc)| gc).ok_or_else(|| format!("unknown symmetry {sym}"))
}

fn parse_args() -> Result<(PathBuf, PathBuf, usize, usize), String> {
    let mut args = env::args().skip(1);
    let mut input = None; let mut out_dir = None; let mut max_crossings = usize::MAX; let mut batch = BATCH;
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--input" => input = args.next().map(PathBuf::from),
            "--out-dir" => out_dir = args.next().map(PathBuf::from),
            "--max-crossings" => max_crossings = args.next().ok_or("missing --max-crossings value")?.parse().map_err(|e: std::num::ParseIntError| e.to_string())?,
            "--batch-size" => batch = args.next().ok_or("missing --batch-size value")?.parse().map_err(|e: std::num::ParseIntError| e.to_string())?,
            "--help" | "-h" => return Err("usage: sphere_prepare --input RAW.tsv --out-dir DIR [--max-crossings N] [--batch-size N]".into()),
            _ => return Err(format!("unknown argument {arg}")),
        }
    }
    if batch == 0 { return Err("batch size must be positive".into()); }
    Ok((input.ok_or("missing --input")?, out_dir.ok_or("missing --out-dir")?, max_crossings, batch))
}

fn run() -> Result<(), String> {
    let (input, out_dir, max_crossings, batch_size) = parse_args()?;
    fs::create_dir_all(&out_dir).map_err(|e| e.to_string())?;
    let target_path = out_dir.join("targets.tsv");
    let map_path = out_dir.join("source_map.tsv");
    if target_path.exists() || map_path.exists() { return Err("output targets.tsv or source_map.tsv already exists; use a fresh directory".into()); }
    let mut targets = BufWriter::new(File::create(&target_path).map_err(|e| e.to_string())?);
    let mut source_map = BufWriter::new(File::create(&map_path).map_err(|e| e.to_string())?);
    writeln!(targets, "id\tvisits\tsigns\taux_tail_arcs").map_err(|e| e.to_string())?;
    writeln!(source_map, "source_row\ttarget_id\ttrace").map_err(|e| e.to_string())?;

    let empty = GaussCode { crossings: vec![], signs: vec![], endpoints: vec![0] };
    let mut target_codes = vec![empty.clone()];
    let mut ids = HashMap::new();
    ids.insert(code_key(&empty), 0usize);
    let (v, s, a) = code_fields(&empty);
    writeln!(targets, "S000000000\t{v}\t{s}\t{a}").map_err(|e| e.to_string())?;

    let file = File::open(&input).map_err(|e| format!("cannot open {}: {e}", input.display()))?;
    let mut reader = BufReader::new(file);
    let mut line = String::new(); let mut source_rows = 0usize; let mut selected_rows = 0usize; let mut targets_count = 1usize;
    let mut eof = false;
    loop {
        let mut batch = Vec::<(usize, String)>::with_capacity(batch_size);
        while batch.len() < batch_size {
            line.clear();
            let n = reader.read_line(&mut line).map_err(|e| e.to_string())?;
            if n == 0 { eof = true; break; }
            source_rows += 1;
            let crossing_count = line.split('\t').next().unwrap_or("").split_whitespace().count() / 2;
            if crossing_count <= max_crossings {
                selected_rows += 1;
                batch.push((source_rows, line.trim_end_matches(['\r','\n']).to_string()));
            }
        }
        if batch.is_empty() { if eof { break; } else { continue; } }
        let reduced = batch.par_iter().map(|(row, text)| -> Result<(usize, GaussCode, String), String> {
            let input_gc = parse_sphere_line(text).map_err(|e| format!("raw row {row}: {e}"))?;
            let (r, mut steps) = trace_reduction(&input_gc).map_err(|e| format!("raw row {row}: {e}"))?;
            let (sym, final_gc) = least_symmetry(&r);
            steps.push(format!("sym:{sym}"));
            let replayed = replay(&input_gc, &steps.join(";"))?;
            if sphere::compare(&replayed, &final_gc) != 0 { return Err(format!("raw row {row}: trace replay differs from target")); }
            Ok((*row, final_gc, steps.join(";")))
        }).collect::<Vec<_>>();
        for result in reduced {
            let (row, gc, trace) = result?;
            let key = code_key(&gc);
            let id = if let Some(&id) = ids.get(&key) { id } else {
                let id = targets_count; targets_count += 1; ids.insert(key, id); target_codes.push(gc.clone());
                let (v, s, a) = code_fields(&gc);
                writeln!(targets, "S{id:09}\t{v}\t{s}\t{a}").map_err(|e| e.to_string())?;
                id
            };
            writeln!(source_map, "{row}\tS{id:09}\t{trace}").map_err(|e| e.to_string())?;
        }
        targets.flush().map_err(|e| e.to_string())?;
        source_map.flush().map_err(|e| e.to_string())?;
        eprintln!("processed source rows={source_rows}, selected rows={selected_rows}, targets including zero={targets_count}");
        if eof { break; }
    }
    eprintln!("complete: source rows={source_rows}, selected rows={selected_rows}, target count including zero={targets_count}");
    Ok(())
}

fn main() {
    if let Err(e) = run() { eprintln!("sphere_prepare: {e}"); std::process::exit(2); }
}
