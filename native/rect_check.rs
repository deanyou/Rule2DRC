// Batch protocol: kind threshold ax ay au av [bx by bu bv], one bit per line.
use floorplan_core::Rect;
use std::io::{self, BufRead, Write};

fn rect(v: &[i64]) -> Rect {
    assert!(v[0] < v[2] && v[1] < v[3]);
    Rect {x:v[0] as f64, y:v[1] as f64, width:(v[2]-v[0]) as f64, height:(v[3]-v[1]) as f64}
}

fn main() {
    let mut out = io::BufWriter::new(io::stdout().lock());
    let mut batch = Vec::new();
    let worker = std::env::args().nth(1).as_deref() == Some("--worker");
    for line in io::stdin().lock().lines() {
        let line = line.unwrap();
        if worker && line.starts_with('@') {
            assert_eq!(line[1..].parse::<usize>().unwrap(), batch.len());
            out.write_all(&batch).unwrap();
            writeln!(out).unwrap();
            out.flush().unwrap();
            batch.clear();
            continue;
        }
        let mut fields = line.split_whitespace();
        let kind = fields.next().unwrap();
        let v: Vec<i64> = fields.map(|x| x.parse().unwrap()).collect();
        assert_eq!(v.len(), if kind == "width_min" {5} else {9});
        assert!(v.iter().all(|n| n.unsigned_abs() <= 1 << 48));
        let d = v[0] as f64;
        assert!(d >= 0.0);
        let a = rect(&v[1..]);
        let ok = if kind == "width_min" {
            a.width.min(a.height) >= d
        } else {
            let b = rect(&v[5..]);
            let halo = Rect {x:a.x-d, y:a.y-d, width:a.width+2.0*d, height:a.height+2.0*d};
            match kind {
                "enclosed" => b.x <= halo.x && b.y <= halo.y && b.right() >= halo.right() && b.top() >= halo.top(),
                "spacing_self" | "separation" | "no_overlap" => halo.overlap(&b) == 0.0,
                _ => panic!("unknown rule"),
            }
        };
        if worker {
            batch.push(b'0' + u8::from(ok));
        } else {
            writeln!(out, "{}", u8::from(ok)).unwrap();
        }
    }
}
