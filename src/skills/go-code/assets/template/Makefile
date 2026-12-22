.PHONY: verify fmt lint vet test test-race build run swagger
GOLANGCI ?= golangci-lint
# structcheck and archcheck, copied from the go-code skill so that CI runs what agents run
CHECKERS ?= tools/skills/go-code/scripts

# The proof before every pull request. Without golangci-lint it checks less and says so; in CI it fails.
verify:
	@if command -v $(GOLANGCI) >/dev/null; then \
		$(GOLANGCI) fmt --diff ./... && $(GOLANGCI) run ./...; \
	elif [ -n "$$CI" ]; then \
		echo "golangci-lint is not installed"; exit 1; \
	else \
		echo "NOT RUN: golangci-lint is not installed; say so in the pull request"; \
		files="$$(gofmt -s -l .)"; [ -z "$$files" ] || { echo "not formatted: $$files"; exit 1; }; \
	fi
	go vet ./...
	go test -race ./...
	go -C $(CHECKERS)/structcheck run . "$(CURDIR)"
	go -C $(CHECKERS)/archcheck run . "$(CURDIR)"
# Formatting is gofmt -s + goimports (std / third-party / module groups), configured in .golangci.yml
fmt:
	$(GOLANGCI) fmt ./...
lint:
	$(GOLANGCI) run ./...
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
