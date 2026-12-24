package main

import (
	"fmt"
	"sort"
	"strconv"
	"strings"
)

type Entry struct {
	word string
	n    int64
	key  string
}

func text(lines int) string {
	var s strings.Builder
	x := int64(7)
	for i := 0; i < lines; i++ {
		for j := 0; j < 10; j++ {
			x = (x * 48271) % 2147483647
			s.WriteByte('w')
			s.WriteString(strconv.FormatInt(x%20000, 10))
			s.WriteByte(' ')
		}
		s.WriteByte('\n')
	}
	return s.String()
}
func main() {
	t := text(200000)
	counts := map[string]int64{}
	for _, line := range strings.Split(t, "\n") {
		for _, w := range strings.Split(strings.TrimSpace(line), " ") {
			if w == "" {
				continue
			}
			counts[w]++
		}
	}
	es := []Entry{}
	for w, n := range counts {
		es = append(es, Entry{w, n, strconv.FormatFloat(float64(10000000-n), 'f', 0, 64) + w})
	}
	sort.SliceStable(es, func(i, j int) bool { return es[i].key < es[j].key })
	for _, e := range es[:5] {
		fmt.Println(e.word, e.n)
	}
	fmt.Println(len(t), len(es))
}
