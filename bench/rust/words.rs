use std::collections::HashMap;
use std::fmt::Write;
fn text(lines: usize) -> String {
    let mut s = String::new();
    let mut x: i64 = 7;
    for _ in 0..lines {
        for _ in 0..10 {
            x = (x * 48271) % 2147483647;
            write!(s, "w{} ", x % 20000).unwrap();
        }
        s.push('\n');
    }
    s
}
fn main() {
    let t = text(200000);
    let mut counts: HashMap<&str, i64> = HashMap::new();
    for line in t.split('\n') {
        for w in line.trim().split(' ') {
            if w.is_empty() { continue; }
            *counts.entry(w).or_insert(0) += 1;
        }
    }
    let mut es: Vec<(&str, i64)> = counts.into_iter().collect();
    es.sort_by_cached_key(|e| format!("{:.0}{}", (10000000 - e.1) as f64, e.0));
    for e in &es[..5] { println!("{} {}", e.0, e.1); }
    println!("{} {}", t.len(), es.len());
}
