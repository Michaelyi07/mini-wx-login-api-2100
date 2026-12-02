# -*- coding: utf-8 -*-
"""verify_gates.py — per-AC mechanical verification for ticket S3-MINI-010.

Each gate runs the mapped pytest subset for real (requires live PostgreSQL 16
and Redis at DATABASE_URL / REDIS_URL) and checks the exit code plus the
mechanism-level marker output. Exit code 0 = all gates pass.
"""
from __future__ import annotations

import subprocess
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

PY = sys.executable

results: list[tuple[str, bool, str]] = []


def gate(name: str, ok: bool, detail: str) -> None:
    results.append((name, ok, detail))


def run_pytest(args: list[str], must_contain: list[str] | None = None) -> tuple[bool, str]:
    proc = subprocess.run(
        [PY, "-m", "pytest", *args, "-q", "-p", "no:warnings"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    ok = proc.returncode == 0
    if must_contain:
        ok = ok and all(marker in out for marker in must_contain)
    return ok, out.strip().splitlines()[-1] if out.strip() else "(no output)"


def main() -> None:
    # AC1: four login scenarios (success 200 / invalid code 400 / WeChat 45011 429 / timeout+5xx 502)
    ok, last = run_pytest(["tests/test_login_scenarios.py"])
    gate("AC1 four login scenarios (200/400/429/502, no-retry asserted)", ok, last)

    # AC2: no session_key/openid in response body or logs
    ok, last = run_pytest(["tests/test_secret_leakage.py"])
    gate("AC2 secret-leakage scan of response body + log stream", ok, last)

    # AC3: 31st request from the same IP -> 429, real Redis window
    ok, last = run_pytest(["tests/test_rate_limit.py"])
    gate("AC3 31st request per-IP 429 + TTL window reset (real Redis)", ok, last)

    # AC4: session_key ciphertext + 3-day TTL in real Redis
    ok, last = run_pytest(["tests/test_session_key_security.py"])
    gate("AC4 Redis ciphertext + round-trip + TTL 3 days (real Redis)", ok, last)

    # Scope: upsert / last_login_at / audit events / unified columns
    ok, last = run_pytest(["tests/test_upsert_and_events.py"])
    gate("SCOPE upsert (org_id,openid) + last_login_at + mini_login_events + unified columns", ok, last)

    # Scope: JWT claim contract
    ok, last = run_pytest(["tests/test_jwt_claims.py"])
    gate("SCOPE JWT claims sub/org_id/site_id/auth_status/typ=mini, 2h", ok, last)

    print("=" * 60)
    ok_all = True
    for name, ok, detail in results:
        ok_all = ok_all and ok
        print(f"[{'PASS' if ok else 'FAIL'}] {name}\n       {detail}")
    print("=" * 60)
    print("ALL GATES:", "PASS" if ok_all else "FAIL")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
