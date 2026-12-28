//! Bounded bidirectional search for a replayable connection between two
//! extended Gauss codes. This is separate from classifier state and labels.

use knotoid::sphere::{self, Move as SphereMove};
use knotoid::{
    add_r1, add_r2, apply_r3, build_pd, change_sign, compare_gc, find_r3, mir_sym, mirror, regions,
    remove_r1, remove_r2, reverse_direction, search_r1, search_r2, sign_outside, GaussCode, Region,
};
use std::collections::{HashMap, HashSet, VecDeque};
use std::fs;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::PathBuf;
use std::sync::OnceLock;
use std::time::Duration;
static SEARCH_SEED: OnceLock<u64> = OnceLock::new();
fn search_seed() -> u64 {
    *SEARCH_SEED.get_or_init(|| 0)
}

#[derive(Clone, Debug, PartialEq, Eq)]
enum Move {
    R1Remove(i32),
    R2Remove([i32; 4], [i32; 4]),
    R3(Vec<[i32; 2]>, Region),
    R1Add(i32, i32, i32),
    R2Add((i32, i32), (i32, i32), i32, i32),
}

fn from_sphere_move(movement: SphereMove, gc: &GaussCode) -> Move {
    match movement {
        SphereMove::RemoveR1(label) => Move::R1Remove(label),
        SphereMove::RemoveR2(site) => {
            let labels = site.map(|i| gc.crossings[i as usize]);
            Move::R2Remove(site, labels)
        }
        SphereMove::R3 { where_, triangle } => Move::R3(where_, triangle),
        SphereMove::AddR1 { arc, sign, over } => Move::R1Add(arc, sign, over),
        SphereMove::AddR2 { a, b, over, region } => Move::R2Add(a, b, over, region),
    }
}

fn to_sphere_move(movement: &Move) -> Option<SphereMove> {
    match movement {
        Move::R1Remove(label) => Some(SphereMove::RemoveR1(*label)),
        Move::R2Remove(site, _) => Some(SphereMove::RemoveR2(*site)),
        Move::R3(where_, triangle) => Some(SphereMove::R3 {
            where_: where_.clone(),
            triangle: triangle.clone(),
        }),
        Move::R1Add(arc, sign, over) => Some(SphereMove::AddR1 {
            arc: *arc,
            sign: *sign,
            over: *over,
        }),
        Move::R2Add(a, b, over, region) => Some(SphereMove::AddR2 {
            a: *a,
            b: *b,
            over: *over,
            region: *region,
        }),
    }
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Topology {
    Plane,
    Sphere,
}
impl Topology {
    fn canonical(self, gc: &GaussCode) -> Result<GaussCode, String> {
        match self {
            Self::Plane => Ok(gc.clone()),
            Self::Sphere => {
                sphere::validate(gc)?;
                Ok(sphere::canonical(gc))
            }
        }
    }

    fn compare(self, a: &GaussCode, b: &GaussCode) -> i32 {
        match self {
            Self::Plane => compare_gc(a, b),
            Self::Sphere => sphere::compare(a, b),
        }
    }

    fn images(self, gc: &GaussCode) -> Vec<(&'static str, GaussCode)> {
        match self {
            Self::Plane => images(gc),
            Self::Sphere => sphere::symmetry_images(gc, true),
        }
    }

    fn orbit_key(self, gc: &GaussCode) -> GaussCode {
        self.images(gc)
            .into_iter()
            .map(|(_, g)| g)
            .reduce(|a, b| if self.compare(&b, &a) == 1 { b } else { a })
            .expect("symmetry orbit is nonempty")
    }
}
#[derive(Clone)]
struct Node {
    gc: GaussCode,
    orbit: GaussCode,
    parent: Option<usize>,
    movement: Option<Move>,
    depth: usize,
    cursor: usize,
}
struct Front {
    nodes: Vec<Node>,
    seen: HashMap<GaussCode, usize>,
    queue: VecDeque<usize>,
    expanded: HashSet<usize>,
    stack: Vec<usize>,
    burst: usize,
    topology: Topology,
}
impl Front {
    fn new(gc: GaussCode, topology: Topology) -> Self {
        let orbit = topology.orbit_key(&gc);
        let node = Node {
            gc: gc.clone(),
            orbit: orbit.clone(),
            parent: None,
            movement: None,
            depth: 0,
            cursor: 0,
        };
        Self {
            nodes: vec![node],
            seen: HashMap::from([(orbit, 0)]),
            queue: VecDeque::from([0]),
            expanded: HashSet::new(),
            stack: Vec::new(),
            burst: 0,
            topology,
        }
    }
    fn add(&mut self, gc: GaussCode, parent: usize, movement: Move) -> Option<usize> {
        let key = self.topology.orbit_key(&gc);
        if self.seen.contains_key(&key) {
            return None;
        }
        let id = self.nodes.len();
        let depth = self.nodes[parent].depth + 1;
        self.seen.insert(key.clone(), id);
        self.nodes.push(Node {
            orbit: key.clone(),
            gc,
            parent: Some(parent),
            movement: Some(movement),
            depth,
            cursor: 0,
        });
        self.stack.push(id);
        Some(id)
    }
    // At most 64 successive continuations before revisiting the oldest
    // deferred branch. Each node appears in exactly one scheduling container.
    fn next_parent(&mut self) -> Option<usize> {
        if self.burst >= 64 || self.stack.is_empty() {
            while let Some(id) = self.stack.pop() {
                self.queue.push_back(id);
            }
            self.burst = 0;
            let id = self.queue.pop_front()?;
            self.burst += 1;
            Some(id)
        } else {
            self.burst += 1;
            self.stack.pop()
        }
    }
    fn pending(&self) -> bool {
        !self.queue.is_empty() || !self.stack.is_empty()
    }
    fn trace(&self, mut id: usize) -> Vec<(GaussCode, Move, GaussCode)> {
        let mut rev = Vec::new();
        while let Some(parent) = self.nodes[id].parent {
            rev.push((
                self.nodes[parent].gc.clone(),
                self.nodes[id].movement.clone().unwrap(),
                self.nodes[id].gc.clone(),
            ));
            id = parent;
        }
        rev.reverse();
        rev
    }
}

fn safe_r3(gc: &GaussCode, t: &Region) -> bool {
    if t.len() != 3
        || t.iter()
            .any(|(a, _)| *a <= 0 || *a >= gc.crossings.len() as i32)
    {
        return false;
    }
    let arcs: HashSet<i32> = t.iter().map(|x| x.0).collect();
    if arcs.len() != 3 || arcs == gc.endpoints.iter().copied().collect() {
        return false;
    }
    let visits: HashSet<i32> = t.iter().flat_map(|(a, _)| [a - 1, *a]).collect();
    if visits.len() != 6 {
        return false;
    }
    let labels: HashSet<i32> = t
        .iter()
        .map(|(a, _)| gc.crossings[*a as usize - 1].abs())
        .collect();
    if labels.len() != 3 {
        return false;
    }
    let mut degrees = HashMap::<i32, usize>::new();
    for position in visits {
        *degrees
            .entry(gc.crossings[position as usize].abs())
            .or_default() += 1;
    }
    if degrees.len() != 3 || degrees.values().any(|&d| d != 2) {
        return false;
    }
    let (mut pp, mut mm, mut mixed) = (false, false, false);
    for &(a, _) in t {
        let x = gc.crossings[a as usize - 1].signum();
        let y = gc.crossings[a as usize].signum();
        if x == 1 && y == 1 {
            pp = true
        } else if x == -1 && y == -1 {
            mm = true
        } else {
            mixed = true
        }
    }
    pp && mm && mixed
}
// Generate move descriptions, applying only the selected moves. In particular,
// a single expansion no longer materializes every crossing-adding child.
fn choices(gc: &GaussCode, cap: usize, topology: Topology) -> (Vec<Move>, Vec<Region>, Region) {
    if topology == Topology::Sphere {
        return (
            sphere_choices_for_seed(gc, cap, search_seed()),
            Vec::new(),
            Vec::new(),
        );
    }
    let regs = regions(&build_pd(gc));
    let out = sign_outside(gc, &regs);
    let r1 = search_r1(gc, &regs);
    let r2 = search_r2(gc, &r1, &regs);
    let mut moves: Vec<Move> = r1.into_iter().map(Move::R1Remove).collect();
    for x in r2 {
        moves.push(Move::R2Remove(x, x.map(|i| gc.crossings[i as usize])));
    }
    let (r3, tri) = find_r3(gc, &regs);
    for (w, t) in r3.into_iter().zip(tri) {
        if safe_r3(gc, &t) {
            moves.push(Move::R3(w, t));
        }
    }
    let n = gc.signs.len();
    if n < cap {
        for arc in 0..gc.crossings.len() as i32 + 1 {
            for sign in [-1, 1] {
                for over in [0, 1] {
                    moves.push(Move::R1Add(arc, sign, over));
                }
            }
        }
    }
    if n.saturating_add(2) <= cap {
        for reg in &regs {
            for i in 0..reg.len() {
                for j in i + 1..reg.len() {
                    let (a, b) = (reg[i], reg[j]);
                    if a != b {
                        for over in [0, 1] {
                            for side in [0, 1] {
                                moves.push(Move::R2Add(a, b, over, side));
                            }
                        }
                    }
                }
            }
        }
    }
    // Fixed, reproducible tie-breaking diversifies move sites. Reductions and
    // RIII come first, but insertions are deferred, never prohibited.
    let seed = stable_hash(enc(gc).as_bytes(), 0xcbf29ce484222325 ^ search_seed());
    moves.sort_by_cached_key(|m| {
        let rank = match m {
            Move::R2Remove(..) => 0,
            Move::R1Remove(..) => 1,
            Move::R3(..) => 2,
            _ => {
                if insertion_enables_r3(gc, m, &regs, &out) {
                    3
                } else {
                    4
                }
            }
        };
        (rank, stable_hash(move_enc(m).as_bytes(), seed), move_enc(m))
    });
    (moves, regs, out)
}

fn sphere_choices_for_seed(gc: &GaussCode, cap: usize, seed: u64) -> Vec<Move> {
    let mut moves = sphere::enumerate_moves(gc, cap)
        .into_iter()
        .map(|movement| from_sphere_move(movement, gc))
        .collect::<Vec<_>>();
    let hash_seed = stable_hash(enc(gc).as_bytes(), 0xcbf29ce484222325 ^ seed);
    moves.sort_by_cached_key(|movement| {
        let rank = match movement {
            Move::R2Remove(..) => 0,
            Move::R1Remove(..) => 1,
            Move::R3(..) => 2,
            Move::R1Add(..) | Move::R2Add(..) if sphere_insertion_enables_r3(gc, movement) => 3,
            _ => 4,
        };
        (
            rank,
            stable_hash(move_enc(movement).as_bytes(), hash_seed),
            move_enc(movement),
        )
    });
    moves
}

fn sphere_insertion_enables_r3(gc: &GaussCode, movement: &Move) -> bool {
    let (arc, count) = match movement {
        Move::R1Add(arc, _, _) => (*arc, 1),
        Move::R2Add(a, b, _, _) => (a.0.min(b.0), 2),
        _ => return false,
    };
    if arc < 0 || arc as usize > gc.crossings.len() {
        return false;
    }
    let first = gc.crossings[..arc as usize]
        .iter()
        .map(|x| x.abs())
        .collect::<HashSet<_>>()
        .len() as i32
        + 1;
    let Some(sphere_move) = to_sphere_move(movement) else {
        return false;
    };
    let child = sphere::apply_move(gc, &sphere_move);
    sphere::enumerate_moves(&child, child.crossings.len() / 2)
        .into_iter()
        .any(|candidate| match candidate {
            SphereMove::R3 { triangle, .. } => triangle.iter().any(|(arc, _)| {
                let n = child.crossings.len();
                if n == 0 || *arc < 0 || *arc as usize > n {
                    return false;
                }
                let previous = if *arc == 0 { n - 1 } else { *arc as usize - 1 };
                let label = child.crossings[previous].abs();
                label >= first && label < first + count
            }),
            _ => false,
        })
}
// Prefer insertions with an immediate RIII continuation involving a new
// crossing. This changes scheduling only: every other move stays available.
fn insertion_enables_r3(gc: &GaussCode, m: &Move, regs: &[Region], out: &Region) -> bool {
    let (arc, count) = match m {
        Move::R1Add(a, _, _) => (*a, 1),
        Move::R2Add(a, b, _, _) => (a.0.min(b.0), 2),
        _ => return false,
    };
    let first = gc.crossings[..arc as usize]
        .iter()
        .map(|x| x.abs())
        .collect::<HashSet<_>>()
        .len() as i32
        + 1;
    let child = apply_choice(gc, m, regs, out, Topology::Plane);
    let child_regs = regions(&build_pd(&child));
    let (_, triangles) = find_r3(&child, &child_regs);
    triangles.iter().any(|t| {
        safe_r3(&child, t)
            && t.iter().any(|(a, _)| {
                let label = child.crossings[*a as usize - 1].abs();
                label >= first && label < first + count
            })
    })
}
fn stable_hash(bytes: &[u8], mut h: u64) -> u64 {
    for &b in bytes {
        h = (h ^ u64::from(b)).wrapping_mul(0x100000001b3);
    }
    h
}
fn apply_choice(
    gc: &GaussCode,
    m: &Move,
    regs: &[Region],
    out: &Region,
    topology: Topology,
) -> GaussCode {
    if topology == Topology::Sphere {
        let movement = to_sphere_move(m).expect("all spherical search moves have a sphere form");
        return sphere::apply_move(gc, &movement);
    }
    match m {
        Move::R1Remove(x) => remove_r1(gc, *x),
        Move::R2Remove(x, _) => remove_r2(gc, x, regs, out),
        Move::R3(w, t) => apply_r3(gc, w, t, regs),
        Move::R1Add(a, s, o) => add_r1(gc, regs, (*a, 1), *s, *o),
        Move::R2Add(a, b, o, r) => add_r2(gc, out, a.0, a.1, b.0, b.1, *o, *r),
    }
}
// Canonical keys are used only for membership. Nodes retain the actual code
// reached by the recorded R move, so no unrecorded symmetry enters a trace.
fn orbit_key(gc: &GaussCode, topology: Topology) -> GaussCode {
    topology.orbit_key(gc)
}

fn images(gc: &GaussCode) -> Vec<(&'static str, GaussCode)> {
    let m = mirror(gc);
    let r = reverse_direction(gc);
    let s = change_sign(gc);
    let ms = mir_sym(gc);
    vec![
        ("identity", gc.clone()),
        ("mirror", m.clone()),
        ("reverse", r.clone()),
        ("reverse_mirror", reverse_direction(&m)),
        ("change_sign", s.clone()),
        ("reverse_change_sign", reverse_direction(&s)),
        ("mir_sym", ms.clone()),
        ("reverse_mir_sym", reverse_direction(&ms)),
    ]
}
fn code_for(s: &str, topology: Topology) -> Result<GaussCode, String> {
    if topology == Topology::Plane {
        return code(s);
    }
    let p: Vec<_> = s.split('|').collect();
    if p.len() != 3 {
        return Err("GC must be crossings|signs|auxiliary_arcs".into());
    }
    let ints = |field: &str| -> Result<Vec<i32>, String> {
        field
            .split(|c: char| c == ',' || c.is_whitespace())
            .filter(|x| !x.is_empty())
            .map(|x| x.parse().map_err(|_| format!("invalid integer {x}")))
            .collect()
    };
    let crossings = ints(p[0])?;
    let signs = p[1]
        .chars()
        .map(|c| match c {
            '+' => Ok(1),
            '-' => Ok(-1),
            _ => Err(format!("invalid sign {c}")),
        })
        .collect::<Result<Vec<_>, _>>()?;
    // Validate the legacy transport field syntactically, then discard it:
    // it is not part of the spherical diagram.
    let _ = ints(p[2])?;
    let gc = GaussCode {
        crossings,
        signs,
        endpoints: Vec::new(),
    };
    sphere::validate(&gc)?;
    Ok(sphere::canonical(&gc))
}

fn catalogue_orbits(input: &str, output: &str) -> Result<(), String> {
    let raw = fs::read_to_string(input).map_err(|e| format!("catalogue read: {e}"))?;
    let mut lines = raw.lines();
    if lines.next() != Some("partition\tcomponent\tdiagram_id\tgc") {
        return Err(
            "catalogue header must be partition<TAB>component<TAB>diagram_id<TAB>gc".into(),
        );
    }
    let mut ids = HashSet::new();
    let mut rows = Vec::new();
    for (line_no, line) in lines.enumerate() {
        let f: Vec<_> = line.split('\t').collect();
        if f.len() != 4 || f[..3].iter().any(|x| x.is_empty()) {
            return Err(format!("catalogue line {} has invalid fields", line_no + 2));
        }
        if !ids.insert(f[2].to_owned()) {
            return Err(format!("duplicate catalogue diagram_id {:?}", f[2]));
        }
        let gc = code_for(f[3], Topology::Plane)?;
        rows.push(format!(
            "{}\t{}\t{}\t{}\t{}",
            f[0],
            f[1],
            f[2],
            enc(&gc),
            enc(&orbit_key(&gc, Topology::Plane))
        ));
    }
    let mut text = String::from("partition\tcomponent\tdiagram_id\tgc\torbit_gc\n");
    for row in rows {
        text.push_str(&row);
        text.push('\n');
    }
    fs::write(output, text).map_err(|e| format!("catalogue write: {e}"))
}

#[derive(Clone)]
struct SharedEndpoint {
    address: String,
    port: u16,
    token: String,
    configuration_sha256: String,
}

struct SharedClient {
    reader: BufReader<TcpStream>,
    writer: TcpStream,
}

struct SharedHit {
    component: String,
    root: GaussCode,
    terminal: GaussCode,
    query_node: usize,
    path: Vec<(GaussCode, Move, GaussCode)>,
}

fn read_endpoint(path: &str) -> Result<SharedEndpoint, String> {
    let text = fs::read_to_string(path).map_err(|e| format!("shared endpoint read: {e}"))?;
    let mut fields = HashMap::new();
    let mut lines = text.lines();
    if lines.next() != Some("schema\tshared-partition-endpoint-v1") {
        return Err("shared endpoint schema mismatch".into());
    }
    for (i, line) in lines.enumerate() {
        let mut p = line.split('\t');
        let k = p.next().unwrap_or("");
        let v = p.next().unwrap_or("");
        if k.is_empty() || v.is_empty() || p.next().is_some() || fields.insert(k, v).is_some() {
            return Err(format!(
                "invalid/duplicate endpoint field on line {}",
                i + 2
            ));
        }
    }
    for required in [
        "address",
        "port",
        "token",
        "configuration_sha256",
        "catalogue_sha256",
    ] {
        if !fields.contains_key(required) {
            return Err(format!("endpoint missing {required}"));
        }
    }
    let port = fields["port"]
        .parse::<u16>()
        .map_err(|_| "invalid endpoint port")?;
    let token = fields["token"];
    let config = fields["configuration_sha256"];
    let catalogue = fields["catalogue_sha256"];
    if token.len() < 32
        || !token.bytes().all(|b| b.is_ascii_hexdigit())
        || config.len() != 64
        || !config.bytes().all(|b| b.is_ascii_hexdigit())
        || catalogue.len() != 64
        || !catalogue.bytes().all(|b| b.is_ascii_hexdigit())
    {
        return Err("endpoint token/configuration hash format invalid".into());
    }
    Ok(SharedEndpoint {
        address: fields["address"].to_string(),
        port,
        token: token.to_string(),
        configuration_sha256: config.to_string(),
    })
}

impl SharedClient {
    fn connect(
        endpoint: &SharedEndpoint,
        client_id: &str,
        job_id: &str,
        seed: u64,
    ) -> Result<Self, String> {
        let address: SocketAddr = format!("{}:{}", endpoint.address, endpoint.port)
            .parse()
            .map_err(|e| format!("invalid shared address: {e}"))?;
        if !address.ip().is_loopback() || address.port() == 0 {
            return Err("shared endpoint must use a nonzero loopback address/port".into());
        }
        let stream = TcpStream::connect_timeout(&address, Duration::from_secs(10))
            .map_err(|e| format!("shared index connect: {e}"))?;
        stream
            .set_nodelay(true)
            .map_err(|e| format!("shared TCP_NODELAY: {e}"))?;
        stream
            .set_read_timeout(Some(Duration::from_secs(120)))
            .map_err(|e| e.to_string())?;
        stream
            .set_write_timeout(Some(Duration::from_secs(120)))
            .map_err(|e| e.to_string())?;
        let reader_stream = stream.try_clone().map_err(|e| e.to_string())?;
        let mut client = Self {
            reader: BufReader::new(reader_stream),
            writer: stream,
        };
        client.send(&format!(
            "HELLO\t{}\t{}\t{}\t{}\t{}\tplane",
            endpoint.token, endpoint.configuration_sha256, client_id, job_id, seed
        ))?;
        match client.response()? {
            Response::Ok(line)
                if line == format!("OK\tshared-lookup-v1\t{}", endpoint.configuration_sha256) =>
            {
                Ok(client)
            }
            Response::Error(e) => Err(format!("shared index rejected HELLO: {e}")),
            _ => Err("unexpected shared index HELLO response".into()),
        }
    }
    fn send(&mut self, text: &str) -> Result<(), String> {
        self.writer
            .write_all(format!("{text}\n").as_bytes())
            .and_then(|_| self.writer.flush())
            .map_err(|e| format!("shared index write: {e}"))
    }
    fn line(&mut self) -> Result<String, String> {
        let mut s = String::new();
        let n = (&mut self.reader)
            .take(1_000_001)
            .read_line(&mut s)
            .map_err(|e| format!("shared index read: {e}"))?;
        if n == 0 {
            return Err("shared index closed connection".into());
        }
        if n > 1_000_000 {
            return Err("shared index response line exceeds limit".into());
        }
        if !s.ends_with('\n') {
            return Err("truncated shared index response".into());
        }
        s.pop();
        if s.ends_with('\r') {
            s.pop();
        }
        Ok(s)
    }
    fn response(&mut self) -> Result<Response, String> {
        let line = self.line()?;
        if line.starts_with("ERR\t") {
            return Ok(Response::Error(line[4..].to_string()));
        }
        if line == "OK" || line.starts_with("OK\t") {
            return Ok(Response::Ok(line));
        }
        if !line.starts_with("HIT\t") {
            return Err(format!("malformed shared response: {line}"));
        }
        let f: Vec<_> = line.split('\t').collect();
        if f.len() != 6 {
            return Err("malformed shared HIT header".into());
        }
        let root = code_for(f[2], Topology::Plane)?;
        let terminal = code_for(f[3], Topology::Plane)?;
        let query_node = f[4].parse().map_err(|_| "invalid shared query node")?;
        let count: usize = f[5].parse().map_err(|_| "invalid shared trace length")?;
        if count > 100_000 {
            return Err("shared trace length exceeds limit".into());
        }
        let mut path = Vec::with_capacity(count);
        for _ in 0..count {
            let sf: Vec<_> = self.line()?.split('\t').map(str::to_owned).collect();
            if sf.len() != 4 || sf[0] != "STEP" {
                return Err("malformed shared STEP".into());
            }
            let movement = parse_move(&sf[2])?.ok_or("empty shared move")?;
            if move_enc(&movement) != sf[2] {
                return Err("noncanonical shared movement encoding".into());
            }
            path.push((
                code_for(&sf[1], Topology::Plane)?,
                movement,
                code_for(&sf[3], Topology::Plane)?,
            ));
        }
        if self.line()? != "END" {
            return Err("shared HIT missing END".into());
        }
        Ok(Response::Hit(SharedHit {
            component: f[1].to_string(),
            root,
            terminal,
            query_node,
            path,
        }))
    }
    fn root(
        &mut self,
        side: usize,
        partition: &str,
        component: &str,
        gc: &GaussCode,
    ) -> Result<(), String> {
        let label = if side == 0 { "L" } else { "R" };
        self.send(&format!(
            "ROOT\t{label}\t{partition}\t{component}\t{}",
            enc(gc)
        ))?;
        match self.response()? {
            Response::Ok(_) => Ok(()),
            Response::Error(e) => Err(format!("shared ROOT rejected: {e}")),
            _ => Err("unexpected shared ROOT response".into()),
        }
    }
    fn node(
        &mut self,
        side: usize,
        id: usize,
        parent: Option<usize>,
        movement: Option<&Move>,
        gc: &GaussCode,
        orbit: &GaussCode,
    ) -> Result<Option<SharedHit>, String> {
        let label = if side == 0 { "L" } else { "R" };
        self.send(&format!(
            "NODE\t{label}\t{id}\t{}\t{}\t{}\t{}",
            parent.map(|x| x.to_string()).unwrap_or_else(|| "-".into()),
            movement.map(move_enc).unwrap_or_else(|| "-".into()),
            enc(gc),
            enc(orbit)
        ))?;
        match self.response()? {
            Response::Ok(_) => Ok(None),
            Response::Hit(hit) if hit.query_node == id => Ok(Some(hit)),
            Response::Hit(_) => Err("shared NODE hit references a different query node".into()),
            Response::Error(e) => Err(format!("shared NODE rejected: {e}")),
        }
    }
    fn batch(&mut self, side: usize, nodes: &[Node]) -> Result<Option<SharedHit>, String> {
        let label = if side == 0 { "L" } else { "R" };
        for (base, chunk) in nodes.chunks(512).enumerate() {
            let mut request = format!("BATCH\t{label}\t{}\n", chunk.len());
            for (offset, node) in chunk.iter().enumerate() {
                let id = base * 512 + offset;
                request.push_str(&format!(
                    "N\t{id}\t{}\t{}\t{}\t{}\n",
                    node.parent
                        .map(|x| x.to_string())
                        .unwrap_or_else(|| "-".into()),
                    node.movement
                        .as_ref()
                        .map(move_enc)
                        .unwrap_or_else(|| "-".into()),
                    enc(&node.gc),
                    enc(&node.orbit)
                ));
            }
            self.writer
                .write_all(request.as_bytes())
                .and_then(|_| self.writer.flush())
                .map_err(|e| format!("shared index batch write: {e}"))?;
            match self.response()? {
                Response::Ok(_) => {}
                Response::Hit(hit)
                    if (base * 512..base * 512 + chunk.len()).contains(&hit.query_node) =>
                {
                    return Ok(Some(hit))
                }
                Response::Hit(_) => {
                    return Err(
                        "shared BATCH hit references a node outside the submitted batch".into(),
                    )
                }
                Response::Error(e) => return Err(format!("shared BATCH rejected: {e}")),
            }
        }
        Ok(None)
    }
}

enum Response {
    Ok(String),
    Hit(SharedHit),
    Error(String),
}

fn strict_code(s: &str, topology: Topology) -> Result<GaussCode, String> {
    let gc = code_for(s, topology)?;
    if topology == Topology::Sphere && enc(&gc) != s {
        return Err("spherical certificate codes must be canonical".into());
    }
    Ok(gc)
}

fn code(s: &str) -> Result<GaussCode, String> {
    let p: Vec<_> = s.split('|').collect();
    if p.len() != 3 {
        return Err("GC must be crossings|signs|exterior_arcs".into());
    }
    let ints = |field: &str| -> Result<Vec<i32>, String> {
        field
            .split(|c: char| c == ',' || c.is_whitespace())
            .filter(|x| !x.is_empty())
            .map(|x| x.parse().map_err(|_| format!("invalid integer {x}")))
            .collect()
    };
    let crossings = ints(p[0])?;
    let mut signs = Vec::new();
    for c in p[1].chars() {
        match c {
            '+' => signs.push(1),
            '-' => signs.push(-1),
            _ => return Err(format!("invalid sign {c}")),
        }
    }
    let endpoints = ints(p[2])?;
    let n = signs.len();
    if crossings.len() != 2 * n || endpoints.is_empty() {
        return Err("invalid GC dimensions".into());
    }
    let mut seen = vec![[false; 2]; n + 1];
    let mut opened = HashSet::new();
    let mut next = 1usize;
    for &x in &crossings {
        let label = x.unsigned_abs() as usize;
        if label == 0 || label > n || seen[label][usize::from(x > 0)] {
            return Err("crossing labels must occur exactly once over and under".into());
        }
        seen[label][usize::from(x > 0)] = true;
        if opened.insert(label) {
            if label != next {
                return Err("crossing labels must follow first appearance order".into());
            }
            next += 1
        }
    }
    if seen.iter().skip(1).any(|v| !v[0] || !v[1]) {
        return Err("crossing labels incomplete".into());
    }
    if endpoints.iter().any(|&x| x < 0 || x as usize > 2 * n)
        || endpoints.iter().copied().collect::<HashSet<_>>().len() != endpoints.len()
    {
        return Err("invalid exterior arcs".into());
    }
    if n == 0 && endpoints != [0] {
        return Err("empty diagram must have exterior [0]".into());
    }
    let g = GaussCode {
        crossings,
        signs,
        endpoints,
    };
    let regs = regions(&build_pd(&g));
    let matches = regs
        .iter()
        .filter(|r| {
            r.iter().map(|x| x.0).collect::<HashSet<_>>() == g.endpoints.iter().copied().collect()
        })
        .count();
    if n > 0 && (regs.len() != n + 1 || matches != 1 || sign_outside(&g, &regs).is_empty()) {
        return Err("exterior is not a unique traced face".into());
    }
    Ok(g)
}
fn enc(g: &GaussCode) -> String {
    format!(
        "{}|{}|{}",
        g.crossings
            .iter()
            .map(ToString::to_string)
            .collect::<Vec<_>>()
            .join(","),
        g.signs
            .iter()
            .map(|s| if *s > 0 { "+" } else { "-" })
            .collect::<String>(),
        g.endpoints
            .iter()
            .map(ToString::to_string)
            .collect::<Vec<_>>()
            .join(",")
    )
}
fn transform(name: &str, g: &GaussCode, topology: Topology) -> Option<GaussCode> {
    topology
        .images(g)
        .into_iter()
        .find(|(n, _)| *n == name)
        .map(|x| x.1)
}
fn move_enc(m: &Move) -> String {
    match m {
        Move::R1Remove(a) => format!("r1-:{a}"),
        Move::R2Remove(s, l) => format!(
            "r2-:{}:{}",
            s.iter()
                .map(ToString::to_string)
                .collect::<Vec<_>>()
                .join(","),
            l.iter()
                .map(ToString::to_string)
                .collect::<Vec<_>>()
                .join(",")
        ),
        Move::R3(w, t) => format!(
            "r3:{}:{}",
            w.iter()
                .map(|x| format!("{},{}", x[0], x[1]))
                .collect::<Vec<_>>()
                .join(";"),
            t.iter()
                .map(|x| format!("{},{}", x.0, x.1))
                .collect::<Vec<_>>()
                .join(";")
        ),
        Move::R1Add(a, s, o) => format!("r1+:{a}:{s}:{o}"),
        Move::R2Add(a, b, o, r) => format!("r2+:{},{}:{},{}:{o}:{r}", a.0, a.1, b.0, b.1),
    }
}
fn replay(
    g: &GaussCode,
    expected: &GaussCode,
    path: &[(GaussCode, Move, GaussCode)],
    topology: Topology,
) -> bool {
    if topology == Topology::Sphere {
        let (Ok(start), Ok(end)) = (topology.canonical(g), topology.canonical(expected)) else {
            return false;
        };
        if start != *g || end != *expected {
            return false;
        }
        let mut cur = g.clone();
        for (before, movement, after) in path {
            let (Ok(canonical_before), Ok(canonical_after)) =
                (topology.canonical(before), topology.canonical(after))
            else {
                return false;
            };
            if &cur != before || canonical_before != *before || canonical_after != *after {
                return false;
            }
            let Some(sphere_move) = to_sphere_move(movement) else {
                return false;
            };
            if let Move::R2Remove(site, labels) = movement {
                if site
                    .iter()
                    .any(|&i| i < 0 || i as usize >= cur.crossings.len())
                    || site.map(|i| cur.crossings[i as usize]) != *labels
                {
                    return false;
                }
            }
            let cap = (cur.crossings.len() / 2).max(after.crossings.len() / 2);
            if !sphere::enumerate_moves(&cur, cap).contains(&sphere_move) {
                return false;
            }
            let next = sphere::apply_move(&cur, &sphere_move);
            if next != *after {
                return false;
            }
            cur = next;
        }
        return cur == *expected;
    }
    let mut cur = g.clone();
    for (before, m, after) in path {
        if &cur != before {
            return false;
        }
        let regs = regions(&build_pd(&cur));
        let out = sign_outside(&cur, &regs);
        let next = match m {
            Move::R1Remove(a) => {
                if search_r1(&cur, &regs).contains(a) {
                    Some(remove_r1(&cur, *a))
                } else {
                    None
                }
            }
            Move::R2Remove(s, l) => {
                if search_r2(&cur, &search_r1(&cur, &regs), &regs).contains(s)
                    && s.map(|i| cur.crossings[i as usize]) == *l
                {
                    Some(remove_r2(&cur, s, &regs, &out))
                } else {
                    None
                }
            }
            Move::R3(w, t) => {
                let (ww, tt) = find_r3(&cur, &regs);
                if safe_r3(&cur, t) && ww.iter().zip(tt).any(|(a, b)| a == w && b == *t) {
                    Some(apply_r3(&cur, w, t, &regs))
                } else {
                    None
                }
            }
            Move::R1Add(a, s, o) => {
                if *a >= 0
                    && *a <= cur.crossings.len() as i32
                    && [-1, 1].contains(s)
                    && [0, 1].contains(o)
                {
                    Some(add_r1(&cur, &regs, (*a, 1), *s, *o))
                } else {
                    None
                }
            }
            Move::R2Add(a, b, o, r) => {
                let pair = regs.iter().any(|reg| {
                    (0..reg.len()).any(|i| {
                        (i + 1..reg.len()).any(|j| {
                            (reg[i] == *a && reg[j] == *b) || (reg[i] == *b && reg[j] == *a)
                        })
                    })
                });
                if pair && a != b && [0, 1].contains(o) && [0, 1].contains(r) {
                    Some(add_r2(&cur, &out, a.0, a.1, b.0, b.1, *o, *r))
                } else {
                    None
                }
            }
        };
        match next {
            Some(x) if &x == after => cur = x,
            _ => return false,
        }
    }
    &cur == expected
}

fn intersect(a: &Front, b: &Front) -> Option<(usize, usize, &'static str)> {
    for ia in 0..a.nodes.len() {
        if let Some((_, ib, g)) = meet_added(0, ia, a, b) {
            return Some((ia, ib, g));
        }
    }
    None
}
fn meet_added(
    side: usize,
    id: usize,
    a: &Front,
    b: &Front,
) -> Option<(usize, usize, &'static str)> {
    if a.topology != b.topology {
        return None;
    }
    let topology = a.topology;
    let (i, j) = if side == 0 {
        (id, *b.seen.get(&orbit_key(&a.nodes[id].gc, topology))?)
    } else {
        (*a.seen.get(&orbit_key(&b.nodes[id].gc, topology))?, id)
    };
    // Even after an orbit-key match, require the exact named transformation
    // between the two stored diagrams; the certificate records this equality.
    topology
        .images(&b.nodes[j].gc)
        .into_iter()
        .find(|(_, g)| *g == a.nodes[i].gc)
        .map(|(g, _)| (i, j, g))
}

fn write_connection(
    id: &str,
    source: &GaussCode,
    target: &GaussCode,
    fronts: &(Front, Front),
    out: &PathBuf,
) -> Result<(), String> {
    let topology = fronts.0.topology;
    if fronts.1.topology != topology {
        return Err("frontier topology mismatch".into());
    }
    let (i, j, g) = intersect(&fronts.0, &fronts.1).ok_or("no intersection")?;
    let left = fronts.0.trace(i);
    let right = fronts.1.trace(j);
    let l = fronts.0.nodes[i].gc.clone();
    let r = fronts.1.nodes[j].gc.clone();
    let gi = transform(g, &r, topology).ok_or("unknown symmetry")?;
    if !replay(source, &l, &left, topology) || !replay(target, &r, &right, topology) || gi != l {
        return Err("internal certificate replay/intersection failed".into());
    }
    write_connection_paths(id, source, target, &l, &r, &left, &right, g, out, topology)
}

fn write_connection_paths(
    id: &str,
    source: &GaussCode,
    target: &GaussCode,
    left_terminal: &GaussCode,
    right_terminal: &GaussCode,
    left: &[(GaussCode, Move, GaussCode)],
    right: &[(GaussCode, Move, GaussCode)],
    g: &'static str,
    out: &PathBuf,
    topology: Topology,
) -> Result<(), String> {
    let gi = transform(g, right_terminal, topology).ok_or("unknown symmetry")?;
    if !replay(source, left_terminal, left, topology)
        || !replay(target, right_terminal, right, topology)
        || gi != *left_terminal
    {
        return Err("connection traces do not replay to an exact permitted-symmetry match".into());
    }
    let header = match topology {
        Topology::Plane => format!(
            "connected\t{id}\t{g}\t{}\t{}\t{}\n",
            enc(left_terminal),
            enc(right_terminal),
            left.len() + right.len()
        ),
        Topology::Sphere => format!(
            "connected-sphere-v1\t{id}\t{g}\t{}\t{}\t{}\tsphere-v1\n",
            enc(left_terminal),
            enc(right_terminal),
            left.len() + right.len()
        ),
    };
    let mut s = header;
    for (side, path) in [("L", left), ("R", right)] {
        for (n, (before, m, after)) in path.iter().enumerate() {
            s.push_str(&format!(
                "step\t{side}\t{n}\t{}\t{}\t{}\n",
                enc(before),
                move_enc(m),
                enc(after)
            ));
        }
    }
    s.push_str(&format!("transform\t{g}\t{}\n", enc(&gi)));
    fs::write(out, s).map_err(|e| e.to_string())
}

fn emit_shared_hit(
    id: &str,
    query_front: &Front,
    query_side: usize,
    query_root: &GaussCode,
    hit: &SharedHit,
    out: &PathBuf,
) -> Result<(), String> {
    let node = query_front
        .nodes
        .get(hit.query_node)
        .ok_or("shared hit references absent query node")?;
    let query_trace = query_front.trace(hit.query_node);
    if !replay(query_root, &node.gc, &query_trace, Topology::Plane)
        || !replay(&hit.root, &hit.terminal, &hit.path, Topology::Plane)
    {
        return Err("shared hit trace replay failed".into());
    }
    let transform_name = images(&hit.terminal)
        .into_iter()
        .find(|(_, image)| image == &node.gc)
        .map(|(name, _)| name)
        .ok_or("shared orbit key did not yield an exact named transform")?;
    let cert_id = format!("{id}_shared_{}", hit.query_node);
    write_connection_paths(
        &cert_id,
        query_root,
        &hit.root,
        &node.gc,
        &hit.terminal,
        &query_trace,
        &hit.path,
        transform_name,
        out,
        Topology::Plane,
    )?;
    let jobs = out.with_extension("jobs.tsv");
    fs::write(
        &jobs,
        format!(
            "job_id\tsource_gc\ttarget_gc\n{cert_id}\t{}\t{}\n",
            enc(query_root),
            enc(&hit.root)
        ),
    )
    .map_err(|e| format!("shared derived jobs write: {e}"))?;
    let provenance = out.with_extension("shared.tsv");
    fs::write(&provenance, format!(
        "job_id\tquery_side\tquery_node\tmatched_component\tquery_root_gc\tmatched_root_gc\tquery_terminal_gc\tmatched_terminal_gc\n{cert_id}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
        if query_side == 0 { "L" } else { "R" }, hit.query_node, hit.component,
        enc(query_root), enc(&hit.root), enc(&node.gc), enc(&hit.terminal)
    )).map_err(|e| format!("shared provenance write: {e}"))?;
    Ok(())
}
fn verify_cli(a: &[String], topology: Topology) -> Result<(), String> {
    if a.len() != 3 {
        return Err("usage: gauss_connect --verify [--sphere] MANIFEST JOB_ID CERTIFICATE".into());
    }
    let manifest = fs::read_to_string(&a[0]).map_err(|e| e.to_string())?;
    let row = manifest
        .lines()
        .find(|x| x.split('\t').next() == Some(a[1].as_str()))
        .ok_or("job id missing from manifest")?;
    let mf: Vec<_> = row.split('\t').collect();
    if mf.len() != 3 {
        return Err("manifest row must have three fields".into());
    }
    let source = code_for(mf[1], topology)?;
    let target = code_for(mf[2], topology)?;
    let cert = fs::read_to_string(&a[2]).map_err(|e| e.to_string())?;
    let mut lines = cert.lines();
    let h: Vec<_> = lines
        .next()
        .ok_or("empty certificate")?
        .split('\t')
        .collect();
    let header_ok = match topology {
        Topology::Plane => h.len() == 6 && h[0] == "connected" && h[1] == a[1],
        Topology::Sphere => {
            h.len() == 7 && h[0] == "connected-sphere-v1" && h[1] == a[1] && h[6] == "sphere-v1"
        }
    };
    if !header_ok {
        return Err("certificate header/job mismatch".into());
    }
    let transform_name = h[2];
    let left = strict_code(h[3], topology)?;
    let right = strict_code(h[4], topology)?;
    let count: usize = h[5].parse().map_err(|_| "invalid declared step count")?;
    let mut lp = Vec::new();
    let mut rp = Vec::new();
    let mut transform_line = None;
    for line in lines {
        let f: Vec<_> = line.split('\t').collect();
        match f.first().copied().unwrap_or("") {
            "step" => {
                if f.len() != 6 {
                    return Err("malformed certificate step".into());
                }
                let ix: usize = f[2].parse().map_err(|_| "invalid step index")?;
                let step = (
                    strict_code(f[3], topology)?,
                    parse_move(f[4])?.ok_or("missing move")?,
                    strict_code(f[5], topology)?,
                );
                let p = match f[1] {
                    "L" => &mut lp,
                    "R" => &mut rp,
                    _ => return Err("unknown trace side".into()),
                };
                if ix != p.len() {
                    return Err("nonconsecutive step index".into());
                }
                p.push(step)
            }
            "transform" => {
                if transform_line.is_some() || f.len() != 3 {
                    return Err("malformed/duplicate transform row".into());
                }
                transform_line = Some((f[1], strict_code(f[2], topology)?))
            }
            _ => return Err("unknown certificate row".into()),
        }
    }
    if lp.len() + rp.len() != count {
        return Err("declared move count mismatch".into());
    }
    if !replay(&source, &left, &lp, topology) || !replay(&target, &right, &rp, topology) {
        return Err("forward trace replay or exact endpoint check failed".into());
    }
    let actual =
        transform(transform_name, &right, topology).ok_or("unknown permitted transform")?;
    if actual != left {
        return Err("named transform does not map right terminal to left terminal".into());
    }
    if transform_line != Some((transform_name, actual)) {
        return Err("transform certificate terminal mismatch".into());
    }
    match topology {
        Topology::Plane => println!("verified\t{}\t{}\t{}", a[1], transform_name, count),
        Topology::Sphere => println!(
            "verified-sphere-v1\t{}\t{}\t{}",
            a[1], transform_name, count
        ),
    }
    Ok(())
}

fn unique_option<'a>(args: &'a [String], name: &str) -> Result<Option<&'a str>, String> {
    let positions: Vec<_> = args
        .iter()
        .enumerate()
        .filter(|(_, arg)| arg.as_str() == name)
        .map(|(i, _)| i)
        .collect();
    if positions.len() > 1 {
        return Err(format!("duplicate {name} option"));
    }
    let Some(&i) = positions.first() else {
        return Ok(None);
    };
    let value = args
        .get(i + 1)
        .ok_or_else(|| format!("{name} missing value"))?;
    if value.starts_with("--") {
        return Err(format!("{name} missing value"));
    }
    Ok(Some(value))
}

fn main_run() -> Result<(), String> {
    let raw: Vec<String> = std::env::args().skip(1).collect();
    if raw.first().is_some_and(|x| x == "--catalogue-orbits") {
        if raw.len() != 3 {
            return Err("usage: gauss_connect --catalogue-orbits INPUT.tsv OUTPUT.tsv".into());
        }
        return catalogue_orbits(&raw[1], &raw[2]);
    }
    let topology = if raw.iter().any(|x| x == "--sphere") {
        Topology::Sphere
    } else {
        Topology::Plane
    };
    let a: Vec<String> = raw.into_iter().filter(|x| x != "--sphere").collect();
    if a.first().is_some_and(|x| x == "--verify") {
        return verify_cli(&a[1..], topology);
    }
    let seed = if let Some(i) = a.iter().position(|x| x == "--seed") {
        a.get(i + 1)
            .ok_or("missing seed")?
            .parse::<u64>()
            .map_err(|_| "invalid seed")?
    } else {
        0
    };
    SEARCH_SEED
        .set(seed)
        .map_err(|_| "seed already initialized")?;
    if a.len() < 6 {
        return Err("usage: gauss_connect [--sphere] MANIFEST JOB_ID MAX_CROSSINGS MAX_STATES CHECKPOINT OUTPUT [--resume] [--seed U64]".into());
    }
    let (manifest, id, max_cross, limit, cp, out) = (
        PathBuf::from(&a[0]),
        &a[1],
        a[2].parse::<usize>().map_err(|_| "bad max crossings")?,
        a[3].parse::<usize>().map_err(|_| "bad state limit")?,
        PathBuf::from(&a[4]),
        PathBuf::from(&a[5]),
    );
    let shared_path = unique_option(&a, "--shared-index")?.map(str::to_owned);
    let shared_client = unique_option(&a, "--shared-client")?.map(str::to_owned);
    if shared_path.is_some() != shared_client.is_some() {
        return Err("--shared-index and --shared-client must be supplied together".into());
    }
    if topology == Topology::Sphere && shared_path.is_some() {
        return Err("shared catalogue lookup is planar-only".into());
    }
    let resume = a.iter().any(|x| x == "--resume");
    let line = fs::read_to_string(&manifest)
        .map_err(|e| e.to_string())?
        .lines()
        .find(|l| l.split('\t').next() == Some(id))
        .ok_or("job id absent from manifest")?
        .to_string();
    let f: Vec<_> = line.split('\t').collect();
    if f.len() != 3 {
        return Err(
            "manifest rows are id<TAB>source_gc<TAB>target_gc; GC=visits|signs|exterior".into(),
        );
    }
    let source = code_for(f[1], topology)?;
    let target = code_for(f[2], topology)?;
    if !resume && cp.exists() {
        return Err("checkpoint exists; pass --resume or choose a new checkpoint".into());
    }
    let (left, right, saved_cap, saved_limit, mut turn) = if resume {
        load_state(&cp, id, &source, &target, topology)?
    } else {
        (
            Front::new(source.clone(), topology),
            Front::new(target.clone(), topology),
            max_cross,
            0,
            0,
        )
    };
    let mut fronts = (left, right);
    if max_cross < source.signs.len().max(target.signs.len()) || max_cross > 16 {
        return Err("MAX_CROSSINGS must cover both inputs and be at most 16".into());
    }
    if limit < 2 {
        return Err("state budget must be at least two".into());
    }
    if resume && max_cross < saved_cap {
        return Err("cannot resume at a lower crossing cap".into());
    }
    if resume && limit < saved_limit {
        return Err("cannot resume with a lower state budget".into());
    }
    if resume && max_cross > saved_cap {
        for front in [&mut fronts.0, &mut fronts.1] {
            front.queue = (0..front.nodes.len()).collect();
            front.stack.clear();
            front.expanded.clear();
            front.burst = 0;
            for node in &mut front.nodes {
                node.cursor = 0;
            }
        }
    }
    let mut state_count = fronts.0.nodes.len() + fronts.1.nodes.len();
    let mut shared = if let Some(endpoint_path) = shared_path {
        let init = (|| -> Result<(SharedClient, Option<(usize, SharedHit)>), String> {
            let endpoint = read_endpoint(&endpoint_path)?;
            let client_id = shared_client.as_deref().expect("paired CLI option");
            let mut shared = SharedClient::connect(&endpoint, client_id, id, seed)?;
            // ROOT binds both endpoints; BATCH publishes every restored node
            // and checks the initial roots before the state-budget gate.
            shared.root(0, "-", "-", &source)?;
            shared.root(1, "-", "-", &target)?;
            if let Some(hit) = shared.batch(0, &fronts.0.nodes)? {
                return Ok((shared, Some((0, hit))));
            }
            if let Some(hit) = shared.batch(1, &fronts.1.nodes)? {
                return Ok((shared, Some((1, hit))));
            }
            Ok((shared, None))
        })();
        match init {
            Ok((client, Some((side, hit)))) => {
                save_state(
                    &cp, id, &source, &target, max_cross, limit, &fronts.0, &fronts.1, turn,
                    topology,
                )?;
                let (query_front, query_root) = if side == 0 {
                    (&fronts.0, &source)
                } else {
                    (&fronts.1, &target)
                };
                let _ = client;
                return emit_shared_hit(id, query_front, side, query_root, &hit, &out);
            }
            Ok((client, None)) => Some(client),
            Err(error) => {
                save_state(
                    &cp, id, &source, &target, max_cross, limit, &fronts.0, &fronts.1, turn,
                    topology,
                )?;
                return Err(error);
            }
        }
    } else {
        None
    };
    let mut last_saved = state_count;
    if intersect(&fronts.0, &fronts.1).is_some() {
        return write_connection(id, &source, &target, &fronts, &out);
    }
    loop {
        let status = if state_count >= limit {
            Some("state_budget")
        } else if !fronts.0.pending() && !fronts.1.pending() {
            Some("cap_exhausted")
        } else {
            None
        };
        if let Some(status) = status {
            save_state(
                &cp, id, &source, &target, max_cross, limit, &fronts.0, &fronts.1, turn, topology,
            )?;
            fs::write(
                &out,
                format!("{status}\t{id}\t{state_count}\t{max_cross}\n"),
            )
            .map_err(|e| e.to_string())?;
            return Ok(());
        }
        let side = if !fronts.0.pending() {
            1
        } else if !fronts.1.pending() {
            0
        } else {
            turn
        };
        turn = 1 - side;
        let added = {
            let front = if side == 0 {
                &mut fronts.0
            } else {
                &mut fronts.1
            };
            let parent = front.next_parent().ok_or("missing scheduled parent")?;
            let gc = front.nodes[parent].gc.clone();
            let (moves, regs, outside) = choices(&gc, max_cross, topology);
            if front.nodes[parent].cursor > moves.len() {
                return Err("checkpoint move cursor exceeds available choices".into());
            }
            let mut added = None;
            while front.nodes[parent].cursor < moves.len() {
                let mv = moves[front.nodes[parent].cursor].clone();
                front.nodes[parent].cursor += 1;
                let next = apply_choice(&gc, &mv, &regs, &outside, topology);
                if let Some(node_id) = front.add(next, parent, mv) {
                    added = Some(node_id);
                    state_count += 1;
                    break; // Follow this continuation before materializing alternatives.
                }
            }
            if front.nodes[parent].cursor < moves.len() {
                front.queue.push_back(parent);
            } else {
                front.expanded.insert(parent);
            }
            added
        };
        if let Some(id) = added {
            if let Some(index) = shared.as_mut() {
                let front = if side == 0 { &fronts.0 } else { &fronts.1 };
                let node = &front.nodes[id];
                let response = index.node(
                    side,
                    id,
                    node.parent,
                    node.movement.as_ref(),
                    &node.gc,
                    &node.orbit,
                );
                let hit = match response {
                    Ok(hit) => hit,
                    Err(error) => {
                        save_state(
                            &cp, &a[1], &source, &target, max_cross, limit, &fronts.0, &fronts.1,
                            turn, topology,
                        )?;
                        return Err(error);
                    }
                };
                if let Some(hit) = hit {
                    save_state(
                        &cp, &a[1], &source, &target, max_cross, limit, &fronts.0, &fronts.1, turn,
                        topology,
                    )?;
                    let query_root = if side == 0 { &source } else { &target };
                    return emit_shared_hit(&a[1], front, side, query_root, &hit, &out);
                }
            }
            if meet_added(side, id, &fronts.0, &fronts.1).is_some() {
                return write_connection(&a[1], &source, &target, &fronts, &out);
            }
        }
        if state_count - last_saved >= (state_count / 20).max(10000) {
            save_state(
                &cp, id, &source, &target, max_cross, limit, &fronts.0, &fronts.1, turn, topology,
            )?;
            last_saved = state_count;
            let depth = fronts
                .0
                .nodes
                .iter()
                .chain(&fronts.1.nodes)
                .map(|n| n.depth)
                .max()
                .unwrap();
            eprintln!("progress\t{id}\tstates={state_count}\tmax_depth={depth}\tfully_expanded={}\tcap={max_cross}",
                fronts.0.expanded.len()+fronts.1.expanded.len());
        }
    }
}

fn save_state(
    path: &PathBuf,
    id: &str,
    s: &GaussCode,
    t: &GaussCode,
    cap: usize,
    budget: usize,
    a: &Front,
    b: &Front,
    turn: usize,
    topology: Topology,
) -> Result<(), String> {
    if a.topology != topology || b.topology != topology {
        return Err("checkpoint topology does not match search".into());
    }
    let (magic, version) = match topology {
        Topology::Plane => ("GCS5", format!("all8-depth64-r3-seed{}", search_seed())),
        Topology::Sphere => (
            "GCS6",
            format!("sphere-v1-all8-depth64-r3-seed{}", search_seed()),
        ),
    };
    let mut o = format!(
        "{magic}\t{version}\t{id}\t{cap}\t{budget}\t{}\t{}\t{turn}\n",
        enc(s),
        enc(t)
    );
    for (side, f) in [("L", a), ("R", b)] {
        for (i, n) in f.nodes.iter().enumerate() {
            o.push_str(&format!(
                "N\t{side}\t{i}\t{}\t{}\t{}\t{}\t{}\n",
                n.parent
                    .map(|x| x.to_string())
                    .unwrap_or_else(|| "-".into()),
                n.depth,
                n.movement
                    .as_ref()
                    .map(move_enc)
                    .unwrap_or_else(|| "-".into()),
                enc(&n.gc),
                n.cursor
            ));
        }
        o.push_str(&format!("B\t{side}\t{}\n", f.burst));
        for x in &f.stack {
            o.push_str(&format!("S\t{side}\t{x}\n"));
        }
        for q in &f.queue {
            o.push_str(&format!("Q\t{side}\t{q}\n"));
        }
        for x in &f.expanded {
            o.push_str(&format!("E\t{side}\t{x}\n"));
        }
    }
    let tmp = path.with_extension("tmp");
    fs::write(&tmp, o).map_err(|e| e.to_string())?;
    fs::rename(tmp, path).map_err(|e| e.to_string())
}
fn arr4(s: &str) -> Result<[i32; 4], String> {
    let v: Vec<i32> = s
        .split(',')
        .map(|x| x.parse().map_err(|_| "invalid move integer".to_string()))
        .collect::<Result<_, _>>()?;
    v.try_into().map_err(|_| "invalid move tuple length".into())
}
fn pair(s: &str) -> Result<(i32, i32), String> {
    let v = arr4(&format!("{},0,0", s))?;
    Ok((v[0], v[1]))
}
fn field<'a>(p: &'a [&str], i: usize) -> Result<&'a str, String> {
    p.get(i)
        .copied()
        .ok_or_else(|| "truncated move record".into())
}
fn parse_move(s: &str) -> Result<Option<Move>, String> {
    if s == "-" {
        return Ok(None);
    }
    let p: Vec<_> = s.split(':').collect();
    let m = match p.first().copied().unwrap_or("") {
        "r1-" => Move::R1Remove(field(&p, 1)?.parse().map_err(|_| "bad r1 label")?),
        "r2-" => Move::R2Remove(arr4(field(&p, 1)?)?, arr4(field(&p, 2)?)?),
        "r1+" => Move::R1Add(
            field(&p, 1)?.parse().map_err(|_| "bad arc")?,
            field(&p, 2)?.parse().map_err(|_| "bad sign")?,
            field(&p, 3)?.parse().map_err(|_| "bad over")?,
        ),
        "r2+" => Move::R2Add(
            pair(field(&p, 1)?)?,
            pair(field(&p, 2)?)?,
            field(&p, 3)?.parse().map_err(|_| "bad over")?,
            field(&p, 4)?.parse().map_err(|_| "bad side")?,
        ),
        "r3" => {
            let w = field(&p, 1)?
                .split(';')
                .map(|x| {
                    let a = arr4(&format!("{},0,0", x))?;
                    Ok::<[i32; 2], String>([a[0], a[1]])
                })
                .collect::<Result<Vec<_>, _>>()?;
            let t = field(&p, 2)?
                .split(';')
                .map(|x| {
                    let a = arr4(&format!("{},0,0", x))?;
                    Ok::<(i32, i32), String>((a[0], a[1]))
                })
                .collect::<Result<Vec<_>, _>>()?;
            Move::R3(w, t)
        }
        _ => return Err("unknown checkpoint move".into()),
    };
    Ok(Some(m))
}
fn load_state(
    p: &PathBuf,
    id: &str,
    s: &GaussCode,
    t: &GaussCode,
    topology: Topology,
) -> Result<(Front, Front, usize, usize, usize), String> {
    let raw = fs::read_to_string(p).map_err(|e| format!("checkpoint read: {e}"))?;
    let mut lines = raw.lines();
    let h: Vec<_> = lines
        .next()
        .ok_or("empty checkpoint")?
        .split('\t')
        .collect();
    if h.len() != 8 {
        return Err("checkpoint schema mismatch".into());
    }
    let expected = match topology {
        Topology::Plane => ("GCS5", format!("all8-depth64-r3-seed{}", search_seed())),
        Topology::Sphere => (
            "GCS6",
            format!("sphere-v1-all8-depth64-r3-seed{}", search_seed()),
        ),
    };
    if h[0] != expected.0 || h[1] != expected.1 {
        if (topology == Topology::Sphere && h[0] == "GCS5")
            || (topology == Topology::Plane && h[0] == "GCS6")
        {
            return Err("checkpoint topology mismatch".into());
        }
        return Err("checkpoint schema mismatch".into());
    }
    if h[2] != id {
        return Err("checkpoint job ID mismatch".into());
    }
    if strict_code(h[5], topology)? != *s || strict_code(h[6], topology)? != *t {
        return Err("checkpoint source/target mismatch".into());
    }
    let turn: usize = h[7].parse().map_err(|_| "invalid turn")?;
    if turn > 1 {
        return Err("invalid saved turn".into());
    }
    let cap = h[3].parse().map_err(|_| "bad saved cap")?;
    let budget = h[4].parse().map_err(|_| "bad saved state budget")?;
    let mut fronts: [Front; 2] = [
        Front::new(s.clone(), topology),
        Front::new(t.clone(), topology),
    ];
    for f in &mut fronts {
        f.nodes.clear();
        f.seen.clear();
        f.queue.clear();
        f.expanded.clear();
    }
    let mut scheduled = [HashSet::new(), HashSet::new()];
    let mut bursts = [false, false];
    for line in lines {
        let f: Vec<_> = line.split('\t').collect();
        match f.first().copied().unwrap_or("") {
            "N" => {
                if f.len() != 8 {
                    return Err("bad node checkpoint row".into());
                }
                let side = if f[1] == "L" {
                    0
                } else if f[1] == "R" {
                    1
                } else {
                    return Err("bad front id".into());
                };
                let id: usize = f[2].parse().map_err(|_| "bad node id")?;
                let parent: Option<usize> = if f[3] == "-" {
                    None
                } else {
                    Some(f[3].parse().map_err(|_| "bad parent id")?)
                };
                let depth = f[4].parse().map_err(|_| "bad depth")?;
                let movement = parse_move(f[5])?;
                let g = strict_code(f[6], topology)?;
                let cursor = f[7].parse().map_err(|_| "invalid cursor")?;
                if g.signs.len() > cap {
                    return Err("node above saved cap".into());
                }
                if id != fronts[side].nodes.len() {
                    return Err("noncontiguous node ids".into());
                }
                if let Some(par) = parent {
                    if par >= id || movement.is_none() || fronts[side].nodes[par].depth + 1 != depth
                    {
                        return Err("invalid predecessor".into());
                    }
                } else if id != 0
                    || depth != 0
                    || movement.is_some()
                    || g != if side == 0 { s.clone() } else { t.clone() }
                {
                    return Err("checkpoint root mismatch".into());
                }
                let orbit = orbit_key(&g, topology);
                if fronts[side].seen.insert(orbit.clone(), id).is_some() {
                    return Err("duplicate checkpoint state".into());
                }
                fronts[side].nodes.push(Node {
                    gc: g,
                    orbit,
                    parent,
                    movement,
                    depth,
                    cursor,
                });
            }
            "Q" | "S" | "E" | "B" => {
                if f.len() != 3 {
                    return Err("bad scheduler row".into());
                }
                let side = match f[1] {
                    "L" => 0,
                    "R" => 1,
                    _ => return Err("bad front id".into()),
                };
                let x: usize = f[2].parse().map_err(|_| "bad scheduler integer")?;
                if f[0] == "B" {
                    if bursts[side] || x > 64 {
                        return Err("invalid burst".into());
                    }
                    bursts[side] = true;
                    fronts[side].burst = x;
                } else {
                    if x >= fronts[side].nodes.len() || !scheduled[side].insert(x) {
                        return Err("invalid/duplicate scheduler ID".into());
                    }
                    match f[0] {
                        "Q" => fronts[side].queue.push_back(x),
                        "S" => fronts[side].stack.push(x),
                        _ => {
                            fronts[side].expanded.insert(x);
                        }
                    }
                }
            }
            _ => return Err("unknown checkpoint row".into()),
        }
    }
    if bursts != [true, true]
        || fronts.iter().any(|f| {
            f.nodes.is_empty()
                || f.nodes[0].parent.is_some()
                || f.queue.iter().any(|&i| i >= f.nodes.len())
                || f.queue.len() + f.stack.len() + f.expanded.len() != f.nodes.len()
        })
    {
        return Err("invalid saved frontier".into());
    }
    let [left, right] = fronts;
    Ok((left, right, cap, budget, turn))
}
fn main() {
    if let Err(e) = main_run() {
        eprintln!("gauss_connect: {e}");
        std::process::exit(2)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    const A: &str = "-1 -2 3 2 -4 5 1 -5 4 -3|-++--|2 3 10";
    const B: &str = "-1 -2 3 2 -4 5 1 -5 4 -3|-++--|0 6 7";

    fn certificate_roundtrips_one_move(
        dir: &std::path::Path,
        id: &str,
        source: &GaussCode,
        movement: Move,
        target: &GaussCode,
    ) {
        let topology = Topology::Sphere;
        let mut left = Front::new(source.clone(), topology);
        assert!(left.add(target.clone(), 0, movement).is_some());
        let right = Front::new(target.clone(), topology);
        let fronts = (left, right);
        let jobs = dir.join(format!("{id}.tsv"));
        let cert = dir.join(format!("{id}.cert"));
        fs::write(&jobs, format!("{id}\t{}\t{}\n", enc(source), enc(target))).unwrap();
        write_connection(id, source, target, &fronts, &cert).unwrap();
        let args = vec![
            jobs.to_string_lossy().to_string(),
            id.to_string(),
            cert.to_string_lossy().to_string(),
        ];
        verify_cli(&args, topology).unwrap();
    }

    #[test]
    fn all_eight_images_share_one_key_without_rewriting_nodes() {
        for gc in [code(A).unwrap(), code(B).unwrap(), code("||0").unwrap()] {
            let key = orbit_key(&gc, Topology::Plane);
            let mut front = Front::new(gc.clone(), Topology::Plane);
            for (_, img) in images(&gc) {
                assert_eq!(orbit_key(&img, Topology::Plane), key);
                // This attempted insertion must be discarded before its move
                // is used: symmetry-equivalent states need no fabricated path.
                assert!(front.add(img, 0, Move::R1Remove(1)).is_none());
            }
            assert_eq!(front.nodes.len(), 1);
            assert_eq!(front.nodes[0].gc, gc);
        }
        assert_ne!(
            orbit_key(&code(A).unwrap(), Topology::Plane),
            orbit_key(&code(B).unwrap(), Topology::Plane)
        );
    }

    #[test]
    fn meeting_names_the_exact_transform_between_raw_nodes() {
        let original = code(A).unwrap();
        for (_, left) in images(&original) {
            for (_, right) in images(&original) {
                let a = Front::new(left.clone(), Topology::Plane);
                let b = Front::new(right.clone(), Topology::Plane);
                for side in [0, 1] {
                    let (i, j, g) = meet_added(side, 0, &a, &b).unwrap();
                    assert_eq!((i, j), (0, 0));
                    assert_eq!(transform(g, &right, Topology::Plane).unwrap(), left);
                }
            }
        }
    }

    #[test]
    fn shared_hit_emits_replayable_original_root_to_nonrepresentative_diagram() {
        let source = code("-1 1|-|0 1 2").unwrap();
        let (moves, regs, outside) = choices(&source, 3, Topology::Plane);
        let (movement, target) = moves
            .into_iter()
            .find_map(|movement| {
                let next = apply_choice(&source, &movement, &regs, &outside, Topology::Plane);
                (next != source).then_some((movement, next))
            })
            .expect("fixture has a legal diagram move");
        let mut query = Front::new(source.clone(), Topology::Plane);
        let node_id = query.add(target.clone(), 0, movement).unwrap();
        let hit = SharedHit {
            component: "catalogue-component-nonrepresentative".into(),
            root: target.clone(),
            terminal: target,
            query_node: node_id,
            path: Vec::new(),
        };
        let temp = std::env::temp_dir().join(format!(
            "gauss-connect-shared-{}-{}",
            std::process::id(),
            node_id
        ));
        let _ = fs::remove_dir_all(&temp);
        fs::create_dir_all(&temp).unwrap();
        let cert = temp.join("hit.tsv");
        emit_shared_hit("job", &query, 0, &source, &hit, &cert).unwrap();
        let jobs = cert.with_extension("jobs.tsv");
        let job_id = format!("job_shared_{node_id}");
        verify_cli(
            &[
                jobs.display().to_string(),
                job_id,
                cert.display().to_string(),
            ],
            Topology::Plane,
        )
        .unwrap();
        let provenance = fs::read_to_string(cert.with_extension("shared.tsv")).unwrap();
        assert!(provenance.contains("catalogue-component-nonrepresentative"));
        fs::remove_dir_all(temp).unwrap();
    }

    #[test]
    fn shared_hit_uses_actual_right_query_root_and_all_eight_terminal_images() {
        let query_root = code(A).unwrap();
        let query = Front::new(query_root.clone(), Topology::Plane);
        let temp = std::env::temp_dir().join(format!(
            "gauss-connect-shared-images-{}",
            std::process::id()
        ));
        let _ = fs::remove_dir_all(&temp);
        fs::create_dir_all(&temp).unwrap();
        for (i, (_, matched)) in images(&query_root).into_iter().enumerate() {
            let hit = SharedHit {
                component: format!("component-{i}"),
                root: matched.clone(),
                terminal: matched,
                query_node: 0,
                path: Vec::new(),
            };
            let cert = temp.join(format!("right-{i}.tsv"));
            emit_shared_hit("right_job", &query, 1, &query_root, &hit, &cert).unwrap();
            let jobs = cert.with_extension("jobs.tsv");
            let fields: Vec<_> = fs::read_to_string(&jobs)
                .unwrap()
                .lines()
                .nth(1)
                .unwrap()
                .split('\t')
                .map(str::to_owned)
                .collect();
            assert_eq!(
                fields[1],
                enc(&query_root),
                "side-R query must be the derived source"
            );
            assert_eq!(fields[2], enc(&hit.root));
            verify_cli(
                &[
                    jobs.display().to_string(),
                    fields[0].clone(),
                    cert.display().to_string(),
                ],
                Topology::Plane,
            )
            .unwrap();
        }
        fs::remove_dir_all(temp).unwrap();
    }

    #[test]
    fn shared_hit_rejects_wrong_terminal_transform_and_nonreplaying_catalogue_trace() {
        let query_root = code(A).unwrap();
        let query = Front::new(query_root.clone(), Topology::Plane);
        let unrelated = code(B).unwrap();
        let temp = std::env::temp_dir().join(format!(
            "gauss-connect-shared-reject-{}",
            std::process::id()
        ));
        let _ = fs::remove_dir_all(&temp);
        fs::create_dir_all(&temp).unwrap();
        let cert = temp.join("bad.tsv");
        let bad_transform = SharedHit {
            component: "wrong".into(),
            root: unrelated.clone(),
            terminal: unrelated.clone(),
            query_node: 0,
            path: Vec::new(),
        };
        assert!(emit_shared_hit("bad", &query, 0, &query_root, &bad_transform, &cert).is_err());
        let nonreplay = SharedHit {
            component: "wrong-path".into(),
            root: unrelated.clone(),
            terminal: query_root.clone(),
            query_node: 0,
            path: Vec::new(),
        };
        assert!(emit_shared_hit("bad", &query, 0, &query_root, &nonreplay, &cert).is_err());
        fs::remove_dir_all(temp).unwrap();
    }

    #[test]
    fn catalogue_orbit_export_preserves_partition_component_ids_and_rejects_duplicate_ids() {
        let temp =
            std::env::temp_dir().join(format!("gauss-connect-catalogue-{}", std::process::id()));
        let _ = fs::remove_dir_all(&temp);
        fs::create_dir_all(&temp).unwrap();
        let input = temp.join("raw.tsv");
        let output = temp.join("orbits.tsv");
        fs::write(
            &input,
            format!(
                "partition\tcomponent\tdiagram_id\tgc\np1\tc1\td1\t{}\np2\tc2\td2\t{}\n",
                A, B
            ),
        )
        .unwrap();
        catalogue_orbits(input.to_str().unwrap(), output.to_str().unwrap()).unwrap();
        let rows: Vec<_> = fs::read_to_string(&output)
            .unwrap()
            .lines()
            .map(str::to_owned)
            .collect();
        assert_eq!(rows[0], "partition\tcomponent\tdiagram_id\tgc\torbit_gc");
        assert!(rows[1].starts_with("p1\tc1\td1\t"));
        assert!(rows[2].starts_with("p2\tc2\td2\t"));
        fs::write(
            &input,
            format!(
                "partition\tcomponent\tdiagram_id\tgc\np1\tc1\td1\t{}\np2\tc2\td1\t{}\n",
                A, B
            ),
        )
        .unwrap();
        assert!(catalogue_orbits(input.to_str().unwrap(), output.to_str().unwrap()).is_err());
        fs::remove_dir_all(temp).unwrap();
    }

    #[test]
    fn generated_moves_replay_with_exterior_regions_and_orbit_keys() {
        let cases = [
            A,
            B,
            "-1 1|-|0 1 2",
            "||0",
            "-1 -2 -3 1 4 3 5 -5 2 -4|--++-|7",
        ];
        let mut kinds = HashSet::new();
        for raw in cases {
            let gc = code(raw).unwrap();
            let (moves, regs, out) = choices(&gc, 7, Topology::Plane);
            assert_eq!(moves, choices(&gc, 7, Topology::Plane).0);
            for mv in moves {
                kinds.insert(move_enc(&mv).split(':').next().unwrap().to_string());
                let child = apply_choice(&gc, &mv, &regs, &out, Topology::Plane);
                assert_eq!(code(&enc(&child)).unwrap(), child);
                assert!(replay(
                    &gc,
                    &child,
                    &[(gc.clone(), mv, child.clone())],
                    Topology::Plane
                ));
                let key = orbit_key(&child, Topology::Plane);
                for (_, img) in images(&child) {
                    assert_eq!(orbit_key(&img, Topology::Plane), key);
                }
            }
        }
        for kind in ["r1-", "r1+", "r2+", "r3"] {
            assert!(kinds.contains(kind));
        }
    }

    #[test]
    fn sphere_scheduling_preserves_moves_prioritizes_r3_and_uses_seed_ties() {
        let fixtures = [
            code_for("-1 2 1 -2|--|0", Topology::Sphere).unwrap(),
            code_for("-1 -2 -3 1 4 3 5 -5 2 -4|--++-|7", Topology::Sphere).unwrap(),
        ];
        let mut observed_r3_insertion = false;
        let mut observed_seed_order = false;
        for gc in &fixtures {
            let expected = sphere::enumerate_moves(gc, gc.crossings.len() / 2 + 2)
                .into_iter()
                .map(|movement| from_sphere_move(movement, gc))
                .map(|movement| move_enc(&movement))
                .collect::<HashSet<_>>();
            let order0 = sphere_choices_for_seed(gc, gc.crossings.len() / 2 + 2, 0);
            let actual = order0.iter().map(move_enc).collect::<HashSet<_>>();
            assert_eq!(actual, expected, "scheduling must retain every move");
            let order1 = sphere_choices_for_seed(gc, gc.crossings.len() / 2 + 2, 1);
            if order0.iter().map(move_enc).collect::<Vec<_>>()
                != order1.iter().map(move_enc).collect::<Vec<_>>()
            {
                observed_seed_order = true;
            }
            let useful = order0
                .iter()
                .enumerate()
                .filter(|(_, movement)| sphere_insertion_enables_r3(gc, movement))
                .map(|(i, _)| i)
                .collect::<Vec<_>>();
            if !useful.is_empty() {
                observed_r3_insertion = true;
                let last_useful = *useful.iter().max().unwrap();
                for (i, movement) in order0.iter().enumerate() {
                    if matches!(movement, Move::R1Add(..) | Move::R2Add(..))
                        && !sphere_insertion_enables_r3(gc, movement)
                    {
                        assert!(i > last_useful, "R3-enabling insertions should rank first");
                    }
                }
            }
        }
        assert!(
            observed_r3_insertion,
            "fixture set should include useful insertions"
        );
        assert!(
            observed_seed_order,
            "different seeds should change tie order"
        );
    }

    #[test]
    fn useful_insertions_precede_others_without_dropping_them() {
        let gc = code(A).unwrap();
        let (moves, regs, out) = choices(&gc, 8, Topology::Plane);
        let proved = Move::R1Add(8, 1, 0);
        assert!(insertion_enables_r3(&gc, &proved, &regs, &out));
        let useful = moves.iter().position(|m| m == &proved).unwrap();
        for (i, m) in moves.iter().enumerate() {
            if matches!(m, Move::R1Add(..) | Move::R2Add(..))
                && !insertion_enables_r3(&gc, m, &regs, &out)
            {
                assert!(i > useful);
            }
        }
        let empty = code("||0").unwrap();
        let (em, er, eo) = choices(&empty, 1, Topology::Plane);
        assert_eq!(em.len(), 4);
        assert!(em
            .iter()
            .all(|m| !insertion_enables_r3(&empty, m, &er, &eo)));
    }

    #[test]
    fn depth_burst_returns_to_deferred_alternatives() {
        let mut front = Front::new(code(A).unwrap(), Topology::Plane);
        front.queue = VecDeque::from([0]);
        front.stack = vec![1];
        front.burst = 63;
        assert_eq!(front.next_parent(), Some(1));
        front.stack.push(2);
        assert_eq!(front.next_parent(), Some(0));
        assert_eq!(front.queue, VecDeque::from([2]));
        assert_eq!(front.burst, 1);
    }

    #[test]
    fn spherical_exterior_monogon_is_a_legal_move_only_in_sphere_mode() {
        let raw = "-1 1|-|1";
        let planar = code(raw).unwrap();
        let planar_regions = regions(&build_pd(&planar));
        assert!(search_r1(&planar, &planar_regions).is_empty());
        assert!(!choices(&planar, 1, Topology::Plane)
            .0
            .iter()
            .any(|m| matches!(m, Move::R1Remove(_))));

        let sphere_gc = code_for(raw, Topology::Sphere).unwrap();
        let movement = sphere::enumerate_moves(&sphere_gc, 1)
            .into_iter()
            .find(|m| matches!(m, SphereMove::RemoveR1(_)))
            .unwrap();
        let local = from_sphere_move(movement.clone(), &sphere_gc);
        let target = sphere::apply_move(&sphere_gc, &movement);
        assert!(target.crossings.is_empty());
        assert!(replay(
            &sphere_gc,
            &target,
            &[(sphere_gc.clone(), local, target.clone())],
            Topology::Sphere
        ));
    }

    #[test]
    fn spherical_rii_and_r3_edges_replay_and_reject_illegal_descriptions() {
        let rii_source = code_for("-1 2 1 -2|--|0", Topology::Sphere).unwrap();
        let rii_add = sphere::enumerate_moves(&rii_source, 4)
            .into_iter()
            .find(|m| matches!(m, SphereMove::AddR2 { .. }))
            .unwrap();
        let rii_target = sphere::apply_move(&rii_source, &rii_add);
        let rii_local = from_sphere_move(rii_add.clone(), &rii_source);
        assert!(replay(
            &rii_source,
            &rii_target,
            &[(rii_source.clone(), rii_local.clone(), rii_target.clone())],
            Topology::Sphere
        ));
        let cert_dir = std::env::temp_dir().join(format!(
            "gauss-connect-move-certs-{}-{}",
            std::process::id(),
            search_seed()
        ));
        fs::create_dir_all(&cert_dir).unwrap();
        certificate_roundtrips_one_move(
            &cert_dir,
            "rii",
            &rii_source,
            rii_local.clone(),
            &rii_target,
        );
        let remove = sphere::enumerate_moves(&rii_target, 4)
            .into_iter()
            .find(|m| {
                matches!(m, SphereMove::RemoveR2(_))
                    && sphere::apply_move(&rii_target, m) == rii_source
            })
            .unwrap();
        let remove_local = from_sphere_move(remove, &rii_target);
        let mut bad_labels = remove_local.clone();
        if let Move::R2Remove(_, labels) = &mut bad_labels {
            labels[0] = labels[0].saturating_add(1);
        }
        assert!(!replay(
            &rii_target,
            &rii_source,
            &[(rii_target.clone(), bad_labels, rii_source.clone())],
            Topology::Sphere
        ));
        assert!(replay(
            &rii_target,
            &rii_source,
            &[(rii_target.clone(), remove_local, rii_source.clone())],
            Topology::Sphere
        ));

        let r3_source = code_for("-1 -2 -3 1 4 3 5 -5 2 -4|--++-|7", Topology::Sphere).unwrap();
        let r3 = sphere::enumerate_moves(&r3_source, 5)
            .into_iter()
            .find(|m| matches!(m, SphereMove::R3 { .. }))
            .unwrap();
        let r3_target = sphere::apply_move(&r3_source, &r3);
        let r3_local = from_sphere_move(r3.clone(), &r3_source);
        assert!(replay(
            &r3_source,
            &r3_target,
            &[(r3_source.clone(), r3_local.clone(), r3_target.clone())],
            Topology::Sphere
        ));
        certificate_roundtrips_one_move(&cert_dir, "r3", &r3_source, r3_local.clone(), &r3_target);
        let mut bad_r3 = r3_local;
        if let Move::R3(_, triangle) = &mut bad_r3 {
            triangle[0].0 = triangle[0].0.saturating_add(1);
        }
        assert!(!replay(
            &r3_source,
            &r3_target,
            &[(r3_source.clone(), bad_r3, r3_target.clone())],
            Topology::Sphere
        ));
        fs::remove_dir_all(cert_dir).unwrap();
        assert!(!replay(
            &r3_source,
            &r3_target,
            &[(
                r3_source.clone(),
                Move::R1Remove(i32::MAX),
                r3_target.clone()
            )],
            Topology::Sphere
        ));
    }

    #[test]
    fn sphere_certificate_requires_canonical_codes_and_sphere_header() {
        assert!(strict_code("-2 1|-|1", Topology::Sphere).is_err());
        assert!(strict_code("1 2 -1", Topology::Sphere).is_err());
        let dir = std::env::temp_dir().join(format!(
            "gauss-connect-verify-{}-{}",
            std::process::id(),
            search_seed()
        ));
        fs::create_dir_all(&dir).unwrap();
        let jobs = dir.join("jobs.tsv");
        let cert = dir.join("sphere.cert");
        fs::write(&jobs, "empty\t||0\t||0\n").unwrap();
        fs::write(
            &cert,
            "connected-sphere-v1\tempty\tidentity\t||0\t||0\t0\tsphere-v1\ntransform\tidentity\t||0\n",
        )
        .unwrap();
        let args = vec![
            jobs.to_string_lossy().to_string(),
            "empty".into(),
            cert.to_string_lossy().to_string(),
        ];
        assert!(verify_cli(&args, Topology::Sphere).is_ok());
        assert!(verify_cli(&args, Topology::Plane).is_err());
        fs::write(
            &cert,
            "connected\tempty\tidentity\t||0\t||0\t0\ntransform\tidentity\t||0\n",
        )
        .unwrap();
        assert!(verify_cli(&args, Topology::Sphere).is_err());
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn spherical_symmetry_terminal_is_named_and_verified() {
        let topology = Topology::Sphere;
        let source = code_for("-1 -2 -3 1 4 3 5 -5 2 -4|--++-|7", topology).unwrap();
        let (_, target) = topology
            .images(&source)
            .into_iter()
            .find(|(name, image)| *name != "identity" && image != &source)
            .unwrap();
        let fronts = (
            Front::new(source.clone(), topology),
            Front::new(target.clone(), topology),
        );
        let dir = std::env::temp_dir().join(format!(
            "gauss-connect-symmetry-cert-{}-{}",
            std::process::id(),
            search_seed()
        ));
        fs::create_dir_all(&dir).unwrap();
        let jobs = dir.join("sym.tsv");
        let cert = dir.join("sym.cert");
        fs::write(&jobs, format!("sym\t{}\t{}\n", enc(&source), enc(&target))).unwrap();
        write_connection("sym", &source, &target, &fronts, &cert).unwrap();
        let header = fs::read_to_string(&cert).unwrap();
        assert!(header.starts_with("connected-sphere-v1\tsym\t"));
        assert!(!header.starts_with("connected-sphere-v1\tsym\tidentity\t"));
        let args = vec![
            jobs.to_string_lossy().to_string(),
            "sym".into(),
            cert.to_string_lossy().to_string(),
        ];
        verify_cli(&args, topology).unwrap();
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn checkpoint_headers_bind_search_topology() {
        let dir = std::env::temp_dir().join(format!(
            "gauss-connect-checkpoint-{}-{}",
            std::process::id(),
            search_seed()
        ));
        fs::create_dir_all(&dir).unwrap();
        let sphere_code = code_for("||0", Topology::Sphere).unwrap();
        let sphere_front = Front::new(sphere_code.clone(), Topology::Sphere);
        let sphere_path = dir.join("sphere.chk");
        save_state(
            &sphere_path,
            "job",
            &sphere_code,
            &sphere_code,
            2,
            2,
            &sphere_front,
            &sphere_front,
            0,
            Topology::Sphere,
        )
        .unwrap();
        assert!(load_state(
            &sphere_path,
            "job",
            &sphere_code,
            &sphere_code,
            Topology::Sphere
        )
        .is_ok());
        assert!(load_state(
            &sphere_path,
            "job",
            &sphere_code,
            &sphere_code,
            Topology::Plane
        )
        .err()
        .unwrap()
        .contains("topology mismatch"));

        let plane_code = code("||0").unwrap();
        let plane_front = Front::new(plane_code.clone(), Topology::Plane);
        let plane_path = dir.join("plane.chk");
        save_state(
            &plane_path,
            "job",
            &plane_code,
            &plane_code,
            2,
            2,
            &plane_front,
            &plane_front,
            0,
            Topology::Plane,
        )
        .unwrap();
        assert!(fs::read_to_string(&plane_path)
            .unwrap()
            .starts_with("GCS5\tall8-depth64-r3-seed0\t"));
        assert!(load_state(
            &plane_path,
            "job",
            &sphere_code,
            &sphere_code,
            Topology::Sphere
        )
        .err()
        .unwrap()
        .contains("topology mismatch"));
        fs::remove_dir_all(dir).unwrap();
    }
}
