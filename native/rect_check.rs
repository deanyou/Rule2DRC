// Batch protocol: kind threshold ax ay au av [bx by bu bv], one bit per line.
use floorplan_core::Rect;
use std::io::{self, BufRead, Write};

fn rect(v: &[i64]) -> Rect {
    assert!(v[0] < v[2] && v[1] < v[3]);
    Rect {x:v[0] as f64, y:v[1] as f64, width:(v[2]-v[0]) as f64, height:(v[3]-v[1]) as f64}
}

// Each record is [component, left, bottom, right, top]. Equal groups never interact.
fn sweep(v: &[i64]) -> bool {
    let d = v[0];
    assert!(d >= 0 && (v.len()-1)%5 == 0);
    let mut events: Vec<_> = v[1..].chunks_exact(5).collect();
    events.sort_unstable_by_key(|b| b[1]);
    let mut active: Vec<&[i64]> = Vec::new();
    for b in events {
        let r = rect(&b[1..]);
        active.retain(|a| a[3]+d > b[1]);
        for a in &active {
            if a[0] != b[0] {
                let halo = Rect { x:(a[1]-d) as f64, y:(a[2]-d) as f64,
                    width:(a[3]-a[1]+2*d) as f64, height:(a[4]-a[2]+2*d) as f64 };
                if halo.overlap(&r) > 0.0 { return false; }
            }
        }
        active.push(b);
    }
    true
}

// Hosts are disjoint rectangles from merged Manhattan polygons.
fn covers(v: &[i64]) -> bool {
    let n = usize::try_from(v[0]).unwrap() * 4;
    let (cuts, hosts) = v[1..].split_at(n);
    assert_eq!(hosts.len() % 4, 0);
    let mut sorted: Vec<_> = hosts.chunks_exact(4).collect();
    sorted.sort_unstable_by_key(|h| h[0]);
    cuts.chunks_exact(4).all(|c| {
        let mut area = 0i128;
        for h in &sorted {
            if h[0] >= c[2] { break; }
            if h[2] <= c[0] || h[3] <= c[1] || h[1] >= c[3] { continue; }
            let w = h[2].min(c[2]) - h[0].max(c[0]);
            let height = h[3].min(c[3]) - h[1].max(c[1]);
            area += i128::from(w) * i128::from(height);
        }
        area == i128::from(c[2]-c[0])*i128::from(c[3]-c[1])
    })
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
        if worker && kind == "covers" {
            assert!(v.iter().all(|n| n.unsigned_abs() <= 1 << 48));
            batch.push(b'0' + u8::from(covers(&v)));
            continue;
        }
        if worker && kind == "edit" {
            // KLayout hull order: left, top, right, bottom.
            assert!(batch.is_empty() && v.len()==7);
            assert!(v.iter().all(|n| n.unsigned_abs() <= 1 << 48));
            let mut b = [v[0], v[1], v[2], v[3]];
            let (edge, dx, dy) = (v[4], v[5], v[6]);
            let valid = match edge {
                0 | 2 if dy == 0 => { b[edge as usize] += dx; true },
                1 | 3 if dx == 0 => { b[4-edge as usize] += dy; true },
                _ => false,
            };
            if valid && b[0] < b[2] && b[1] < b[3] && b.iter().all(|x| i32::try_from(*x).is_ok()) {
                writeln!(out, "{} {} {} {}", b[0], b[1], b[2], b[3]).unwrap();
            } else {
                writeln!(out, "invalid").unwrap();
            }
            out.flush().unwrap();
            continue;
        }
        if worker && kind == "landing" {
            // Old and edited cut, then old and edited rectangular hosts.
            assert!(v.len() >= 8 && v.len()%8 == 0);
            assert!(v.iter().all(|n| n.unsigned_abs() <= 1 << 48));
            let overlaps = |a: &[i64], b: &[i64]| {
                a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3]
            };
            let unchanged = v[8..].chunks_exact(8).all(|h|
                overlaps(&v,h) == overlaps(&v[4..],&h[4..]));
            batch.push(b'0'+u8::from(unchanged));
            continue;
        }
        if kind != "sweep" {
            assert_eq!(v.len(), if kind == "width_min" {5} else {9});
        }
        assert!(v.iter().all(|n| n.unsigned_abs() <= 1 << 48));
        if worker && kind == "sweep" {
            batch.push(b'0' + u8::from(sweep(&v)));
            continue;
        }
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
