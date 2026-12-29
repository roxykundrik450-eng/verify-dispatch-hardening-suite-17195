"""Semantic mutation testing against the reference implementation.

Each mutant is one small meaning-changing edit to the hardened service:
a widened role table, a weakened threshold, a dropped mask, a broken
chain link. A mutant is killed when the behavior suite fails on it.
The suite must kill at least 85 percent; the recorded run targets all.
"""

import pathlib
import shutil
import time

from harness import apply_patch, fresh_copy, run_tests

SERVICE = pathlib.Path("src/dispatch_hardening/service.py")

MUTANTS = [
    ("MUT01", "driver may create shipments",
     'CREATE_ROLES = ("dispatcher",)', 'CREATE_ROLES = ("dispatcher", "driver")'),
    ("MUT02", "auditor may assign drivers",
     'ASSIGN_ROLES = ("dispatcher",)', 'ASSIGN_ROLES = ("dispatcher", "auditor")'),
    ("MUT03", "driver may use legacy assign",
     'LEGACY_ASSIGN_ROLES = ("dispatcher",)',
     'LEGACY_ASSIGN_ROLES = ("dispatcher", "driver")'),
    ("MUT04", "driver may export manifest",
     'EXPORT_ROLES = ("dispatcher", "auditor")',
     'EXPORT_ROLES = ("dispatcher", "auditor", "driver")'),
    ("MUT05", "driver may use legacy export",
     'LEGACY_EXPORT_ROLES = ("dispatcher", "auditor")',
     'LEGACY_EXPORT_ROLES = ("dispatcher", "auditor", "driver")'),
    ("MUT06", "driver may read audit log",
     'AUDIT_ROLES = ("dispatcher", "auditor")',
     'AUDIT_ROLES = ("dispatcher", "auditor", "driver")'),
    ("MUT07", "auditor may purge records",
     'PURGE_ROLES = ("dispatcher",)', 'PURGE_ROLES = ("dispatcher", "auditor")'),
    ("MUT08", "driver may update status",
     'UPDATE_ROLES = ("dispatcher",)', 'UPDATE_ROLES = ("dispatcher", "driver")'),
    ("MUT09", "auditor may read shipments",
     'READ_ROLES = ("dispatcher", "driver")',
     'READ_ROLES = ("dispatcher", "driver", "auditor")'),
    ("MUT10", "login failure limit raised to 50",
     "MAX_FAILED_LOGINS = 5", "MAX_FAILED_LOGINS = 50"),
    ("MUT11", "login lock duration zeroed",
     "LOGIN_LOCK_SECONDS = 900", "LOGIN_LOCK_SECONDS = 0"),
    ("MUT12", "session lifetime stretched",
     "SESSION_TTL_SECONDS = 8 * 3600", "SESSION_TTL_SECONDS = 8 * 360000"),
    ("MUT13", "raw session token stored",
     "self.sessions[token_hash] =", "self.sessions[token] ="),
    ("MUT14", "raw password stored",
     '"password_hash": _digest(salt + ":" + password),',
     '"password_hash": password,'),
    ("MUT15", "claimed role trusted",
     'if user["role"] not in allowed:',
     'if (claimed_role or user["role"]) not in allowed:'),
    ("MUT16", "driver reads any shipment",
     'if user["role"] == "driver" and shipment["driver_id"] != user["user_id"]:',
     "if False:"),
    ("MUT17", "driver lists other drivers",
     'if user["role"] == "driver" and driver_id not in (None, user["user_id"]):',
     "if False:"),
    ("MUT18", "assignment signature constant",
     'return hmac.new(self.signing_key, material.encode("utf-8"),\n'
     "                        hashlib.sha256).hexdigest()",
     'return "0" * 64'),
    ("MUT19", "assignment expiry ignored",
     'if self.now >= assignment["expires_at"]:', "if False:"),
    ("MUT20", "assignment signature always accepted",
     'return hmac.compare_digest(expected, str(assignment.get("signature", "")))',
     "return True"),
    ("MUT21", "phone mask removed",
     'return "***-***-" + "".join(digits[-4:])', "return phone"),
    ("MUT22", "address mask removed",
     'def mask_address(address):\n    if not address:\n'
     '        return address\n    return "***"',
     "def mask_address(address):\n    return address"),
    ("MUT23", "export count inflated",
     '"count": len(rows),', '"count": len(rows) + 1,'),
    ("MUT24", "export weight total zeroed",
     '"total_weight_kg": round(sum(r["weight_kg"] for r in rows), 3),',
     '"total_weight_kg": 0,'),
    ("MUT25", "export price total zeroed",
     '"total_price_cents": sum(r["price_cents"] for r in rows),',
     '"total_price_cents": 0,'),
    ("MUT26", "purge ignores legal hold",
     'if shipment["legal_hold"]:', "if False:"),
    ("MUT27", "purge removes unexpired fields",
     "if expires is None or expires > self.now:", "if expires is None:"),
    ("MUT28", "purge keeps address field",
     'shipment["address"] = None', 'shipment["address"] = shipment["address"]'),
    ("MUT29", "audit entries not linked",
     'prev_hash = self.audit[-1]["hash"] if self.audit else GENESIS_HASH',
     "prev_hash = GENESIS_HASH"),
    ("MUT30", "audit hash never compared",
     'if not hmac.compare_digest(expected, entry["hash"]):', "if False:"),
    ("MUT31", "assign writes no audit record",
     'self._audit(user["user_id"], "assign", shipment_id)', "pass"),
    ("MUT32", "logout does not revoke",
     "self.sessions.pop(_digest(token), None)",
     'self.sessions.pop("never-present", None)'),
    ("MUT33", "wrong password accepted",
     "if not password_ok:", "if False and not password_ok:"),
    ("MUT34", "success keeps failure count",
     "self.login_failures.pop(user_id, None)", "pass"),
    ("MUT35", "export row phone unmasked",
     '"phone": mask_phone(shipment["phone"]),', '"phone": shipment["phone"],'),
]


def run_mutations():
    started = time.monotonic()
    results = []
    for mutant_id, description, old, new in MUTANTS:
        repo = fresh_copy()
        try:
            apply_patch(repo, "solution/reference.patch")
            path = repo / SERVICE
            text = path.read_text(encoding="utf-8")
            if old not in text:
                raise RuntimeError("%s target missing: %r" % (mutant_id, old))
            path.write_text(text.replace(old, new, 1), encoding="utf-8")
            outcome = run_tests(repo)
            results.append({
                "id": mutant_id,
                "description": description,
                "killed": outcome["exit_code"] != 0,
                "exit_code": outcome["exit_code"],
                "failures": outcome["failures"],
                "errors": outcome["errors"],
                "elapsed_seconds": outcome["elapsed_seconds"],
            })
        finally:
            shutil.rmtree(repo.parent, ignore_errors=True)
    killed = sum(1 for item in results if item["killed"])
    return {
        "total": len(results),
        "killed": killed,
        "survived": len(results) - killed,
        "kill_rate": round(killed / len(results), 4) if results else 0,
        "floor": 0.85,
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "mutants": results,
    }


if __name__ == "__main__":
    report = run_mutations()
    print("mutants killed %d/%d rate %.4f in %.3fs" % (
        report["killed"], report["total"], report["kill_rate"],
        report["elapsed_seconds"]))
    for item in report["mutants"]:
        if not item["killed"]:
            print("SURVIVED %s %s" % (item["id"], item["description"]))
