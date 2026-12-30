// Each factor is scheduled exactly when its last variable becomes bound.
use std::io::{self, Read, BufRead, Write};
type Score = (u128, usize, u128);
struct Factor {
    ids: Vec<usize>,
    bits: Vec<u8>,
}
struct Search {
    cost: Vec<Vec<u128>>,
    factors: Vec<Vec<Factor>>,
    best: Option<(Score, Vec<usize>)>,
    visited: usize,
}
impl Search {
    fn visit(&mut self, x: &mut Vec<usize>, s: Score) {
        let i = x.len();
        if i == self.cost.len() {
            self.best = Some((s, x.clone()));
            return;
        }
        for j in 0..self.cost[i].len() {
            self.visited += 1;
            let c = self.cost[i][j];
            let next = (
                s.0.checked_add(c).expect("cost overflow"),
                s.1 + usize::from(c > 0),
                s.2.max(c),
            );
            if self.best.as_ref().is_some_and(|b| next >= b.0) {
                continue;
            }
            x.push(j);
            if self.factors[i].iter().all(|f| {
                let index = f.ids.iter().fold(0, |a, &k| a * self.cost[k].len() + x[k]);
                f.bits[index] == b'1'
            }) {
                self.visit(x, next)
            }
            x.pop();
        }
    }
}
fn main() {
    if std::env::args().nth(1).as_deref()==Some("--worker"){
        for line in io::stdin().lock().lines(){
            solve(&line.unwrap());
            io::stdout().flush().unwrap();
        }
        return
    }
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    solve(&input);
}
fn solve(input:&str){
    let mut tokens = input.split_whitespace();
    let mut s = Search {
        cost: vec![],
        factors: vec![],
        best: None,
        visited: 0,
    };
    for line in tokens.by_ref().take_while(|v| *v != "-") {
        s.cost
            .push(line.split(',').map(|a| a.parse().unwrap()).collect());
        s.factors.push(vec![]);
    }
    for line in tokens {
        let (keys, values) = line.split_once(':').unwrap();
        let ids: Vec<usize> = keys.split(',').map(|a| a.parse().unwrap()).collect();
        s.factors[*ids.last().unwrap()].push(Factor {
            ids,
            bits: values.as_bytes().to_vec(),
        });
    }
    s.visit(&mut vec![], (0, 0, 0));
    match s.best {
        Some((_, v)) => println!("{} {:?}", s.visited, v),
        None => println!("{} null", s.visited),
    }
}
