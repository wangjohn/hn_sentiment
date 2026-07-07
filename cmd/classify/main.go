// Command classify labels each fetched comment using the Anthropic API.
// It is resumable: comment IDs already present in the output file are skipped.
//
// Usage:
//
//	ANTHROPIC_API_KEY=sk-... go run ./cmd/classify -workers 4
package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"flag"
	"fmt"
	"net/http"
	"os"
	"strings"
	"sync"
	"time"
)

var validCategories = map[string]bool{
	"celebration":           true,
	"constructive_critique": true,
	"dismissive_attack":     true,
	"nitpick":               true,
	"question":              true,
	"off_topic":             true,
}

type CommentRecord struct {
	StoryID    string `json:"story_id"`
	StoryTitle string `json:"story_title"`
	Year       int    `json:"year"`
	CommentID  int64  `json:"comment_id"`
	Rank       int    `json:"rank"`
	Text       string `json:"text"`
}

type LabeledRecord struct {
	CommentRecord
	Category string `json:"category"`
}

type apiRequest struct {
	Model     string    `json:"model"`
	MaxTokens int       `json:"max_tokens"`
	System    string    `json:"system,omitempty"`
	Messages  []message `json:"messages"`
}

type message struct {
	Role    string `json:"role"`
	Content string `json:"content"`
}

type apiResponse struct {
	Content []struct {
		Type string `json:"type"`
		Text string `json:"text"`
	} `json:"content"`
	Error *struct {
		Type    string `json:"type"`
		Message string `json:"message"`
	} `json:"error"`
}

func callAnthropic(client *http.Client, apiKey, model, system, user string) (string, error) {
	body, _ := json.Marshal(apiRequest{
		Model: model, MaxTokens: 64, System: system,
		Messages: []message{{Role: "user", Content: user}},
	})
	var lastErr error
	for attempt := 0; attempt < 4; attempt++ {
		req, _ := http.NewRequest("POST", "https://api.anthropic.com/v1/messages", bytes.NewReader(body))
		req.Header.Set("content-type", "application/json")
		req.Header.Set("x-api-key", apiKey)
		req.Header.Set("anthropic-version", "2023-06-01")
		resp, err := client.Do(req)
		if err != nil {
			lastErr = err
			time.Sleep(time.Duration(1<<attempt) * time.Second)
			continue
		}
		var ar apiResponse
		err = json.NewDecoder(resp.Body).Decode(&ar)
		resp.Body.Close()
		if err != nil {
			lastErr = err
			continue
		}
		if resp.StatusCode == 429 || resp.StatusCode >= 500 {
			lastErr = fmt.Errorf("status %d", resp.StatusCode)
			time.Sleep(time.Duration(1<<attempt) * time.Second)
			continue
		}
		if ar.Error != nil {
			return "", fmt.Errorf("api error: %s", ar.Error.Message)
		}
		for _, c := range ar.Content {
			if c.Type == "text" {
				return c.Text, nil
			}
		}
		return "", fmt.Errorf("no text in response")
	}
	return "", lastErr
}

func parseCategory(s string) (string, bool) {
	s = strings.TrimSpace(s)
	s = strings.TrimPrefix(s, "```json")
	s = strings.TrimPrefix(s, "```")
	s = strings.TrimSuffix(s, "```")
	var out struct {
		Category string `json:"category"`
	}
	if err := json.Unmarshal([]byte(strings.TrimSpace(s)), &out); err == nil && validCategories[out.Category] {
		return out.Category, true
	}
	// Fallback: bare category word
	w := strings.ToLower(strings.Trim(strings.TrimSpace(s), `"`))
	if validCategories[w] {
		return w, true
	}
	return "", false
}

func main() {
	in := flag.String("in", "data/comments.jsonl", "input JSONL")
	out := flag.String("out", "data/labeled.jsonl", "output JSONL (appended, resumable)")
	promptPath := flag.String("prompt", "prompts/classify.txt", "system prompt file")
	model := flag.String("model", "claude-haiku-4-5", "Anthropic model")
	workers := flag.Int("workers", 4, "concurrent API calls")
	limit := flag.Int("limit", 0, "max comments to classify this run (0 = all)")
	flag.Parse()

	apiKey := os.Getenv("ANTHROPIC_API_KEY")
	if apiKey == "" {
		fmt.Fprintln(os.Stderr, "ANTHROPIC_API_KEY is required")
		os.Exit(1)
	}
	systemPrompt, err := os.ReadFile(*promptPath)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}

	// Load already-labeled IDs for resumability.
	done := map[int64]bool{}
	if f, err := os.Open(*out); err == nil {
		sc := bufio.NewScanner(f)
		sc.Buffer(make([]byte, 1<<20), 1<<20)
		for sc.Scan() {
			var lr LabeledRecord
			if json.Unmarshal(sc.Bytes(), &lr) == nil {
				done[lr.CommentID] = true
			}
		}
		f.Close()
	}

	inF, err := os.Open(*in)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	defer inF.Close()

	outF, err := os.OpenFile(*out, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0644)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	defer outF.Close()

	var pending []CommentRecord
	sc := bufio.NewScanner(inF)
	sc.Buffer(make([]byte, 1<<20), 1<<20)
	for sc.Scan() {
		var cr CommentRecord
		if json.Unmarshal(sc.Bytes(), &cr) != nil || done[cr.CommentID] {
			continue
		}
		pending = append(pending, cr)
		if *limit > 0 && len(pending) >= *limit {
			break
		}
	}
	fmt.Fprintf(os.Stderr, "%d already labeled, %d pending\n", len(done), len(pending))

	client := &http.Client{Timeout: 60 * time.Second}
	jobs := make(chan CommentRecord)
	var mu sync.Mutex
	enc := json.NewEncoder(outF)
	var wg sync.WaitGroup
	var completed, failed int

	for w := 0; w < *workers; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for cr := range jobs {
				user := fmt.Sprintf("Post title: %s\n\nComment:\n%s", cr.StoryTitle, truncate(cr.Text, 4000))
				resp, err := callAnthropic(client, apiKey, *model, string(systemPrompt), user)
				if err != nil {
					mu.Lock()
					failed++
					mu.Unlock()
					fmt.Fprintf(os.Stderr, "warn: comment %d: %v\n", cr.CommentID, err)
					continue
				}
				cat, ok := parseCategory(resp)
				if !ok {
					mu.Lock()
					failed++
					mu.Unlock()
					fmt.Fprintf(os.Stderr, "warn: comment %d: unparseable %q\n", cr.CommentID, resp)
					continue
				}
				mu.Lock()
				enc.Encode(LabeledRecord{CommentRecord: cr, Category: cat})
				completed++
				if completed%100 == 0 {
					fmt.Fprintf(os.Stderr, "progress: %d/%d\n", completed, len(pending))
				}
				mu.Unlock()
			}
		}()
	}
	for _, cr := range pending {
		jobs <- cr
	}
	close(jobs)
	wg.Wait()
	fmt.Fprintf(os.Stderr, "done: %d labeled, %d failed\n", completed, failed)
}

func truncate(s string, n int) string {
	if len(s) <= n {
		return s
	}
	return s[:n] + "…"
}
