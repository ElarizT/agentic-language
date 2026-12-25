package main

import "fmt"

func main() {
	seen := map[int64]int64{}
	var x int64 = 1
	for i := 0; i < 5000000; i++ {
		x = (x * 48271) % 2147483647
		seen[x%500000]++
	}
	var top, sum int64
	for k, v := range seen {
		top = max(top, v)
		sum += k * v % 1000
	}
	fmt.Println(len(seen), top, sum)
}
