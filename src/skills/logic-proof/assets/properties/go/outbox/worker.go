package outbox

import (
	"context"
	"fmt"
)

// WorkOnce handles one job; false when no job is free. After an error the job stays leased, and is
// sent again with the same key when the lease runs out.
func WorkOnce(
	ctx context.Context,
	store Store,
	sender Sender,
	clock Clock,
	lease int64,
) (bool, error) {
	job, found, err := store.Claim(ctx, clock(), lease)
	if err != nil || !found {
		return false, err
	}
	if err := sender.Send(ctx, fmt.Sprintf("job-%d", job.ID), job.Body); err != nil {
		return false, fmt.Errorf("send job %d: %w", job.ID, err)
	}
	if _, err := store.Finish(ctx, job.ID, job.Token); err != nil {
		return false, fmt.Errorf("finish job %d: %w", job.ID, err)
	}
	return true, nil
}
