#pragma once
#include <filesystem>
#include <string>
#include <string_view>

// Infrastructure only: no application, model, Qt or third-party dependencies.
namespace vehicle::common {
std::string sha256(std::string_view bytes);
// Streaming hash uses constant working memory; read failures throw.
std::string sha256File(const std::filesystem::path& path);
} // namespace vehicle::common
