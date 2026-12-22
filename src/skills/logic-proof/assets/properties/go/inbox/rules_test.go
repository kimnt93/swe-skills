// The rules of the consumer on the real Handle, with a death, an error or a rebalance at any call.
package inbox_test

import (
	"fmt"
	"os"
	"testing"

	"pgregory.net/rapid"

	"example.com/logic/internal/cases"
)

func TestMain(m *testing.M) { cases.Main(m) }

// rule plays the story of logic.json, then drawn ones, and reports what `broken` finds.
func rule(t *testing.T, id string, fixed []cases.Moment, broken func(w *world) string) {
	t.Helper()

	problem := func(script []cases.Moment) string {
		if found := broken(newWorld(script...).play()); found != "" {
			return fmt.Sprintf("%s: script %v, %s", id, script, found)
		}
		return ""
	}

	if found := problem(fixed); found != "" {
		t.Fatal(found)
	}

	rapid.Check(t, func(t *rapid.T) {
		script := rapid.SliceOfN(rapid.SampledFrom(cases.Moments), 0, 10).Draw(t, "script")
		if found := problem(script); found != "" {
			t.Fatal(found)
		}
	})
}

func TestInR1AMessageTakesEffectOnce(t *testing.T) {
	fixed := []cases.Moment{cases.DiesAfter}
	rule(t, "IN-R1", fixed, func(w *world) string {
		for id, by := range w.applied {
			if len(by) != 1 {
				return "expected 1 effect of message " + id + ", got more"
			}
		}
		return ""
	})
}

func TestInR2TheOffsetFollowsTheEffect(t *testing.T) {
	fixed := []cases.Moment{cases.DiesBefore}
	rule(t, "IN-R2", fixed, func(w *world) string {
		saved := map[string]bool{}
		for _, e := range w.events {
			if e["event"] == "save" && e["new"] == true {
				saved[e["id"].(string)] = true
			}
			if !e.Allowed("commit") {
				continue
			}
			if id := topic[e["offset"].(int64)-1]; !saved[id] {
				return "expected the effect before the offset, got the offset first"
			}
		}
		return ""
	})
}

func TestInR3TwoConsumersDoNotBothApply(t *testing.T) {
	fixed := []cases.Moment{cases.Slow}
	rule(t, "IN-R3", fixed, func(w *world) string {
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
	fixed := []cases.Moment{cases.DiesBefore}
	rule(t, "IN-R4", fixed, func(w *world) string {
		for _, id := range topic {
			if len(w.applied[id]) == 0 {
				return "expected an effect of message " + id + ", got none"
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
		"calm":                  newWorld().play(),
		"dies_before_the_save":  newWorld(before).play(),
		"dies_after_the_save":   newWorld(after).play(),
		"commit_times_out":      newWorld(ok, late).play(),
		"rebalance_in_the_save": newWorld(slow).play(),
		"rebalance_in_a_commit": newWorld(ok, slow).play(),
	} {
		recorded[name] = w.events
	}

	return recorded
}

func TestSavedInboxRuns(t *testing.T) {
	cases.SameRuns(t, "../saved/inbox", runs())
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
