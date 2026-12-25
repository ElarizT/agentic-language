const seen = new Map()
let x = 1
for (let i = 0; i < 5000000; i++) {
  x = (x * 48271) % 2147483647
  const k = x % 500000
  seen.set(k, (seen.get(k) ?? 0) + 1)
}
let top = 0, sum = 0
for (const [k, v] of seen) { top = Math.max(top, v); sum += k * v % 1000 }
console.log(`${seen.size} ${top} ${sum}`)
