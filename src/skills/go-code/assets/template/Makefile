.PHONY: verify checkers fmt lint vet test test-race build run swagger
GOLANGCI ?= golangci-lint
# structcheck and archcheck, copied from the go-code skill so that CI runs what agents run
CHECKERS ?= tools/skills/go-code/scripts

# The full check, which CI runs on every pull request. Once verify.mk (the verify-create skill) is here, it runs lint,
# test-race and the checkers itself and adds the contract audit and the live run; go vet stays here.
ifeq ($(wildcard verify.mk),)
verify: lint vet test-race checkers
else
verify: vet
include verify.mk
endif
checkers:
	go -C $(CHECKERS)/structcheck run . "$(CURDIR)"
	go -C $(CHECKERS)/archcheck run . "$(CURDIR)"
# Formatting is gofmt -s + goimports (std / third-party / module groups), configured in .golangci.yml
fmt:
	$(GOLANGCI) fmt ./...
# Format and lint. Without golangci-lint it checks less and says so; in CI it fails.
lint:
	@if command -v $(GOLANGCI) >/dev/null; then \
		$(GOLANGCI) fmt --diff ./... && $(GOLANGCI) run ./...; \
	elif [ -n "$$CI" ]; then \
		echo "golangci-lint is not installed"; exit 1; \
	else \
		echo "NOT RUN: golangci-lint is not installed; say so in the pull request"; \
		files="$$(gofmt -s -l .)"; [ -z "$$files" ] || { echo "not formatted: $$files"; exit 1; }; \
	fi
vet:
	go vet ./...
test:
	go test ./...
test-race:
	go test -race ./...
build:
	CGO_ENABLED=1 go build -trimpath -o bin/api ./cmd/api
run:
	go run ./cmd/api
# Writes internal/interfaces/httpapi/openapi/swagger.json, which /docs/openapi.json serves. Commit it.
swagger:
	"$$(go env GOPATH)/bin/swag" init -g cmd/api/main.go --parseInternal \
		-o internal/interfaces/httpapi/openapi --outputTypes json
