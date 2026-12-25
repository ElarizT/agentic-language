fn build(n: usize, seed: f64) -> Vec<Vec<f64>> {
    let k = seed / (n * n) as f64;
    (0..n).map(|i| (0..n).map(|j| k * (i as f64 - j as f64) * (i + j) as f64).collect()).collect()
}
fn mul(a: &[Vec<f64>], b: &[Vec<f64>]) -> Vec<Vec<f64>> {
    let n = a.len();
    a.iter()
        .map(|ai| {
            let mut row = vec![0.0; n];
            for (x, bk) in ai.iter().zip(b) {
                for (r, y) in row.iter_mut().zip(bk) {
                    *r += x * y;
                }
            }
            row
        })
        .collect()
}
fn main() {
    let n = 1000;
    println!("{:.6}", mul(&build(n, 1.0), &build(n, 2.0))[n / 2][n / 2]);
}
