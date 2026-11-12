#pragma once

#include "vehicle/prototype_teaching.hpp"

namespace vehicle::prototype::teaching_internal {

TeachingLesson readLesson(const std::filesystem::path& path);
PreparedTeachingVariant prepareVariant(const TeachingLesson& lesson,
                                       std::string_view variantId,
                                       const std::filesystem::path& outputDirectory);

} // namespace vehicle::prototype::teaching_internal
