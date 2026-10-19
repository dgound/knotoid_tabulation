//! Deterministic short-template Reidemeister reductions for GC3 TSV rows.
//!
//! This binary calls only the isolated `rules` engine. It does not alter the
//! classifier or the random/breadth-first `gauss_trace` search.

use knotoid::rules::{run_rules, RuleMove, RulesOutcome};
use knotoid::{build_pd, regions, sign_outside, GaussCode};
use std::collections::HashSet;
use std::io::{self, BufRead, BufReader, BufWriter, Write};
use std::path::PathBuf;
use std::time::{Duration, Instant};

#[derive(Debug)]
struct Options {
    input: PathBuf,
    output: Option<PathBuf>,
    cap: Option<usize>,
    budget: usize,
    involution: String,
    time_ms: Option<u64>,
}

fn options() -> Result<Options, String> {
    let mut args = std::env::args().skip(1);
    let input = args.next().ok_or("usage: gauss_rules INPUT.tsv [--cap N] [--budget N] [--involution core4|core8] [--time-ms N] [--output PATH]")?;
    let mut out = Options {
        input: PathBuf::from(input),
        output: None,
        cap: None,
        budget: 512,
        involution: "core4".into(),
        time_ms: None,
    };
    while let Some(flag) = args.next() {
        let value = args.next().ok_or_else(|| format!("{flag} needs a value"))?;
        match flag.as_str() {
            "--cap" => out.cap = Some(value.parse().map_err(|_| "invalid --cap")?),
            "--budget" => out.budget = value.parse().map_err(|_| "invalid --budget")?,
            "--involution" if value == "core4" || value == "core8" => out.involution = value,
            "--involution" => return Err("--involution must be core4 or core8".into()),
            "--time-ms" => out.time_ms = Some(value.parse().map_err(|_| "invalid --time-ms")?),
            "--output" => out.output = Some(PathBuf::from(value)),
            _ => return Err(format!("unknown option {flag}")),
        }
    }
    Ok(out)
}

fn parse_gc3(fields: &[&str], line_no: usize) -> Result<GaussCode, String> {
    if fields.len() < 3 {
        return Err(format!(
            "line {line_no}: expected at least 3 tab-separated GC3 fields"
        ));
    }
    let crossings = fields[0]
        .split_whitespace()
        .map(|x| {
            x.parse::<i32>()
                .map_err(|_| format!("line {line_no}: invalid crossing label {x:?}"))
        })
        .collect::<Result<Vec<_>, _>>()?;
    let signs = fields[1]
        .chars()
        .map(|c| match c {
            '+' => Ok(1),
            '-' => Ok(-1),
            _ => Err(format!("line {line_no}: invalid sign {c:?}")),
        })
        .collect::<Result<Vec<_>, _>>()?;
    let endpoints = fields[2]
        .split_whitespace()
        .map(|x| {
            x.parse::<i32>()
                .map_err(|_| format!("line {line_no}: invalid endpoint {x:?}"))
        })
        .collect::<Result<Vec<_>, _>>()?;
    let n = signs.len();
    if crossings.len() != 2 * n {
        return Err(format!(
            "line {line_no}: crossing visits and signs disagree"
        ));
    }
    let mut seen = vec![[false; 2]; n + 1];
    for &x in &crossings {
        let label = x.unsigned_abs() as usize;
        if label == 0 || label > n || seen[label][usize::from(x > 0)] {
            return Err(format!(
                "line {line_no}: each crossing must occur once over and once under"
            ));
        }
        seen[label][usize::from(x > 0)] = true;
    }
    if seen.iter().skip(1).any(|v| !v[0] || !v[1]) {
        return Err(format!(
            "line {line_no}: crossing labels must be contiguous and complete"
        ));
    }
    if endpoints.is_empty() || endpoints.iter().any(|&x| x < 0 || x as usize > 2 * n) {
        return Err(format!("line {line_no}: invalid exterior arc set"));
    }
    if endpoints.iter().copied().collect::<HashSet<_>>().len() != endpoints.len() {
        return Err(format!(
            "line {line_no}: exterior arc set contains duplicates"
        ));
    }
    if n == 0 && endpoints != [0] {
        return Err(format!(
            "line {line_no}: empty diagram must use exterior arc [0]"
        ));
    }
    let mut next = 1usize;
    let mut opened = HashSet::new();
    for &x in &crossings {
        let label = x.unsigned_abs() as usize;
        if !opened.contains(&label) {
            if label != next {
                return Err(format!(
                    "line {line_no}: crossing labels must follow first-appearance order"
                ));
            }
            opened.insert(label);
            next += 1;
        }
    }
    let gc = GaussCode {
        crossings,
        signs,
        endpoints,
    };
    let regs = regions(&build_pd(&gc));
    let exterior = gc.endpoints.iter().copied().collect::<HashSet<_>>();
    let matches = regs
        .iter()
        .filter(|r| r.iter().map(|x| x.0).collect::<HashSet<_>>() == exterior)
        .count();
    if n > 0 && (regs.len() != n + 1 || matches != 1 || sign_outside(&gc, &regs).is_empty()) {
        return Err(format!("line {line_no}: exterior is not a traced face"));
    }
    Ok(gc)
}

fn output_aliases_input(input: &std::path::Path, output: &std::path::Path) -> bool {
    if let (Ok(a), Ok(b)) = (input.canonicalize(), output.canonicalize()) {
        if a == b {
            return true;
        }
    }
    if let (Ok(a), Ok(b)) = (std::fs::metadata(input), std::fs::metadata(output)) {
        #[cfg(unix)]
        {
            use std::os::unix::fs::MetadataExt;
            if a.dev() == b.dev() && a.ino() == b.ino() {
                return true;
            }
        }
    }
    false
}

fn arr(v: &[i32]) -> String {
    format!(
        "[{}]",
        v.iter()
            .map(ToString::to_string)
            .collect::<Vec<_>>()
            .join(",")
    )
}
fn jgc(gc: &GaussCode) -> String {
    format!(
        "[{},{},{}]",
        arr(&gc.crossings),
        arr(&gc.signs),
        arr(&gc.endpoints)
    )
}
fn pair(p: [i32; 2]) -> String {
    format!("[{},{}]", p[0], p[1])
}

fn move_json(gc: &GaussCode, movement: &RuleMove) -> String {
    match movement {
        RuleMove::RemoveR1 { label } => format!("{{\"kind\":\"remove_r1\",\"args\":{{\"label\":{label}}}}}"),
        RuleMove::RemoveR2 { site } => {
            let labels = site.map(|i| gc.crossings[i as usize]);
            format!("{{\"kind\":\"remove_r2\",\"args\":{{\"site\":{},\"labels\":{}}}}}", arr(site), arr(&labels))
        }
        RuleMove::R3 { where_, triangle } => {
            let w = format!("[{}]", where_.iter().copied().map(pair).collect::<Vec<_>>().join(","));
            let t = format!("[{}]", triangle.iter().map(|(a,b)| pair([*a,*b])).collect::<Vec<_>>().join(","));
            format!("{{\"kind\":\"r3\",\"args\":{{\"where\":{w},\"triangle\":{t}}}}}")
        }
        RuleMove::AddR1 { arc, sign, over } => format!("{{\"kind\":\"add_r1\",\"args\":{{\"arc\":{arc},\"sign\":{sign},\"over\":{over}}}}}"),
        RuleMove::AddR2 { a, b, over, region } => format!("{{\"kind\":\"add_r2\",\"args\":{{\"a\":{},\"b\":{},\"over\":{over},\"region\":{region}}}}}", pair([a.0, a.1]), pair([b.0, b.1])),
    }
}

fn trace_json(
    gc: &GaussCode,
    row: usize,
    cap: usize,
    budget: usize,
    scope: &str,
    outcome: RulesOutcome,
    applications: usize,
    elapsed_ms: u128,
) -> String {
    let (result, terminal, target, template, steps) = match outcome {
        RulesOutcome::Reduced {
            target,
            target_transform,
            template,
            steps,
        } => {
            let terminal = steps
                .last()
                .map(|s| s.after.clone())
                .unwrap_or_else(|| gc.clone());
            let body = steps
                .iter()
                .map(|s| {
                    let movement = move_json(&s.before, &s.movement);
                    format!(
                        "{{\"before\":{},\"after\":{},{} }}",
                        jgc(&s.before),
                        jgc(&s.after),
                        &movement[1..movement.len() - 1]
                    )
                })
                .collect::<Vec<_>>()
                .join(",");
            (
                "reduction_found",
                terminal,
                Some(format!(
                    "{{\"transform\":\"{target_transform}\",\"gcode\":{}}}",
                    jgc(&target)
                )),
                Some(template),
                body,
            )
        }
        RulesOutcome::NoTemplateMatch => ("rule_no_match", gc.clone(), None, None, String::new()),
        RulesOutcome::ApplicationBudgetExceeded => (
            "rule_budget_exhausted",
            gc.clone(),
            None,
            None,
            String::new(),
        ),
        RulesOutcome::TimeBudgetExceeded => {
            ("rule_time_exhausted", gc.clone(), None, None, String::new())
        }
    };
    let target = target.unwrap_or_else(|| "null".into());
    let template = template
        .map(|x| format!("\"{x}\""))
        .unwrap_or_else(|| "null".into());
    format!("{{\"schema\":\"gauss-move-trace-v1\",\"input\":{},\"result\":\"{result}\",\"terminal\":{},\"target\":{target},\"nodes\":{applications},\"max_crossings\":{cap},\"max_nodes\":{budget},\"max_depth\":3,\"involution\":true,\"crossing_decrease\":false,\"steps\":[{steps}],\"row_index\":{},\"symmetry_scope\":\"{scope}\",\"template\":{template},\"template_set\":\"rules-v1\",\"applications\":{applications},\"elapsed_ms\":{elapsed_ms}}}", jgc(gc), jgc(&terminal), row)
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let opts = options().map_err(|e| io::Error::new(io::ErrorKind::InvalidInput, e))?;
    if let Some(path) = &opts.output {
        if output_aliases_input(&opts.input, path) {
            return Err("output path aliases input file".into());
        }
    }
    let input = std::fs::File::open(&opts.input)?;
    let mut output: Box<dyn Write> = match &opts.output {
        Some(path) => Box::new(BufWriter::new(std::fs::File::create(path)?)),
        None => Box::new(BufWriter::new(io::stdout().lock())),
    };
    let mut rows = 0usize;
    for (index, line) in BufReader::new(input).lines().enumerate() {
        let line = line?;
        if line.trim().is_empty() {
            continue;
        }
        rows += 1;
        let fields: Vec<_> = line.split('\t').collect();
        let gc = parse_gc3(&fields, index + 1)?;
        let cap = opts
            .cap
            .map(|n| n.max(gc.signs.len()))
            .unwrap_or(gc.signs.len().saturating_add(2));
        let row_started = Instant::now();
        let deadline = match opts.time_ms {
            Some(ms) => Some(
                row_started
                    .checked_add(Duration::from_millis(ms))
                    .ok_or("--time-ms is too large")?,
            ),
            None => None,
        };
        let result = run_rules(&gc, cap, opts.budget, opts.involution == "core8", deadline);
        writeln!(
            output,
            "{}",
            trace_json(
                &gc,
                index,
                cap,
                opts.budget,
                &opts.involution,
                result.outcome,
                result.applications,
                row_started.elapsed().as_millis()
            )
        )?;
    }
    if rows == 0 {
        return Err("input has no nonempty rows".into());
    }
    output.flush()?;
    Ok(())
}
