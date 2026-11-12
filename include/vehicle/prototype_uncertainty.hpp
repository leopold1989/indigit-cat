#pragma once

#include "vehicle/prototype_constraints.hpp"

#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

// REQ-038 deterministic ranking-uncertainty analysis. The analysis reports
// only what the supplied bounded samples and source provenance can support.
namespace vehicle::prototype {

inline constexpr std::string_view prototypeUncertaintySchema =
    "prototype-uncertainty-analysis-1";

enum class UncertaintyStatus { Analyzed,
                               InsufficientEvidence,
                               BudgetExceeded };

enum class SensitivityStatus { Estimated,
                               ZeroPerturbation,
                               OutOfDomain,
                               NoiseDominated,
                               InsufficientSamples,
                               CorrelatedSources,
                               BudgetExceeded };

struct UncertaintyFactor {
    std::string caseId;
    std::string parameterId;
    std::string sourceFamily;
    std::string correlationGroup;
    double nominal = 0;
    double lower = 0;
    double upper = 0;
};

struct UncertaintyFactorValue {
    std::string parameterId;
    double value = 0;
};

struct UncertaintySample {
    std::string id;
    std::string caseId;
    std::string sourceFamily;
    // A duplicate draw keeps this identity. Repeating it does not add an
    // independent observation.
    std::string sourceSampleId;
    std::string correlationGroup;
    std::vector<UncertaintyFactorValue> values;
    bool inDomain = true;
};

struct UncertaintyObjective {
    std::string caseId;
    std::string metricId;
    std::string unit;
    TargetDirection direction = TargetDirection::Minimize;
};

struct UncertaintyObservation {
    std::string candidateId;
    std::string caseId;
    std::string metricId;
    std::string sampleId;
    double value = 0;
    double numericalNoise = 0;
    bool inDomain = true;
};

struct UncertaintyRequest {
    std::vector<UncertaintyFactor> factors;
    std::vector<UncertaintySample> samples;
    std::vector<UncertaintyObjective> objectives;
    std::vector<UncertaintyObservation> observations;
    std::uint64_t evaluationBudget = 0;
    std::uint64_t seed = 0;
    // An effect is not separated from numerical noise unless it exceeds this
    // multiple of the declared observation noise.
    double noiseRatio = 1;
};

struct SensitivityEstimate {
    std::string caseId;
    std::string metricId;
    std::string candidateId;
    std::string parameterId;
    SensitivityStatus status = SensitivityStatus::InsufficientSamples;
    double slopePerUnit = 0;
    double sampledEffect = 0;
    double parameterLow = 0;
    double parameterHigh = 0;
    std::size_t independentSamples = 0;
    std::size_t duplicateEvaluations = 0;
    std::size_t outOfDomainEvaluations = 0;
};

struct RankingFlip {
    std::string caseId;
    std::string metricId;
    std::string candidateA;
    std::string candidateB;
    std::string sampleId;
    std::string parameterId;
    double valueA = 0;
    double valueB = 0;
};

// Deliberately separate from sampled extrema. No interval is produced for the
// finite bounded design because no validated probability distribution exists.
struct ConfidenceInterval {
    double lower = 0;
    double upper = 0;
};

struct UncertaintyAnalysis {
    UncertaintyStatus status = UncertaintyStatus::InsufficientEvidence;
    std::string analysisId;
    std::size_t evaluationCount = 0;
    std::size_t inDomainEvaluations = 0;
    std::size_t outOfDomainEvaluations = 0;
    std::size_t duplicateEvaluations = 0;
    std::size_t correlationGroups = 0;
    std::vector<SensitivityEstimate> sensitivities;
    std::vector<RankingFlip> rankingFlips;
    std::vector<std::string> influencedParameters;
    std::optional<ConfidenceInterval> confidenceInterval;
};

UncertaintyAnalysis analyzeUncertainty(const UncertaintyRequest& request);

// Deterministic bounded one-factor-at-a-time design. Factors in one
// correlation group move together. The seed changes design order only.
std::vector<UncertaintySample> boundedUncertaintySamples(
    const std::vector<UncertaintyFactor>& factors, std::size_t maximumSamples,
    std::uint64_t seed);

} // namespace vehicle::prototype
