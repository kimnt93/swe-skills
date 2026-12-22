package cases

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
)

// Moment is what happens at one call a worker makes through a port.
type Moment string

// Every call takes the next moment of a script.
const (
	OK         Moment = "ok"
	DiesBefore Moment = "dies_before" // the process dies just before the call
	DiesAfter  Moment = "dies_after"  // the process dies just after it
	Fails      Moment = "fails"       // the call does nothing and returns an error
	TimesOut   Moment = "times_out"   // the call works, but returns an error
	Slow       Moment = "slow"        // others act before the call lands
)

// Moments lists them all.
var Moments = []Moment{OK, DiesBefore, DiesAfter, Fails, TimesOut, Slow}

// ErrPort is what a failing port returns.
var ErrPort = errors.New("the port failed")

type died struct{}

// Script hands out the moments of one test; after the last one everything works.
type Script struct{ Left []Moment }

func (s *Script) next() Moment {
	if len(s.Left) == 0 {
		return OK
	}
	first := s.Left[0]
	s.Left = s.Left[1:]
	return first
}

// Call runs one port call at the script's next moment. A death is a panic, so no error handling can
// survive it.
func (s *Script) Call(others, action func()) error {
	switch s.next() {
	case DiesBefore:
		panic(died{})
	case Fails:
		return ErrPort
	case TimesOut:
		action()
		return ErrPort
	case DiesAfter:
		action()
		panic(died{})
	case Slow:
		others()
		action()
	default:
		action()
	}
	return nil
}

// Lives runs one process and reports whether it neither died nor gave up with an error.
func Lives(process func() error) (alive bool) {
	defer func() {
		if r := recover(); r != nil {
			if _, dead := r.(died); !dead {
				panic(r)
			}
			alive = false
		}
	}()
	return process() == nil
}

// Event is one line of a recorded run.
type Event map[string]any

// Allowed says whether this is the named event and the store or the broker agreed to it.
func (e Event) Allowed(name string) bool { return e["event"] == name && e["ok"] == true }

// Record writes a run where the gate looks for it: LOGIC_RUNS is the {out} folder of the manifest's
// record command.
func Record(name string, events []Event) error {
	var lines []byte
	for _, event := range events {
		line, err := json.Marshal(event)
		if err != nil {
			return err
		}
		lines = append(append(lines, line...), '\n')
	}
	return os.WriteFile(filepath.Join(os.Getenv("LOGIC_RUNS"), name+".ndjson"), lines, 0o600)
}
