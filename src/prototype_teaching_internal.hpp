#pragma once

#include "strict_json.hpp"
#include "vehicle/prototype_teaching.hpp"
#include <utility>

namespace vehicle::prototype::teaching_internal {

inline void require(bool condition, TeachingErrorCode code, std::string detail) {
    if (!condition)
        throw TeachingError(code, std::move(detail));
}

inline const dynamic_io::Json& field(const dynamic_io::Json& object, std::string_view name) {
    require(object.kind == dynamic_io::Json::Kind::Object, TeachingErrorCode::InvalidLesson,
            "teaching object expected");
    const auto found = object.object.find(std::string(name));
    require(found != object.object.end(), TeachingErrorCode::InvalidLesson,
            "teaching field missing: " + std::string(name));
    return found->second;
}

inline std::string text(const dynamic_io::Json& object, std::string_view name) {
    const auto& value = field(object, name);
    require(value.kind == dynamic_io::Json::Kind::String, TeachingErrorCode::InvalidLesson,
            "teaching string expected: " + std::string(name));
    return value.str();
}

TeachingLesson readLesson(const std::filesystem::path& path);
PreparedTeachingVariant prepareVariant(const TeachingLesson& lesson,
                                       std::string_view variantId,
                                       const std::filesystem::path& outputDirectory);

} // namespace vehicle::prototype::teaching_internal
