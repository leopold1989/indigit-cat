from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sys

from tools.design_study.errors import StudyError
from tools.design_study.report_snapshot import compose_report_snapshot

results = []
for argument in sys.argv[1:]:
    root = Path(argument)
    try:
        snapshot = compose_report_snapshot(root)
    except StudyError as error:
        results.append({"study": str(root), "accepted": False, "error": {"code": error.code, "path": error.path, "reason": error.reason}})
        continue
    encoded = json.dumps(asdict(snapshot), sort_keys=True, ensure_ascii=True, allow_nan=False).encode()
    assert snapshot.evaluation.index_sha256 == snapshot.comparison.index_sha256 == snapshot.index_sha256
    assert snapshot.definition.study_identity == snapshot.records.study_identity
    cases = {case.case_id: case for case in snapshot.records.cases}
    for case in snapshot.evaluation.cases:
        for target in case.targets:
            assert target.evidence is next(metric for metric in cases[case.case_id].metrics if metric.name == target.target.metric)
    for section in snapshot.comparison.comparisons:
        for entry in section.entries:
            for evidence in entry.objective_evidence:
                assert evidence is next(metric for metric in cases[entry.case_id].metrics if metric.name == evidence.name)
    for analysis in snapshot.sensitivities:
        for scenario in analysis.scenarios:
            for sample in scenario.samples:
                assert sample.evidence is next(metric for metric in cases[sample.case_id].metrics if metric.name == analysis.declaration.metric)
    results.append({"study": str(root), "accepted": True, "schema": snapshot.schema,
                    "study_identity": snapshot.records.study_identity, "index_sha256": snapshot.index_sha256,
                    "snapshot_sha256": hashlib.sha256(encoded).hexdigest(), "snapshot_bytes": len(encoded),
                    "statuses": asdict(snapshot.statuses), "provenance": asdict(snapshot.provenance),
                    "source_bindings": {key: asdict(getattr(snapshot.records, key))
                                        for key in ("definition", "plan", "execution", "build_receipt", "execution_start")},
                    "native_records": [asdict(case) for case in snapshot.records.cases],
                    "targets": {"declarations": snapshot.evaluation.declaration_status,
                                "cases": [asdict(case) for case in snapshot.evaluation.cases],
                                "candidates": [asdict(candidate) for candidate in snapshot.evaluation.candidates]},
                    "comparison": {"status": snapshot.comparison.status,
                                   "fronts": [{"scope": asdict(section.scope), "status": section.status, "frontier": section.frontier}
                                              for section in snapshot.comparison.comparisons]},
                    "sensitivities": {"status": snapshot.sensitivity_status,
                                      "analyses": [asdict(analysis) for analysis in snapshot.sensitivities]},
                    "section_evidence_is_original_metric_objects": True})
print(json.dumps(results, sort_keys=True, ensure_ascii=True, allow_nan=False, indent=2))
raise SystemExit(0 if results and all(result["accepted"] for result in results) else 1)
