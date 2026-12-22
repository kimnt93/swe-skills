// The rules of the consumer on the real Handle, with a death, an error or a rebalance at any call.
package inbox_test

import (
	"os"
	"testing"

	"pgregory.net/rapid"

	"example.com/logic/internal/cases"
)

func TestMain(m *testing.M) { cases.Main(m) }

func rule(t *testing.T, id string, broken func(w *world) string) {
	t.Helper()
	rapid.Check(t, func(t *rapid.T) {
		script := rapid.SliceOfN(rapid.SampledFrom(cases.Moments), 0, 10).Draw(t, "script")
		if problem := broken(newWorld(script...).play()); problem != "" {
			t.Fatalf("%s: script %v, %s", id, script, problem)
		}
	})
}

func TestInR1AMessageTakesEffectOnce(t *testing.T) {
	rule(t, "IN-R1", func(w *world) string {
		for id, by := range w.applied {
			if len(by) != 1 {
				return "expected 1 effect of message " + id + ", got more"
			}
		}
		return ""
	})
}

func TestInR2TheOffsetFollowsTheEffect(t *testing.T) {
	rule(t, "IN-R2", func(w *world) string {
		saved := map[string]bool{}
		for _, e := range w.events {
			if e["event"] == "save" && e["new"] == true {
				saved[e["id"].(string)] = true
			}
			if e["event"] == "commit" && e["ok"] == true && !saved[topic[e["offset"].(int64)-1]] {
				return "expected the effect before the offset, got the offset first"
			}
		}
		return ""
	})
}

func TestInR3TwoConsumersDoNotBothApply(t *testing.T) {
	rule(t, "IN-R3", func(w *world) string {
		for id, by := range w.applied {
			for _, consumer := range by {
				if consumer != by[0] {
					return "expected one consumer to apply message " + id + ", got two"
				}
			}
		}
		return ""
	})
}

func TestInR4EveryMessageTakesEffect(t *testing.T) {
	rule(t, "IN-R4", func(w *world) string {
		for _, id := range topic {
			if len(w.applied[id]) == 0 {
				return "expected an effect of message " + id + ", got none"
			}
		}
		return ""
	})
}

// The gate runs this one to record what the real consumer does; without LOGIC_RUNS it is skipped.
func TestRecordRuns(t *testing.T) {
	if os.Getenv("LOGIC_RUNS") == "" {
		t.Skip("LOGIC_RUNS is not set")
	}
	const ok, before, after, late, slow = cases.OK, cases.DiesBefore, cases.DiesAfter, cases.TimesOut, cases.Slow
	for name, w := range map[string]*world{
		"calm":                  newWorld().play(),
		"dies_before_the_save":  newWorld(before).play(),
		"dies_after_the_save":   newWorld(after).play(),
		"commit_times_out":      newWorld(ok, late).play(),
		"rebalance_in_the_save": newWorld(slow).play(),
		"rebalance_in_a_commit": newWorld(ok, slow).play(),
	} {
		if err := cases.Record(name, w.events); err != nil {
			t.Fatal(err)
		}
	}
}
