package main

import "fmt"

func build(n int, seed float64) [][]float64 {
	k := seed / float64(n*n)
	m := make([][]float64, n)
	for i := range m {
		m[i] = make([]float64, n)
		for j := range m[i] {
			m[i][j] = k * float64(i-j) * float64(i+j)
		}
	}
	return m
}
func mul(a, b [][]float64) [][]float64 {
	n := len(a)
	c := make([][]float64, n)
	for i := range c {
		row := make([]float64, n)
		for k, x := range a[i] {
			bk := b[k][:n]
			for j := range row {
				row[j] += x * bk[j]
			}
		}
		c[i] = row
	}
	return c
}
func main() {
	n := 1000
	fmt.Printf("%.6f\n", mul(build(n, 1), build(n, 2))[n/2][n/2])
}
