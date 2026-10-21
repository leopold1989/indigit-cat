from .schema_build import HASH, TEXT, IDENTITY, MODE, POWER, PARAMETERS, array, definitions, obj


def catalog_schema():
    source = definitions()["Source"]
    source["properties"]["rawSha256"] = HASH
    entry = obj({"source": source, "rawName": TEXT, "field": {"enum": list(PARAMETERS)}, "unit": TEXT,
                 "range": array({"type": "number"}, minItems=2, maxItems=2), "value": {"type": "number"},
                 "method": TEXT, "evidenceId": TEXT, "licenseApprovalId": TEXT,
                 "provenance": {"enum": ["estimated", "official_spec", "measured", "calibrated"]},
                 "applicableIdentity": IDENTITY, "modelMode": MODE, "powertrain": POWER})
    return obj({"catalogVersion": {"const": "local-source-catalog-1"}, "catalogRevision": TEXT,
                "approvalId": TEXT, "licenseApprovalId": TEXT,
                "approvalRecord": obj({"relativeName": TEXT, "sha256": HASH}), "entries": array(entry, minItems=1, maxItems=256),
                "importedScenarioHashes": array(HASH, uniqueItems=True, maxItems=256)})
