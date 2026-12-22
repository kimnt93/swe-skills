// Package cases sets how many cases every property test tries.
package cases

import (
	"flag"
	"os"
	"testing"
)

// Main is the TestMain of a package with property tests: 100 cases in a normal test run (rapid's default), as many as
// LOGIC_CASES says under the gate.
func Main(m *testing.M) {
	if count := os.Getenv("LOGIC_CASES"); count != "" {
		if err := flag.Set("rapid.checks", count); err != nil {
			panic(err)
		}
	}
	os.Exit(m.Run())
}
