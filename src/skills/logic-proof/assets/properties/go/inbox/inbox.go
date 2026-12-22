// Package inbox applies each message of a Kafka topic once to PostgreSQL, although Kafka may
// deliver it many times.
package inbox

import (
	"context"
	"fmt"
)

// Message is one record. ID comes from the producer and is the same when it sends the message
// again; the offset is not.
type Message struct {
	Offset int64
	ID     string
	Amount int64
}

// Tx is one open transaction.
type Tx interface {
	// Remember saves the ID under a unique key; false when it was there: INSERT ... ON CONFLICT DO
	// NOTHING.
	Remember(ctx context.Context, id string) (bool, error)
	// Add is the effect of a message.
	Add(ctx context.Context, amount int64) error
}

// Store runs work in one transaction: all of it is saved, or nothing when work returns an error or
// the process dies.
type Store interface {
	InTx(ctx context.Context, work func(Tx) error) error
}

// Offsets commits how far the consumer group has come. The broker refuses a consumer that lost the
// partition.
type Offsets interface {
	Commit(ctx context.Context, offset int64) error
}

// Handle applies one message and then commits its offset. After an error the message is delivered
// again.
func Handle(ctx context.Context, store Store, offsets Offsets, m Message) error {
	err := store.InTx(ctx, func(tx Tx) error {
		fresh, err := tx.Remember(ctx, m.ID)
		if err != nil || !fresh {
			return err
		}
		return tx.Add(ctx, m.Amount)
	})
	if err != nil {
		return fmt.Errorf("save message %s: %w", m.ID, err)
	}
	if err := offsets.Commit(ctx, m.Offset); err != nil {
		return fmt.Errorf("commit offset %d: %w", m.Offset, err)
	}
	return nil
}
