file(REMOVE_RECURSE "${WORK}")
file(MAKE_DIRECTORY "${WORK}")
set(config "${DATA}/prototype/ice-assumed.json")
set(csv "${WORK}/prototype.csv")
set(manifest "${csv}.manifest.json")
set(base --model prototype --prototype-config "${config}" --output "${csv}")

if(SELECTOR STREQUAL "ev_assumed")
    set(config "${DATA}/prototype/ev-assumed.json")
    set(base --model prototype --prototype-config "${config}" --output "${csv}")
endif()

function(check expected)
    execute_process(COMMAND "${CLI}" ${ARGN} RESULT_VARIABLE result OUTPUT_VARIABLE output ERROR_VARIABLE error)
    if(NOT "${result}" STREQUAL "${expected}")
        message(FATAL_ERROR "exit=${result}, expected=${expected}; args=${ARGN}\n${output}\n${error}")
    endif()
    set(output "${output}" PARENT_SCOPE)
    set(error "${error}" PARENT_SCOPE)
endfunction()

function(require_replay)
    check(0 --replay "${manifest}")
    if(NOT output MATCHES "max_normalized_difference=([0-9.eE+-]+)")
        message(FATAL_ERROR "replay difference missing: ${output}")
    endif()
    if(CMAKE_MATCH_1 GREATER 0.000001)
        message(FATAL_ERROR "replay difference ${CMAKE_MATCH_1} exceeds 1e-6")
    endif()
endfunction()

function(run_happy)
    check(0 ${base})
    if(NOT EXISTS "${csv}" OR NOT EXISTS "${manifest}")
        message(FATAL_ERROR "prototype run did not publish CSV and manifest")
    endif()
    file(READ "${manifest}" content)
    string(JSON schema GET "${content}" manifest_schema)
    if(NOT schema STREQUAL "prototype-run-1")
        message(FATAL_ERROR "unexpected prototype manifest schema: ${schema}")
    endif()
    string(JSON validation GET "${content}" scientific_validation)
    string(JSON acceptance GET "${content}" scientific_acceptance)
    if(NOT validation STREQUAL "unvalidated" OR NOT acceptance STREQUAL "EXCLUDED")
        message(FATAL_ERROR "prototype manifest must remain scientifically excluded")
    endif()
    require_replay()
endfunction()

function(assert_mode mode)
    set(script "${WORK}/assert_prototype_cli.py")
    file(WRITE "${script}" [=[import json
import sys
from pathlib import Path


def parse_snapshot(blob):
    schema = b"prototype-snapshot-2" if blob.startswith(b"prototype-snapshot-2") else b"prototype-snapshot-1"
    if not blob.startswith(schema):
        raise SystemExit("snapshot bytes do not start with a known prototype snapshot schema")
    index = len(schema)
    fields = {}
    while index < len(blob):
        colon = blob.index(b":", index)
        key_length = int(blob[index:colon])
        index = colon + 1
        key = blob[index : index + key_length].decode()
        index += key_length
        colon = blob.index(b":", index)
        value_length = int(blob[index:colon])
        index = colon + 1
        fields[key] = blob[index : index + value_length].decode()
        index += value_length
    return schema.decode(), fields


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def main():
    mode, csv_path, manifest_path = sys.argv[1:]
    manifest = json.loads(Path(manifest_path).read_text())
    require(manifest["manifest_schema"] == "prototype-run-1", "run schema changed")
    require(manifest["csv_schema"] == "prototype-session-journal-1", "journal schema changed")
    require(manifest["scientific_validation"] == "unvalidated", "validation flag changed")
    require(manifest["scientific_acceptance"] == "EXCLUDED", "acceptance flag changed")
    electrical = manifest["electrical_configuration_sha256"]
    thermal = manifest["thermal_configuration_sha256"]
    integrator = manifest["integrator"]
    lines = [line for line in Path(csv_path).read_text().splitlines() if line and not line.startswith("#")]
    header, *data = lines
    columns = header.split(",")
    require(
        columns
        == [
            "accepted_step",
            "time_s",
            "snapshot_sha256",
            "drive_work_j",
            "aero_work_j",
            "soc",
            "temperature_k",
            "state_hex",
        ],
        "journal columns changed",
    )
    rows = [dict(zip(columns, line.split(","))) for line in data]
    require(len(rows) >= 2, "journal has no accepted step")
    schema, fields = parse_snapshot(bytes.fromhex(rows[-1]["state_hex"]))
    soc = [row["soc"] for row in rows]
    temperature = [row["temperature_k"] for row in rows]
    reasons = [fields[key] for key in sorted(fields) if key.startswith("trace.") and key.endswith(".reason")]
    hex_digits = set("0123456789abcdef")
    if mode == "mechanical":
        require(integrator == "dormand-prince-54-full-guided-1", integrator)
        require(electrical == "" and thermal == "", "mechanical-only hashes must stay empty")
        require(schema == "prototype-snapshot-1", schema)
        require(all(value == "" for value in soc + temperature), "mechanical-only journal exposed SOC or temperature")
    elif mode == "electrical":
        require(integrator == "dormand-prince-54-prototype-joint-1", integrator)
        require(len(electrical) == 64 and set(electrical) <= hex_digits and thermal == "", electrical)
        require(schema == "prototype-snapshot-2", schema)
        require(all(value != "" for value in soc) and soc[0] != soc[-1], f"SOC did not change: {soc}")
        require(all(value == "" for value in temperature), "fixed-temperature run published a thermal state")
    elif mode == "thermal":
        require(integrator == "dormand-prince-54-prototype-joint-1", integrator)
        require(electrical == "" and len(thermal) == 64 and set(thermal) <= hex_digits, thermal)
        require(schema == "prototype-snapshot-2", schema)
        require(all(value == "" for value in soc), "thermal-only run published SOC")
        require(
            all(value != "" for value in temperature) and temperature[0] != temperature[-1],
            f"temperature did not change: {temperature}",
        )
    elif mode == "both":
        require(integrator == "dormand-prince-54-prototype-joint-1", integrator)
        require(len(electrical) == 64 and set(electrical) <= hex_digits, electrical)
        require(len(thermal) == 64 and set(thermal) <= hex_digits, thermal)
        require(schema == "prototype-snapshot-2", schema)
        require(soc[0] != soc[-1] and temperature[0] != temperature[-1], f"states {soc} {temperature}")
        require("0" in reasons and ("1" in reasons or "2" in reasons), f"trial reasons {reasons}")
    else:
        raise SystemExit(f"unknown mode {mode}")
    print(
        f"artifact-ok mode={mode} integrator={integrator} electrical={electrical} thermal={thermal} "
        f"soc={soc[0]}->{soc[-1]} temperature={temperature[0]}->{temperature[-1]} "
        f"accepted_trials={reasons.count('0')} rejected_trials={sum(reason != '0' for reason in reasons)}"
    )


if __name__ == "__main__":
    main()
]=])
    execute_process(COMMAND python3 "${script}" "${mode}" "${csv}" "${manifest}"
        RESULT_VARIABLE py_result
        OUTPUT_VARIABLE py_output
        ERROR_VARIABLE py_error)
    if(NOT py_result EQUAL 0)
        message(FATAL_ERROR "artifact assertion failed for ${mode}\n${py_output}\n${py_error}")
    endif()
    message(STATUS "${py_output}")
endfunction()

function(expect_reject label pattern)
    set(script "${WORK}/mutate_prototype_cli.py")
    file(WRITE "${script}" [=[import json
import sys
from pathlib import Path


def main():
    label, data, destination = sys.argv[1:]
    root = Path(data)
    base = json.loads((root / "mechanical-electrical.json").read_text())
    base["definitionPath"] = str(root / "definition-ev.json")
    if label == "missing_field":
        del base["battery"]["capacityC"]
    elif label == "wrong_type":
        base["battery"]["initial"]["soc"] = "half"
    elif label == "unknown_field":
        base["battery"]["notAField"] = 1
    elif label == "illegal_soc":
        base["battery"]["initial"]["soc"] = 1.2
    elif label == "illegal_temperature":
        base["batteryTemperatureK"] = 0
    elif label == "nonpositive_tolerance":
        base["jointSolver"]["relativeTolerance"] = 0
    elif label == "missing_dc_port":
        base = json.loads((root / "ev-assumed.json").read_text())
        electrical = json.loads((root / "mechanical-electrical.json").read_text())
        base["definitionPath"] = str(root / "definition-ev.json")
        base["battery"] = electrical["battery"]
        base["batteryTemperatureK"] = 300
        base["jointSolver"] = electrical["jointSolver"]
    else:
        raise SystemExit(f"unknown mutation {label}")
    Path(destination).write_text(json.dumps(base) + "\n")


if __name__ == "__main__":
    main()
]=])
    execute_process(COMMAND python3 "${script}" "${label}" "${DATA}/prototype" "${WORK}/${label}.json"
        RESULT_VARIABLE py_result
        ERROR_VARIABLE py_error)
    if(NOT py_result EQUAL 0)
        message(FATAL_ERROR "could not prepare ${label}\n${py_error}")
    endif()
    check(2 --model prototype --prototype-config "${WORK}/${label}.json" --output "${csv}")
    if(EXISTS "${csv}" OR EXISTS "${manifest}")
        message(FATAL_ERROR "${label} published artifacts")
    endif()
    if(NOT error MATCHES "${pattern}")
        message(FATAL_ERROR "${label} rejected for an unexpected reason: ${error}")
    endif()
endfunction()

if(SELECTOR STREQUAL "happy")
    run_happy()
elseif(SELECTOR STREQUAL "unknown_field")
    file(READ "${config}" content)
    string(JSON invalid SET "${content}" unknownField "1")
    set(bad "${WORK}/unknown-field.json")
    file(WRITE "${bad}" "${invalid}\n")
    check(2 --model prototype --prototype-config "${bad}" --output "${csv}")
    if(EXISTS "${csv}" OR EXISTS "${manifest}")
        message(FATAL_ERROR "unknown config field published artifacts")
    endif()
elseif(SELECTOR STREQUAL "existing_output")
    run_happy()
    file(SHA256 "${csv}" csv_before)
    file(SHA256 "${manifest}" manifest_before)
    check(3 ${base})
    file(SHA256 "${csv}" csv_after)
    file(SHA256 "${manifest}" manifest_after)
    if(NOT csv_before STREQUAL csv_after OR NOT manifest_before STREQUAL manifest_after)
        message(FATAL_ERROR "existing output bytes changed after rejected run")
    endif()
elseif(SELECTOR STREQUAL "old_manifest")
    run_happy()
    file(READ "${manifest}" content)
    string(JSON old SET "${content}" manifest_schema "\"prototype-session-manifest-1\"")
    set(old_manifest "${WORK}/old.manifest.json")
    file(WRITE "${old_manifest}" "${old}\n")
    check(3 --replay "${old_manifest}")
elseif(SELECTOR STREQUAL "guided_wheel_travel")
    set(display "${WORK}/wheel-display")
    set(view --model prototype --prototype-config "${config}" --prototype-wheel-travel-output "${display}")
    check(2 ${base} --prototype-wheel-travel-output "${display}")
    check(2 ${view} --prototype-wheel-travel-sample -1)
    check(2 ${view} --prototype-wheel-travel-sample 0junk)
    check(2 ${base} --prototype-wheel-travel-sample 0)
    if(EXISTS "${csv}" OR EXISTS "${display}")
        message(FATAL_ERROR "invalid display invocation published artifacts")
    endif()
    check(0 ${view} --prototype-wheel-travel-sample 0)
    file(READ "${display}/wheel-travel.json" display_json)
    string(JSON sample GET "${display_json}" accepted_step)
    string(JSON unit GET "${display_json}" obj_length_unit)
    if(NOT sample EQUAL 0 OR NOT unit STREQUAL "mm" OR NOT EXISTS "${display}/wheel-travel.obj")
        message(FATAL_ERROR "selected initial wheel display missing or wrong unit")
    endif()
    file(SHA256 "${display}/wheel-travel.obj" before)
    check(3 ${view})
    file(SHA256 "${display}/wheel-travel.obj" after)
    if(NOT before STREQUAL after OR EXISTS "${csv}")
        message(FATAL_ERROR "existing display changed or unexpected scientific CSV")
    endif()
elseif(SELECTOR STREQUAL "ev_assumed")
    run_happy()
elseif(SELECTOR STREQUAL "mechanical_only")
    run_happy()
    assert_mode(mechanical)
elseif(SELECTOR STREQUAL "mechanical_electrical")
    set(config "${DATA}/prototype/mechanical-electrical.json")
    set(base --model prototype --prototype-config "${config}" --output "${csv}")
    run_happy()
    assert_mode(electrical)
elseif(SELECTOR STREQUAL "mechanical_thermal")
    set(config "${DATA}/prototype/mechanical-thermal.json")
    set(base --model prototype --prototype-config "${config}" --output "${csv}")
    run_happy()
    assert_mode(thermal)
elseif(SELECTOR STREQUAL "mechanical_electrical_thermal")
    set(config "${DATA}/prototype/mechanical-electrical-thermal.json")
    set(base --model prototype --prototype-config "${config}" --output "${csv}")
    run_happy()
    assert_mode(both)
elseif(SELECTOR STREQUAL "joint_missing_field")
    expect_reject(missing_field "missing field: capacityC")
elseif(SELECTOR STREQUAL "joint_wrong_type")
    expect_reject(wrong_type "expected finite number")
elseif(SELECTOR STREQUAL "joint_unknown_field")
    expect_reject(unknown_field "unknown field: notAField")
elseif(SELECTOR STREQUAL "joint_illegal_soc")
    expect_reject(illegal_soc "illegal SOC")
elseif(SELECTOR STREQUAL "joint_illegal_temperature")
    expect_reject(illegal_temperature "illegal temperature")
elseif(SELECTOR STREQUAL "joint_nonpositive_tolerance")
    expect_reject(nonpositive_tolerance "must be finite and positive")
elseif(SELECTOR STREQUAL "joint_missing_dc_port")
    expect_reject(missing_dc_port "edu-dc-power")
else()
    message(FATAL_ERROR "unknown selector: ${SELECTOR}")
endif()
