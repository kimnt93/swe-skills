package inbox_test

import (
	"context"
	"fmt"

	"example.com/logic/inbox"
	"example.com/logic/internal/cases"
)

// topic holds message 1 twice: a producer that got no answer sends again, and the copy has an
// offset of its own.
var topic = []string{"1", "2", "1"}

// world runs the real consumer behind ports that can fail: a store with transactions, and a broker
// that can give the partition to another consumer at any call.
type world struct {
	saved     map[string]bool  // the IDs under the unique key
	applied   map[string][]int // message -> the consumers whose effect was saved
	committed int              // messages of the topic whose offset is committed
	owner     int
	script    cases.Script
	events    []cases.Event
}

func newWorld(script ...cases.Moment) *world {
	return &world{
		saved:   map[string]bool{},
		applied: map[string][]int{},
		owner:   1,
		script:  cases.Script{Left: script},
	}
}

func (w *world) log(event string, consumer int, values cases.Event) {
	values["event"], values["consumer"] = event, fmt.Sprintf("c%d", consumer)
	w.events = append(w.events, values)
}

// rebalance gives the partition to the next consumer, which starts at the committed offset.
func (w *world) rebalance() {
	w.owner++
	w.log("assign", w.owner, cases.Event{})
}

// round lets the owner handle the next message that is not committed.
func (w *world) round() {
	if w.committed == len(topic) {
		return
	}
	me := &ports{w, w.owner, topic[w.committed]}
	offset := int64(w.committed + 1)
	w.log("read", me.consumer, cases.Event{"offset": offset})
	message := inbox.Message{Offset: offset, ID: me.id, Amount: 1}
	alive := cases.Lives(func() error {
		return inbox.Handle(context.Background(), me, me, message)
	})
	if !alive {
		// dead or gave up: the message is delivered again
		w.log("crash", me.consumer, cases.Event{})
	}
}

// play runs the topic with the script, then without trouble to its end.
func (w *world) play() *world {
	for len(w.script.Left) > 0 && w.committed < len(topic) {
		w.round()
	}
	w.script.Left = nil
	for range 2 * len(topic) {
		w.round()
	}
	return w
}

// ports are the store and the broker as one consumer sees them, while it handles one message.
type ports struct {
	*world
	consumer int
	id       string
}

func (p *ports) call(action func()) error {
	return p.script.Call(func() { p.rebalance(); p.round() }, action)
}

type tx struct {
	saved map[string]bool
	fresh []string
	added int64
}

func (t *tx) Remember(_ context.Context, id string) (bool, error) {
	if t.saved[id] {
		return false, nil
	}
	t.fresh = append(t.fresh, id)
	return true, nil
}

func (t *tx) Add(_ context.Context, amount int64) error {
	t.added += amount
	return nil
}

func (p *ports) InTx(_ context.Context, work func(inbox.Tx) error) (err error) {
	failed := p.call(func() {
		open := &tx{saved: p.saved}
		if err = work(open); err != nil {
			return
		}
		for _, id := range open.fresh {
			p.saved[id] = true
		}
		for range open.added {
			p.applied[p.id] = append(p.applied[p.id], p.consumer)
		}
		p.log("save", p.consumer, cases.Event{"id": p.id, "new": open.added > 0})
	})
	if failed != nil {
		return failed
	}
	return err
}

func (p *ports) Commit(_ context.Context, offset int64) error {
	var refused error
	failed := p.call(func() {
		owns := p.owner == p.consumer
		p.log("commit", p.consumer, cases.Event{"offset": offset, "ok": owns})
		if owns {
			p.committed = int(offset)
		} else {
			refused = cases.ErrPort
		}
	})
	if failed != nil {
		return failed
	}
	return refused
}
