package main

import "fmt"

type Node struct{ l, r *Node }

func build(d int) *Node {
	if d == 0 {
		return &Node{}
	}
	return &Node{build(d - 1), build(d - 1)}
}
func count(t *Node) int {
	if t == nil {
		return 0
	}
	return 1 + count(t.l) + count(t.r)
}
func main() {
	n := 20
	long := build(n)
	for d := 4; d <= n; d += 4 {
		iters := 1 << (n - d + 4)
		c := 0
		for i := 0; i < iters; i++ {
			c += count(build(d))
		}
		fmt.Printf("%d trees of depth %d: %d\n", iters, d, c)
	}
	fmt.Println(count(long))
}
