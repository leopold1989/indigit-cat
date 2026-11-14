# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
# Run via issue27_a5_diagnose.py with the repository's Python.
"""Build the archived probe and isolated diagnostic copies of the joint solver."""
from __future__ import annotations

import json
import shlex
import shutil
from pathlib import Path
from typing import TypedDict


class Compilation(TypedDict):
    command: str
    file: str
    output: str


def replace(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise RuntimeError(f"diagnostic source anchor changed: {old!r}")
    return source.replace(old, new)


def probe_source(archive: Path, work: Path) -> Path:
    source = (archive / "joint_probe.cpp").read_text()
    for fixture in archive.glob("*.inc"):
        shutil.copyfile(fixture, work / fixture.name)
    source = replace(source, "#include <iomanip>", "#include <iomanip>\n#include <cstdlib>")
    source = replace(source, '    config.stepS = sampleStep;', '''    if (schedule == "no-camber-cusp") {
        for (auto& wheel : config.mechanical.contact->wheels)
            w::bindCoefficient(*wheel, "PKY3", 0.);
    }
    config.stepS = sampleStep;''')
    source = replace(source, '    const p::PrototypeDynamics mechanical(config.mechanical);', '''    const bool fixed = schedule == "reference" || schedule == "fixed" || schedule == "fixed-offset";
    if (schedule == "tight" || fixed) {
        const double scale = fixed ? 64. : .01;
        for (auto* tolerance : {&solver.relativeTolerance, &solver.positionAbsoluteToleranceM,
                 &solver.angleAbsoluteToleranceRad, &solver.linearVelocityAbsoluteToleranceMps,
                 &solver.angularVelocityAbsoluteToleranceRadS, &solver.workAbsoluteToleranceJ})
            **tolerance *= scale;
        auto& j = config.jointSolver;
        for (double* tolerance : {&j.relativeTolerance, &j.socAbsoluteTolerance, &j.temperatureAbsoluteToleranceK,
                 &j.chargeAbsoluteToleranceC, &j.electricalWorkAbsoluteToleranceJ, &j.thermalWorkAbsoluteToleranceJ})
            *tolerance *= scale;
    }
    if (fixed) {
        const auto sub = std::stoul(std::getenv("A5_SUBDIVISIONS"));
        solver.initialInternalStepS = solver.maxInternalStepS = sampleStep / (sub * divisor);
        if (schedule == "reference")
            solver.maxTrials = 1024;
    }
    const p::PrototypeDynamics mechanical(config.mechanical);''')
    source = replace(source, '    contactSample(initialStage);', '''    contactSample(initialStage);
    std::cerr << "rf_prescribed_steer_rad=" << initialStage.inputs.steer[1].value
              << " rf_spin_angle_rad=" << initial->mechanical().y[11] << '\\n';''')
    source = replace(source, '        require(schedule == "a5", "unknown schedule");\n        sampleStep = .0078125;\n        publicIntervals = 12;',
                     '''        const bool halfGrid = schedule == "half-public";
        sampleStep = halfGrid ? .00390625 : .0078125;
        publicIntervals = halfGrid ? 24 : 12;''')
    path = work / "joint_probe.cpp"
    path.write_text(source)
    return path


def integrator_source(root: Path, work: Path) -> Path:
    source = (root / "src/prototype_joint_integrator.cpp").read_text()
    source = replace(source, "#include <cmath>", '''#include <cmath>
#include <cstdlib>
#include <iomanip>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <sstream>''')
    source = replace(source, "    unsigned acceptedInternal", '''    const char* mode = std::getenv("A5_MESH");
    const std::string_view mesh = mode ? mode : "";
    std::vector<double> joins;
    if (const char* value = std::getenv("A5_CAMBER_JOINS")) {
        std::istringstream input(value);
        for (double time; input >> time;)
            joins.push_back(time);
    }
    std::vector<std::pair<double, double>> replay;
    if (const char* dir = std::getenv("A5_REPLAY_DIR"); dir && *dir) {
        std::ifstream in(std::filesystem::path(dir) / std::to_string(*settings.resolutionDivisor));
        for (double time, step; in >> time >> step;)
            replay.emplace_back(time, step);
        if (replay.empty())
            throw std::runtime_error("missing replay grid");
    }
    unsigned acceptedInternal''')
    source = replace(source, "            const double boundary =", "            double boundary =")
    source = replace(source, "            h = std::min({h,", '''            for (double join : joins)
                if (join > state.mechanical.timeS)
                    boundary = std::min(boundary, join);
            if (!replay.empty()) {
                const auto it = std::upper_bound(replay.begin(), replay.end(), state.mechanical.timeS,
                    [](double time, const auto& entry) { return time < entry.first; });
                if (it == replay.end())
                    throw std::runtime_error("replay grid ends before target");
                const double end = std::min(boundary, it->first);
                const double current = state.mechanical.timeS;
                h = end == it->first && current + it->second == end ? it->second : end - current;
            } else if (mesh == "offset") {
                // Perturb the two halves of each fixed pair by ±1/8.
                const double base = *settings.initialInternalStepS;
                h = std::min(base * (acceptedInternal % 2 == 0 ? 1.125 : .875),
                             boundary - state.mechanical.timeS);
                if (h > *settings.safetyFactor * .2 / (*settings.resolutionDivisor * attempt.ratePerS))
                    throw std::runtime_error("offset mesh exceeds rate bound");
            } else
                h = std::min({h,''')
    source = replace(source, "            if (!(h > 0)", '''            if (mesh == "fixed" && h != std::min(*settings.maxInternalStepS, boundary - state.mechanical.timeS))
                throw std::runtime_error("fixed mesh clipped by the rate guard");
            if (!(h > 0)''')
    source = replace(source, "            if (h > rateUpper) {", '''            if (h > rateUpper) {
                if (!mesh.empty())
                    throw std::runtime_error("diagnostic fixed mesh exceeds stage rate bound");''')
    source = replace(source, "                    ys[j] += h * delta;", '''                    if (std::getenv("A5_WIDE_SUM")) {
                        long double wide = 0;
                        for (std::size_t k = 0; k < i; ++k)
                            wide += static_cast<long double>(a[i][k]) * (*stages)[k].rhs[j];
                        ys[j] = static_cast<double>(static_cast<long double>(y[j]) + h * wide);
                    } else
                        ys[j] += h * delta;''')
    source = replace(source, "                if (attempt.errorNorm > 1) {", '''                if (attempt.errorNorm > 1 && !mesh.empty())
                    throw std::runtime_error("diagnostic mesh exceeds its embedded error budget");
                if (attempt.errorNorm > 1) {''')
    source = replace(source, "                    state = std::move(candidate);", '''                    const auto& first = (*stages)[0].mechanical;
                    const auto& last = (*stages)[6].mechanical;
                    std::clog << std::setprecision(17) << "STEP," << *settings.resolutionDivisor
                              << ',' << attempt.startTimeS << ',' << attempt.timeS;
                    for (const auto* stage : {&first, &last}) {
                        for (const auto& wheel : stage->contact.wheels)
                            std::clog << ',' << wheel.gammaRad;
                        std::clog << ',' << stage->contact.wheels[1].kappa
                                  << ',' << stage->contact.wheels[1].alphaPublicRad
                                  << ',' << stage->inputs.steer[1].value
                                  << ',' << stage->rhs[19] << ',' << stage->rhs[25];
                    }
                    for (unsigned slot : {5u, 19u, 11u, 25u})
                        std::clog << ',' << candidate.mechanical.y[slot];
                    std::clog << '\\n';
                    state = std::move(candidate);''')
    source = replace(source, "                    h *= attempt.errorNorm", '''                    if (mesh == "fixed")
                        h = *settings.initialInternalStepS;
                    else
                        h *= attempt.errorNorm''')
    path = work / "prototype_joint_integrator.cpp"
    path.write_text(source)
    return path


def compile_commands(
    build: Path, link: str, work: Path, probe: Path, integrator: Path | None,
) -> list[list[str]]:
    entries: list[Compilation] = json.loads((build / "compile_commands.json").read_text())
    test, = (item for item in entries if Path(item["file"]).name == "prototype_session_tests.cpp")
    before, after = link.split(" -o vehicle_prototype_session_tests ")
    marker = test["output"]
    first = work / "joint_probe.o"
    commands = [compile_one(test, probe, first, Path(test["file"]).parent)]
    link_args = [str(first) if word == marker else word for word in shlex.split(before.removeprefix(": && "))]
    if integrator is not None:
        joint, = (item for item in entries if Path(item["file"]).name == integrator.name)
        joint_object = work / "diagnostic_integrator.o"
        commands.append(compile_one(joint, integrator, joint_object, Path(joint["file"]).parent))
        link_args.append(str(joint_object))
    inputs = shlex.split(after)
    commands.append([*link_args, "-o", str(work / "joint_probe"), *inputs[:inputs.index("&&")]])
    return commands


def compile_one(entry: Compilation, source: Path, output: Path, include: Path) -> list[str]:
    args = shlex.split(entry["command"])
    args[args.index("-o") + 1] = str(output)
    args[args.index("-c") + 1] = str(source)
    return [*args, "-I", str(include)]
