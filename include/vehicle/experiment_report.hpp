#pragma once

#include <filesystem>
#include <optional>

// Application-only read/display of existing records, independent of Qt.
// Does not run a solver, replay or scientific validation. REQ-022.
namespace vehicle::app {
struct ExperimentReportRequest {
    std::filesystem::path manifestA;
    std::optional<std::filesystem::path> manifestB;
    std::filesystem::path outputHtml;
};

// Throws with a diagnostic on unsupported/inconsistent/oversize input or I/O
// failure. Inputs remain read-only; output must be new. Publication requires
// same-filesystem hard-link support; failure never falls back to truncation.
void writeExperimentReport(const ExperimentReportRequest& request);
} // namespace vehicle::app
