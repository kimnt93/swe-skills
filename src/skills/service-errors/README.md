# service-errors

You get the errors and crashes of a service reported to Sentry or GlitchTip, with nothing private in them.

**Use it when:** a Go, Python or Rust service or a web app has to report its failures. For log lines use `service-logging`; to see who calls whom use `service-tracing`.

**Ask for it like this:** "Send the errors of this Go service to Sentry" or "Check that our Sentry events hold no customer data", or run `/swe:service-errors`.

**In this folder:**
- `scripts/audit_errors.py`: reads the files of a service and lists what breaks the rules.
- `scripts/sentry_receiver.py`: stands in for Sentry on this machine and checks what the service really sends.
- `references/`: the rules, a page for each language and the web, and how to check. `assets/`: templates for Go, Python and Rust, and example settings.
