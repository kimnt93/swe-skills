// Command payoutadapter answers shared cases with the real code: one JSON object per line in, one
// per line out.
package main

import (
	"bufio"
	"encoding/json"
	"errors"
	"io"
	"log"
	"os"

	"example.com/logic/payout"
)

type request struct {
	Asked   int64 `json:"asked"`
	Balance int64 `json:"balance"`
	Limit   int64 `json:"limit"`
	Lot     int64 `json:"lot"`
}

func main() {
	out := bufio.NewWriter(os.Stdout)
	in, answers := json.NewDecoder(bufio.NewReader(os.Stdin)), json.NewEncoder(out)
	for {
		var r request
		if err := in.Decode(&r); errors.Is(err, io.EOF) {
			break
		} else if err != nil {
			log.Fatal(err)
		}
		if err := answers.Encode(payout.Decide(r.Asked, r.Balance, r.Limit, r.Lot)); err != nil {
			log.Fatal(err)
		}
	}
	if err := out.Flush(); err != nil {
		log.Fatal(err)
	}
}
