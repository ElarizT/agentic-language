package main

import (
	"fmt"
	"math"
)

type Body struct{ x, y, z, vx, vy, vz, m float64 }

const year = 365.24

func planet(x, y, z, vx, vy, vz, m float64) Body {
	return Body{x, y, z, vx * year, vy * year, vz * year, m * 4 * math.Pi * math.Pi}
}
func step(b []Body, dt float64) {
	for i := range b {
		p := &b[i]
		for j := i + 1; j < len(b); j++ {
			q := &b[j]
			dx, dy, dz := p.x-q.x, p.y-q.y, p.z-q.z
			d2 := dx*dx + dy*dy + dz*dz
			mag := dt / (d2 * math.Sqrt(d2))
			p.vx -= dx * q.m * mag
			p.vy -= dy * q.m * mag
			p.vz -= dz * q.m * mag
			q.vx += dx * p.m * mag
			q.vy += dy * p.m * mag
			q.vz += dz * p.m * mag
		}
	}
	for i := range b {
		p := &b[i]
		p.x += dt * p.vx
		p.y += dt * p.vy
		p.z += dt * p.vz
	}
}
func energy(bs []Body) float64 {
	e := 0.0
	for i, b := range bs {
		e += 0.5 * b.m * (b.vx*b.vx + b.vy*b.vy + b.vz*b.vz)
		for _, c := range bs[i+1:] {
			dx, dy, dz := b.x-c.x, b.y-c.y, b.z-c.z
			e -= b.m * c.m / math.Sqrt(dx*dx+dy*dy+dz*dz)
		}
	}
	return e
}
func main() {
	bs := []Body{
		planet(0, 0, 0, 0, 0, 0, 1),
		planet(4.84143144246472090, -1.16032004402742839, -0.103622044471123109, 0.00166007664274403694, 0.00769901118419740425, -0.0000690460016972063023, 0.000954791938424326609),
		planet(8.34336671824457987, 4.12479856412430479, -0.403523417114321381, -0.00276742510726411831, 0.00499852801234917238, 0.0000230417297573763929, 0.000285885980666130812),
		planet(12.8943695621391310, -15.1111514016986312, -0.223307578892655734, 0.00296460137564761618, 0.00237847173959480950, -0.0000296589568540237556, 0.0000436624404335156298),
		planet(15.3796971148509165, -25.9193146099879641, 0.179258772950371181, 0.00268067772490389322, 0.00162824170038242295, -0.0000951592254519715870, 0.0000515138902046611451),
	}
	px, py, pz := 0.0, 0.0, 0.0
	for _, b := range bs {
		px += b.vx * b.m
		py += b.vy * b.m
		pz += b.vz * b.m
	}
	bs[0].vx, bs[0].vy, bs[0].vz = -px/bs[0].m, -py/bs[0].m, -pz/bs[0].m
	fmt.Printf("%.9f\n", energy(bs))
	for i := 0; i < 10000000; i++ {
		step(bs, 0.01)
	}
	fmt.Printf("%.9f\n", energy(bs))
}
