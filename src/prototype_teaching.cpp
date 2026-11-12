#include "vehicle/prototype_teaching.hpp"

#include "prototype_teaching_internal.hpp"

#include <algorithm>
#include <sstream>
#include <utility>

namespace vehicle::prototype {

TeachingError::TeachingError(TeachingErrorCode code, std::string detail)
    : std::runtime_error(detail), code_(code), detail_(std::move(detail)) {}

TeachingLesson readTeachingLesson(const std::filesystem::path& path) {
    return teaching_internal::readLesson(path);
}

PreparedTeachingVariant
prepareTeachingVariant(const TeachingLesson& lesson, std::string_view variantId,
                       const std::filesystem::path& outputDirectory) {
    return teaching_internal::prepareVariant(lesson, variantId, outputDirectory);
}

void rejectDerivedTeachingEdit(const TeachingLesson& lesson,
                               std::string_view fieldName) {
    if (std::find(lesson.lockedFields.begin(), lesson.lockedFields.end(),
                  fieldName) != lesson.lockedFields.end())
        throw TeachingError(TeachingErrorCode::LockedDerivedMass,
                            "derived value is read-only: " +
                                std::string(fieldName));
}

TeachingExperiment::TeachingExperiment(TeachingLesson lesson)
    : lesson_(std::move(lesson)) {}

void TeachingExperiment::recordPrediction(std::string prediction) {
    if (prediction.empty())
        throw TeachingError(TeachingErrorCode::InvalidPrediction,
                            "teaching prediction must be entered before running");
    prediction_ = std::move(prediction);
}

PreparedTeachingVariant
TeachingExperiment::prepare(std::string_view variantId,
                            const std::filesystem::path& outputDirectory) const {
    if (!predictionRecorded())
        throw TeachingError(TeachingErrorCode::InvalidPrediction,
                            "record a prediction before preparing a teaching run");
    return prepareTeachingVariant(lesson_, variantId, outputDirectory);
}

std::string
TeachingExperiment::explain(const PreparedTeachingVariant& prepared) const {
    std::ostringstream output;
    output.precision(17);
    output << "prediction=" << prediction_
           << "; variant=" << prepared.variantId
           << "; total_mass_kg=" << prepared.totalMassKg
           << "; cg_y_m=" << prepared.cgM[1]
           << "; scientific_acceptance=EXCLUDED"
           << "; assumptions=" << lesson_.assumption;
    if (!lesson_.missingFigures.empty()) {
        output << "; limitations=";
        for (std::size_t i = 0; i < lesson_.missingFigures.size(); ++i) {
            if (i)
                output << '|';
            output << lesson_.missingFigures[i];
        }
    }
    return output.str();
}

} // namespace vehicle::prototype
