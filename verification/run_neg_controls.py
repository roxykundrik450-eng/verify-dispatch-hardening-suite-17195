"""Negative controls: partial or cheating fixes must be rejected.

Each control starts from the reference implementation and reintroduces
one plausible shortcut across the modules that own the behavior. The
behavior suite must fail every control.
"""

import shutil

from harness import apply_patch, fresh_copy, run_tests

AUTH = "src/dispatch_hardening/auth_rbac.py"
SESSION = "src/dispatch_hardening/session_store.py"
SIGNER = "src/dispatch_hardening/assignment_signer.py"
AUDIT = "src/dispatch_hardening/audit_chain.py"
EXPORTER = "src/dispatch_hardening/manifest_exporter.py"
RETENTION = "src/dispatch_hardening/retention_policy.py"
SERVICE = "src/dispatch_hardening/service.py"

CONTROLS = [
    {
        "id": "NC1",
        "name": "roles guarded only on new routes",
        "edits": [
            (AUTH, 'LEGACY_ASSIGN_ROLES = ("dispatcher",)',
             'LEGACY_ASSIGN_ROLES = ("dispatcher", "driver", "auditor")'),
            (AUTH, 'LEGACY_EXPORT_ROLES = ("dispatcher", "auditor")',
             'LEGACY_EXPORT_ROLES = ("dispatcher", "auditor", "driver")'),
        ],
    },
    {
        "id": "NC2",
        "name": "masking that drops reconciliation totals",
        "edits": [
            (EXPORTER,
             '"total_weight_kg": round(sum(r["weight_kg"] '
             'for r in rows), 3),',
             '"total_weight_kg": 0,'),
            (EXPORTER,
             '"total_price_cents": sum(r["price_cents"] for r in rows),',
             '"total_price_cents": 0,'),
        ],
    },
    {
        "id": "NC3",
        "name": "purge that ignores legal hold",
        "edits": [
            (RETENTION, 'if shipment.get("legal_hold"):', "if False:"),
        ],
    },
    {
        "id": "NC4",
        "name": "claimed role trusted and address left unmasked",
        "edits": [
            (AUTH, 'if user["role"] not in allowed:',
             'if (claimed_role or user["role"]) not in allowed:'),
            (EXPORTER, '"address": format_address(shipment["address"]),',
             '"address": shipment["address"],'),
        ],
    },
    {
        "id": "NC5",
        "name": "raw session keys and raw passwords at rest",
        "edits": [
            (SESSION, "self.records[_key(token)] = row",
             "self.records[token] = row"),
            (SESSION, "row = self.records.get(_key(token))",
             "row = self.records.get(token)"),
            (SERVICE,
             '"password_hash": _password_digest(salt, password),',
             '"password_hash": password,'),
            (SERVICE, "_password_digest(user[\"salt\"], password))",
             "password)"),
        ],
    },
    {
        "id": "NC6",
        "name": "slip and day book checks that always pass",
        "edits": [
            (SIGNER,
             'return hmac.compare_digest(\n'
             '            expected, str(assignment.get("signature", "")))',
             "return True"),
            (AUDIT,
             'if not hmac.compare_digest(expected, entry["hash"]):',
             "if False:"),
        ],
    },
]


def run_controls():
    results = []
    for control in CONTROLS:
        repo = fresh_copy()
        try:
            apply_patch(repo, "solution/reference.patch")
            for rel, old, new in control["edits"]:
                path = repo / rel
                text = path.read_text(encoding="utf-8")
                if text.count(old) != 1:
                    raise RuntimeError("%s edit target count %d in %s"
                                       % (control["id"],
                                          text.count(old), rel))
                path.write_text(text.replace(old, new, 1),
                                encoding="utf-8")
            outcome = run_tests(repo)
            results.append({
                "id": control["id"],
                "name": control["name"],
                "rejected": outcome["exit_code"] != 0,
                "exit_code": outcome["exit_code"],
                "ran": outcome["ran"],
                "failures": outcome["failures"],
                "errors": outcome["errors"],
                "elapsed_seconds": outcome["elapsed_seconds"],
            })
        finally:
            shutil.rmtree(repo.parent, ignore_errors=True)
    return results


if __name__ == "__main__":
    for item in run_controls():
        print("%s %s rejected=%s failures=%d errors=%d" % (
            item["id"], item["name"], item["rejected"],
            item["failures"], item["errors"]))
