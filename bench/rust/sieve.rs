fn sieve(n: usize) -> i64 {
    let mut composite = vec![false; n + 1];
    let mut count = 0;
    for i in 2..=n {
        if composite[i] { continue; }
        count += 1;
        let mut j = i * i;
        while j <= n {
            composite[j] = true;
            j += i;
        }
    }
    count
}
fn main() {
    let mut total = 0;
    for r in 0..5 { total += sieve(20000000 + r); }
    println!("{}", total);
}
