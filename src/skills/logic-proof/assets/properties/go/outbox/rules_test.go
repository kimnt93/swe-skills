// The rules of the outbox on the real worker, with a death, an error or a slow call at any step.
package outbox_test

import (
	"os"
	"testing"

	"pgregory.net/rapid"

	"example.com/logic/internal/cases"
)

func TestMain(m *testing.M) { cases.Main(m) }

// rule plays a drawn script and reports the first thing `broken` finds.
func rule(t *testing.T, id string, broken func(w *world) string) {
	t.Helper()
	rapid.Check(t, func(t *rapid.T) {
		jobs := rapid.IntRange(1, 3).Draw(t, "jobs")
		script := rapid.SliceOfN(rapid.SampledFrom(cases.Moments), 0, 10).Draw(t, "script")
		if problem := broken(newWorld(jobs, script...).play(4)); problem != "" {
			t.Fatalf("%s: %d jobs, script %v, %s", id, jobs, script, problem)
		}
	})
}

func TestOutR1OneMessagePerJob(t *testing.T) {
	rule(t, "OUT-R1", func(w *world) string {
		for _, count := range w.delivered {
			if count > 1 {
				return "expected 1 message for a job, got more"
			}
		}
		return ""
	})
}

func TestOutR2EverySavedJobIsSent(t *testing.T) {
	rule(t, "OUT-R2", func(w *world) string {
		if len(w.delivered) < len(w.jobs) {
			return "expected a message for every job, got none for one"
		}
		return ""
	})
}

func TestOutR3DoneOnlyAfterTheMessage(t *testing.T) {
	rule(t, "OUT-R3", func(w *world) string {
		sent := map[any]bool{}
		for _, e := range w.events {
			if e["event"] == "send" {
				sent[e["job"]] = true
			}
			if e["event"] == "finish" && e["ok"] == true && !sent[e["job"]] {
				return "expected the message before the job is done, got done first"
			}
		}
		return ""
	})
}

func TestOutR4OnlyTheLatestLeaseMayFinish(t *testing.T) {
	rule(t, "OUT-R4", func(w *world) string {
		latest := map[any]any{}
		for _, e := range w.events {
			if e["event"] == "claim" {
				latest[e["job"]] = e["token"]
			}
			if e["event"] == "finish" && e["ok"] == true && latest[e["job"]] != e["token"] {
				return "expected an old lease to be refused, got done"
			}
		}
		return ""
	})
}

// The gate runs this one to record what the real worker does; without LOGIC_RUNS it is skipped.
func TestRecordRuns(t *testing.T) {
	if os.Getenv("LOGIC_RUNS") == "" {
		t.Skip("LOGIC_RUNS is not set")
	}
	const ok, before, after, late, slow = cases.OK, cases.DiesBefore, cases.DiesAfter, cases.TimesOut, cases.Slow
	for name, w := range map[string]*world{
		"calm":                newWorld(2).play(2),
		"dies_with_the_job":   newWorld(1, ok, before).play(1),
		"dies_after_the_send": newWorld(2, ok, after).play(1),
		"send_times_out":      newWorld(1, ok, late).play(1),
		"slow_send":           newWorld(1, ok, slow).play(1),
		"slow_finish":         newWorld(2, ok, ok, slow).play(2),
	} {
		if err := cases.Record(name, w.events); err != nil {
			t.Fatal(err)
		}
	}
}
