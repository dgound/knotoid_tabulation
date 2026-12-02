use std::fs::{self, File, OpenOptions};
use std::io::{self, Read, Write};
use std::path::Path;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Record {
    pub gc: String,
    pub partition: String,
    pub status: String,
    pub diagnostic: String,
    pub target: String,
    pub affine: String,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Snapshot {
    pub input: String,
    pub settings: String,
    pub round: usize,
    pub stable: usize,
    pub records: Vec<Record>,
}

const MAGIC: &[u8] = b"KNOTOID_CHECKPOINT_V2";

fn put(out: &mut Vec<u8>, s: &str) {
    out.extend_from_slice(&(s.len() as u64).to_le_bytes());
    out.extend_from_slice(s.as_bytes());
}
fn get(data: &[u8], at: &mut usize) -> io::Result<String> {
    if data.len().saturating_sub(*at) < 8 {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "truncated checkpoint length",
        ));
    }
    let mut b = [0u8; 8];
    b.copy_from_slice(&data[*at..*at + 8]);
    *at += 8;
    let n = u64::from_le_bytes(b);
    let n_usize = usize::try_from(n).map_err(|_| {
        io::Error::new(
            io::ErrorKind::InvalidData,
            "checkpoint field length overflow",
        )
    })?;
    if n_usize > data.len().saturating_sub(*at) {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "invalid checkpoint field length",
        ));
    }
    let end = *at + n_usize;
    let s = std::str::from_utf8(&data[*at..end])
        .map_err(|_| io::Error::new(io::ErrorKind::InvalidData, "invalid UTF-8"))?
        .to_owned();
    *at = end;
    Ok(s)
}
fn num(data: &[u8], at: &mut usize) -> io::Result<usize> {
    if data.len().saturating_sub(*at) < 8 {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "truncated checkpoint number",
        ));
    };
    let mut b = [0u8; 8];
    b.copy_from_slice(&data[*at..*at + 8]);
    *at += 8;
    usize::try_from(u64::from_le_bytes(b))
        .map_err(|_| io::Error::new(io::ErrorKind::InvalidData, "checkpoint number overflow"))
}

pub fn save(path: &Path, s: &Snapshot) -> io::Result<()> {
    let mut d = Vec::from(MAGIC);
    put(&mut d, &s.input);
    put(&mut d, &s.settings);
    d.extend_from_slice(&(s.round as u64).to_le_bytes());
    d.extend_from_slice(&(s.stable as u64).to_le_bytes());
    d.extend_from_slice(&(s.records.len() as u64).to_le_bytes());
    for r in &s.records {
        put(&mut d, &r.gc);
        put(&mut d, &r.partition);
        put(&mut d, &r.status);
        put(&mut d, &r.diagnostic);
        put(&mut d, &r.target);
        put(&mut d, &r.affine);
    }
    let stamp = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let tmp = path.with_file_name(format!(
        "{}.tmp.{}.{}",
        path.file_name()
            .and_then(|x| x.to_str())
            .unwrap_or("checkpoint"),
        std::process::id(),
        stamp
    ));
    let mut f = OpenOptions::new().write(true).create_new(true).open(&tmp)?;
    let result = (|| {
        f.write_all(&d)?;
        f.sync_all()
    })();
    drop(f);
    if result.is_err() {
        let _ = fs::remove_file(&tmp);
        return result;
    }
    fs::rename(&tmp, path).or_else(|e| {
        let _ = fs::remove_file(&tmp);
        Err(e)
    })
}
pub fn load(path: &Path) -> io::Result<Snapshot> {
    let mut d = Vec::new();
    File::open(path)?.read_to_end(&mut d)?;
    if d.len() < MAGIC.len() || &d[..MAGIC.len()] != MAGIC {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "checkpoint magic mismatch",
        ));
    };
    let mut a = MAGIC.len();
    let input = get(&d, &mut a)?;
    let settings = get(&d, &mut a)?;
    let round = num(&d, &mut a)?;
    let stable = num(&d, &mut a)?;
    let n = num(&d, &mut a)?;
    if n > d.len().saturating_sub(a) / 48 {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "record count exceeds remaining data",
        ));
    };
    let mut records = Vec::with_capacity(n);
    for _ in 0..n {
        records.push(Record {
            gc: get(&d, &mut a)?,
            partition: get(&d, &mut a)?,
            status: get(&d, &mut a)?,
            diagnostic: get(&d, &mut a)?,
            target: get(&d, &mut a)?,
            affine: get(&d, &mut a)?,
        });
    }
    if a != d.len() {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "trailing checkpoint data",
        ));
    }
    Ok(Snapshot {
        input,
        settings,
        round,
        stable,
        records,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{SystemTime, UNIX_EPOCH};
    fn p() -> std::path::PathBuf {
        std::env::temp_dir().join(format!(
            "kcp-{}",
            SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ))
    }
    fn s(n: usize) -> Snapshot {
        Snapshot {
            input: "a\t\n".into(),
            settings: "x".into(),
            round: n,
            stable: 2,
            records: vec![Record {
                gc: "g".into(),
                partition: "p".into(),
                status: "candidate".into(),
                diagnostic: "".into(),
                target: "".into(),
                affine: "q\n".into(),
            }],
        }
    }
    #[test]
    fn roundtrip() {
        let q = p();
        save(&q, &s(3)).unwrap();
        assert_eq!(load(&q).unwrap(), s(3));
        fs::remove_file(q).unwrap()
    }
    #[test]
    fn truncation() {
        let q = p();
        save(&q, &s(1)).unwrap();
        let mut d = fs::read(&q).unwrap();
        d.pop();
        fs::write(&q, d).unwrap();
        assert!(load(&q).is_err());
        fs::remove_file(q).unwrap()
    }
    #[test]
    fn replace() {
        let q = p();
        save(&q, &s(1)).unwrap();
        save(&q, &s(9)).unwrap();
        assert_eq!(load(&q).unwrap().round, 9);
        fs::remove_file(q).unwrap()
    }
}
