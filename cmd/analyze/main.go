// Command analyze aggregates labeled comments into per-year category
// proportions and a hostility index, writing results/by_year.csv and
// printing a summary table.
//
// Usage:
//
//	go run ./cmd/analyze
package main

import (
	"bufio"
	"encoding/csv"
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"sort"
)

var categories = []string{
	"celebration", "constructive_critique", "dismissive_attack",
	"nitpick", "question", "off_topic",
}

type LabeledRecord struct {
	Year     int    `json:"year"`
	Rank     int    `json:"rank"`
	Category string `json:"category"`
}

func main() {
	in := flag.String("in", "data/labeled.jsonl", "labeled JSONL")
	out := flag.String("out", "results/by_year.csv", "output CSV")
	topRanks := flag.Int("top-ranks", 0, "only include comments ranked <= N (0 = all); rank proxies visibility")
	flag.Parse()

	f, err := os.Open(*in)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	defer f.Close()

	counts := map[int]map[string]int{} // year -> category -> n
	sc := bufio.NewScanner(f)
	sc.Buffer(make([]byte, 1<<20), 1<<20)
	for sc.Scan() {
		var lr LabeledRecord
		if json.Unmarshal(sc.Bytes(), &lr) != nil {
			continue
		}
		if *topRanks > 0 && lr.Rank > *topRanks {
			continue
		}
		if counts[lr.Year] == nil {
			counts[lr.Year] = map[string]int{}
		}
		counts[lr.Year][lr.Category]++
	}

	var years []int
	for y := range counts {
		years = append(years, y)
	}
	sort.Ints(years)

	outF, err := os.Create(*out)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	defer outF.Close()
	w := csv.NewWriter(outF)
	header := append([]string{"year", "total"}, categories...)
	header = append(header, "hostility_index")
	w.Write(header)

	fmt.Printf("%-6s %-7s", "year", "total")
	for _, c := range categories {
		fmt.Printf(" %-22s", c)
	}
	fmt.Printf(" %s\n", "hostility")

	for _, y := range years {
		total := 0
		for _, c := range categories {
			total += counts[y][c]
		}
		if total == 0 {
			continue
		}
		// Hostility index: attacks as a share of all substantive reactions
		// to the work itself (celebration + critique + attack).
		substantive := counts[y]["celebration"] + counts[y]["constructive_critique"] + counts[y]["dismissive_attack"]
		hostility := 0.0
		if substantive > 0 {
			hostility = float64(counts[y]["dismissive_attack"]) / float64(substantive)
		}

		row := []string{fmt.Sprint(y), fmt.Sprint(total)}
		fmt.Printf("%-6d %-7d", y, total)
		for _, c := range categories {
			p := float64(counts[y][c]) / float64(total)
			row = append(row, fmt.Sprintf("%.4f", p))
			fmt.Printf(" %-22.3f", p)
		}
		row = append(row, fmt.Sprintf("%.4f", hostility))
		fmt.Printf(" %.3f\n", hostility)
		w.Write(row)
	}
	w.Flush()
	fmt.Fprintf(os.Stderr, "wrote %s\n", *out)
}
