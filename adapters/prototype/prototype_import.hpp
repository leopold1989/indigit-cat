#pragma once
#include "vehicle/prototype_definition.hpp"
#include <filesystem>
#include <istream>

namespace vehicle::prototype_io {
// Initial format-reader budget, not a physical or solver limit. Reject, never truncate.
inline constexpr std::size_t definitionByteLimit = 256U * 1024U;
prototype::PrototypeDefinition importDefinition(std::string_view bytes);
prototype::PrototypeDefinition readDefinition(std::istream& input);
prototype::PrototypeDefinition readDefinition(const std::filesystem::path& path);
std::string exportDefinition(const prototype::PrototypeDefinition& definition);
// Publishes a fresh file atomically from owned staging on the same filesystem.
// Existing files, directories, aliases and dangling links are never replaced.
void writeDefinition(const prototype::PrototypeDefinition& definition, const std::filesystem::path& path);
} // namespace vehicle::prototype_io
