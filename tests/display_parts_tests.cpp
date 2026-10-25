#include "vehicle/display_parts.hpp"

#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <stdexcept>

namespace {
using vehicle::display::DisplayParts;
using vehicle::display::PartTransform;
using vehicle::display::PartVector;
int checks = 0;

void check(bool ok, const char* scenario) {
    ++checks;
    if (!ok)
        throw std::runtime_error(scenario);
}
void near(double actual, double expected, const char* scenario) {
    if (!std::isfinite(actual) || std::abs(actual - expected) >= 2e-12)
        std::cerr << std::setprecision(17) << scenario << ": actual=" << actual << " expected=" << expected << '\n';
    check(std::isfinite(actual) && std::abs(actual - expected) < 2e-12, scenario);
}
void near(PartVector actual, PartVector expected, const char* scenario) {
    for (int i = 0; i < 3; ++i)
        near(actual[i], expected[i], scenario);
}
DisplayParts independentParts() {
    DisplayParts parts;
    for (auto id : DisplayParts::canonicalIds)
        check(parts.configure(id, parts.part(id)->pivot, true), "declare actual test drawing boundary");
    return parts;
}
void advance(DisplayParts& parts, int count, double dt = .1) {
    for (int i = 0; i < count; ++i)
        check(parts.advance(dt), "valid display delta");
}
template <class Action>
void rejected(DisplayParts& parts, Action action) {
    const auto before = parts.entries();
    const auto selected = parts.selectedPart(), instance = parts.selectedInstance();
    const double progress = parts.explodeProgress(), time = parts.displayTimeS();
    const bool playing = parts.timelinePlaying();
    check(!action(), "invalid input returned success");
    check(!parts.diagnostic().empty(), "rejection has no diagnostic");
    check(parts.entries() == before && parts.selectedPart() == selected && parts.selectedInstance() == instance &&
              parts.explodeProgress() == progress && parts.displayTimeS() == time && parts.timelinePlaying() == playing,
          "rejected input changed display state");
}

void transforms() {
    // Hand-computed 90-degree rotations about a nonzero pivot with translation.
    const double halfPi = std::numbers::pi / 2;
    const PartVector pivot{2, -3, 4}, translation{.3, -.4, .5}, source{3, -1, 7};
    const std::array<PartVector, 3> expected = {{{3.3, -6.4, 6.5}, {5.3, -1.4, 3.5}, {.3, -2.4, 7.5}}};
    const std::array<PartVector, 3> normals = {{{1, -3, 2}, {3, 2, -1}, {-2, 1, 3}}};
    for (int axis = 0; axis < 3; ++axis) {
        const auto transform = PartTransform::make(pivot, translation, axis, halfPi);
        check(transform.has_value(), "valid nondefault transform");
        near(transform->point(source), expected[axis], "known quarter-turn point");
        near(transform->inversePoint(expected[axis]), source, "known inverse point");
        near(transform->normal({1, 2, 3}), normals[axis], "known normal ignores translation/pivot");
        near(transform->inverseNormal(normals[axis]), {1, 2, 3}, "inverse normal");
        near(transform->point(pivot), {2.3, -3.4, 4.5}, "pivot follows translation");
        const auto matrix = transform->matrix();
        PartVector viaMatrix{};
        for (int row = 0; row < 3; ++row) {
            viaMatrix[row] = matrix[12 + row];
            for (int column = 0; column < 3; ++column)
                viaMatrix[row] += matrix[4 * column + row] * source[column];
        }
        near(viaMatrix, expected[axis], "GL matrix agrees with independent point oracle");
        check(matrix[3] == 0 && matrix[7] == 0 && matrix[11] == 0 && matrix[15] == 1, "affine matrix bottom row");
    }
    const auto skew = PartTransform::make({-.7, 1.8, .23}, {-.4, .6, .2}, 1, .713);
    const PartVector point{4.1, -.93, 2.4};
    near(skew->inversePoint(skew->point(point)), point, "non-quarter-turn roundtrip");
    const auto a = skew->point({1, 2, 3}), b = skew->point({4, 6, 3});
    near(std::hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]), 5, "rigid transform preserves source distance");
    std::cout << "PASS known-point, matrix, normal, inverse and distance invariance\n";
}

void metadataAndVectors() {
    DisplayParts unavailable;
    check(unavailable.entries().size() == 12, "eight groups and four wheel instances");
    for (auto id : DisplayParts::canonicalIds) {
        check(unavailable.part(id) && !unavailable.part(id)->separable, "renderer capability not fabricated");
        check(!unavailable.transform(id), "unconfigured boundary has no independent transform");
    }
    check(unavailable.configure("cabin", {0, 0, 1.1}, true), "declare cabin drawing boundary");
    check(unavailable.configure("interior", {.1, .2, .9}, false, "cabin"), "truthful merged interior");
    check(unavailable.setProgress(.63), "merged progress");
    near(unavailable.transform("interior")->point({1, 2, 3}), unavailable.transform("cabin")->point({1, 2, 3}), "merged transform follows actual owner");
    rejected(unavailable, [&] { return unavailable.setVector("interior", {.2, .3, .4}); });
    rejected(unavailable, [&] { return unavailable.configure("cabin", {0, 0, 1}, false, "interior"); });
    rejected(unavailable, [&] { return unavailable.configure("cabin", {0, 0, 1}, false); });
    check(unavailable.select("interior") && unavailable.selectedPart() == "interior", "merged canonical selection remains addressable");

    auto parts = independentParts();
    for (std::size_t i = 0; i < 8; ++i)
        check(parts.entries()[i].id == DisplayParts::canonicalIds[i], "canonical schedule order");
    for (auto instance : DisplayParts::wheelIds) {
        const auto* p = parts.part("wheels", instance);
        check(p && p->id == instance && p->canonicalPart == "wheels" && p->instance == instance, "wheel identity");
        check((p->pivot[1] > 0) == (instance == "FL" || instance == "RL"), "left/right wheel pivot");
        check((p->offsetM[1] > 0) == (p->pivot[1] > 0), "wheels separate outwards");
    }
    check(parts.setVector("engine", {.3, -.4, .2}), "nondefault editable vector");
    const auto before = parts.part("engine")->offsetM;
    check(parts.beginVector("engine"), "begin vector edit");
    check(parts.setVector("engine", {-.6, .2, .4}), "edit vector");
    check(parts.beginVector("engine"), "repeated begin does not lose cancel checkpoint");
    check(parts.defaultVector("engine"), "default vector while editing");
    near(parts.part("engine")->offsetM, {0, 0, .70}, "documented default distinct from edit checkpoint");
    check(parts.cancelVector("engine"), "cancel restores original user vector");
    check(parts.part("engine")->offsetM == before, "cancel restored exact nondefault vector");
    rejected(parts, [&] { return parts.cancelVector("engine"); });
    check(parts.beginVector("wheels"), "group vector checkpoint");
    check(parts.setVector("wheels", {.2, .3, .4}), "group edit");
    check(parts.cancelVector("wheels"), "group cancel");
    near(parts.part("wheels", "FR")->offsetM, {0, -.42, 0}, "cancel preserves opposite wheel vectors");
    check(parts.setProgress(.7), "vector application progress");
    const auto* engine = parts.part("engine");
    PartVector applied = before;
    for (auto& x : applied)
        x *= engine->progress;
    near(engine->appliedOffsetM(), applied, "translation uses current editable vector times progress");
    near(parts.transform("engine")->point(engine->pivot), {engine->pivot[0] + applied[0], engine->pivot[1] + applied[1], engine->pivot[2] + applied[2]}, "model transform uses editable vector");
    std::cout << "PASS renderer boundaries, identities, vector edit/cancel/default and application\n";
}

void timeline() {
    auto parts = independentParts();
    parts.playExpand();
    advance(parts, 1);
    check(parts.part("body")->progress > 0 && parts.part("cabin")->progress == 0, "fixed 0.1-second stagger");
    // Independently evaluated high-precision reference at u=1/2.
    check(parts.setProgress(.4 / 1.5), "half-duration body progress");
    near(parts.part("body")->progress, .9111727853096281, "normalized critical damping reference");
    const auto manual = parts.entries();
    advance(parts, 8, .25);
    check(parts.entries() == manual && !parts.timelinePlaying(), "manual slider pauses and holds");
    parts.continuePlayback();
    advance(parts, 6, .25);
    for (const auto& p : parts.entries())
        check(p.progress == 1, "exact expansion endpoint");
    check(parts.explodeProgress() == 1 && !parts.timelinePlaying(), "global expansion complete");
    parts.playCollapse();
    advance(parts, 15);
    for (const auto& p : parts.entries())
        check(p.progress == 0, "exact collapsed endpoint");
    check(parts.explodeProgress() == 0 && !parts.timelinePlaying(), "global collapse complete");

    auto a = independentParts(), b = independentParts();
    a.playExpand();
    b.playExpand();
    check(a.setSpin("engine", true) && b.setSpin("engine", true), "spin clock sequence comparison");
    advance(a, 16, .0625);
    for (int i = 0; i < 4; ++i) {
        check(b.advance(.125) && b.advance(.0625) && b.advance(.0625), "alternative accepted dt partition");
    }
    for (std::size_t i = 0; i < a.entries().size(); ++i) {
        near(a.entries()[i].progress, b.entries()[i].progress, "same accumulated display time progress");
        near(a.entries()[i].spinAngleRad, b.entries()[i].spinAngleRad, "same accumulated display time angle");
    }
    near(a.displayTimeS(), b.displayTimeS(), "same accumulated display clock");
    auto clamped = independentParts(), quarter = independentParts();
    clamped.playExpand();
    quarter.playExpand();
    check(clamped.advance(10000) && quarter.advance(.25), "long display delta accepted with cap");
    check(clamped.entries() == quarter.entries() && clamped.displayTimeS() == .25, "drop-frame delta capped at .25 seconds");

    auto clock = independentParts();
    clock.playExpand();
    check(clock.advanceTo(123) && clock.displayTimeS() == 0, "absolute clock anchors without catchup");
    check(clock.advanceTo(123.125), "absolute clock tick");
    clock.pause();
    const auto paused = clock.entries();
    check(clock.advanceTo(300), "paused absolute clock consumes long gap");
    check(clock.entries() == paused, "pause holds progress across clock gap");
    clock.continuePlayback();
    check(clock.advanceTo(300.125), "explicit clock continue");
    check(clock.part("body")->progress > paused[0].progress, "continue resumes from paused elapsed time");
    rejected(clock, [&] { return clock.advanceTo(299); });
    check(clock.advanceTo(300.25), "rejected stale clock did not move anchor");
    std::cout << "PASS schedule oracle, endpoints, manual hold/continue, dt partitions and absolute clock\n";
}

void interruptionsAndSpin() {
    auto parts = independentParts();
    parts.playExpand();
    advance(parts, 3, .125);
    for (int repeat = 0; repeat < 32; ++repeat) {
        const auto before = parts.entries();
        parts.pause();
        advance(parts, 2);
        check(parts.entries() == before, "repeated pause holds state");
        parts.continuePlayback();
        check(parts.entries() == before, "continue has no immediate jump");
        if (repeat % 2 == 0)
            parts.playCollapse();
        else
            parts.playExpand();
        check(parts.entries() == before, "reversal starts continuously at current state");
        advance(parts, 1, .125);
        for (std::size_t i = 0; i < parts.entries().size(); ++i)
            check(repeat % 2 == 0 ? parts.entries()[i].progress <= before[i].progress : parts.entries()[i].progress >= before[i].progress,
                  "reversal moves only toward requested endpoint");
        check(parts.beginVector("cabin") && parts.setVector("cabin", {.2, .4, .8}) && parts.cancelVector("cabin"), "interrupted vector edit cancels");
    }
    parts.playCollapse();
    advance(parts, 6, .25);
    check(parts.select("engine"), "single-part select");
    advance(parts, 4, .2);
    for (const auto& p : parts.entries())
        check(p.progress == (p.id == "engine" ? 1 : 0), "select expands one part and holds all others");
    parts.clear();
    check(parts.selectedPart().empty() && parts.part("engine")->progress == 1, "clear retains disassembly");
    check(parts.setProgress(.48), "selection from nondefault global state");
    const auto beforeSelection = parts.entries();
    check(parts.select("wheels", "RR") && parts.selectedPart() == "wheels" && parts.selectedInstance() == "RR", "select wheel instance");
    advance(parts, 4, .2);
    for (std::size_t i = 0; i < parts.entries().size(); ++i)
        check(parts.entries()[i].progress == (parts.entries()[i].id == "RR" ? 1 : beforeSelection[i].progress), "wheel instance select holds other nondefault states");

    parts.reset();
    check(parts.setSpinRate("engine", 180) && parts.setSpin("engine", true), "engine analysis spin");
    check(parts.setAxis("body", 2) && parts.setSpinRate("body", 90) && parts.setSpin("body", true), "independent body spin");
    advance(parts, 2, .25);
    near(parts.part("engine")->spinAngleRad, std::numbers::pi / 2, "engine spins 90 degrees about X");
    near(parts.part("body")->spinAngleRad, std::numbers::pi / 4, "body independently spins 45 degrees about Z");
    near(parts.transform("engine")->normal({0, 1, 0}), {0, 0, 1}, "engine default X axis");
    check(parts.setSpin("engine", false), "stop engine spin");
    advance(parts, 2, .25);
    near(parts.part("engine")->spinAngleRad, std::numbers::pi / 2, "stopped engine holds angle");
    near(parts.part("body")->spinAngleRad, std::numbers::pi / 2, "body continues independently");
    check(parts.setSpinRate("body", 180), "change spin rate continuously");
    near(parts.part("body")->spinAngleRad, std::numbers::pi / 2, "rate change does not jump angle");
    advance(parts, 2, .25);
    near(parts.part("body")->spinAngleRad, std::numbers::pi, "new rate starts at preserved angle");
    advance(parts, 4, .25);
    near(parts.part("body")->spinAngleRad, 0, "spin wraps at a full turn");
    check(parts.setSpinRate("wheels", 180) && parts.setSpin("wheels", true), "wheel analysis spin");
    advance(parts, 2, .25);
    near(parts.transform("wheels", "FL", 1.234)->normal({1, 0, 0}), {0, 0, -1}, "analysis excludes accepted wheel roll");
    check(parts.setAxis("wheels", 0) && parts.setSpin("wheels", false), "switch wheels back to accepted roll");
    near(parts.transform("wheels", "FL", std::numbers::pi / 2)->normal({1, 0, 0}), {0, 0, -1}, "accepted wheel roll uses Y and excludes analysis angle");
    check(parts.setVector("body", {.5, .2, .1}) && parts.beginVector("body"), "reset with pending edit");
    const double clockBeforeReset = parts.displayTimeS();
    parts.reset();
    check(parts.selectedPart().empty() && !parts.timelinePlaying() && parts.explodeProgress() == 0, "display reset stops selection/timeline");
    for (const auto& p : parts.entries())
        check(p.progress == 0 && !p.spinEnabled && p.spinAngleRad == 0 && p.offsetM == p.defaultOffsetM && p.separable, "reset restores display while retaining renderer boundaries");
    check(parts.displayTimeS() == clockBeforeReset, "reset retains caller clock identity");
    rejected(parts, [&] { return parts.cancelVector("body"); });
    advance(parts, 4, .25);
    for (const auto& p : parts.entries())
        check(p.progress == 0 && p.spinAngleRad == 0, "reset leaves no stale animation");
    std::cout << "PASS repeated interruptions, selection, independent spin, roll exclusion and reset\n";
}

void invalidInputs() {
    auto parts = independentParts();
    check(parts.select("engine") && parts.beginVector("engine"), "nontrivial rejection starting state");
    advance(parts, 1, .125);
    for (auto id : {"", "Engine", "front-axle", "FL", "missing"}) {
        rejected(parts, [&] { return parts.select(id); });
        rejected(parts, [&] { return parts.setVector(id, {.2, .3, .4}); });
        rejected(parts, [&] { return parts.beginVector(id); });
        rejected(parts, [&] { return parts.cancelVector(id); });
        rejected(parts, [&] { return parts.defaultVector(id); });
        rejected(parts, [&] { return parts.setSpin(id, true); });
        rejected(parts, [&] { return parts.setSpinRate(id, 12); });
        rejected(parts, [&] { return parts.setAxis(id, 1); });
        check(!parts.transform(id), "invalid transform ID");
    }
    rejected(parts, [&] { return parts.select("engine", "FL"); });
    rejected(parts, [&] { return parts.select("wheels", "RF"); });
    for (double bad : {std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity(), -std::numeric_limits<double>::infinity()}) {
        rejected(parts, [&] { return parts.setProgress(bad); });
        rejected(parts, [&] { return parts.setSpinRate("engine", bad); });
        rejected(parts, [&] { return parts.advance(bad); });
        rejected(parts, [&] { return parts.advanceTo(bad); });
        check(!parts.transform("engine", {}, bad), "reject nonfinite accepted roll");
        check(!PartTransform::make({0, 0, 0}, {0, 0, 0}, 1, bad), "reject nonfinite transform angle");
        for (int component = 0; component < 3; ++component) {
            PartVector vector{.2, .3, .4};
            vector[component] = bad;
            rejected(parts, [&] { return parts.setVector("engine", vector); });
            rejected(parts, [&] { return parts.configure("engine", vector, true); });
            check(!PartTransform::make(vector, {0, 0, 0}, 1, 0) && !PartTransform::make({0, 0, 0}, vector, 1, 0), "reject nonfinite transform vectors");
        }
    }
    for (auto bad : {PartVector{0, 0, 0}, PartVector{.049, 0, 0}, PartVector{1.501, 0, 0}, PartVector{1, 1, 1}, PartVector{std::numeric_limits<double>::max(), 0, 0}})
        rejected(parts, [&] { return parts.setVector("engine", bad); });
    for (double bad : {-1., 1.001})
        rejected(parts, [&] { return parts.setProgress(bad); });
    for (double bad : {-1., 180.001})
        rejected(parts, [&] { return parts.setSpinRate("engine", bad); });
    for (int bad : {-1, 3, 100}) {
        rejected(parts, [&] { return parts.setAxis("engine", bad); });
        check(!PartTransform::make({0, 0, 0}, {0, 0, 0}, bad, 0), "invalid/zero axis representation rejected");
    }
    rejected(parts, [&] { return parts.advance(-.1); });
    rejected(parts, [&] { return parts.configure("engine", {0, 0, 0}, true, "body"); });
    rejected(parts, [&] { return parts.configure("engine", {0, 0, 0}, false, "engine"); });
    rejected(parts, [&] { return parts.configure("engine", {0, 0, 0}, false, "missing"); });
    check(parts.setVector("engine", {.05, 0, 0}) && parts.setVector("engine", {0, -1.5, 0}), "inclusive vector norm bounds");
    check(parts.cancelVector("engine"), "invalid input never damaged edit checkpoint");
    near(parts.part("engine")->offsetM, {0, 0, .70}, "checkpoint survives all rejected commands");
    check(parts.setSpinRate("engine", 0) && parts.setSpinRate("engine", 180), "inclusive spin rate bounds");
    check(parts.setProgress(1), "exact manual endpoint");
    for (const auto& p : parts.entries())
        check(p.progress == 1, "manual upper endpoint exact for every part");
    std::cout << "PASS malformed inputs reject atomically, retain checkpoints and diagnose\n";
}

void writeState(std::ostream& output) {
    auto parts = independentParts();
    check(parts.setProgress(.57) && parts.select("engine"), "surface scenario selection");
    check(parts.setVector("engine", {.3, -.4, .2}) && parts.setSpinRate("engine", 120) && parts.setSpin("engine", true), "surface scenario custom vector and spin");
    advance(parts, 2, .25);
    output << std::setprecision(17) << "{\"scenario\":\"manual-then-engine-select-spin\",\"selectedPart\":\"" << parts.selectedPart()
           << "\",\"timelinePlaying\":" << (parts.timelinePlaying() ? "true" : "false") << ",\"explodeProgress\":" << parts.explodeProgress() << ",\"parts\":[";
    const auto vector = [&](PartVector v) { output << '[' << v[0] << ',' << v[1] << ',' << v[2] << ']'; };
    bool first = true;
    for (const auto& p : parts.entries()) {
        if (!first)
            output << ',';
        first = false;
        output << "{\"id\":\"" << p.id << "\",\"canonicalPart\":\"" << p.canonicalPart << "\",\"instance\":\"" << p.instance << "\",\"separable\":" << (p.separable ? "true" : "false")
               << ",\"mergedInto\":\"" << p.mergedInto << "\",\"progress\":" << p.progress << ",\"pivot\":";
        vector(p.pivot);
        output << ",\"defaultOffsetM\":";
        vector(p.defaultOffsetM);
        output << ",\"offsetM\":";
        vector(p.offsetM);
        output << ",\"appliedOffsetM\":";
        vector(p.appliedOffsetM());
        output << ",\"spinAxis\":" << p.spinAxis << ",\"spinAngleRad\":" << p.spinAngleRad << ",\"spinEnabled\":" << (p.spinEnabled ? "true" : "false") << '}';
    }
    output << "]}\n";
    check(output.good(), "state artifact write succeeded");
}
} // namespace

int main(int argc, char** argv) {
    try {
        if (argc > 2)
            throw std::runtime_error("usage: display-parts-tests [state.json]");
        transforms();
        metadataAndVectors();
        timeline();
        interruptionsAndSpin();
        invalidInputs();
        if (argc == 2) {
            std::ofstream output(argv[1]);
            check(output.is_open(), "state artifact open failed");
            writeState(output);
            output.close();
            check(!output.fail(), "state artifact close failed");
        } else {
            writeState(std::cout);
        }
        std::cout << "PASS display-parts checks=" << checks << '\n';
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "FAIL display-parts: " << error.what() << '\n';
        return 1;
    }
}
