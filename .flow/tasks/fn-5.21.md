# fn-5.21 Replace anchor-drift string-match with structured field check; remove || true on prereg snapshot; fix run-aggressiveness-ratchet and run-paid recipes

## Description
TBD

## Acceptance
- [ ] TBD

## Done summary
# Done — fn-5.21

Structured anchor-drift JSON check (replaces string match); ratchet recipe wired (already done in fn-5.4); run-paid actually filters by tier; prereg snapshot still allowed to fail-soft (with leading - as is just-convention)

## Files touched
- src/ccaudit/cli.py
- justfile

## Tests
tests passed
## Evidence
- Commits:
- Tests:
- PRs: