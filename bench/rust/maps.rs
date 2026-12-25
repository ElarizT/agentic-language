use std::collections::HashMap;
fn main() {
    let mut seen: HashMap<i64, i64> = HashMap::new();
    let mut x: i64 = 1;
    for _ in 0..5000000 {
        x = (x * 48271) % 2147483647;
        *seen.entry(x % 500000).or_insert(0) += 1;
    }
    let (mut top, mut sum) = (0, 0);
    for (k, v) in &seen {
        top = top.max(*v);
        sum += k * v % 1000;
    }
    println!("{} {} {}", seen.len(), top, sum);
}
