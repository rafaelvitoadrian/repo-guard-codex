"""Reconcile explicitly supplied inventories with other declared controls, never with a live service."""

import json

from .inputs import clean, digest, local
from .metadata import redact


def names(items):
    if not isinstance(items, list) or len(items) > 512:
        raise ValueError("Expected a list of control names")
    result = [clean(i) for i in items]
    if len(set(result)) != len(result):
        raise ValueError("Duplicate control")
    return set(result)


def read(raw):
    obj = json.loads(raw)
    if not isinstance(obj, dict) or redact(obj) != obj:
        raise ValueError("Invalid or sensitive declarations")
    services = obj.get("services")
    if not isinstance(services, list) or not 1 <= len(services) <= 2000:
        raise ValueError("Expected declared services")
    indexed = {}
    for item in services:
        key = clean(item["name"])
        if key in indexed:
            raise ValueError("Duplicate service name")
        indexed[key] = {
            k: clean(item[k]) if k in item else None for k in ("owner", "boundary")
        }
        indexed[key]["controls"] = names(item.get("controls", []))
    return obj, indexed


def compare(path, evidence, strict):
    raw = local(path)
    doc, services = read(raw)
    required = names(doc["required_controls"])
    if not required or len(evidence) > 16:
        raise ValueError("Supply required controls and up to 16 evidence documents")
    sources = {}
    inventory = digest(raw)
    for name in evidence:
        raw = local(name)
        key = digest(raw)
        if key == inventory or key in sources:
            raise ValueError("Use separate evidence documents")
        sources[key] = read(raw)[1]
    result = []
    for service, record in services.items():
        controls = record["controls"]
        row = {
            "service": service,
            "owner": record["owner"] or "unknown",
            "boundary": record["boundary"] or "unknown",
            "controls": sorted(controls),
            "missing_fields": [k for k in ("owner", "boundary") if not record[k]],
            "not_documented": sorted(required - controls),
        }
        matches = []
        for key, document in sources.items():
            other = document.get(service)
            if other is None:
                continue
            missing = [
                k for k in ("owner", "boundary") if not record[k] or not other[k]
            ]
            conflict = [
                k
                for k in ("owner", "boundary")
                if k not in missing and record[k] != other[k]
            ]
            matches.append(
                {
                    "source_sha256": key,
                    "missing_fields": missing,
                    "conflicting_fields": conflict,
                    "only_inventory": sorted(controls - other["controls"]),
                    "only_evidence": sorted(other["controls"] - controls),
                }
            )
        row["comparisons"] = matches
        if any(
            m["conflicting_fields"] or m["only_evidence"] or m["only_inventory"]
            for m in matches
        ):
            row["status"] = "conflict"
        elif (
            not matches
            or row["not_documented"]
            or any(m["missing_fields"] for m in matches)
        ):
            row["status"] = "incomplete"
        else:
            row["status"] = "consistent"
        result.append(row)
    extra = sorted(
        {
            key
            for document in sources.values()
            for key in document
            if key not in services
        }
    )
    print(
        json.dumps(
            {
                "basis": "declarations only",
                "limitations": "Hanya deklarasi terpilih. Tidak mencari kerentanan otomatis atau menjamin keamanan sistem.",
                "required_controls": sorted(required),
                "coverage": {
                    "services": len(services),
                    "owners": sum(bool(r["owner"]) for r in services.values()),
                    "boundaries": sum(bool(r["boundary"]) for r in services.values()),
                    "declared_required": sum(len(required & r["controls"]) for r in services.values()),
                    "expected": len(required) * len(services),
                },
                "inventory_sha256": inventory,
                "sources": list(sources),
                "services": result,
                "unlisted_services": extra,
            },
            indent=2,
        )
    )
    return (
        3
        if strict and (extra or any(r["status"] != "consistent" for r in result))
        else 0
    )
