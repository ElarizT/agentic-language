function text(lines) {
  let s = '', x = 7
  for (let i = 0; i < lines; i++) {
    for (let j = 0; j < 10; j++) {
      x = (x * 48271) % 2147483647
      s += `w${x % 20000} `
    }
    s += '\n'
  }
  return s
}
const t = text(200000)
const counts = new Map()
for (const line of t.split('\n')) for (const w of line.trim().split(' ')) {
  if (w === '') continue
  counts.set(w, (counts.get(w) ?? 0) + 1)
}
const es = [...counts].map(([w, n]) => [(10000000 - n).toFixed(0) + w, w, n])
es.sort((a, b) => a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0)
for (const e of es.slice(0, 5)) console.log(`${e[1]} ${e[2]}`)
console.log(`${t.length} ${es.length}`)
