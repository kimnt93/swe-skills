package outbox_test

import (
	"context"
	"fmt"

	"example.com/logic/internal/cases"
	"example.com/logic/outbox"
)

const lease = 30

// world runs the real worker behind ports that can fail. The product code is not changed for it.
type world struct {
	now       int64
	jobs      []outbox.Job
	keys      map[string]bool // the sender delivers each key once
	delivered map[int64]int
	script    cases.Script
	busy      int // workers inside a round; a slow call starts the next one
	events    []cases.Event
}

func newWorld(jobs int, script ...cases.Moment) *world {
	w := &world{
		keys:      map[string]bool{},
		delivered: map[int64]int{},
		script:    cases.Script{Left: script},
	}
	for id := range int64(jobs) {
		w.jobs = append(w.jobs, outbox.Job{ID: id + 1, Body: fmt.Sprint(id + 1)})
	}
	return w
}

// passTime moves the clock past every lease.
func (w *world) passTime() {
	for _, job := range w.jobs {
		if !job.Done && job.Until > w.now {
			w.events = append(w.events, cases.Event{"event": "expire", "job": job.ID})
		}
	}
	w.now += lease
}

// round lets one worker handle one job.
func (w *world) round() (worked bool) {
	w.busy++
	defer func() { w.busy-- }()
	me := &ports{w, fmt.Sprintf("w%d", w.busy)}
	clock := func() int64 { return w.now }
	alive := cases.Lives(func() (err error) {
		worked, err = outbox.WorkOnce(context.Background(), me, me, clock, lease)
		return err
	})
	if !alive {
		me.log("crash", cases.Event{}) // dead or gave up: for the job it is the same
	}
	return worked && alive
}

// play runs some rounds of the script, then healthy workers until nothing is left to do.
func (w *world) play(rounds int) *world {
	for range rounds {
		w.round()
		w.passTime()
	}
	w.script.Left = nil
	for range 2 * len(w.jobs) {
		w.round()
	}
	return w
}

// ports are the store and the sender as one worker sees them.
type ports struct {
	*world
	name string
}

func (p *ports) log(event string, values cases.Event) {
	values["event"], values["worker"] = event, p.name
	p.events = append(p.events, values)
}

func (p *ports) call(action func()) error {
	return p.script.Call(func() { p.passTime(); p.round() }, action)
}

func (p *ports) Claim(_ context.Context, _, lease int64) (got outbox.Job, found bool, err error) {
	err = p.call(func() {
		for i, job := range p.jobs {
			if next, ok := job.Claim(p.now, lease); ok {
				p.jobs[i], got, found = next, next, true
				p.log("claim", cases.Event{"job": next.ID, "token": next.Token})
				return
			}
		}
	})
	return got, found, err
}

func (p *ports) Finish(_ context.Context, id, token int64) (done bool, err error) {
	err = p.call(func() {
		p.jobs[id-1], done = p.jobs[id-1].Finish(token)
		p.log("finish", cases.Event{"job": id, "token": token, "ok": done})
	})
	return done, err
}

func (p *ports) Send(_ context.Context, key, body string) error {
	return p.call(func() {
		var job int64
		if _, err := fmt.Sscan(body, &job); err != nil {
			panic(err)
		}
		fresh := !p.keys[key]
		p.keys[key] = true
		if fresh {
			p.delivered[job]++
		}
		p.log("send", cases.Event{"job": job, "new": fresh})
	})
}
