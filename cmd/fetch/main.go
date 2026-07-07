// Command fetch samples "Show HN" posts per year via the Algolia HN Search API
// and writes their top-level comments to data/comments.jsonl.
//
// Usage:
//
//	go run ./cmd/fetch -start 2012 -end 2025 -per-year 200 -comments-per-post 10
//
// No API key required. Be polite: Algolia allows ~10k requests/hour.
package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"html"
	"math/rand"
	"net/http"
	"os"
	"regexp"
	"strings"
	"time"
)

const algoliaBase = "https://hn.algolia.com/api/v1"

type searchResponse struct {
	Hits []struct {
		ObjectID    string `json:"objectID"`
		Title       string `json:"title"`
		Points      int    `json:"points"`
		NumComments int    `json:"num_comments"`
		CreatedAtI  int64  `json:"created_at_i"`
	} `json:"hits"`
}

type item struct {
	ID        int64   `json:"id"`
	Author    string  `json:"author"`
	Text      string  `json:"text"`
	CreatedAt string  `json:"created_at"`
	Children  []*item `json:"children"`
}

// CommentRecord is one top-level comment on a sampled Show HN post.
type CommentRecord struct {
	StoryID     string `json:"story_id"`
	StoryTitle  string `json:"story_title"`
	StoryPoints int    `json:"story_points"`
	Year        int    `json:"year"`
	CommentID   int64  `json:"comment_id"`
	Rank        int    `json:"rank"` // position among top-level comments (HN ordering)
	Author      string `json:"author"`
	Text        string `json:"text"`
}

var tagRe = regexp.MustCompile(`<[^>]+>`)

func cleanHTML(s string) string {
	s = strings.ReplaceAll(s, "<p>", "\n")
	s = tagRe.ReplaceAllString(s, "")
	return strings.TrimSpace(html.UnescapeString(s))
}

func getJSON(client *http.Client, url string, v any) error {
	for attempt := 0; attempt < 3; attempt++ {
		resp, err := client.Get(url)
		if err == nil && resp.StatusCode == 200 {
			defer resp.Body.Close()
			return json.NewDecoder(resp.Body).Decode(v)
		}
		if resp != nil {
			resp.Body.Close()
		}
		time.Sleep(time.Duration(attempt+1) * 2 * time.Second)
	}
	return fmt.Errorf("failed after retries: %s", url)
}

func main() {
	start := flag.Int("start", 2012, "first year (inclusive)")
	end := flag.Int("end", 2025, "last year (inclusive)")
	perYear := flag.Int("per-year", 200, "posts to sample per year")
	perPost := flag.Int("comments-per-post", 10, "max top-level comments per post")
	minComments := flag.Int("min-comments", 3, "skip posts with fewer comments")
	out := flag.String("out", "data/comments.jsonl", "output JSONL path")
	seed := flag.Int64("seed", 42, "sampling seed (reproducibility)")
	flag.Parse()

	rng := rand.New(rand.NewSource(*seed))
	client := &http.Client{Timeout: 30 * time.Second}

	f, err := os.Create(*out)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	defer f.Close()
	enc := json.NewEncoder(f)

	total := 0
	for year := *start; year <= *end; year++ {
		// Query month-by-month for temporal spread within the year
		// (Algolia caps pagination at ~1000 hits per query).
		type hit struct {
			id     string
			title  string
			points int
		}
		var candidates []hit
		for month := 1; month <= 12; month++ {
			from := time.Date(year, time.Month(month), 1, 0, 0, 0, 0, time.UTC).Unix()
			to := time.Date(year, time.Month(month)+1, 1, 0, 0, 0, 0, time.UTC).Unix()
			url := fmt.Sprintf(
				"%s/search_by_date?tags=show_hn,story&numericFilters=created_at_i>=%d,created_at_i<%d,num_comments>=%d&hitsPerPage=100",
				algoliaBase, from, to, *minComments)
			var sr searchResponse
			if err := getJSON(client, url, &sr); err != nil {
				fmt.Fprintf(os.Stderr, "warn: %v\n", err)
				continue
			}
			for _, h := range sr.Hits {
				candidates = append(candidates, hit{h.ObjectID, h.Title, h.Points})
			}
			time.Sleep(300 * time.Millisecond)
		}

		rng.Shuffle(len(candidates), func(i, j int) {
			candidates[i], candidates[j] = candidates[j], candidates[i]
		})
		n := min(*perYear, len(candidates))
		fmt.Fprintf(os.Stderr, "%d: %d candidates, sampling %d\n", year, len(candidates), n)

		for _, c := range candidates[:n] {
			var it item
			if err := getJSON(client, fmt.Sprintf("%s/items/%s", algoliaBase, c.id), &it); err != nil {
				fmt.Fprintf(os.Stderr, "warn: %v\n", err)
				continue
			}
			rank := 0
			for _, child := range it.Children {
				if child == nil || strings.TrimSpace(child.Text) == "" {
					continue // deleted/dead comments arrive empty
				}
				rank++
				if rank > *perPost {
					break
				}
				enc.Encode(CommentRecord{
					StoryID: c.id, StoryTitle: c.title, StoryPoints: c.points,
					Year: year, CommentID: child.ID, Rank: rank,
					Author: child.Author, Text: cleanHTML(child.Text),
				})
				total++
			}
			time.Sleep(300 * time.Millisecond)
		}
	}
	fmt.Fprintf(os.Stderr, "wrote %d comments to %s\n", total, *out)
}
