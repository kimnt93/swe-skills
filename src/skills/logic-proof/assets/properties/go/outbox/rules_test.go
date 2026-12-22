// The rules of the outbox on the real worker, with a death, an error or a slow call at any step.
package outbox_test

import (
	"fmt"
	"os"
	"testing"

	"pgregory.net/rapid"

	"example.com/logic/internal/cases"
)

func TestMain(m *testing.M) { cases.Main(m) }

// story is how many jobs there are and what happens at each call of the workers.
type story struct {
	jobs   int
	script []cases.Moment
}

// rule plays the story of logic.json, then drawn ones, and reports what `broken` finds.
func rule(t *testing.T, id string, fixed story, broken func(w *world) string) {
	t.Helper()

	problem := func(s story) string {
		if found := broken(newWorld(s.jobs, s.script...).play(4)); found != "" {
			return fmt.Sprintf("%s: %d jobs, script %v, %s", id, s.jobs, s.script, found)
		}
		return ""
	}

	if found := problem(fixed); found != "" {
		t.Fatal(found)
	}

	rapid.Check(t, func(t *rapid.T) {
		jobs := rapid.IntRange(1, 3).Draw(t, "jobs")
		script := rapid.SliceOfN(rapid.SampledFrom(cases.Moments), 0, 10).Draw(t, "script")
		if found := problem(story{jobs, script}); found != "" {
			t.Fatal(found)
		}
	})
}

func TestOutR1OneMessagePerJob(t *testing.T) {
	fixed := story{1, []cases.Moment{cases.OK, cases.DiesAfter}}
	rule(t, "OUT-R1", fixed, func(w *world) string {
		for _, count := range w.delivered {
			if count > 1 {
				return "expected 1 message for a job, got more"
			}
		}
		return ""
	})
}

func TestOutR2EverySavedJobIsSent(t *testing.T) {
	fixed := story{1, []cases.Moment{cases.OK, cases.DiesBefore}}
	rule(t, "OUT-R2", fixed, func(w *world) string {
		if len(w.delivered) < len(w.jobs) {
			return "expected a message for every job, got none for one"
		}
		return ""
	})
}

func TestOutR3DoneOnlyAfterTheMessage(t *testing.T) {
	fixed := story{1, []cases.Moment{cases.OK, cases.OK, cases.DiesAfter}}
	rule(t, "OUT-R3", fixed, func(w *world) string {
		sent := map[any]bool{}
		for _, e := range w.events {
			if e["event"] == "send" {
				sent[e["job"]] = true
			}
			if e.Allowed("finish") && !sent[e["job"]] {
				return "expected the message before the job is done, got done first"
			}
		}
		return ""
	})
}

func TestOutR4OnlyTheLatestLeaseMayFinish(t *testing.T) {
	fixed := story{1, []cases.Moment{cases.OK, cases.Slow}}
	rule(t, "OUT-R4", fixed, func(w *world) string {
		latest := map[any]any{}
		for _, e := range w.events {
			if e["event"] == "claim" {
				latest[e["job"]] = e["token"]
			}
			if e.Allowed("finish") && latest[e["job"]] != e["token"] {
				return "expected an old lease to be refused, got done"
			}
		}
		return ""
	})
}

// runs plays the runs that are recorded for the TLA+ model; they are the same each time.
func runs() map[string][]cases.Event {
	const (
		ok     = cases.OK
		before = cases.DiesBefore
		after  = cases.DiesAfter
		late   = cases.TimesOut
		slow   = cases.Slow
	)

	recorded := map[string][]cases.Event{}
	for name, w := range map[string]*world{
		"calm":                newWorld(2).play(2),
		"dies_with_the_job":   newWorld(1, ok, before).play(1),
		"dies_after_the_send": newWorld(2, ok, after).play(1),
		"send_times_out":      newWorld(1, ok, late).play(1),
		"slow_send":           newWorld(1, ok, slow).play(1),
		"slow_finish":         newWorld(2, ok, ok, slow).play(2),
	} {
		recorded[name] = w.events
	}

	return recorded
}

func TestSavedOutboxRuns(t *testing.T) {
	cases.SameRuns(t, "../saved/outbox", runs())
}

// The gate runs this one to record what the real code does; without LOGIC_RUNS it is skipped.
func TestRecordRuns(t *testing.T) {
	if os.Getenv("LOGIC_RUNS") == "" {
		t.Skip("LOGIC_RUNS is not set")
	}

	for name, events := range runs() {
		if err := cases.Record(name, events); err != nil {
			t.Fatal(err)
		}
	}
}
