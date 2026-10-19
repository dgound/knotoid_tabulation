//! Bounded input preparation for the unified classifier. This is an input
//! phase of that classifier: it only applies explicit decreasing R1/R2 moves
//! and permitted symmetries, and retains a replay trace for every source row.
use crate::consolidation::symmetry_images;
use knotoid::{build_pd, compare_gc, remove_r1, remove_r2, regions, search_r1, search_r2, sign_outside, GaussCode};
use rustc_hash::FxHashMap;
use rayon::prelude::*;
use std::fs::{self, File};
use std::io::{BufRead, BufReader, BufWriter, Write};
use std::path::Path;

const BATCH: usize = 4096;

#[derive(Clone)]
struct Source {
    row: u64,
    gc: GaussCode,
    key: String,
}
struct Reduced { row: u64, key: String, target: String, trace: String }

fn canonical(gc: &GaussCode) -> (GaussCode, &'static str) {
    symmetry_images(gc, true)
        .into_iter()
        .min_by(|(na,a),(nb,b)| {
            match compare_gc(a,b) {
                1 => std::cmp::Ordering::Less,
                -1 => std::cmp::Ordering::Greater,
                _ => a.format().cmp(&b.format()).then_with(|| na.cmp(nb)),
            }
        }).map(|(name, image)| (image, name)).expect("identity symmetry")
}

fn reduce(source: Source) -> Result<Reduced, String> {
    let mut gc = source.gc;
    let mut trace = String::new();
    loop {
        let regs = regions(&build_pd(&gc));
        if regs.is_empty() && !gc.crossings.is_empty() {
            return Err(format!("row {}: invalid planar diagram", source.row));
        }
        let r1 = search_r1(&gc, &regs);
        let r2 = search_r2(&gc, &r1, &regs);
        let (next, step) = if let Some(label)=r1.first() {
            (remove_r1(&gc,*label),format!("R1:{label}"))
        } else if !r2.is_empty() {
            let mut moves=r2;
            moves.sort_unstable();
            let m=&moves[0];
            let outside=sign_outside(&gc,&regs);
            (remove_r2(&gc,m,&regs,&outside),format!("R2:{},{},{},{}",m[0],m[1],m[2],m[3]))
        } else { break };
        if next.crossings.len() >= gc.crossings.len() {
            return Err(format!("row {}: decreasing move did not lower crossing count", source.row));
        }
        gc = next;
        if !trace.is_empty(){trace.push('|')} trace.push_str(&step);
    }
    let (gc,sym)=canonical(&gc);
    if !trace.is_empty(){trace.push('|')} trace.push_str(&format!("S:{sym}"));
    Ok(Reduced { row: source.row, key: source.key, target: gc.format(), trace })
}

#[derive(Default)] struct Dsu { p: Vec<usize>, sz: Vec<usize> }
impl Dsu {
    fn add(&mut self) -> usize { let i=self.p.len(); self.p.push(i); self.sz.push(1); i }
    fn root(&mut self, x:usize)->usize { if self.p[x]!=x { self.p[x]=self.root(self.p[x]); } self.p[x] }
    fn join(&mut self,a:usize,b:usize) { let(mut a,mut b)=(self.root(a),self.root(b)); if a==b{return} if self.sz[a]<self.sz[b]{std::mem::swap(&mut a,&mut b)} self.p[b]=a;self.sz[a]+=self.sz[b]; }
}

fn parse_source(line: &str, row: u64) -> Result<Source,String> {
    let cols: Vec<_> = line.split('\t').collect();
    if cols.len()!=6 { return Err(format!("row {row}: expected six TSV columns, found {}",cols.len())); }
    if !cols[5].is_empty() { return Err(format!("row {row}: source error field is nonempty: {}",cols[5])); }
    let text=cols[..3].join("\t");
    let gc=std::panic::catch_unwind(|| GaussCode::parse(&text)).map_err(|_|format!("row {row}: malformed Gauss code"))?;
    let n=gc.signs.len();
    if gc.crossings.len()!=2*n || gc.endpoints.is_empty() || gc.endpoints.iter().any(|&x| x<0 || x>2*n as i32)
        || cols[1].chars().any(|c| c!='+' && c!='-') {
        return Err(format!("row {row}: malformed crossing/sign/endpoint fields"));
    }
    let mut seen=vec![0u8;n+1];
    for &v in &gc.crossings { let k=v.unsigned_abs() as usize; if k==0 || k>n {return Err(format!("row {row}: crossing label out of range"));} let bit=if v>0{1}else{2}; if seen[k]&bit!=0{return Err(format!("row {row}: each crossing must occur once over and once under"));} seen[k]|=bit; }
    if seen[1..].iter().any(|&x|x!=3) {return Err(format!("row {row}: each crossing must occur once over and once under"));}
    if cols[3].is_empty() || cols[4].is_empty() {return Err(format!("row {row}: invariant fields must be nonempty"));}
    if n>0 && sign_outside(&gc,&regions(&build_pd(&gc))).is_empty() {return Err(format!("row {row}: exterior arcs do not identify a planar region"));}
    Ok(Source{row,gc,key:format!("{}\t{}",cols[3],cols[4])})
}

/// `prepare <input.tsv> <output-dir> [--involution|--no-involution]`.
/// Produces candidates.tsv, source_map.tsv, partitions.tsv, and preparation.json.
pub fn run(args:&[String])->Result<(),String>{
    if args.len()!=3 { return Err("usage: knotoid prepare <six-column-input.tsv> <output-dir>".into()); }
    let input=Path::new(&args[1]); let out=Path::new(&args[2]);
    fs::create_dir_all(out).map_err(|e|e.to_string())?;
    for name in ["candidates.tsv","source_map.tsv","partitions.tsv","targets.tsv","preparation.json"] {
        if out.join(name).exists() {return Err(format!("refusing to overwrite existing {}",out.join(name).display()));}
    }
    let f=File::open(input).map_err(|e|format!("open input: {e}"))?;
    let mut reader=BufReader::new(f); let mut header=String::new(); reader.read_line(&mut header).map_err(|e|e.to_string())?;
    if header.trim_end_matches(['\r','\n'])!="gauss_code\tcrossing_signs\texterior_arcs\tloop_arrow_polynomial\tdbc_jones\terror" { return Err("unexpected six-column input header".into()); }
    let tmp=out.join("source_map.raw.tmp");
    let mut rawmap=BufWriter::new(File::create(&tmp).map_err(|e|e.to_string())?);
    let mut key_ids:FxHashMap<String,usize>=FxHashMap::default(); let mut keys:Vec<String>=Vec::new();
    let mut target_ids:FxHashMap<String,usize>=FxHashMap::default(); let mut targets:Vec<String>=Vec::new();
    let mut target_keys:Vec<Vec<usize>>=Vec::new(); let mut dsu=Dsu::default();
    // The zero-crossing object is restored explicitly. Its invariant partition
    // is connected only through actual source reductions reaching this target.
    let empty=GaussCode{crossings:vec![],signs:vec![],endpoints:vec![0]}.format();
    let empty_id=0usize; target_ids.insert(empty.clone(),empty_id); targets.push(empty); target_keys.push(Vec::new());
    // Verified crossing-free invariant key (loop-arrow 1, DBC v).
    let empty_key="+ 1\t+ v".to_owned();
    let empty_pid=dsu.add(); key_ids.insert(empty_key.clone(),empty_pid); keys.push(empty_key); target_keys[empty_id].push(empty_pid);
    let mut count=0u64; let mut buf=String::new(); let mut batch:Vec<Source>=Vec::with_capacity(BATCH);
    loop {
        buf.clear(); let n=reader.read_line(&mut buf).map_err(|e|e.to_string())?; if n==0 {break}
        let line=buf.trim_end_matches(['\r','\n']); if line.is_empty(){return Err(format!("row {}: blank line",count+1));}
        count+=1; batch.push(parse_source(line,count)?);
        if batch.len()==BATCH {
            process_batch(&mut batch,&mut rawmap,&mut key_ids,&mut keys,&mut target_ids,&mut targets,&mut target_keys,&mut dsu)?;
            if count%100_000 < BATCH as u64 { eprintln!("prepared {count} rows; {} targets, {} invariant keys",targets.len(),keys.len()); }
        }
    }
    if !batch.is_empty(){process_batch(&mut batch,&mut rawmap,&mut key_ids,&mut keys,&mut target_ids,&mut targets,&mut target_keys,&mut dsu)?;}
    rawmap.flush().map_err(|e|e.to_string())?; drop(rawmap);
    // Every exact target reached from distinct invariant keys certifies those
    // keys lie in one partition orbit; equal polynomials alone never join.
    for pids in &target_keys { if let Some((&first,rest))=pids.split_first(){for &other in rest{dsu.join(first,other);}} }
    let mut root_labels:FxHashMap<usize,usize>=FxHashMap::default();
    let mut key_label=vec![0usize;keys.len()];
    for i in 0..keys.len(){let root=dsu.root(i);let next=root_labels.len();let id=*root_labels.entry(root).or_insert(next);key_label[i]=id;}
    let mut part_out=BufWriter::new(File::create(out.join("partitions.tsv")).map_err(|e|e.to_string())?);
    writeln!(part_out,"partition_id\tloop_arrow_polynomial\tdbc_jones").map_err(|e|e.to_string())?;
    for (i,key) in keys.iter().enumerate(){let(a,b)=key.split_once('\t').unwrap_or((key.as_str(),""));writeln!(part_out,"{}\t{}\t{}",key_label[i],a,b).map_err(|e|e.to_string())?;}
    part_out.flush().map_err(|e|e.to_string())?;
    let mut candidates=BufWriter::new(File::create(out.join("candidates.tsv")).map_err(|e|e.to_string())?);
    let mut target_out=BufWriter::new(File::create(out.join("targets.tsv")).map_err(|e|e.to_string())?);
    writeln!(target_out,"target_id\tgauss_code\tcrossing_signs\texterior_arcs\tpartition_id").map_err(|e|e.to_string())?;
    for (i,target) in targets.iter().enumerate(){
        if target_keys[i].is_empty(){continue}
        let label=key_label[target_keys[i][0]];
        let code=if target=="empty_diagram" {"\t\t0".to_string()} else {target.clone()};
        writeln!(candidates,"{}\t{}\tcandidate_prime",code,label).map_err(|e|e.to_string())?;
        writeln!(target_out,"{}\t{}\t{}",i,code,label).map_err(|e|e.to_string())?;
    }
    candidates.flush().map_err(|e|e.to_string())?; target_out.flush().map_err(|e|e.to_string())?;
    let mut map_out=BufWriter::new(File::create(out.join("source_map.tsv")).map_err(|e|e.to_string())?);
    writeln!(map_out,"source_row\tpartition_id\ttarget_id\treduction_trace").map_err(|e|e.to_string())?;
    writeln!(map_out,"0\t{}\t0\tS:identity",key_label[empty_pid]).map_err(|e|e.to_string())?;
    let raw=BufReader::new(File::open(&tmp).map_err(|e|e.to_string())?);
    for line in raw.lines(){let line=line.map_err(|e|e.to_string())?;let c:Vec<_>=line.splitn(4,'\t').collect();if c.len()!=4{return Err("corrupt temporary source map".into())}let pid:usize=c[1].parse().map_err(|_|"bad temp partition id")?;writeln!(map_out,"{}\t{}\t{}\t{}",c[0],key_label[pid],c[2],c[3]).map_err(|e|e.to_string())?;}
    map_out.flush().map_err(|e|e.to_string())?; drop(map_out); fs::remove_file(&tmp).map_err(|e|e.to_string())?;
    let mut meta=BufWriter::new(File::create(out.join("preparation.json")).map_err(|e|e.to_string())?);
    writeln!(meta,"{{\"input\":\"{}\",\"source_rows\":{},\"target_orbits\":{},\"partition_keys\":{},\"involution\":true,\"reduction\":\"greedy_decreasing_R1_R2_then_permitted_symmetry\",\"trace_format\":\"R1:label|R2:i,j,k,l|S:permitted-name\",\"conceptual_empty_target_id\":0,\"conceptual_empty_invariants\":\"+ 1 / + v\",\"candidate_inventory_header\":false}}",input.display().to_string().replace('\\',"\\\\").replace('"',"\\\""),count,targets.len(),keys.len()).map_err(|e|e.to_string())?;
    Ok(())
}

#[allow(clippy::too_many_arguments)]
fn process_batch(batch:&mut Vec<Source>, rawmap:&mut BufWriter<File>, key_ids:&mut FxHashMap<String,usize>,keys:&mut Vec<String>,target_ids:&mut FxHashMap<String,usize>,targets:&mut Vec<String>,target_keys:&mut Vec<Vec<usize>>,dsu:&mut Dsu)->Result<(),String>{
    let reduced:Vec<Result<Reduced,String>>=batch.par_iter().cloned().map(reduce).collect(); batch.clear();
    for item in reduced {let r=item?; let pid=if let Some(&id)=key_ids.get(&r.key){id}else{let id=dsu.add();keys.push(r.key.clone());key_ids.insert(r.key.clone(),id);id};let tid=if let Some(&id)=target_ids.get(&r.target){id}else{let id=targets.len();targets.push(r.target.clone());target_keys.push(Vec::new());target_ids.insert(r.target.clone(),id);id}; if !target_keys[tid].contains(&pid){target_keys[tid].push(pid);} writeln!(rawmap,"{}\t{}\t{}\t{}",r.row,pid,tid,r.trace).map_err(|e|e.to_string())?; }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    fn replay(src:&GaussCode, trace:&str)->GaussCode {
        let mut gc=src.clone();
        for op in trace.split('|') {
            if let Some(x)=op.strip_prefix("R1:") {let label:i32=x.parse().unwrap();let regs=regions(&build_pd(&gc));assert!(search_r1(&gc,&regs).contains(&label));gc=remove_r1(&gc,label);}
            else if let Some(x)=op.strip_prefix("R2:") {let v:Vec<i32>=x.split(',').map(|x|x.parse().unwrap()).collect();let m:[i32;4]=v.try_into().unwrap();let regs=regions(&build_pd(&gc));let r1=search_r1(&gc,&regs);assert!(search_r2(&gc,&r1,&regs).contains(&m));let out=sign_outside(&gc,&regs);gc=remove_r2(&gc,&m,&regs,&out);}
            else if let Some(name)=op.strip_prefix("S:") {let(expected,chosen)=canonical(&gc);assert_eq!(chosen,name);gc=expected;}
            else {panic!("unknown trace op {op}")}
        }
        gc
    }
    #[test]
    fn r1_trace_replays_to_empty() {
        let gc=GaussCode::parse("-1 1\t-\t0 1 2");
        let reduced=reduce(Source{row:1,gc:gc.clone(),key:"A\tB".into()}).unwrap();
        assert!(reduced.trace.contains("R1:"));
        assert_eq!(replay(&gc,&reduced.trace).format(),"empty_diagram");
    }
    #[test]
    fn r2_trace_replays_to_target() {
        let symbols=[1,-1,2,-2];
        let mut found=None;
        for a in 0..4 {for b in 0..4 {if b==a{continue} for c in 0..4 {if c==a||c==b{continue} let d=6-a-b-c;let word=[symbols[a],symbols[b],symbols[c],symbols[d]];
            for signs in [[1,1],[1,-1],[-1,1],[-1,-1]] {let mut base=GaussCode{crossings:word.to_vec(),signs:signs.to_vec(),endpoints:vec![]};let regs=regions(&build_pd(&base));
                for reg in &regs {let mut ends:Vec<i32>=reg.iter().map(|x|x.0).collect();ends.sort_unstable();ends.dedup();base.endpoints=ends.clone();let r1=search_r1(&base,&regs);if r1.is_empty()&&!search_r2(&base,&r1,&regs).is_empty(){found=Some(base.clone());break}}
                if found.is_some(){break}
            } if found.is_some(){break}
        } if found.is_some(){break} }}
        let gc=found.expect("a planar RII pair exists among two-crossing codes");
        let reduced=reduce(Source{row:1,gc:gc.clone(),key:"A\tB".into()}).unwrap();
        assert!(reduced.trace.contains("R2:"));
        assert_eq!(replay(&gc,&reduced.trace).format(),reduced.target);
    }
    #[test]
    fn equal_invariant_labels_do_not_merge_distinct_reduced_targets() {
        let a=GaussCode::parse("-1 -2 -3 1 -4 -5 4 -6 3 2 6 5\t--++--\t2 9");
        let b=GaussCode::parse("-1 2 3 4 5 6 -6 -5 -4 -3 -2 1\t------\t6");
        let ra=reduce(Source{row:1,gc:a,key:"same\tpolynomial".into()}).unwrap();
        let rb=reduce(Source{row:2,gc:b,key:"same\tpolynomial".into()}).unwrap();
        assert_ne!(ra.target,rb.target);
    }
}
