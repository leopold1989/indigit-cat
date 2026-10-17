#include "vehicle/paired_experiment.hpp"
#include "vehicle/experiment_report.hpp"
#include <cmath>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <locale>
#include <stdexcept>

// REQ-023 / DES-014. Source regressions; NOT-RUN under the no-build instruction.
namespace {
using namespace vehicle;
using namespace vehicle::app;
void check(bool value, const char* message) {
    if (!value)
        throw std::runtime_error(message);
}
template <class F>
void rejects(F action) {
    bool failed = false;
    try {
        action();
    } catch (const std::exception&) {
        failed = true;
    }
    check(failed, "expected explicit rejection");
}
PairRequest request(bool extended = false, Powertrain power = Powertrain::Electric) {
    PairRequest r;
    r.common.extendedModel = extended;
    r.common.extended = assumedExtendedDemo(power);
    r.common.config.powertrain = power;
    r.common.config.durationS = .0135;
    r.common.extended.base = r.common.config;
    r.dragAreaAM2 = r.dragAreaBM2 = .65;
    return r;
}
void finish(PairedExperiment& p) {
    p.start();
    while (p.frame().status == RunStatus::Running)
        p.advance();
    check(p.frame().status == RunStatus::Completed, "completed paired integration");
}
void equality() {
    for (bool extended : {false, true})
        for (auto power : {Powertrain::Electric, Powertrain::Combustion}) {
            auto r = request(extended, power);
            PairedExperiment p(r);
            finish(p);
            check(p.journal().size() == 15, "short terminal step counted exactly");
            for (const auto& sample : p.journal()) {
                check(sample->a.timeS == sample->b.timeS && sample->a.speedMps == sample->b.speedMps &&
                          sample->a.positionM == sample->b.positionM,
                      "equal configurations give equal paired motion");
                check(sample->deltaSpeedMps == 0 && sample->deltaDistanceM == 0, "zero deltas are real values");
            }
            auto previous = p.journal().back();
            p.reset();
            finish(p);
            check(p.frame().generation == 1 && previous->a.speedMps == p.frame().a.speedMps, "reset reproduces frozen identity");
            if (extended) {
                ExtendedExperiment single(p.requestA().extended);
                for (std::size_t k = 1; k < p.journal().size(); ++k)
                    single.step();
                check(single.snapshot().motion.speedMps == p.frame().a.speedMps &&
                          single.snapshot().axles[0].wheelSpeedRadS == p.frame().extendedA->axles[0].wheelSpeedRadS,
                      "independent extended backend equals actual side A");
            }
        }
}
void swap() {
    auto r = request();
    r.common.config.initialSpeedMps = 20;
    r.common.config.rollingCoefficient = 0;
    r.common.config.throttle = .4;
    r.common.config.durationS = 2;
    r.dragAreaAM2 = .4;
    r.dragAreaBM2 = .9;
    PairedExperiment a(r);
    finish(a);
    std::swap(r.dragAreaAM2, r.dragAreaBM2);
    PairedExperiment b(r);
    finish(b);
    check(a.frame().deltaSpeedMps > 0 && a.frame().deltaDistanceM > 0, "controlled CdA effect comes from real solving");
    for (std::size_t k = 0; k < a.journal().size(); ++k) {
        check(a.journal()[k]->a.speedMps == b.journal()[k]->b.speedMps &&
                  a.journal()[k]->b.positionM == b.journal()[k]->a.positionM &&
                  a.journal()[k]->deltaSpeedMps == -b.journal()[k]->deltaSpeedMps,
              "swap exchanges genuine trajectories");
    }
}
void invalid() {
    // REQ-025: retain each backend's domain, independently on either side.
    // A shared CdA <= 20 restriction would wrongly reject valid legacy inputs.
    for (bool extended : {false, true})
        for (bool sideA : {true, false}) {
            for (double bad : {-1., std::nextafter(0., -1.),
                               -std::numeric_limits<double>::infinity(),
                               std::numeric_limits<double>::infinity(),
                               std::numeric_limits<double>::quiet_NaN()}) {
                auto r = request(extended);
                (sideA ? r.dragAreaAM2 : r.dragAreaBM2) = bad;
                rejects([&] { PairedExperiment p(r); });
            }
            for (double boundary : {0., std::numeric_limits<double>::min(), 20.}) {
                auto r = request(extended);
                (sideA ? r.dragAreaAM2 : r.dragAreaBM2) = boundary;
                PairedExperiment p(r);
                check(p.requestA().config.dragAreaM2 == r.dragAreaAM2 &&
                          p.requestB().config.dragAreaM2 == r.dragAreaBM2 &&
                          p.frame().status == RunStatus::Ready && p.journal().size() == 1,
                      "legal CdA boundaries preserve both frozen inputs and the initial record");
            }
            for (double aboveExtended : {std::nextafter(20., 21.), 21.}) {
                auto r = request(extended);
                (sideA ? r.dragAreaAM2 : r.dragAreaBM2) = aboveExtended;
                if (extended)
                    rejects([&] { PairedExperiment p(r); });
                else {
                    PairedExperiment p(r);
                    check(p.requestA().config.dragAreaM2 == r.dragAreaAM2 &&
                              p.requestB().config.dragAreaM2 == r.dragAreaBM2,
                          "legacy accepts finite CdA above the extended-only upper bound");
                }
            }
        }
    auto r = request(true);
    r.common.extended.crossWindMps = 1;
    rejects([&] { PairedExperiment p(r); });
    r = request(true);
    r.common.extended.steerAngleRad = .01;
    rejects([&] { PairedExperiment p(r); });
    r = request();
    r.common.stopAfterSteps = 0;
    rejects([&] { PairedExperiment p(r); });
    auto a = request(true).common, b = a;
    b.extended.gearRatios[7] += .01;
    rejects([&] { validatePairRequests(a, b); });
    b = a;
    b.extended.base.initialSpeedMps = 1;
    rejects([&] { validatePairRequests(a, b); });
    b = a;
    b.extended.initialTireTemperatureK += 1;
    rejects([&] { validatePairRequests(a, b); });
    b = a;
    b.extended.base.massKg += 1;
    rejects([&] { validatePairRequests(a, b); });
    b = a;
    b.extended.base.powertrain = Powertrain::Combustion;
    rejects([&] { validatePairRequests(a, b); });
    b = a;
    b.extended.base.stepS = .002;
    rejects([&] { validatePairRequests(a, b); });
    b = a;
    b.extended.lateralAssumed.yawInertiaKgM2 += 1;
    rejects([&] { validatePairRequests(a, b); });
}
void atomicity() {
    for (bool failB : {true, false}) {
        testing::PairHooks hooks;
        hooks.beforeSideStep = [failB](char side, std::uint64_t step) {if(failB && side=='B' && step==2)throw std::runtime_error("B solver fault"); };
        hooks.beforeRecord = [failB](std::uint64_t step) {if(!failB && step==2)throw std::bad_alloc(); };
        PairedExperiment p(request(), {}, hooks);
        p.step();
        const auto previous = p.journal().back();
        p.step();
        check(p.frame().status == RunStatus::Failed && p.frame().acceptedStep == 1 && p.journal().size() == 2,
              "failed candidate never commits a half pair");
        check(p.journal().back() == previous && p.frame().a.timeS == previous->a.timeS &&
                  p.frame().b.positionM == previous->b.positionM && !p.frame().diagnostic.empty(),
              "immutable complete prefix survives");
        rejects([&] { p.start(); });
        p.reset();
        check(p.frame().status == RunStatus::Ready, "failed worker can reset");
    }
}
void lifecycle() {
    PairedExperiment p(request());
    p.pause();
    p.step();
    check(p.frame().acceptedStep == 1, "single paired step");
    p.start();
    p.start();
    rejects([&] { p.step(); });
    rejects([&] { p.reset(); });
    p.advance();
    p.pause();
    p.pause();
    auto k = p.frame().acceptedStep;
    p.step();
    check(p.frame().acceptedStep == k + 1 && p.frame().status == RunStatus::Paused, "pause then step");
    finish(p);
    k = p.frame().acceptedStep;
    p.step();
    p.start();
    check(p.frame().acceptedStep == k, "completed no extra sample");
    p.reset();
    check(p.journal().size() == 1 && p.events().size() == 1 && p.frame().generation == 1, "reset both journals and audit generation");
}
void limits() {
    auto r = request();
    PairLimits limits;
    limits.records = 15;
    PairedExperiment exact(r, limits);
    finish(exact);
    exact.advance();
    exact.step();
    check(exact.journal().size() == 15, "full exact-capacity completion adds no record");
    limits.records = 14;
    rejects([&] { PairedExperiment p(r, limits); });
    r = request(true);
    r.common.extended.base.durationS = 30;
    rejects([&] { PairedExperiment p(r); });
    limits = {};
    limits.events = 2;
    PairedExperiment p(request(), limits);
    p.pause();
    p.pause();
    check(p.frame().status == RunStatus::Failed && p.journal().size() == 1, "audit bound explicitly fails without recording loss");
}
struct Comma : std::numpunct<char> {
    char do_decimal_point() const override { return ','; }
    char do_thousands_sep() const override { return '.'; }
    std::string do_grouping() const override { return "\3"; }
};
void bundle() {
    const auto parent = std::filesystem::temp_directory_path() / std::filesystem::path("vehicle-pair-" + std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    std::filesystem::create_directory(parent);
    try {
        auto r = request();
        r.common.config.windMps = -2;
        r.dragAreaAM2 = 1e-300;
        r.dragAreaBM2 = 20;
        PairedExperiment p(r);
        p.step();
        const auto old = std::locale();
        std::locale::global(std::locale(old, new Comma));
        try {
            exportPairBundle(p, parent / "new", "cli");
        } catch (...) {
            std::locale::global(old);
            throw;
        }
        std::locale::global(old);
        check(std::filesystem::exists(parent / "new" / "comparison.json") && std::filesystem::exists(parent / "new" / "comparison.html"), "complete package includes real report and final marker");
        for (const auto side : {"A", "B"}) {
            auto m = parent / "new" / (std::string(side) + ".csv.manifest.json");
            check(readManifest(m).executionStatus == "partial (accepted-step boundary)", "prefix never claims completed");
            check(replay(m).passed, "actual journal is accepted by old replay");
        }
        rejects([&] { exportPairBundle(p, parent / "new", "cli"); });
        std::filesystem::create_directory(parent / "empty");
        rejects([&] { exportPairBundle(p, parent / "empty", "cli"); });
        rejects([&] { exportPairBundle(p, parent / "missing" / "new", "cli"); });
        for (const auto stage : {"A.csv", "A.csv.manifest.json", "B.csv", "B.csv.manifest.json", "comparison.html", "comparison.json"}) {
            const auto path = parent / (std::string("fail-") + stage);
            testing::PairExportHook hook = [stage](std::string_view file) {if(file==stage)throw std::runtime_error("injected disk failure"); };
            rejects([&] { exportPairBundle(p, path, "cli", hook); });
            check(!std::filesystem::exists(path), "failed export cleans only its own new directory");
        }
        PairedExperiment ready(request());
        exportPairBundle(ready, parent / "ready", "desktop");
        check(replay(parent / "ready" / "A.csv.manifest.json").passed, "initial single point prefix replays");
        auto er = request(true);
        PairedExperiment extended(er);
        finish(extended);
        exportPairBundle(extended, parent / "extended", "cli");
        check(replay(parent / "extended" / "B.csv.manifest.json").passed, "completed extended package replays");
        check(sha256File(parent / "extended" / "A.csv") == sha256File(parent / "extended" / "B.csv"), "equal extended configuration compares every serialized full snapshot field");
        for (bool isExtended : {false, true}) {
            auto gr = request(isExtended);
            gr.common.config.roadGrade = .1;
            gr.common.extended.base.roadGrade = .1;
            PairedExperiment grade(gr);
            finish(grade);
            const auto path = parent / (isExtended ? "grade-extended" : "grade-legacy");
            exportPairBundle(grade, path, "cli");
            check(replay(path / "A.csv.manifest.json").passed && replay(path / "B.csv.manifest.json").passed, "nonzero-grade real paired journals replay");
        }
        for (bool throwsAfterCreate : {false, true}) {
            const auto collision = parent / (throwsAfterCreate ? "sentinel-throw" : "sentinel-return");
            testing::PairExportHook hook = [&](std::string_view file) {if(file=="A.csv"){std::ofstream(collision/"A.csv")<<"user sentinel";if(throwsAfterCreate)throw std::runtime_error("hook failure after foreign file creation");} };
            rejects([&] { exportPairBundle(p, collision, "cli", hook); });
            std::ifstream in(collision / "A.csv");
            std::string text;
            std::getline(in, text);
            check(text == "user sentinel" && !std::filesystem::exists(collision / "comparison.json"), "concurrent foreign fixed-name file is never overwritten or cleaned");
        }
    } catch (...) {
        std::filesystem::remove_all(parent);
        throw;
    }
    std::filesystem::remove_all(parent);
}
} // namespace
int main(int argc, char** argv) {
    try {
        const std::string name = argc > 1 ? argv[1] : "";
        if (name == "equality")
            equality();
        else if (name == "swap")
            swap();
        else if (name == "invalid")
            invalid();
        else if (name == "atomicity")
            atomicity();
        else if (name == "lifecycle")
            lifecycle();
        else if (name == "limits")
            limits();
        else if (name == "bundle")
            bundle();
        else
            throw std::runtime_error("unknown paired test");
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
