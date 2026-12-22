// Package outbox sends each saved job once. A worker leases a job, sends it, then marks it done.
//
// Every decision is a method of Job, with no I/O, so it can be checked. The store adapter only runs
// it in one transaction with the row locked; see references/stack.md for what PostgreSQL adds.
package outbox

import "context"

// Job is one saved message and who may work on it.
type Job struct {
	ID    int64
	Body  string
	Done  bool
	Token int64 // grows with every lease
	Until int64 // the latest lease runs out then
}

// Claim gives the job a new lease, unless it is done or somebody holds it.
func (j Job) Claim(now, lease int64) (Job, bool) {
	if j.Done || j.Until > now {
		return j, false
	}
	j.Token++
	j.Until = now + lease
	return j, true
}

// Finish marks the job done, unless a later lease was given.
func (j Job) Finish(token int64) (Job, bool) {
	if token != j.Token {
		return j, false
	}
	j.Done = true
	return j, true
}

// Store holds the jobs. Each method is one transaction that locks the row, calls the method of Job
// and saves its result.
type Store interface {
	// Claim leases the first job that Job.Claim allows; false when there is none.
	Claim(ctx context.Context, now, lease int64) (Job, bool, error)
	// Finish runs Job.Finish and says whether it was allowed.
	Finish(ctx context.Context, id, token int64) (bool, error)
}

// Sender delivers a message once per key. An error may come after the message was delivered.
type Sender interface {
	Send(ctx context.Context, key, body string) error
}

// Clock tells the time in seconds.
type Clock func() int64
