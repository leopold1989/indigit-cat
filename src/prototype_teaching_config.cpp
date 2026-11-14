#include "prototype_teaching_internal.hpp"

#include "prototype_import.hpp"
#include "strict_json.hpp"
#include "vehicle/common/io.hpp"
#include "vehicle/common/sha256.hpp"

#include <algorithm>
#include <cmath>
#include <fstream>

namespace vehicle::prototype::teaching_internal {
namespace {
namespace fs = std::filesystem;
using J = dynamic_io::Json;

void require(bool condition, TeachingErrorCode code, std::string detail) {
    if (!condition)
        throw TeachingError(code, std::move(detail));
}

const J& field(const J& object, std::string_view name) {
    require(object.kind == J::Kind::Object, TeachingErrorCode::InvalidLesson,
            "teaching object expected");
    const auto found = object.object.find(std::string(name));
    require(found != object.object.end(), TeachingErrorCode::InvalidLesson,
            "teaching field missing: " + std::string(name));
    return found->second;
}

std::string text(const J& object, std::string_view name) {
    const auto& value = field(object, name);
    require(value.kind == J::Kind::String, TeachingErrorCode::InvalidLesson,
            "teaching string expected: " + std::string(name));
    return value.str();
}

std::string writeJson(const J& value) {
    return dynamic_io::compact(value) + '\n';
}

void writeNewFile(const fs::path& path, std::string_view bytes) {
    std::error_code error;
    require(!fs::exists(fs::symlink_status(path, error)),
            TeachingErrorCode::ExistingOutput,
            "teaching output already exists: " + path.string());
    std::ofstream output;
    output.exceptions(std::ios::failbit | std::ios::badbit);
    output.open(path, std::ios::binary | std::ios::trunc);
    output.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    output.flush();
    output.close();
}

J& requireObject(J& value, TeachingErrorCode code, std::string_view label) {
    require(value.kind == J::Kind::Object, code,
            std::string(label) + " must be an object");
    return value;
}

J& requireArray(J& value, TeachingErrorCode code, std::string_view label) {
    require(value.kind == J::Kind::Array, code,
            std::string(label) + " must be an array");
    return value;
}

J& member(J& object, std::string_view key, TeachingErrorCode code) {
    const auto found = object.object.find(std::string(key));
    require(found != object.object.end(), code,
            "required teaching config field missing: " + std::string(key));
    return found->second;
}

fs::path resolvedConfig(const fs::path& lessonPath, std::string_view configured) {
    const fs::path path(configured);
    return path.is_absolute() ? path.lexically_normal()
                              : (lessonPath.parent_path() / path).lexically_normal();
}

void applyMassPosition(J& definition, double deltaM) {
    auto& assembly = requireObject(
        member(definition, "assembly", TeachingErrorCode::InvalidLesson),
        TeachingErrorCode::InvalidLesson, "assembly");
    auto& elements = requireArray(
                         member(assembly, "elements", TeachingErrorCode::InvalidLesson),
                         TeachingErrorCode::InvalidLesson, "assembly.elements")
                         .array;
    for (auto& element : elements) {
        requireObject(element, TeachingErrorCode::InvalidLesson, "mass element");
        const auto& instance = field(element, "instanceId");
        if (instance.kind == J::Kind::String && instance.str() == "chassis") {
            auto& cg = requireObject(
                member(element, "localCgM", TeachingErrorCode::InvalidLesson),
                TeachingErrorCode::InvalidLesson, "localCgM");
            auto& value = requireArray(
                              member(cg, "value", TeachingErrorCode::InvalidLesson),
                              TeachingErrorCode::InvalidLesson, "localCgM.value")
                              .array;
            require(value.size() == 3 && value[1].kind == J::Kind::Number,
                    TeachingErrorCode::InvalidLesson,
                    "localCgM must contain three SI values");
            value[1] = J::number(value[1].real() + deltaM);
            return;
        }
    }
    throw TeachingError(TeachingErrorCode::InvalidLesson,
                        "teaching fixture has no chassis mass element");
}

void applyConfigVariant(J& config, TeachingKind kind, double delta) {
    switch (kind) {
    case TeachingKind::MassPosition:
        return;
    case TeachingKind::DriveRatio: {
        auto& powertrain = requireObject(
            member(config, "powertrain", TeachingErrorCode::InvalidLesson),
            TeachingErrorCode::InvalidLesson, "powertrain");
        auto& transmission = requireObject(
            member(powertrain, "transmission", TeachingErrorCode::InvalidLesson),
            TeachingErrorCode::InvalidLesson, "powertrain.transmission");
        transmission.object["ratio"] = J::number(2. + delta);
        return;
    }
    case TeachingKind::TireGrip: {
        auto& tire = requireObject(
            member(config, "tire", TeachingErrorCode::InvalidLesson),
            TeachingErrorCode::InvalidLesson, "tire");
        auto& coefficients = requireObject(
            member(tire, "coefficients", TeachingErrorCode::InvalidLesson),
            TeachingErrorCode::InvalidLesson, "tire.coefficients");
        coefficients.object["LMUX"] = J::number(1. + delta);
        coefficients.object["PDX1"] = J::number(1. + delta);
        return;
    }
    case TeachingKind::Cooling:
        throw TeachingError(TeachingErrorCode::MissingFigure,
                            "cooling lesson has no thermal model or boundary figures");
    }
}

const TeachingVariant& variant(const TeachingLesson& lesson,
                               std::string_view variantId) {
    const auto found = std::find_if(
        lesson.variants.begin(), lesson.variants.end(),
        [&](const TeachingVariant& item) { return item.id == variantId; });
    require(found != lesson.variants.end(), TeachingErrorCode::UnknownVariant,
            "unknown teaching variant: " + std::string(variantId));
    return *found;
}
} // namespace

PreparedTeachingVariant
prepareVariant(const TeachingLesson& lesson, std::string_view variantId,
               const fs::path& outputDirectory) {
    require(lesson.availability == TeachingAvailability::Runnable,
            TeachingErrorCode::MissingFigure,
            lesson.missingFigures.empty()
                ? "teaching lesson is limited"
                : "teaching limitation; missing figures: " +
                      lesson.missingFigures.front());
    const auto& selected = variant(lesson, variantId);
    std::error_code error;
    require(!fs::exists(outputDirectory, error),
            TeachingErrorCode::ExistingOutput,
            "teaching output directory must not exist");
    fs::create_directories(outputDirectory);
    auto config = dynamic_io::parse(common::readFileBounded(
        lesson.prototypeConfig, prototype_io::definitionByteLimit));
    auto definitionPath = resolvedConfig(
        lesson.prototypeConfig, text(config, "definitionPath"));
    auto definition = dynamic_io::parse(common::readFileBounded(
        definitionPath, prototype_io::definitionByteLimit));
    if (lesson.kind == TeachingKind::MassPosition)
        applyMassPosition(definition, selected.delta);
    applyConfigVariant(config, lesson.kind, selected.delta);
    const auto exportedDefinition = prototype_io::exportDefinition(
        prototype_io::importDefinition(writeJson(definition)));
    const auto definitionName =
        "teaching-" + lesson.id + "-" + selected.id + ".definition.json";
    const auto localDefinition = outputDirectory / definitionName;
    writeNewFile(localDefinition, exportedDefinition);
    config.object["definitionPath"] = J::string(definitionName);
    config.object["definitionSha256"] =
        J::string(common::sha256(exportedDefinition));
    config.object["configurationId"] =
        J::string("teaching-" + lesson.id + "-" + selected.id);
    const auto configBytes = writeJson(config);
    const auto localConfig =
        outputDirectory /
        ("teaching-" + lesson.id + "-" + selected.id + ".config.json");
    writeNewFile(localConfig, configBytes);
    const auto declaration = prototype_io::importDefinition(exportedDefinition);
    PreparedTeachingVariant result;
    result.lessonId = lesson.id;
    result.variantId = selected.id;
    result.configPath = localConfig;
    result.definitionPath = localDefinition;
    result.configurationSha256 = common::sha256(configBytes);
    result.definitionSha256 = common::sha256(exportedDefinition);
    result.totalMassKg = declaration.assembly().total().massKg;
    result.cgM = declaration.assembly().total().cgM;
    return result;
}

} // namespace vehicle::prototype::teaching_internal
