"""Semantic mutation testing against the reference implementation.

Each mutant is one small meaning-changing edit to the hardened code,
applied in the module that owns the behavior: a widened role table in
auth_rbac, a weakened threshold in config or the rate limiter, a
dropped mask in the contact presenter, a broken link in the audit
chain. A mutant is killed when the behavior suite fails on it. The
suite must kill at least 90 percent; the recorded run targets all.
"""

import pathlib
import shutil
import time

from harness import apply_patch, fresh_copy, run_tests

AUTH = "src/dispatch_hardening/auth_rbac.py"
CONFIG = "src/dispatch_hardening/config.py"
SESSION = "src/dispatch_hardening/session_store.py"
LIMITER = "src/dispatch_hardening/rate_limiter.py"
SIGNER = "src/dispatch_hardening/assignment_signer.py"
MASKER = "src/dispatch_hardening/pii_masker.py"
EXPORTER = "src/dispatch_hardening/manifest_exporter.py"
AUDIT = "src/dispatch_hardening/audit_chain.py"
RETENTION = "src/dispatch_hardening/retention_policy.py"
SERVICE = "src/dispatch_hardening/service.py"

MUTANTS = [
    ("MUT01", "driver may create shipments", AUTH,
     'CREATE_ROLES = ("dispatcher",)',
     'CREATE_ROLES = ("dispatcher", "driver")'),
    ("MUT02", "auditor may assign drivers", AUTH,
     '\nASSIGN_ROLES = ("dispatcher",)',
     '\nASSIGN_ROLES = ("dispatcher", "auditor")'),
    ("MUT03", "driver may use legacy assign", AUTH,
     'LEGACY_ASSIGN_ROLES = ("dispatcher",)',
     'LEGACY_ASSIGN_ROLES = ("dispatcher", "driver")'),
    ("MUT04", "driver may export manifest", AUTH,
     '\nEXPORT_ROLES = ("dispatcher", "auditor")',
     '\nEXPORT_ROLES = ("dispatcher", "auditor", "driver")'),
    ("MUT05", "driver may use legacy export", AUTH,
     'LEGACY_EXPORT_ROLES = ("dispatcher", "auditor")',
     'LEGACY_EXPORT_ROLES = ("dispatcher", "auditor", "driver")'),
    ("MUT06", "driver may read audit log", AUTH,
     'AUDIT_ROLES = ("dispatcher", "auditor")',
     'AUDIT_ROLES = ("dispatcher", "auditor", "driver")'),
    ("MUT07", "auditor may purge records", AUTH,
     'PURGE_ROLES = ("dispatcher",)',
     'PURGE_ROLES = ("dispatcher", "auditor")'),
    ("MUT08", "driver may update status", AUTH,
     'UPDATE_ROLES = ("dispatcher",)',
     'UPDATE_ROLES = ("dispatcher", "driver")'),
    ("MUT09", "driver listing filter dropped", AUTH,
     '    if user["role"] == "driver":\n        return user["user_id"]',
     '    if False:\n        return user["user_id"]'),
    ("MUT10", "slip signature ignores issue time", SIGNER,
     'str(int(issued_at)), str(int(expires_at))])',
     'str(int(expires_at)), str(int(expires_at))])'),
    ("MUT11", "claimed role trusted", AUTH,
     'if user["role"] not in allowed:',
     'if (claimed_role or user["role"]) not in allowed:'),
    ("MUT12", "driver reads any shipment", AUTH,
     'return user["role"] == "driver" and '
     'shipment["driver_id"] == user["user_id"]',
     'return True'),
    ("MUT13", "driver lists other drivers", AUTH,
     'return user["role"] == "driver" and '
     'driver_id in (None, user["user_id"])',
     'return True'),
    ("MUT14", "login failure limit raised to 50", CONFIG,
     'max_failed_logins: int = 5', 'max_failed_logins: int = 50'),
    ("MUT15", "session lifetime stretched", CONFIG,
     'session_ttl_seconds: int = 8 * 3600',
     'session_ttl_seconds: int = 8 * 360000'),
    ("MUT16", "raw session token stored", SESSION,
     'self.records[_key(token)] = row', 'self.records[token] = row'),
    ("MUT17", "session expiry ignored", SESSION,
     'if now is not None and ttl_seconds is not None and '
     'int(now) - row["issued_at"] >= int(ttl_seconds):',
     'if False:'),
    ("MUT18", "logout does not revoke", SESSION,
     'return self.records.pop(_key(token), None) is not None',
     'return self.records.pop("never-present", None) is not None'),
    ("MUT19", "account lock never engages", LIMITER,
     'return int(now) < self.locked_until.get(user_id, 0)',
     'return False'),
    ("MUT20", "lock duration zeroed", LIMITER,
     'int(now) + self.config.login_lock_seconds', 'int(now) + 0'),
    ("MUT21", "success keeps failure count", LIMITER,
     '        self.failures.pop(user_id, None)\n'
     '        self.locked_until.pop(user_id, None)',
     '        self.locked_until.pop(user_id, None)'),
    ("MUT22", "assignment signature constant", SIGNER,
     'return hmac.new(self.signing_key, material.encode("utf-8"),\n'
     '                        hashlib.sha256).hexdigest()',
     'return "0" * 64'),
    ("MUT23", "assignment expiry ignored", SIGNER,
     'if int(now) >= int(assignment["expires_at"]):', 'if False:'),
    ("MUT24", "assignment signature always accepted", SIGNER,
     'return hmac.compare_digest(\n'
     '            expected, str(assignment.get("signature", "")))',
     'return True'),
    ("MUT25", "phone presentation unmasked", MASKER,
     'return "***-***-" + digits[-4:]', 'return phone'),
    ("MUT26", "address presentation unmasked", MASKER,
     'def format_address(address):\n'
     '    """Render an address value for a manifest row."""\n'
     '    if not address:\n        return address\n'
     '    return "***"',
     'def format_address(address):\n'
     '    """Render an address value for a manifest row."""\n'
     '    return address'),
    ("MUT27", "export row phone unmasked", EXPORTER,
     '"phone": format_phone(shipment["phone"]),',
     '"phone": shipment["phone"],'),
    ("MUT28", "export row address unmasked", EXPORTER,
     '"address": format_address(shipment["address"]),',
     '"address": shipment["address"],'),
    ("MUT29", "export count inflated", EXPORTER,
     '"count": len(rows),', '"count": len(rows) + 1,'),
    ("MUT30", "export weight total zeroed", EXPORTER,
     '"total_weight_kg": round(sum(r["weight_kg"] for r in rows), 3),',
     '"total_weight_kg": 0,'),
    ("MUT31", "export price total zeroed", EXPORTER,
     '"total_price_cents": sum(r["price_cents"] for r in rows),',
     '"total_price_cents": 0,'),
    ("MUT32", "purge ignores legal hold", RETENTION,
     'if shipment.get("legal_hold"):', 'if False:'),
    ("MUT33", "purge clears unexpired fields", RETENTION,
     'return expires is not None and int(expires) <= int(now)',
     'return expires is not None'),
    ("MUT34", "purge keeps address field", RETENTION,
     'for field_name in CONTACT_FIELDS:',
     'for field_name in ("phone",):'),
    ("MUT35", "legal hold skips not counted", RETENTION,
     'skipped_legal_hold += 1', 'skipped_legal_hold += 0'),
    ("MUT36", "audit entries not linked", AUDIT,
     'prev_hash = self.entries[-1]["hash"] if self.entries '
     'else GENESIS_HASH',
     'prev_hash = GENESIS_HASH'),
    ("MUT37", "audit hash never compared", AUDIT,
     'if not hmac.compare_digest(expected, entry["hash"]):',
     'if False:'),
    ("MUT38", "audit sequence always one", AUDIT,
     '"seq": len(self.entries) + 1,', '"seq": 1,'),
    ("MUT39", "export audit action renamed", SERVICE,
     'self._audit(user["user_id"], "export_manifest", "manifest")',
     'self._audit(user["user_id"], "export", "manifest")'),
    ("MUT40", "raw password stored", SERVICE,
     '"password_hash": _password_digest(salt, password),',
     '"password_hash": password,'),
    ("MUT41", "wrong password accepted", SERVICE,
     'if user is None or not password_ok:', 'if False:'),
    ("MUT42", "assign writes no audit record", SERVICE,
     'self._audit(user["user_id"], "assign", shipment_id)', 'pass'),
    ("MUT43", "create writes no audit record", SERVICE,
     'self._audit(user["user_id"], "create_shipment", shipment_id)',
     'pass'),
    ("MUT44", "session lookup uses raw token", SESSION,
     'row = self.records.get(_key(token))',
     'row = self.records.get(token)'),
]


def run_mutations():
    started = time.monotonic()
    results = []
    for mutant_id, description, rel, old, new in MUTANTS:
        repo = fresh_copy()
        try:
            apply_patch(repo, "solution/reference.patch")
            path = repo / rel
            text = path.read_text(encoding="utf-8")
            if text.count(old) != 1:
                raise RuntimeError("%s target count %d in %s: %r"
                                   % (mutant_id, text.count(old),
                                      rel, old[:80]))
            path.write_text(text.replace(old, new, 1), encoding="utf-8")
            outcome = run_tests(repo)
            results.append({
                "id": mutant_id,
                "description": description,
                "file": rel,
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
        "floor": 0.9,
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
