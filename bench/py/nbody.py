import sys
from math import pi, sqrt
YEAR = 365.24
STEPS = int(sys.argv[1]) if len(sys.argv) > 1 else 10000000
class Body:
    __slots__ = ("x", "y", "z", "vx", "vy", "vz", "m")
    def __init__(self, x, y, z, vx, vy, vz, m):
        self.x, self.y, self.z = x, y, z
        self.vx, self.vy, self.vz = vx * YEAR, vy * YEAR, vz * YEAR
        self.m = m * 4 * pi * pi
def step(bs, dt):
    n = len(bs)
    for i in range(n):
        p = bs[i]
        for j in range(i + 1, n):
            q = bs[j]
            dx, dy, dz = p.x - q.x, p.y - q.y, p.z - q.z
            d2 = dx * dx + dy * dy + dz * dz
            mag = dt / (d2 * sqrt(d2))
            p.vx -= dx * q.m * mag
            p.vy -= dy * q.m * mag
            p.vz -= dz * q.m * mag
            q.vx += dx * p.m * mag
            q.vy += dy * p.m * mag
            q.vz += dz * p.m * mag
    for p in bs:
        p.x += dt * p.vx
        p.y += dt * p.vy
        p.z += dt * p.vz
def energy(bs):
    e = 0.0
    for i, b in enumerate(bs):
        e += 0.5 * b.m * (b.vx * b.vx + b.vy * b.vy + b.vz * b.vz)
        for c in bs[i + 1:]:
            dx, dy, dz = b.x - c.x, b.y - c.y, b.z - c.z
            e -= b.m * c.m / sqrt(dx * dx + dy * dy + dz * dz)
    return e
bs = [
    Body(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0),
    Body(4.84143144246472090, -1.16032004402742839, -0.103622044471123109, 0.00166007664274403694, 0.00769901118419740425, -0.0000690460016972063023, 0.000954791938424326609),
    Body(8.34336671824457987, 4.12479856412430479, -0.403523417114321381, -0.00276742510726411831, 0.00499852801234917238, 0.0000230417297573763929, 0.000285885980666130812),
    Body(12.8943695621391310, -15.1111514016986312, -0.223307578892655734, 0.00296460137564761618, 0.00237847173959480950, -0.0000296589568540237556, 0.0000436624404335156298),
    Body(15.3796971148509165, -25.9193146099879641, 0.179258772950371181, 0.00268067772490389322, 0.00162824170038242295, -0.0000951592254519715870, 0.0000515138902046611451),
]
px = sum(b.vx * b.m for b in bs)
py = sum(b.vy * b.m for b in bs)
pz = sum(b.vz * b.m for b in bs)
bs[0].vx, bs[0].vy, bs[0].vz = -px / bs[0].m, -py / bs[0].m, -pz / bs[0].m
print("%.9f" % energy(bs))
for _ in range(STEPS):
    step(bs, 0.01)
print("%.9f" % energy(bs))
