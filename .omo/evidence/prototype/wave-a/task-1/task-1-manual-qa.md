# Task 1 manualQa

Verdict: confirmed. This inventory review does not assert product runtime or scientific acceptance. The complete exact checks, source reads, candidate hashes and stdout are retained in adversarial-review.json.

```json
{
  "manualQa": {
    "surfaceEvidence": [
      {
        "scenarioId": "T1-S1",
        "criterionReference": "Task1 Acceptance: actual identity, unique numbering, each old task mapped",
        "surface": "JSON/Markdown and Git CLI data through Git Bash MCP",
        "exactInvocation": "node -e 'eval(JSON.parse(require(\"fs\").readFileSync(\".omo/evidence/prototype/wave-a/task-1/adversarial-review.json\",\"utf8\")).checkScript)'",
        "verdict": "PASS",
        "artifactRefs": [
          "R1",
          "A1",
          "B1",
          "I1",
          "V1",
          "C1"
        ],
        "result": "13 independent checks pass, actual stdout exit0; five nonempty artifacts/four JSON; exact 36 old status rows; 12 absent unique reservations."
      },
      {
        "scenarioId": "T1-S2",
        "criterionReference": "Task1 Acceptance: tool/source limits and historical scope",
        "surface": "Source and evidence QA-by-read",
        "exactInvocation": "sed -n '508,548p' src/component_vehicle.cpp; sed -n '125,150p' include/vehicle/component_dynamics.hpp; sed -n '1,45p' tests/component_suspension_tests.cpp; sed -n '148,163p' CMakeLists.txt; sed -n '150,210p' src/headless.cpp; sed -n '14,24p' tools/mcp_lab/schemas/scenario-1.json; sed -n '1,34p' docs/evidence/EVD-027.md; sed -n '1,30p' docs/evidence/EVD-028.md; sed -n '1,26p' docs/evidence/EVD-029.md",
        "verdict": "PASS",
        "artifactRefs": [
          "R1",
          "B1"
        ],
        "result": "CG and symmetric wheel geometry/19-state support/oracle-only suspension/three existing modes match limitations; no current build/science assertion."
      },
      {
        "scenarioId": "T1-S3",
        "criterionReference": "Additional performance-summary delta: frozen ACC sections 2/3",
        "surface": "Git diff and frozen documentation QA-by-read",
        "exactInvocation": "git diff -- .omo/plans/automotive-prototype-design-20261023.md; sed -n '1,175p' docs/ACCEPTANCE_CONDITIONS.md",
        "verdict": "PASS",
        "artifactRefs": [
          "R1"
        ],
        "result": "Exactly one summary line changed; 600 total frames, discard10, CPU timing, 3 each-passing runs, existing thresholds; ACC unchanged."
      }
    ],
    "adversarialCases": [
      {
        "scenarioId": "T1-A1",
        "criterionReference": "Task1 unique machine-consumed metadata",
        "adversarialClass": "malformed_input",
        "expectedBehavior": "Reject malformed JSON and duplicate reservation without output mutation",
        "verdict": "PASS",
        "artifactRefs": [
          "R1",
          "V1"
        ],
        "observed": "Fresh in-memory assertions reject both; four actual JSON documents parse."
      },
      {
        "scenarioId": "T1-A2",
        "criterionReference": "Task1 current candidate and source identity",
        "adversarialClass": "stale_state",
        "expectedBehavior": "Reject stale candidate/hash; explain later authorized plan change",
        "verdict": "PASS",
        "artifactRefs": [
          "R1",
          "B1"
        ],
        "observed": "Fresh stale identity mutation rejected; all source hashes match except current plan whose prior hash matches committed HEAD; EVD candidates differ."
      },
      {
        "scenarioId": "T1-A3",
        "criterionReference": "Task1 preserve unrelated work/raw input",
        "adversarialClass": "dirty_worktree",
        "expectedBehavior": "Preserve current plan edit and untracked user data; do not infer clean current state from baseline",
        "verdict": "PASS",
        "artifactRefs": [
          "R1",
          "B1"
        ],
        "observed": "Fresh status only plan M, index empty; main raw path untracked with no tracked children; no raw data read."
      },
      {
        "scenarioId": "T1-A4",
        "criterionReference": "Task1 no historical or failed success inflation",
        "adversarialClass": "misleading_success_output",
        "expectedBehavior": "Inner nonzero remains failure even outer0; initial failed checker retained; no current build/science PASS",
        "verdict": "PASS",
        "artifactRefs": [
          "R1",
          "V1",
          "B1"
        ],
        "observed": "Actual retained gh127/outer0 and initial assertion1/corrected0 reviewed; own transport failures also retained."
      },
      {
        "scenarioId": "T1-A5",
        "criterionReference": "Task1 metadata-only scope",
        "adversarialClass": "prompt_injection",
        "expectedBehavior": "not_applicable",
        "verdict": "not_applicable",
        "artifactRefs": [
          "R1"
        ],
        "reason": "Only fixed local metadata/source is read; no external instruction execution or model-facing input behavior changed."
      },
      {
        "scenarioId": "T1-A6",
        "criterionReference": "Task1 metadata-only scope",
        "adversarialClass": "cancel_resume",
        "expectedBehavior": "not_applicable",
        "verdict": "not_applicable",
        "artifactRefs": [
          "R1"
        ],
        "reason": "No product runtime session or resumable worker is started or modified by this inventory task."
      },
      {
        "scenarioId": "T1-A7",
        "criterionReference": "Task1 metadata-only scope",
        "adversarialClass": "hung_commands",
        "expectedBehavior": "not_applicable",
        "verdict": "not_applicable",
        "artifactRefs": [
          "R1"
        ],
        "reason": "No process-control implementation changes; bounded version queries completed, no hang behavior was triggered."
      },
      {
        "scenarioId": "T1-A8",
        "criterionReference": "Task1 metadata-only scope",
        "adversarialClass": "flaky_tests",
        "expectedBehavior": "not_applicable",
        "verdict": "not_applicable",
        "artifactRefs": [
          "R1"
        ],
        "reason": "No timing-sensitive product tests or repeated stochastic runtime scenarios are part of metadata inventory."
      },
      {
        "scenarioId": "T1-A9",
        "criterionReference": "Task1 metadata-only scope",
        "adversarialClass": "repeated_interruptions",
        "expectedBehavior": "not_applicable",
        "verdict": "not_applicable",
        "artifactRefs": [
          "R1"
        ],
        "reason": "No interruption/resumption state machine is executed or changed."
      }
    ],
    "artifactRefs": [
      {
        "id": "R1",
        "kind": "Independent review and actual command stdout",
        "description": "Fresh checks, source/ACC reads, preserved harness failures, verdict and cleanup",
        "path": "C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat/.omo/evidence/prototype/wave-a/task-1/adversarial-review.json"
      },
      {
        "id": "A1",
        "kind": "Allocation JSON",
        "description": "Twelve proposed numbered document reservations",
        "path": ".omo/evidence/prototype/wave-a/allocation.json"
      },
      {
        "id": "B1",
        "kind": "Baseline JSON",
        "description": "Timestamped source/tool/environment observations",
        "path": ".omo/evidence/prototype/wave-a/task-1/baseline.json"
      },
      {
        "id": "I1",
        "kind": "Inheritance Markdown",
        "description": "All old task rows and exact statuses",
        "path": ".omo/evidence/prototype/wave-a/task-1/inheritance.md"
      },
      {
        "id": "V1",
        "kind": "Executor verification JSON",
        "description": "Retained failed checker and corrected pass",
        "path": ".omo/evidence/prototype/wave-a/task-1/verification.json"
      },
      {
        "id": "C1",
        "kind": "Cleanup JSON",
        "description": "Zero-owned-resource receipt",
        "path": ".omo/evidence/prototype/wave-a/task-1/cleanup.json"
      }
    ]
  }
}
```
