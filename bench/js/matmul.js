function build(n, seed) {
  const k = seed / (n * n), m = []
  for (let i = 0; i < n; i++) {
    const r = new Float64Array(n)
    for (let j = 0; j < n; j++) r[j] = k * (i - j) * (i + j)
    m.push(r)
  }
  return m
}
function mul(a, b) {
  const n = a.length, c = []
  for (let i = 0; i < n; i++) {
    const row = new Float64Array(n), ai = a[i]
    for (let k = 0; k < n; k++) {
      const x = ai[k], bk = b[k]
      for (let j = 0; j < n; j++) row[j] += x * bk[j]
    }
    c.push(row)
  }
  return c
}
const n = 1000
console.log(mul(build(n, 1), build(n, 2))[n / 2][n / 2].toFixed(6))
