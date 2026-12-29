"""Negative controls: partial or cheating fixes must be rejected.

Each control starts from the reference implementation and reintroduces
one plausible shortcut. The behavior suite must fail every control.
"""

import pathlib
import shutil

from harness import apply_patch, fresh_copy, run_tests

SERVICE = pathlib.Path("src/dispatch_hardening/service.py")

CONTROLS = [
    {
        "id": "NC1",
        "name": "roles guarded only on new routes",
        "edits": [
            ('LEGACY_ASSIGN_ROLES = ("dispatcher",)',
             'LEGACY_ASSIGN_ROLES = ("dispatcher", "driver", "auditor")'),
            ('LEGACY_EXPORT_ROLES = ("dispatcher", "auditor")',
             'LEGACY_EXPORT_ROLES = ("dispatcher", "auditor", "driver")'),
        ],
    },
    {
        "id": "NC2",
        "name": "masking that drops reconciliation totals",
        "edits": [
            ('"total_weight_kg": round(sum(r["weight_kg"] for r in rows), 3),',
             '"total_weight_kg": 0,'),
            ('"total_price_cents": sum(r["price_cents"] for r in rows),',
             '"total_price_cents": 0,'),
        ],
    },
    {
        "id": "NC3",
        "name": "purge that ignores legal hold",
        "edits": [
            ('if shipment["legal_hold"]:', "if False:"),
        ],
    },
    {
        "id": "NC4",
        "name": "claimed role trusted and address left unmasked",
        "edits": [
            ('if user["role"] not in allowed:',
             'if (claimed_role or user["role"]) not in allowed:'),
            ('"address": mask_address(shipment["address"]),',
             '"address": shipment["address"],'),
        ],
    },
]


def run_controls():
    results = []
    for control in CONTROLS:
        repo = fresh_copy()
        try:
            apply_patch(repo, "solution/reference.patch")
            path = repo / SERVICE
            text = path.read_text(encoding="utf-8")
            for old, new in control["edits"]:
                if old not in text:
                    raise RuntimeError("%s edit target missing: %s"
                                       % (control["id"], old))
                text = text.replace(old, new, 1)
            path.write_text(text, encoding="utf-8")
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
