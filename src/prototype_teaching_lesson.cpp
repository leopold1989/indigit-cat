#include "prototype_teaching_internal.hpp"

#include "strict_json.hpp"
#include "vehicle/common/io.hpp"
#include "vehicle/common/sha256.hpp"

#include <algorithm>
#include <cmath>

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

double number(const J& object, std::string_view name) {
    const auto& value = field(object, name);
    require(value.kind == J::Kind::Number && std::isfinite(value.real()),
            TeachingErrorCode::InvalidLesson,
            "teaching finite number expected: " + std::string(name));
    return value.real();
}

std::vector<std::string> strings(const J& object, std::string_view name) {
    const auto& value = field(object, name);
    require(value.kind == J::Kind::Array, TeachingErrorCode::InvalidLesson,
            "teaching string array expected: " + std::string(name));
    std::vector<std::string> result;
    for (const auto& item : value.array) {
        require(item.kind == J::Kind::String, TeachingErrorCode::InvalidLesson,
                "teaching array item must be text");
        result.push_back(item.str());
    }
    return result;
}

TeachingKind parseKind(std::string_view value) {
    if (value == "mass_position")
        return TeachingKind::MassPosition;
    if (value == "drive_ratio")
        return TeachingKind::DriveRatio;
    if (value == "tire_grip")
        return TeachingKind::TireGrip;
    if (value == "cooling")
        return TeachingKind::Cooling;
    throw TeachingError(TeachingErrorCode::InvalidLesson,
                        "unknown teaching kind: " + std::string(value));
}

TeachingAvailability parseAvailability(std::string_view value) {
    if (value == "runnable")
        return TeachingAvailability::Runnable;
    if (value == "limited")
        return TeachingAvailability::Limited;
    throw TeachingError(TeachingErrorCode::InvalidLesson,
                        "unknown teaching availability: " + std::string(value));
}
} // namespace

TeachingLesson readLesson(const fs::path& path) {
    const auto json = dynamic_io::parse(
        common::readFileBounded(path, common::metadataByteLimit));
    require(text(json, "schema") == teachingLessonSchema,
            TeachingErrorCode::InvalidLesson, "unsupported teaching schema");
    TeachingLesson lesson;
    lesson.id = text(json, "id");
    lesson.title = text(json, "title");
    lesson.assumption = text(json, "assumption");
    lesson.predictionPrompt = text(json, "predictionPrompt");
    lesson.kind = parseKind(text(json, "kind"));
    lesson.availability = parseAvailability(text(json, "availability"));
    const fs::path configured(text(json, "prototypeConfig"));
    lesson.prototypeConfig =
        configured.is_absolute()
            ? configured.lexically_normal()
            : (path.parent_path() / configured).lexically_normal();
    lesson.prototypeConfigSha256 = text(json, "prototypeConfigSha256");
    lesson.lockedFields = strings(json, "lockedFields");
    lesson.missingFigures = strings(json, "missingFigures");
    require(lesson.assumption == "assumed", TeachingErrorCode::InvalidLesson,
            "teaching lessons must remain explicitly assumed");
    require(lesson.prototypeConfigSha256.size() == 64 &&
                fs::is_regular_file(lesson.prototypeConfig),
            TeachingErrorCode::MissingConfig, "teaching config/hash is missing");
    require(common::sha256File(lesson.prototypeConfig) ==
                lesson.prototypeConfigSha256,
            TeachingErrorCode::ArtifactMismatch,
            "teaching prototype config hash differs");
    const auto& variants = field(json, "variants");
    require(variants.kind == J::Kind::Array, TeachingErrorCode::InvalidLesson,
            "teaching variants must be an array");
    for (const auto& source : variants.array) {
        TeachingVariant value{text(source, "id"), text(source, "label"),
                              number(source, "delta")};
        require(std::none_of(lesson.variants.begin(), lesson.variants.end(),
                             [&](const TeachingVariant& existing) {
                                 return existing.id == value.id;
                             }),
                TeachingErrorCode::InvalidLesson, "duplicate teaching variant");
        lesson.variants.push_back(std::move(value));
    }
    if (lesson.availability == TeachingAvailability::Runnable)
        require(lesson.variants.size() >= 2,
                TeachingErrorCode::InvalidLesson,
                "runnable teaching lesson needs two compared variants");
    if (lesson.availability == TeachingAvailability::Limited)
        require(!lesson.missingFigures.empty(),
                TeachingErrorCode::InvalidLesson,
                "limited teaching lesson must name missing figures");
    return lesson;
}

} // namespace vehicle::prototype::teaching_internal
