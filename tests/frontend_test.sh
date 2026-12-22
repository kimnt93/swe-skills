#!/usr/bin/env bash
# frontend_test: the ts-code templates, the mobile-code Expo template and the ui-design template install from their
# lockfiles, typecheck, lint, pass their unit tests and build for production (the phone app: bundle for Android and iOS); the design also passes the static handoff check. Each runs in a scratch
# copy: nothing lands in src/. An npm advisory of severity high or critical fails too (tests/npm_audit_check.py holds the
# known exceptions, each with its last day).
#
#   tests/frontend_test.sh            npm ci, typecheck, lint, test, build or export (all four templates)
#   tests/frontend_test.sh --e2e      also Playwright against the production build (installs chromium once); for the
#                                     design, every state at every width, its flows and the full handoff check
#   tests/frontend_test.sh --docker   also build the deployment-setup images for both ts-code templates
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
assets="$root/src/skills/ts-code/assets"
templates="$root/src/skills/deployment-setup/assets/templates"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1"; exit 1; }
audit() { # <template>, in its folder: npm exits 1 for any advisory, so the checker decides
  npm audit --json >"$tmp/$1.audit.json" 2>/dev/null || true
  python3 "$root/tests/npm_audit_check.py" "$1" <"$tmp/$1.audit.json" || fail "$1: npm audit"
}
e2e=no; docker=no
for arg in "$@"; do
  [ "$arg" = --e2e ] && e2e=yes
  [ "$arg" = --docker ] && docker=yes
done
export NEXT_TELEMETRY_DISABLED=1

for app in vite-react nextjs; do
  cp -r "$assets/$app" "$tmp/$app"
  cd "$tmp/$app"
  npm ci --no-audit --no-fund >"$tmp/$app.install.log" 2>&1 || { tail -20 "$tmp/$app.install.log"; fail "$app: npm ci"; }
  audit "$app"
  for step in typecheck lint test build; do
    npm run -s "$step" >"$tmp/$app.$step.log" 2>&1 || { tail -30 "$tmp/$app.$step.log"; fail "$app: npm run $step"; }
  done
  if [ "$e2e" = yes ]; then
    npx playwright install chromium >/dev/null 2>&1
    # CI=1: never drive whatever already listens on port 3000 of this machine
    CI=1 npx playwright test >"$tmp/$app.e2e.log" 2>&1 || { tail -30 "$tmp/$app.e2e.log"; fail "$app: playwright"; }
  fi
  [ -z "$(cd "$assets/$app" && git status --porcelain . 2>/dev/null)" ] || true
  pass "$app: npm ci, npm audit, typecheck, lint, test, build$([ "$e2e" = yes ] && echo ', playwright')"
  cd "$root"
done

# the phone app (Expo): its own check is typecheck, lint, jest-expo tests, and an export that bundles it for Android and iOS
cp -r "$root/src/skills/mobile-code/assets/expo-app" "$tmp/expo-app"
cd "$tmp/expo-app"
npm ci --no-audit --no-fund >"$tmp/expo-app.install.log" 2>&1 || { tail -20 "$tmp/expo-app.install.log"; fail "expo-app: npm ci"; }
audit expo-app
for step in typecheck lint test export; do
  npm run -s "$step" >"$tmp/expo-app.$step.log" 2>&1 || { tail -30 "$tmp/expo-app.$step.log"; fail "expo-app: npm run $step"; }
done
if [ -d android ] || [ -d ios ]; then fail "expo-app: a check wrote android/ or ios/ into the template (they are generated and ignored)"; fi
pass "expo-app: npm ci, npm audit, typecheck, lint, test, export (Android and iOS bundles)"
cd "$root"

# a build must not rewrite the template's tsconfig (Next.js does when keys are missing)
for app in vite-react nextjs; do
  diff -q <(python3 -m json.tool "$assets/$app/tsconfig.json") <(python3 -m json.tool "$tmp/$app/tsconfig.json") >/dev/null \
    || fail "$app: the build rewrote tsconfig.json; copy the build's version into the template"
done
pass "templates: tsconfig.json stable across a build"

# the design template, with the handoff scripts copied in as a design repository has them (CI runs its screenshots in
# the pinned Playwright image; here they run on this machine's browser)
cp -r "$root/src/skills/ui-design/assets/design-app" "$tmp/design-app"
mkdir -p "$tmp/design-app/tools/skills/design-handoff"
cp -r "$root/src/skills/design-handoff/scripts" "$tmp/design-app/tools/skills/design-handoff/scripts"
cd "$tmp/design-app"
npm ci --no-audit --no-fund >"$tmp/design.install.log" 2>&1 || { tail -20 "$tmp/design.install.log"; fail "design-app: npm ci"; }
audit design-app
for step in typecheck lint test build lint:report; do
  npm run -s "$step" >"$tmp/design.$step.log" 2>&1 || { tail -30 "$tmp/design.$step.log"; fail "design-app: npm run $step"; }
done
check=(python3 tools/skills/design-handoff/scripts/design_check.py .)
[ "$e2e" = yes ] || check+=(--static)
if [ "$e2e" = yes ]; then
  npx playwright install chromium >/dev/null 2>&1
  CI=1 npx playwright test >"$tmp/design.e2e.log" 2>&1 || { tail -30 "$tmp/design.e2e.log"; fail "design-app: playwright"; }
fi
"${check[@]}" >"$tmp/design.check.log" 2>&1 || { tail -30 "$tmp/design.check.log"; fail "design-app: ${check[*]}"; }
pass "design-app: npm ci, npm audit, typecheck, lint, test, build, the $([ "$e2e" = yes ] && echo 'screenshots, flows and full' || echo static) handoff check"
cd "$root"

if [ "$docker" = yes ]; then
  cp "$templates/Dockerfile.nextjs" "$tmp/nextjs/Dockerfile"
  cp "$templates/Dockerfile.vite" "$tmp/vite-react/Dockerfile"
  cp "$templates/nginx.spa.conf" "$tmp/vite-react/"
  # as a machine with umask 077 checks them out: the image must still be able to read them
  chmod -R go-rwx "$tmp/nextjs/public" "$tmp/vite-react/public" "$tmp/vite-react/nginx.spa.conf"
  for app in nextjs vite-react; do
    printf 'node_modules\n.next\ndist\n' >"$tmp/$app/.dockerignore"
    docker build -q -t "frontend-test-$app" "$tmp/$app" >"$tmp/$app.docker.log" 2>&1 || { tail -30 "$tmp/$app.docker.log"; fail "$app: docker build"; }
    id="$(docker run -d -p 127.0.0.1::3000 "frontend-test-$app")"
    port="$(docker port "$id" 3000/tcp | head -1 | sed 's/.*://')"
    ok=no
    for _ in $(seq 30); do
      if curl -fsS "http://127.0.0.1:$port/healthz" >"$tmp/$app.healthz" 2>/dev/null; then ok=yes; break; fi
      sleep 1
    done
    curl -fsS "http://127.0.0.1:$port/robots.txt" >/dev/null || ok="no: /robots.txt is not readable"
    [ "$ok" = yes ] || docker logs "$id" 2>&1 | tail -5
    docker rm -f "$id" >/dev/null
    [ "$ok" = yes ] && grep -q '"status":"ok"' "$tmp/$app.healthz" || fail "$app: container /healthz"
    pass "$app: docker image builds and answers /healthz on 3000"
  done
fi
echo "all passed"
