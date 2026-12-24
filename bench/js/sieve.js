function sieve(n) {
  const composite = new Uint8Array(n + 1)
  let count = 0
  for (let i = 2; i <= n; i++) {
    if (composite[i]) continue
    count++
    for (let j = i * i; j <= n; j += i) composite[j] = 1
  }
  return count
}
let total = 0
for (let r = 0; r < 5; r++) total += sieve(20000000 + r)
console.log(total)
