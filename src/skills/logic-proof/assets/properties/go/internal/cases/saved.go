package cases

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// Advice ends every failure of a test that compares the code with what is saved.
const Advice = "A bug: fix the code. Changed on purpose: change the rule and the model, " +
	"then run `@PLUGIN@-logic-gate save`."

// Answer is one saved case and the answer of the proved model to it.
type Answer [2]json.RawMessage

// Answers reads the file that `@PLUGIN@-logic-gate save` wrote: many cases on each line.
func Answers(t *testing.T, file string) []Answer {
	t.Helper()

	var all []Answer

	for _, line := range strings.Split(strings.TrimSpace(read(t, file)), "\n") {
		var some []Answer
		if err := json.Unmarshal([]byte(line), &some); err != nil {
			t.Fatal(err)
		}

		all = append(all, some...)
	}

	return all
}

// SameRuns compares the runs recorded now with those the TLA+ model accepted.
func SameRuns(t *testing.T, folder string, now map[string][]Event) {
	t.Helper()

	files, err := filepath.Glob(filepath.Join(folder, "*.json"))
	if err != nil {
		t.Fatal(err)
	}

	if len(files) != len(now) {
		t.Errorf("expected %d runs, got %d. %s", len(files), len(now), Advice)
	}

	for _, file := range files {
		var saved []Event
		if err := json.Unmarshal([]byte(read(t, file)), &saved); err != nil {
			t.Fatal(err)
		}

		name := strings.TrimSuffix(filepath.Base(file), ".json")
		if wrong := difference(saved, now[name]); wrong != "" {
			t.Errorf("the run %s, %s. %s", name, wrong, Advice)
		}
	}
}

// difference is the first event that is not as saved.
func difference(saved, now []Event) string {
	for n := range max(len(saved), len(now)) {
		expected, got := text(saved, n), text(now, n)
		if expected != got {
			return fmt.Sprintf("event %d, expected %s, got %s", n+1, expected, got)
		}
	}

	return ""
}

// text is one event as JSON, with its fields in order.
func text(events []Event, n int) string {
	if n >= len(events) {
		return "nothing"
	}

	line, err := json.Marshal(events[n])
	if err != nil {
		return err.Error()
	}

	return string(line)
}

func read(t *testing.T, file string) string {
	t.Helper()

	data, err := os.ReadFile(file)
	if err != nil {
		t.Fatal(err)
	}

	return string(data)
}
