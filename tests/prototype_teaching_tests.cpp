#include "vehicle/prototype_teaching.hpp"

#include "strict_json.hpp"
#include "vehicle/common/io.hpp"
#include "vehicle/common/sha256.hpp"

#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace {
namespace fs = std::filesystem;
namespace p = vehicle::prototype;
using J = vehicle::dynamic_io::Json;

void require(bool condition, const std::string& message) {
    if (!condition)
        throw std::runtime_error(message);
}

fs::path lessonPath(const std::string& name) {
    return fs::path(VEHICLE_PROTOTYPE_DATA) / ("teaching-" + name + ".json");
}

fs::path newDirectory(const fs::path& root, const std::string& name) {
    const auto path = root / name;
    std::error_code ignored;
    fs::remove_all(path, ignored);
    return path;
}

const J& nested(const J& value, std::initializer_list<std::string_view> path) {
    const J* current = &value;
    for (const auto name : path) {
        require(current->kind == J::Kind::Object, "teaching config object expected");
        const auto found = current->object.find(std::string(name));
        require(found != current->object.end(),
                "teaching config field missing: " + std::string(name));
        current = &found->second;
    }
    return *current;
}

void requireLocked(const p::TeachingLesson& lesson, std::string_view field) {
    try {
        p::rejectDerivedTeachingEdit(lesson, field);
    } catch (const p::TeachingError& error) {
        require(error.code() == p::TeachingErrorCode::LockedDerivedMass,
                "locked derived mass returned the wrong error");
        return;
    }
    throw std::runtime_error("derived mass edit was accepted");
}

void massPosition(const fs::path& root) {
    auto lesson = p::readTeachingLesson(lessonPath("mass-position"));
    const auto centered =
        p::prepareTeachingVariant(lesson, "centered", newDirectory(root, "centered"));
    const auto shifted =
        p::prepareTeachingVariant(lesson, "shifted-left", newDirectory(root, "shifted-left"));
    require(std::abs(centered.totalMassKg - shifted.totalMassKg) < 1e-12,
            "moving a component changed its owned mass");
    require(shifted.cgM[1] > centered.cgM[1],
            "left component movement did not move aggregate CG in +Y");
    require(centered.definitionSha256 != shifted.definitionSha256,
            "component edit did not create a new definition identity");
    require(centered.scientificAcceptance == "EXCLUDED" &&
                shifted.scientificAcceptance == "EXCLUDED",
            "teaching result claimed scientific acceptance");
    requireLocked(lesson, "totalMassKg");
    requireLocked(lesson, "cgM");

    p::TeachingExperiment experiment(lesson);
    experiment.recordPrediction("wrong prediction retained for discussion");
    const auto prepared =
        experiment.prepare("shifted-left", newDirectory(root, "prediction-run"));
    const auto explanation = experiment.explain(prepared);
    require(explanation.find("prediction=wrong prediction retained") !=
                    std::string::npos &&
                explanation.find("scientific_acceptance=EXCLUDED") !=
                    std::string::npos,
            "wrong prediction or scientific boundary was discarded");
    std::cout << "mass_unchanged=true cg_shift_m="
              << shifted.cgM[1] - centered.cgM[1]
              << " definition_identity_changed=true locked_mass=rejected "
                 "prediction_retained=true scientific_acceptance=EXCLUDED\n";
}

void invalidTeachingInputs(p::TeachingLesson lesson) {
    const auto reject = [](auto read, std::string_view detail) {
        try {
            read();
        } catch (const p::TeachingError& error) {
            require(error.code() == p::TeachingErrorCode::InvalidLesson &&
                        error.detail() == detail && std::string_view(error.what()) == detail,
                    "unexpected teaching diagnostic: " + error.detail());
            return;
        }
        throw std::runtime_error("malformed teaching input accepted");
    };
    struct Case {
        std::string_view input, lessonError, configError;
    };
    for (const Case& sample : {
             Case{"[]", "teaching object expected", "teaching object expected"},
             Case{"{}", "teaching field missing: schema", "teaching field missing: definitionPath"},
             Case{R"({"schema":false,"id":false,"definitionPath":7,"tire":false})",
                  "teaching string expected: schema", "teaching string expected: definitionPath"},
         }) {
        vehicle::common::ScratchDirectory scratch;
        const auto path = scratch.file("malformed.json");
        std::ofstream stream;
        stream.exceptions(std::ios::failbit | std::ios::badbit);
        stream.open(path, std::ios::binary);
        stream << sample.input;
        stream.close();
        reject([&] { (void)p::readTeachingLesson(path); }, sample.lessonError);

        lesson.prototypeConfig = path;
        lesson.prototypeConfigSha256 = vehicle::common::sha256(sample.input);
        const auto output = scratch.file("variant");
        reject([&] { (void)p::prepareTeachingVariant(lesson, "baseline", output); }, sample.configError);
        require(!fs::exists(output) || (fs::is_directory(output) && fs::is_empty(output)),
                "malformed teaching config published an artifact");
    }
}

void driveRatio(const fs::path& root) {
    const auto lesson = p::readTeachingLesson(lessonPath("drive-ratio"));
    invalidTeachingInputs(lesson);
    const auto baseline =
        p::prepareTeachingVariant(lesson, "baseline", newDirectory(root, "baseline"));
    const auto higher = p::prepareTeachingVariant(
        lesson, "higher-ratio", newDirectory(root, "higher-ratio"));
    const auto baselineConfig =
        vehicle::dynamic_io::parse(vehicle::common::readFileBounded(
            baseline.configPath, vehicle::common::metadataByteLimit));
    const auto higherConfig =
        vehicle::dynamic_io::parse(vehicle::common::readFileBounded(
            higher.configPath, vehicle::common::metadataByteLimit));
    const double ratio0 =
        nested(baselineConfig,
               {"powertrain", "transmission", "ratio"})
            .real();
    const double ratio1 =
        nested(higherConfig, {"powertrain", "transmission", "ratio"}).real();
    require(ratio0 == 2. && ratio1 == 2.4,
            "drive ratio variants do not hold all other teaching inputs fixed");
    std::cout << "ratio_baseline=" << ratio0 << " ratio_variant=" << ratio1
              << " scientific_acceptance=EXCLUDED\n";
}

void tireGrip(const fs::path& root) {
    const auto lesson = p::readTeachingLesson(lessonPath("tire-grip"));
    const auto baseline =
        p::prepareTeachingVariant(lesson, "baseline", newDirectory(root, "baseline"));
    const auto higher = p::prepareTeachingVariant(
        lesson, "higher-grip", newDirectory(root, "higher-grip"));
    const auto baselineConfig =
        vehicle::dynamic_io::parse(vehicle::common::readFileBounded(
            baseline.configPath, vehicle::common::metadataByteLimit));
    const auto higherConfig =
        vehicle::dynamic_io::parse(vehicle::common::readFileBounded(
            higher.configPath, vehicle::common::metadataByteLimit));
    const double lmux0 =
        nested(baselineConfig, {"tire", "coefficients", "LMUX"}).real();
    const double lmux1 =
        nested(higherConfig, {"tire", "coefficients", "LMUX"}).real();
    require(lmux0 == 1. && lmux1 == 1.12,
            "tire grip variants did not apply the assumed teaching delta");
    std::cout << "lmux_baseline=" << lmux0 << " lmux_variant=" << lmux1
              << " missing_figures=" << lesson.missingFigures.size()
              << " scientific_acceptance=EXCLUDED\n";
}

void coolingLimited(const fs::path& root) {
    const auto lesson = p::readTeachingLesson(lessonPath("cooling"));
    require(lesson.availability == p::TeachingAvailability::Limited,
            "cooling lesson must remain limited without a thermal fixture");
    try {
        (void)p::prepareTeachingVariant(
            lesson, "missing", newDirectory(root, "must-not-exist"));
    } catch (const p::TeachingError& error) {
        require(error.code() == p::TeachingErrorCode::MissingFigure,
                "cooling limitation returned the wrong error");
        require(error.detail().find("missing") != std::string::npos ||
                    error.detail().find("cooling") != std::string::npos,
                "cooling limitation did not identify the missing input");
        require(!fs::exists(root / "must-not-exist"),
                "limited lesson created a prerecorded curve directory");
        std::cout << "cooling_status=limited missing_figures="
                  << lesson.missingFigures.size()
                  << " curve_emitted=false scientific_acceptance=EXCLUDED\n";
        return;
    }
    throw std::runtime_error("limited cooling lesson unexpectedly produced a run");
}

void prepareCli(const std::string& name, const fs::path& root) {
    const auto lesson = p::readTeachingLesson(lessonPath(name));
    std::vector<p::PreparedTeachingVariant> prepared;
    for (const auto& variant : lesson.variants)
        prepared.push_back(p::prepareTeachingVariant(
            lesson, variant.id, newDirectory(root, variant.id)));
    require(prepared.size() == 2,
            "CLI preparation requires exactly two teaching variants");
    for (const auto& item : prepared)
        require(fs::is_regular_file(item.configPath) &&
                    fs::is_regular_file(item.definitionPath),
                "CLI teaching config or definition was not materialized");
    std::cout << "prepared lesson=" << lesson.id << " variants=2 "
                                                    "scientific_acceptance=EXCLUDED\n";
}

void verifyCli(const std::string& name) {
    const auto lesson = p::readTeachingLesson(lessonPath(name));
    require(lesson.variants.size() == 2,
            "CLI verification requires two variants");
    std::cout << "verified lesson=" << lesson.id
              << " assumed_only=true scientific_acceptance=EXCLUDED\n";
}

} // namespace

int main(int argc, char** argv) {
    try {
        require(argc >= 2, "selector required");
        const std::string selector = argv[1];
        const fs::path root =
            argc >= 3 ? fs::path(argv[2])
                      : fs::temp_directory_path() / "vehicle-prototype-teaching";
        if (selector == "mass_position")
            massPosition(root);
        else if (selector == "drive_ratio")
            driveRatio(root);
        else if (selector == "tire_grip")
            tireGrip(root);
        else if (selector == "cooling_limited")
            coolingLimited(root);
        else if (selector == "prepare_cli") {
            require(argc == 4, "prepare_cli requires lesson and output root");
            prepareCli(argv[2], fs::path(argv[3]));
        } else if (selector == "verify_cli") {
            require(argc == 3, "verify_cli requires lesson");
            verifyCli(argv[2]);
        } else
            throw std::runtime_error("unknown selector: " + selector);
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
