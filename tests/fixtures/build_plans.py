"""Builds the Terraform plan fixtures in tests/fixtures/plans/ (run: python tests/fixtures/build_plans.py).

Each fixture is a realistic `terraform show -json` plan plus `expected` violations,
used by tests/test_policy_parity.py to check the Python validator and the generated
Rego (via OPA) agree. Edit the cases here, re-run, and commit the JSON.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

TAGS = {"CostCentre": "1234", "Owner": "platform", "Environment": "test"}
PAB = {"block_public_acls": True, "block_public_policy": True, "ignore_public_acls": True, "restrict_public_buckets": True}
OUT = Path(__file__).parent / "plans"


def r(type_, name, values=None, *, index=None, module=None, unknown=None, refs=None, actions=("create",)):
    return {"type": type_, "name": name, "index": index, "module": module, "values": values or {},
            "unknown": unknown or {}, "refs": refs or {}, "actions": list(actions)}


def bucket(name, **kw):
    return r("aws_s3_bucket", name, {"bucket": f"{name}-bkt", "tags_all": TAGS}, unknown={"id": True, "arn": True}, **kw)


def pab(name, target_ref, **kw):
    return r("aws_s3_bucket_public_access_block", name, dict(PAB), unknown={"bucket": True},
             refs={"bucket": [f"{target_ref}.id", target_ref]}, **kw)


def sse(name, target_ref, **kw):
    return r("aws_s3_bucket_server_side_encryption_configuration", name,
             {"rule": [{"apply_server_side_encryption_by_default": [{"sse_algorithm": "aws:kms"}]}]},
             unknown={"bucket": True}, refs={"bucket": [f"{target_ref}.id", target_ref]}, **kw)


def db(name, **overrides):
    v = {"identifier": name, "storage_encrypted": True, "multi_az": True, "backup_retention_period": 7, "tags_all": TAGS}
    unknown = overrides.pop("unknown", {"arn": True})
    v.update(overrides)
    return r("aws_db_instance", name, v, unknown=unknown)


def address(res):
    a = f"{res['type']}.{res['name']}"
    if res["index"] is not None:
        a += f"[{json.dumps(res['index'])}]"
    return (f"module.{res['module']}." if res["module"] else "") + a


def build(resources):
    root_pv, child_pv = [], defaultdict(list)
    changes, root_cfg, mod_cfg = [], {}, defaultdict(dict)
    for res in resources:
        addr = address(res)
        entry = {"address": addr, "mode": "managed", "type": res["type"], "name": res["name"],
                 "provider_name": "registry.terraform.io/hashicorp/aws", "schema_version": 0,
                 "values": res["values"], "sensitive_values": {}}
        if res["index"] is not None:
            entry["index"] = res["index"]
        rc = {k: entry[k] for k in ("address", "mode", "type", "name", "provider_name")}
        if res["index"] is not None:
            rc["index"] = res["index"]
        if res["module"]:
            rc["module_address"] = f"module.{res['module']}"
        rc["change"] = {"actions": res["actions"], "before": None if res["actions"] == ["create"] else res["values"],
                        "after": None if res["actions"] == ["delete"] else res["values"],
                        "after_unknown": res["unknown"], "before_sensitive": False, "after_sensitive": {}}
        changes.append(rc)
        if res["actions"] != ["delete"]:
            (child_pv[res["module"]] if res["module"] else root_pv).append(entry)
        cfg = {"address": f"{res['type']}.{res['name']}", "mode": "managed", "type": res["type"], "name": res["name"],
               "provider_config_key": "aws", "schema_version": 0,
               "expressions": {k: {"references": v} for k, v in res["refs"].items()}}
        (mod_cfg[res["module"]] if res["module"] else root_cfg)[cfg["address"]] = cfg
    root_module = {"resources": root_pv}
    if child_pv:
        root_module["child_modules"] = [{"address": f"module.{m}", "resources": rs} for m, rs in child_pv.items()]
    configuration = {"provider_config": {"aws": {"name": "aws", "full_name": "registry.terraform.io/hashicorp/aws"}},
                     "root_module": {"resources": list(root_cfg.values()),
                                     "module_calls": {m: {"source": f"./modules/{m}", "module": {"resources": list(c.values())}}
                                                      for m, c in mod_cfg.items()}}}
    return {"format_version": "1.2", "terraform_version": "1.9.8", "planned_values": {"root_module": root_module},
            "resource_changes": changes, "configuration": configuration}


CASES = {
    "root_compliant": ([bucket("logs"), pab("logs", "aws_s3_bucket.logs"), sse("logs", "aws_s3_bucket.logs"), db("orders")], []),
    "module_compliant": ([bucket("data", module="storage"), pab("data", "aws_s3_bucket.data", module="storage"),
                          sse("data", "aws_s3_bucket.data", module="storage")], []),
    "module_missing_pab": ([bucket("data", module="storage"), sse("data", "aws_s3_bucket.data", module="storage")],
                           [("ORG-SEC-002", "module.storage.aws_s3_bucket.data")]),
    "count_partial_pab": ([bucket("b", index=0), bucket("b", index=1),
                           pab("b", "aws_s3_bucket.b", index=0),
                           sse("b", "aws_s3_bucket.b", index=0), sse("b", "aws_s3_bucket.b", index=1)],
                          [("ORG-SEC-002", "aws_s3_bucket.b[1]")]),
    "for_each_missing_sse": ([bucket("b", index="a"), bucket("b", index="z"),
                              pab("b", "aws_s3_bucket.b", index="a"), pab("b", "aws_s3_bucket.b", index="z")],
                             [("ORG-SEC-001", 'aws_s3_bucket.b["a"]'), ("ORG-SEC-001", 'aws_s3_bucket.b["z"]')]),
    "single_pab_for_counted_buckets": ([bucket("b", index=0), bucket("b", index=1),
                                        pab("shared", "aws_s3_bucket.b"),
                                        sse("b", "aws_s3_bucket.b", index=0), sse("b", "aws_s3_bucket.b", index=1)], []),
    "delete_ignored": ([r("aws_s3_bucket", "old", {"bucket": "old"}, actions=("delete",))], []),
    "unknown_not_failed": ([db("orders", multi_az=None, unknown={"arn": True, "multi_az": True})], []),
    "db_violations": ([db("orders", multi_az=False, backup_retention_period=1, storage_encrypted=False)],
                      [("ORG-REL-001", "aws_db_instance.orders"), ("ORG-REL-002", "aws_db_instance.orders"),
                       ("ORG-SEC-001", "aws_db_instance.orders")]),
    "public_pab": ([bucket("site"), dict(pab("site", "aws_s3_bucket.site"), values={**PAB, "block_public_policy": False}),
                    sse("site", "aws_s3_bucket.site")],
                   [("ORG-SEC-002", "aws_s3_bucket_public_access_block.site")]),
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, (resources, expected) in CASES.items():
        (OUT / f"{name}.json").write_text(json.dumps(build(resources), indent=2), encoding="utf-8")
        (OUT / f"{name}.expected.json").write_text(json.dumps(sorted(map(list, expected)), indent=2), encoding="utf-8")
    print(f"Wrote {len(CASES)} fixtures to {OUT}")


if __name__ == "__main__":
    main()
