const YEAR = 365.24, PI = Math.PI
const planet = (x, y, z, vx, vy, vz, m) => ({ x, y, z, vx: vx * YEAR, vy: vy * YEAR, vz: vz * YEAR, m: m * 4 * PI * PI })
function step(b, dt) {
  const n = b.length
  for (let i = 0; i < n; i++) {
    const p = b[i]
    for (let j = i + 1; j < n; j++) {
      const q = b[j]
      const dx = p.x - q.x, dy = p.y - q.y, dz = p.z - q.z
      const d2 = dx * dx + dy * dy + dz * dz
      const mag = dt / (d2 * Math.sqrt(d2))
      p.vx -= dx * q.m * mag; p.vy -= dy * q.m * mag; p.vz -= dz * q.m * mag
      q.vx += dx * p.m * mag; q.vy += dy * p.m * mag; q.vz += dz * p.m * mag
    }
  }
  for (const p of b) { p.x += dt * p.vx; p.y += dt * p.vy; p.z += dt * p.vz }
}
function energy(bs) {
  let e = 0
  for (let i = 0; i < bs.length; i++) {
    const b = bs[i]
    e += 0.5 * b.m * (b.vx * b.vx + b.vy * b.vy + b.vz * b.vz)
    for (let j = i + 1; j < bs.length; j++) {
      const c = bs[j], dx = b.x - c.x, dy = b.y - c.y, dz = b.z - c.z
      e -= b.m * c.m / Math.sqrt(dx * dx + dy * dy + dz * dz)
    }
  }
  return e
}
const bs = [
  planet(0, 0, 0, 0, 0, 0, 1),
  planet(4.84143144246472090, -1.16032004402742839, -0.103622044471123109, 0.00166007664274403694, 0.00769901118419740425, -0.0000690460016972063023, 0.000954791938424326609),
  planet(8.34336671824457987, 4.12479856412430479, -0.403523417114321381, -0.00276742510726411831, 0.00499852801234917238, 0.0000230417297573763929, 0.000285885980666130812),
  planet(12.8943695621391310, -15.1111514016986312, -0.223307578892655734, 0.00296460137564761618, 0.00237847173959480950, -0.0000296589568540237556, 0.0000436624404335156298),
  planet(15.3796971148509165, -25.9193146099879641, 0.179258772950371181, 0.00268067772490389322, 0.00162824170038242295, -0.0000951592254519715870, 0.0000515138902046611451),
]
let px = 0, py = 0, pz = 0
for (const b of bs) { px += b.vx * b.m; py += b.vy * b.m; pz += b.vz * b.m }
bs[0].vx = -px / bs[0].m; bs[0].vy = -py / bs[0].m; bs[0].vz = -pz / bs[0].m
console.log(energy(bs).toFixed(9))
for (let i = 0; i < 10000000; i++) step(bs, 0.01)
console.log(energy(bs).toFixed(9))
