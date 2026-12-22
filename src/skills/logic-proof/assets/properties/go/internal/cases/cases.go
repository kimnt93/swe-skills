// Package cases sets how many cases every property test tries, and which tests wait.
package cases

import (
	"flag"
	"os"
	"testing"
)

// KnownBroken marks the test of a rule the code is known to break: an ordinary run skips it and
// names the link, the gate (it sets LOGIC_CASES) runs it. The rule in logic.json has the same link.
func KnownBroken(t *testing.T, link string) {
	t.Helper()

	if os.Getenv("LOGIC_CASES") == "" {
		t.Skip("known broken: " + link)
	}
}

// Main is the TestMain of a package with property tests: 100 cases in a normal test run (rapid's
// default), as many as LOGIC_CASES says under the gate.
func Main(m *testing.M) {
	if count := os.Getenv("LOGIC_CASES"); count != "" {
		if err := flag.Set("rapid.checks", count); err != nil {
			panic(err)
		}
	}
	os.Exit(m.Run())
}
