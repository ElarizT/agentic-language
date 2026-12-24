const make = d => d === 0 ? { l: null, r: null } : { l: make(d - 1), r: make(d - 1) }
const count = t => t === null ? 0 : 1 + count(t.l) + count(t.r)
const n = 20
const long = make(n)
for (let d = 4; d <= n; d += 4) {
  const iters = 1 << (n - d + 4)
  let c = 0
  for (let i = 0; i < iters; i++) c += count(make(d))
  console.log(`${iters} trees of depth ${d}: ${c}`)
}
console.log(count(long))
