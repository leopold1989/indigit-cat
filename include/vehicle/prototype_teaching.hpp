#pragma once

#include "vehicle/prototype_definition.hpp"

#include <filesystem>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace vehicle::prototype {

inline constexpr std::string_view teachingLessonSchema = "prototype-teaching-1";

enum class TeachingKind { MassPosition,
                          DriveRatio,
                          TireGrip,
                          Cooling };
enum class TeachingAvailability { Runnable,
                                  Limited };
enum class TeachingErrorCode {
    InvalidLesson,
    MissingConfig,
    MissingFigure,
    LockedDerivedMass,
    UnknownVariant,
    InvalidPrediction,
    ExistingOutput,
    ArtifactMismatch,
};

class TeachingError final : public std::runtime_error {
  public:
    TeachingError(TeachingErrorCode code, std::string detail);
    TeachingErrorCode code() const noexcept { return code_; }
    const std::string& detail() const noexcept { return detail_; }

  private:
    TeachingErrorCode code_;
    std::string detail_;
};

struct TeachingVariant {
    std::string id, label;
    double delta = 0;
};

struct TeachingLesson {
    std::string id, title, assumption, predictionPrompt;
    TeachingKind kind{};
    TeachingAvailability availability{};
    std::filesystem::path prototypeConfig;
    std::string prototypeConfigSha256;
    std::vector<TeachingVariant> variants;
    std::vector<std::string> lockedFields;
    std::vector<std::string> missingFigures;
};

TeachingLesson readTeachingLesson(const std::filesystem::path& path);

struct PreparedTeachingVariant {
    std::string lessonId, variantId;
    std::filesystem::path configPath, definitionPath;
    std::string configurationSha256, definitionSha256;
    double totalMassKg = 0;
    component::Vector3 cgM{};
    std::string limitation;
    std::string scientificAcceptance = "EXCLUDED";
};

// The lesson is an assumed teaching input. It only materializes a regular
// prototype session config; it never supplies a prerecorded result curve.
PreparedTeachingVariant prepareTeachingVariant(const TeachingLesson& lesson,
                                               std::string_view variantId,
                                               const std::filesystem::path& outputDirectory);

// Derived values are displayed from the assembly and cannot be patched into a
// lesson input. This is also the fail-closed entry used by the desktop editor.
void rejectDerivedTeachingEdit(const TeachingLesson& lesson, std::string_view field);

class TeachingExperiment final {
  public:
    explicit TeachingExperiment(TeachingLesson lesson);
    const TeachingLesson& lesson() const noexcept { return lesson_; }

    // Predictions are retained verbatim for discussion. They are never parsed
    // into solver values or used to select a result.
    void recordPrediction(std::string prediction);
    const std::string& prediction() const noexcept { return prediction_; }
    bool predictionRecorded() const noexcept { return !prediction_.empty(); }
    PreparedTeachingVariant prepare(std::string_view variantId,
                                    const std::filesystem::path& outputDirectory) const;
    std::string explain(const PreparedTeachingVariant& variant) const;

  private:
    TeachingLesson lesson_;
    std::string prediction_;
};

} // namespace vehicle::prototype
