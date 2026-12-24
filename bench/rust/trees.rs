struct Node { l: Option<Box<Node>>, r: Option<Box<Node>> }
fn make(d: i32) -> Option<Box<Node>> {
    if d == 0 { return Some(Box::new(Node { l: None, r: None })); }
    Some(Box::new(Node { l: make(d - 1), r: make(d - 1) }))
}
fn count(t: &Option<Box<Node>>) -> i64 {
    match t { None => 0, Some(n) => 1 + count(&n.l) + count(&n.r) }
}
fn main() {
    let n = 20;
    let long = make(n);
    let mut d = 4;
    while d <= n {
        let iters = 1i64 << (n - d + 4);
        let mut c = 0;
        for _ in 0..iters { c += count(&make(d)); }
        println!("{} trees of depth {}: {}", iters, d, c);
        d += 4;
    }
    println!("{}", count(&long));
}
