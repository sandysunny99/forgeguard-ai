---
paths:
  - "tests/**"
  - "src/**"
---
# Testing

- Every check must be able to fail: add a failure control (a planted fault the test must reject).
- New detection or gate logic needs a test on simulated data from `forgeguard_lab.injector`.
- Lab tests run only on 127.0.0.1 and are marked `@pytest.mark.lab`.
- Never skip, delete or weaken a test to get green, least of all `tests/test_read_only.py`.
- After a failure, re-run only the failing tests while fixing; run the full suite before commit.
