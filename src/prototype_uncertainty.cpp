// allow: SIZE_OK - estimation, source dedupe, and ranking comparison implement one bounded analysis contract.
#include "vehicle/prototype_uncertainty.hpp"

#include "vehicle/common/sha256.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>
#include <map>
#include <set>
#include <stdexcept>
#include <string_view>
#include <tuple>

namespace vehicle::prototype {
namespace {

[[noreturn]] void invalid(std::string_view path, std::string_view diagnostic) {
    throw std::invalid_argument("prototype uncertainty " + std::string(path) + ": " +
                                std::string(diagnostic));
}

bool finite(double value) {
    return std::isfinite(value);
}

void text(std::string& bytes, std::string_view value) {
    bytes += std::to_string(value.size()) + ":" + std::string(value);
}

void number(std::string& bytes, double value) {
    // Exact-enough canonical bit representation avoids locale and formatting.
    std::uint64_t bits = 0;
    static_assert(sizeof(bits) == sizeof(value));
    std::memcpy(&bits, &value, sizeof(bits));
    text(bytes, std::to_string(bits));
}

double tolerance(double first, double second) {
    return 1e-12 * std::max({1.0, std::abs(first), std::abs(second)});
}

bool same(double first, double second) {
    return std::abs(first - second) <= tolerance(first, second);
}

std::uint64_t splitmix(std::uint64_t value) {
    value += 0x9e3779b97f4a7c15ULL;
    value = (value ^ (value >> 30U)) * 0xbf58476d1ce4e5b9ULL;
    value = (value ^ (value >> 27U)) * 0x94d049bb133111ebULL;
    return value ^ (value >> 31U);
}

std::string evidenceKey(std::string_view candidate, std::string_view caseId,
                        std::string_view metric, const UncertaintySample& sample) {
    std::string result;
    for (const auto value :
         {candidate, caseId, metric, std::string_view(sample.sourceFamily),
          std::string_view(sample.sourceSampleId)})
        text(result, value);
    return result;
}

struct Evidence {
    std::string candidateId;
    std::string caseId;
    std::string metricId;
    const UncertaintySample* sample = nullptr;
    double value = 0;
    double noise = 0;
    bool duplicate = false;
};

struct Fit {
    double slope = 0;
    double low = 0;
    double high = 0;
};

std::optional<Fit> linearFit(const std::vector<std::pair<double, double>>& points) {
    if (points.size() < 2)
        return std::nullopt;
    double meanX = 0, meanY = 0;
    for (const auto& [x, y] : points) {
        meanX += x;
        meanY += y;
    }
    meanX /= static_cast<double>(points.size());
    meanY /= static_cast<double>(points.size());
    long double covariance = 0, variance = 0;
    for (const auto& [x, y] : points) {
        covariance += static_cast<long double>(x - meanX) * (y - meanY);
        variance += static_cast<long double>(x - meanX) * (x - meanX);
    }
    if (!(variance > 0) || !finite(static_cast<double>(variance)))
        return std::nullopt;
    const auto slope = static_cast<double>(covariance / variance);
    if (!finite(slope))
        return std::nullopt;
    auto [low, high] = std::minmax_element(
        points.begin(), points.end(),
        [](const auto& a, const auto& b) { return a.first < b.first; });
    return Fit{slope, low->first, high->first};
}

bool better(TargetDirection direction, double first, double second) {
    return direction == TargetDirection::Minimize ? first < second : first > second;
}

} // namespace

std::vector<UncertaintySample> boundedUncertaintySamples(
    const std::vector<UncertaintyFactor>& factors, std::size_t maximumSamples,
    std::uint64_t seed) {
    if (factors.empty() || maximumSamples == 0)
        return {};
    const auto caseId = factors.front().caseId;
    std::set<std::string> ids;
    std::map<std::string, std::vector<std::size_t>, std::less<>> groups;
    for (std::size_t i = 0; i < factors.size(); ++i) {
        const auto& factor = factors[i];
        const std::string path = "factors[" + std::to_string(i) + "]";
        if (factor.caseId.empty() || factor.parameterId.empty() ||
            factor.sourceFamily.empty() || factor.correlationGroup.empty())
            invalid(path, "identities must not be blank");
        if (factor.caseId != caseId)
            invalid(path, "one bounded design must target one original case");
        if (!ids.insert(factor.caseId + "\n" + factor.parameterId).second)
            invalid(path, "case/parameter identity must be unique");
        if (!finite(factor.nominal) || !finite(factor.lower) || !finite(factor.upper) ||
            factor.lower > factor.nominal || factor.nominal > factor.upper)
            invalid(path, "bounds must be finite and contain the nominal value");
        groups[factor.correlationGroup].push_back(i);
    }

    std::vector<std::string> groupIds;
    for (const auto& [id, members] : groups) {
        (void)members;
        groupIds.push_back(id);
    }
    std::sort(groupIds.begin(), groupIds.end(), [&](const auto& a, const auto& b) {
        return common::sha256(std::to_string(seed) + ":" + a) <
               common::sha256(std::to_string(seed) + ":" + b);
    });

    std::vector<UncertaintySample> result;
    result.reserve(maximumSamples);
    for (std::size_t i = 0; i < maximumSamples; ++i) {
        UncertaintySample sample;
        sample.caseId = factors.front().caseId;
        sample.sourceFamily = "bounded-design";
        sample.correlationGroup = groupIds[(i / 2) % groupIds.size()];
        const bool lower = ((i / 2) + (splitmix(seed) & 1U)) % 2 == 0;
        for (const auto& factor : factors)
            sample.values.push_back(
                {factor.parameterId, factor.nominal});
        const auto found = groups.find(sample.correlationGroup);
        for (const auto index : found->second) {
            const auto& factor = factors[index];
            sample.caseId = factor.caseId;
            auto& value = sample.values[index].value;
            value = lower ? factor.lower : factor.upper;
        }
        std::string identity;
        text(identity, std::to_string(seed));
        text(identity, std::to_string(i));
        text(identity, sample.correlationGroup);
        sample.id = "bounded-" + common::sha256(identity);
        sample.sourceSampleId = sample.id;
        result.push_back(std::move(sample));
    }
    return result;
}

UncertaintyAnalysis analyzeUncertainty(const UncertaintyRequest& request) {
    if (request.evaluationBudget == 0)
        invalid("evaluationBudget", "must be nonzero");
    if (!finite(request.noiseRatio) || request.noiseRatio < 0)
        invalid("noiseRatio", "must be finite and nonnegative");

    std::map<std::pair<std::string, std::string>, const UncertaintyFactor*, std::less<>>
        factors;
    for (std::size_t i = 0; i < request.factors.size(); ++i) {
        const auto& factor = request.factors[i];
        const auto path = "factors[" + std::to_string(i) + "]";
        if (factor.caseId.empty() || factor.parameterId.empty() ||
            factor.sourceFamily.empty() || factor.correlationGroup.empty())
            invalid(path, "identities must not be blank");
        if (!finite(factor.nominal) || !finite(factor.lower) || !finite(factor.upper) ||
            factor.lower > factor.nominal || factor.nominal > factor.upper)
            invalid(path, "bounds must be finite and contain the nominal value");
        if (!factors.emplace(std::pair{factor.caseId, factor.parameterId}, &factor).second)
            invalid(path, "case/parameter identity must be unique");
    }
    if (factors.empty())
        invalid("factors", "must be nonempty");

    std::map<std::string, const UncertaintySample*, std::less<>> samples;
    std::set<std::string> sampleIds;
    for (std::size_t i = 0; i < request.samples.size(); ++i) {
        const auto& sample = request.samples[i];
        const auto path = "samples[" + std::to_string(i) + "]";
        if (sample.id.empty() || sample.caseId.empty() || sample.sourceFamily.empty() ||
            sample.sourceSampleId.empty() || sample.correlationGroup.empty())
            invalid(path, "identities must not be blank");
        if (!sampleIds.insert(sample.id).second)
            invalid(path, "sample identity must be unique");
        std::set<std::string> values;
        for (const auto& value : sample.values) {
            const auto factor = factors.find({sample.caseId, value.parameterId});
            if (factor == factors.end())
                invalid(path + ".values", "parameter is not registered for this case");
            if (!values.insert(value.parameterId).second)
                invalid(path + ".values", "parameter is duplicated");
            if (!finite(value.value))
                invalid(path + ".values", "value must be finite");
        }
        samples.emplace(sample.id, &sample);
    }
    if (samples.empty())
        invalid("samples", "must be nonempty");

    std::map<std::pair<std::string, std::string>, const UncertaintyObjective*, std::less<>>
        objectives;
    for (std::size_t i = 0; i < request.objectives.size(); ++i) {
        const auto& objective = request.objectives[i];
        const auto path = "objectives[" + std::to_string(i) + "]";
        if (objective.caseId.empty() || objective.metricId.empty() || objective.unit.empty())
            invalid(path, "identities and unit must not be blank");
        if (!objectives.emplace(std::pair{objective.caseId, objective.metricId}, &objective).second)
            invalid(path, "objective identity must be unique");
    }
    if (objectives.empty())
        invalid("objectives", "must be nonempty");

    std::map<std::string, const UncertaintyObservation*, std::less<>> observations;
    std::set<std::string> observationIds;
    for (std::size_t i = 0; i < request.observations.size(); ++i) {
        const auto& observation = request.observations[i];
        const auto path = "observations[" + std::to_string(i) + "]";
        if (observation.candidateId.empty() || observation.caseId.empty() ||
            observation.metricId.empty() || observation.sampleId.empty())
            invalid(path, "identities must not be blank");
        if (!finite(observation.value) || !finite(observation.numericalNoise) ||
            observation.numericalNoise < 0)
            invalid(path, "value/noise must be finite and noise nonnegative");
        const auto sample = samples.find(observation.sampleId);
        if (sample == samples.end() || sample->second->caseId != observation.caseId)
            invalid(path + ".sampleId", "sample is missing or belongs to another case");
        if (!objectives.contains({observation.caseId, observation.metricId}))
            invalid(path + ".metricId", "objective is not registered for this case");
        const auto identity = observation.candidateId + "\n" + observation.caseId + "\n" +
                              observation.metricId + "\n" + observation.sampleId;
        if (!observationIds.insert(identity).second)
            invalid(path, "candidate/case/metric/sample observation is duplicated");
        observations.emplace(identity, &observation);
    }

    UncertaintyAnalysis result;
    result.evaluationCount = request.observations.size();
    std::string canonical;
    text(canonical, prototypeUncertaintySchema);
    text(canonical, std::to_string(request.seed));
    text(canonical, std::to_string(request.evaluationBudget));
    number(canonical, request.noiseRatio);
    for (const auto& factor : request.factors) {
        text(canonical, factor.caseId);
        text(canonical, factor.parameterId);
        text(canonical, factor.sourceFamily);
        text(canonical, factor.correlationGroup);
        for (const auto value : {factor.nominal, factor.lower, factor.upper})
            number(canonical, value);
    }
    for (const auto& sample : request.samples) {
        text(canonical, sample.id);
        text(canonical, sample.caseId);
        text(canonical, sample.sourceFamily);
        text(canonical, sample.sourceSampleId);
        text(canonical, sample.correlationGroup);
        text(canonical, sample.inDomain ? "1" : "0");
        for (const auto& value : sample.values) {
            text(canonical, value.parameterId);
            number(canonical, value.value);
        }
    }
    for (const auto& observation : request.observations) {
        text(canonical, observation.candidateId);
        text(canonical, observation.caseId);
        text(canonical, observation.metricId);
        text(canonical, observation.sampleId);
        number(canonical, observation.value);
        number(canonical, observation.numericalNoise);
        text(canonical, observation.inDomain ? "1" : "0");
    }
    for (const auto& [objectiveKey, objective] : objectives) {
        const auto& [caseId, metricId] = objectiveKey;
        text(canonical, caseId);
        text(canonical, metricId);
        text(canonical, objective->unit);
        text(canonical, std::to_string(static_cast<int>(objective->direction)));
    }
    result.analysisId = common::sha256(canonical);

    std::vector<Evidence> evidence;
    std::set<std::string> evidenceKeys;
    std::set<std::string> groups;
    for (const auto& observation : request.observations) {
        const auto& sample = *samples.at(observation.sampleId);
        if (!observation.inDomain || !sample.inDomain) {
            ++result.outOfDomainEvaluations;
            continue;
        }
        ++result.inDomainEvaluations;
        groups.insert(sample.correlationGroup);
        const auto key = evidenceKey(observation.candidateId, observation.caseId,
                                     observation.metricId, sample);
        const bool duplicate = !evidenceKeys.insert(key).second;
        if (duplicate)
            ++result.duplicateEvaluations;
        evidence.push_back({observation.candidateId, observation.caseId,
                            observation.metricId, &sample, observation.value,
                            observation.numericalNoise, duplicate});
    }
    result.correlationGroups = groups.size();
    if (result.evaluationCount > request.evaluationBudget) {
        result.status = UncertaintyStatus::BudgetExceeded;
        return result;
    }

    std::set<std::string> candidates;
    for (const auto& value : request.observations)
        candidates.insert(value.candidateId);
    for (const auto& [objectiveKey, objective] : objectives) {
        const auto& [caseId, metricId] = objectiveKey;
        for (const auto& candidate : candidates)
            for (const auto& [factorKey, factor] : factors) {
                if (factorKey.first != caseId)
                    continue;
                SensitivityEstimate estimate;
                estimate.caseId = caseId;
                estimate.metricId = metricId;
                estimate.candidateId = candidate;
                estimate.parameterId = factor->parameterId;
                std::vector<std::pair<double, double>> points;
                std::set<std::string> sourceGroups;
                double maximumNoise = 0;
                std::size_t outOfDomain = 0;
                for (const auto& observation : request.observations) {
                    if (observation.candidateId != candidate ||
                        observation.caseId != caseId ||
                        observation.metricId != metricId)
                        continue;
                    const auto& sample = *samples.at(observation.sampleId);
                    if (!observation.inDomain || !sample.inDomain) {
                        ++outOfDomain;
                        continue;
                    }
                }
                for (const auto& value : evidence) {
                    if (value.candidateId != candidate || value.caseId != caseId ||
                        value.metricId != metricId || value.duplicate)
                        continue;
                    const auto& sample = *value.sample;
                    const auto target = std::find_if(
                        sample.values.begin(), sample.values.end(),
                        [&](const auto& item) {
                            return item.parameterId == factor->parameterId;
                        });
                    if (target == sample.values.end())
                        continue;
                    bool otherFactorsNominal = true;
                    for (const auto& item : sample.values)
                        if (item.parameterId != factor->parameterId) {
                            const auto other =
                                factors.find({sample.caseId, item.parameterId});
                            otherFactorsNominal =
                                otherFactorsNominal &&
                                same(item.value, other->second->nominal);
                        }
                    if (!otherFactorsNominal)
                        continue;
                    points.emplace_back(target->value, value.value);
                    sourceGroups.insert(sample.sourceFamily + "\n" +
                                        sample.sourceSampleId);
                    maximumNoise = std::max(maximumNoise, value.noise);
                }
                estimate.independentSamples = sourceGroups.size();
                for (const auto& value : evidence)
                    if (value.duplicate && value.candidateId == candidate &&
                        value.caseId == caseId && value.metricId == metricId)
                        ++estimate.duplicateEvaluations;
                estimate.outOfDomainEvaluations = outOfDomain;
                if (points.empty()) {
                    estimate.status = outOfDomain
                                          ? SensitivityStatus::OutOfDomain
                                          : SensitivityStatus::InsufficientSamples;
                } else {
                    const auto fit = linearFit(points);
                    if (!fit) {
                        estimate.status = estimate.independentSamples <= 1
                                              ? SensitivityStatus::CorrelatedSources
                                              : SensitivityStatus::ZeroPerturbation;
                    } else {
                        estimate.parameterLow = fit->low;
                        estimate.parameterHigh = fit->high;
                        estimate.slopePerUnit = fit->slope;
                        estimate.sampledEffect =
                            std::abs(fit->slope) * (fit->high - fit->low);
                        if (!(fit->high > fit->low))
                            estimate.status = SensitivityStatus::ZeroPerturbation;
                        else if (maximumNoise > 0 &&
                                 estimate.sampledEffect <=
                                     request.noiseRatio * maximumNoise)
                            estimate.status = SensitivityStatus::NoiseDominated;
                        else
                            estimate.status = SensitivityStatus::Estimated;
                    }
                }
                result.sensitivities.push_back(std::move(estimate));
            }
    }

    std::set<std::string> influenced;
    for (const auto& [objectiveKey, objective] : objectives) {
        const auto& [caseId, metricId] = objectiveKey;
        std::set<std::string> sampleIds;
        for (const auto& value : evidence)
            if (value.caseId == caseId && value.metricId == metricId)
                sampleIds.insert(value.sample->id);
        for (auto first = candidates.begin(); first != candidates.end(); ++first)
            for (auto second = std::next(first); second != candidates.end(); ++second) {
                std::optional<bool> firstOrder;
                for (const auto& sampleId : sampleIds) {
                    const Evidence* a = nullptr;
                    const Evidence* b = nullptr;
                    for (const auto& value : evidence)
                        if (value.sample->id == sampleId && value.caseId == caseId &&
                            value.metricId == metricId) {
                            if (value.candidateId == *first)
                                a = &value;
                            if (value.candidateId == *second)
                                b = &value;
                        }
                    if (!a || !b || a->duplicate || b->duplicate)
                        continue;
                    const bool aBetter = better(objective->direction, a->value, b->value);
                    const bool bBetter = better(objective->direction, b->value, a->value);
                    if (!aBetter && !bBetter)
                        continue;
                    if (!firstOrder)
                        firstOrder = aBetter;
                    else if (*firstOrder != aBetter) {
                        std::string parameter;
                        for (const auto& factor : request.factors)
                            if (factor.caseId == caseId) {
                                parameter = factor.parameterId;
                                break;
                            }
                        for (const auto& value : a->sample->values) {
                            const auto factor =
                                factors.find({caseId, value.parameterId});
                            if (factor != factors.end() &&
                                !same(value.value, factor->second->nominal)) {
                                parameter = value.parameterId;
                                break;
                            }
                        }
                        result.rankingFlips.push_back(
                            {caseId, metricId, *first, *second, sampleId, parameter,
                             a->value, b->value});
                        influenced.insert(parameter);
                        break;
                    }
                }
            }
    }
    result.influencedParameters.assign(influenced.begin(), influenced.end());
    result.confidenceInterval.reset();
    result.status = std::any_of(
                        result.sensitivities.begin(), result.sensitivities.end(),
                        [](const auto& value) {
                            return value.status == SensitivityStatus::Estimated;
                        })
                        ? UncertaintyStatus::Analyzed
                        : UncertaintyStatus::InsufficientEvidence;
    return result;
}

} // namespace vehicle::prototype
