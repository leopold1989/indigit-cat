#include "vehicle/prototype_study.hpp"
#include "vehicle/common/sha256.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <set>

namespace vehicle::prototype {
namespace {

using Clock = std::chrono::steady_clock;

[[noreturn]] void configurationFailure(StudyErrorCode code, const std::string& path,
                                       const std::string& diagnostic) {
    throw StudyConfigurationError(code, path, diagnostic);
}

void requiredText(const std::string& value, const std::string& path) {
    if (value.find_first_not_of(" \t\r\n") == std::string::npos)
        configurationFailure(StudyErrorCode::InvalidInput, path, "must not be blank");
}

void text(std::string& bytes, std::string_view value) {
    bytes += std::to_string(value.size()) + ":" + std::string(value);
}

bool add(std::uint64_t& target, std::uint64_t amount) {
    if (amount > std::numeric_limits<std::uint64_t>::max() - target)
        return false;
    target += amount;
    return true;
}

bool reserveLaunch(StudyUsage& usage, const StudyLimits& limits, const StudyCharge& charge,
                   bool retry, bool refinement) {
    auto next = usage;
    if (!add(next.evaluations, charge.evaluations) ||
        !add(next.modelCalls, charge.modelCalls) ||
        !add(next.diskBytes, charge.diskBytes) ||
        !add(next.wallTimeMilliseconds, charge.wallTimeMilliseconds) ||
        (retry && !add(next.retries, 1)) ||
        (refinement && !add(next.refinements, 1)))
        return false;
    if (next.evaluations > limits.evaluations || next.modelCalls > limits.modelCalls ||
        next.retries > limits.retries || next.refinements > limits.refinements ||
        next.diskBytes > limits.diskBytes ||
        next.wallTimeMilliseconds > limits.wallTimeMilliseconds)
        return false;
    usage = next;
    return true;
}

StudyError makeError(StudyErrorCode code, std::string path, std::string diagnostic) {
    return {code, std::move(path), std::move(diagnostic)};
}

StudyError resultError(const StudyAttemptResult& attempt, StudyErrorCode fallback,
                       const std::string& path, const std::string& diagnostic) {
    if (attempt.error.code != StudyErrorCode::None)
        return attempt.error;
    return makeError(fallback, path, attempt.diagnostic.empty() ? diagnostic : attempt.diagnostic);
}

std::string studyCanonical(const StudyMatrix& matrix, const StudyCharge& charge,
                           const StudyLimits& limits, std::uint64_t seed) {
    std::string bytes;
    text(bytes, prototypeStudySchema);
    text(bytes, std::to_string(seed));
    for (const auto& candidate : matrix.candidates)
        text(bytes, candidate.id);
    text(bytes, "|");
    for (const auto& scenario : matrix.scenarios)
        text(bytes, scenario.id);
    text(bytes, "|");
    for (const auto& sample : matrix.samples)
        text(bytes, sample.id);
    for (const auto value : {charge.evaluations, charge.modelCalls, charge.diskBytes,
                             charge.wallTimeMilliseconds, limits.evaluations, limits.modelCalls,
                             limits.retries, limits.refinements, limits.diskBytes,
                             limits.wallTimeMilliseconds})
        text(bytes, std::to_string(value));
    return bytes;
}

std::string caseCanonical(const std::string& studyId, std::size_t candidate,
                          std::size_t scenario, std::size_t sample) {
    std::string bytes;
    text(bytes, studyId);
    text(bytes, std::to_string(candidate));
    text(bytes, std::to_string(scenario));
    text(bytes, std::to_string(sample));
    return common::sha256(bytes);
}

void validateUniqueIds(const auto& values, const std::string& path) {
    std::set<std::string> ids;
    for (std::size_t i = 0; i < values.size(); ++i) {
        requiredText(values[i].id, path + "[" + std::to_string(i) + "].id");
        if (!ids.insert(values[i].id).second)
            configurationFailure(StudyErrorCode::InvalidInput,
                                 path + "[" + std::to_string(i) + "].id",
                                 "duplicate identity");
    }
}

bool dominates(const std::vector<double>& candidate, const std::vector<double>& other,
               std::span<const SearchObjective> objectives) {
    bool strict = false;
    for (std::size_t i = 0; i < objectives.size(); ++i) {
        if (objectives[i].direction == TargetDirection::Minimize) {
            if (candidate[i] > other[i])
                return false;
            strict = strict || candidate[i] < other[i];
        } else {
            if (candidate[i] < other[i])
                return false;
            strict = strict || candidate[i] > other[i];
        }
    }
    return strict;
}

struct FeasiblePoint {
    std::size_t candidate = 0;
    std::vector<double> objectives;
};

void addUnresolved(SearchResult& result, const std::string& candidateId,
                   std::string path, std::string diagnostic) {
    result.unresolved.push_back(
        {candidateId, std::move(path), std::move(diagnostic)});
}

} // namespace

StudyCancellation::StudyCancellation()
    : cancelled_(std::make_shared<std::atomic<bool>>(false)) {}

void StudyCancellation::cancel() noexcept {
    cancelled_->store(true, std::memory_order_release);
}

bool StudyCancellation::cancelled() const noexcept {
    return cancelled_->load(std::memory_order_acquire);
}

StudyConfigurationError::StudyConfigurationError(StudyErrorCode code, std::string path,
                                                 std::string diagnostic)
    : std::invalid_argument("prototype study " + path + ": " + diagnostic),
      code_(code), path_(std::move(path)) {}

PrototypeStudy::PrototypeStudy(StudyMatrix matrix, StudyCharge charge, StudyLimits limits,
                               std::uint64_t seed)
    : charge_(charge), limits_(limits) {
    validateUniqueIds(matrix.candidates, "candidates");
    validateUniqueIds(matrix.scenarios, "scenarios");
    validateUniqueIds(matrix.samples, "samples");
    if (matrix.candidates.empty() || matrix.scenarios.empty() || matrix.samples.empty())
        configurationFailure(StudyErrorCode::InvalidInput, "matrix",
                             "candidates, scenarios and samples must each be nonempty");
    if (charge.evaluations == 0 || charge.modelCalls == 0)
        configurationFailure(StudyErrorCode::InvalidInput, "charge",
                             "each launch must charge at least one evaluation and model call");
    if (limits.evaluations == 0 || limits.modelCalls == 0)
        configurationFailure(StudyErrorCode::InvalidInput, "limits",
                             "evaluation and model-call limits must be nonzero");

    std::size_t count = matrix.candidates.size();
    for (const auto dimension : {matrix.scenarios.size(), matrix.samples.size()}) {
        if (dimension > std::numeric_limits<std::size_t>::max() / count)
            configurationFailure(StudyErrorCode::InvalidInput, "matrix",
                                 "cartesian case count overflows");
        count *= dimension;
    }
    id_ = common::sha256(studyCanonical(matrix, charge_, limits_, seed));
    cases_.reserve(count);
    for (std::size_t c = 0; c < matrix.candidates.size(); ++c)
        for (std::size_t s = 0; s < matrix.scenarios.size(); ++s)
            for (std::size_t u = 0; u < matrix.samples.size(); ++u)
                cases_.push_back({caseCanonical(id_, c, s, u),
                                  matrix.candidates[c].id, matrix.scenarios[s].id,
                                  matrix.samples[u].id, c, s, u, charge_});
}

StudyCheckpoint PrototypeStudy::checkpoint(const StudyUsage& usage,
                                           std::vector<StudyCaseRecord> records) const {
    return {std::string(prototypeStudySchema), id_, usage, std::move(records)};
}

StudyCheckpoint PrototypeStudy::initialCheckpoint() const {
    std::vector<StudyCaseRecord> records;
    records.reserve(cases_.size());
    for (const auto& value : cases_)
        records.push_back(StudyCaseRecord{.studyCase = value});
    return checkpoint({}, std::move(records));
}

StudyRunResult PrototypeStudy::run(const StudyExecutor& executor,
                                   StudyCancellation& cancellation,
                                   const StudyCheckpoint* resume) const {
    if (!executor)
        configurationFailure(StudyErrorCode::InvalidInput, "executor",
                             "an executor callback is required");

    auto state = resume ? *resume : initialCheckpoint();
    if (state.schema != prototypeStudySchema || state.studyId != id_ ||
        state.cases.size() != cases_.size())
        configurationFailure(StudyErrorCode::CheckpointMismatch, "resume",
                             "checkpoint does not belong to this study");
    for (std::size_t i = 0; i < cases_.size(); ++i) {
        const auto& record = state.cases[i];
        if (record.studyCase.id != cases_[i].id)
            configurationFailure(StudyErrorCode::CheckpointMismatch,
                                 "resume.cases[" + std::to_string(i) + "].id",
                                 "case registry/order mismatch");
        if (record.status == StudyCaseStatus::Pending && record.attempts != 0)
            configurationFailure(StudyErrorCode::CheckpointMismatch,
                                 "resume.cases[" + std::to_string(i) + "].status",
                                 "pending case cannot retain attempt history");
    }

    StudyRunResult result;
    result.checkpoint = checkpoint(state.usage, std::move(state.cases));
    bool cancelled = false;
    bool budgetStopped = false;
    for (auto& record : result.checkpoint.cases) {
        if (record.status != StudyCaseStatus::Pending)
            continue;
        if (cancellation.cancelled()) {
            cancelled = true;
            result.terminalError = makeError(StudyErrorCode::Cancelled, "study.cancel",
                                             "cancellation observed before next launch");
            break;
        }

        std::size_t retryLaunches = 0;
        std::size_t refinementLaunches = 0;
        bool attemptRetry = false;
        bool attemptRefinement = false;
        while (record.status == StudyCaseStatus::Pending) {
            if (cancellation.cancelled()) {
                cancelled = true;
                if (record.attempts != 0) {
                    record.status = StudyCaseStatus::Cancelled;
                    record.error = makeError(StudyErrorCode::Cancelled, "study.cancel",
                                             "cancelled before retry/refinement launch");
                }
                result.terminalError = makeError(StudyErrorCode::Cancelled, "study.cancel",
                                                 "cancellation observed before next launch");
                break;
            }

            const auto reservedBefore = result.checkpoint.usage;
            if (!reserveLaunch(result.checkpoint.usage, limits_, charge_, attemptRetry,
                               attemptRefinement)) {
                result.checkpoint.usage = reservedBefore;
                budgetStopped = true;
                result.terminalError = makeError(
                    StudyErrorCode::BudgetExceeded, "study.budget",
                    "total study budget cannot cover the next launch");
                if (record.attempts != 0) {
                    record.status = StudyCaseStatus::Failed;
                    record.error = *result.terminalError;
                }
                break;
            }

            const auto attempt = record.attempts + 1;
            StudyLaunch launch{record.studyCase.id, attempt, attemptRetry,
                               attemptRefinement, Clock::now()};
            if (charge_.wallTimeMilliseconds <=
                static_cast<std::uint64_t>(
                    std::chrono::milliseconds::max().count()))
                launch.reservationDeadline +=
                    std::chrono::milliseconds(charge_.wallTimeMilliseconds);
            StudyAttemptReceipt receipt{
                .caseId = record.studyCase.id,
                .launch = launch,
                .reserved = charge_};

            if (cancellation.cancelled()) {
                receipt.directive = StudyDirective::Cancel;
                receipt.error = makeError(StudyErrorCode::Cancelled, "study.cancel",
                                          "cancelled after budget reservation");
                result.receipts.push_back(receipt);
                record.status = StudyCaseStatus::Cancelled;
                record.error = receipt.error;
                result.terminalError = receipt.error;
                cancelled = true;
                break;
            }

            StudyAttemptResult attemptResult;
            try {
                attemptResult = executor(record.studyCase, launch, cancellation);
            } catch (const std::exception& error) {
                attemptResult.directive = StudyDirective::Fail;
                attemptResult.error = makeError(StudyErrorCode::ExecutorException,
                                                "executor", error.what());
            } catch (...) {
                attemptResult.directive = StudyDirective::Fail;
                attemptResult.error = makeError(StudyErrorCode::ExecutorException,
                                                "executor", "unknown executor exception");
            }
            if (cancellation.cancelled() &&
                attemptResult.directive != StudyDirective::Cancel) {
                attemptResult.directive = StudyDirective::Cancel;
                attemptResult.error = makeError(StudyErrorCode::Cancelled,
                                                "executor.cancellation",
                                                "cancellation observed after launch");
            }
            receipt.directive = attemptResult.directive;
            record.attempts = attempt;
            switch (attemptResult.directive) {
            case StudyDirective::Accept:
                record.objectives = std::move(attemptResult.objectives);
                record.constraints = std::move(attemptResult.constraints);
                record.status = StudyCaseStatus::Complete;
                record.error = {};
                break;
            case StudyDirective::Retry:
                if (retryLaunches >= limits_.retries ||
                    result.checkpoint.usage.retries >= limits_.retries) {
                    record.status = StudyCaseStatus::Failed;
                    record.error = makeError(StudyErrorCode::AttemptLimit,
                                             "case.retry",
                                             "retry limit exhausted");
                } else {
                    ++retryLaunches;
                    attemptRetry = true;
                    attemptRefinement = false;
                }
                break;
            case StudyDirective::Refine:
                if (refinementLaunches >= limits_.refinements ||
                    result.checkpoint.usage.refinements >= limits_.refinements) {
                    record.status = StudyCaseStatus::Failed;
                    record.error = makeError(StudyErrorCode::AttemptLimit,
                                             "case.refinement",
                                             "refinement limit exhausted");
                } else {
                    ++refinementLaunches;
                    attemptRetry = false;
                    attemptRefinement = true;
                }
                break;
            case StudyDirective::Fail:
                record.status = StudyCaseStatus::Failed;
                record.error = resultError(attemptResult, StudyErrorCode::ExecutionFailed,
                                           "executor", "executor reported failure");
                break;
            case StudyDirective::Cancel:
                record.status = StudyCaseStatus::Cancelled;
                record.error = resultError(attemptResult, StudyErrorCode::Cancelled,
                                           "executor.cancellation",
                                           "executor reported cancellation");
                result.terminalError = record.error;
                cancelled = true;
                break;
            }
            if (record.status != StudyCaseStatus::Pending) {
                receipt.error = record.error;
                result.receipts.push_back(std::move(receipt));
                break;
            }
            result.receipts.push_back(std::move(receipt));
        }
        if (cancelled || budgetStopped)
            break;
    }

    bool anyPending = false, anyComplete = false, anyFailed = false, anyCancelled = false;
    for (const auto& record : result.checkpoint.cases) {
        anyPending = anyPending || record.status == StudyCaseStatus::Pending;
        anyComplete = anyComplete || record.status == StudyCaseStatus::Complete;
        anyFailed = anyFailed || record.status == StudyCaseStatus::Failed;
        anyCancelled = anyCancelled || record.status == StudyCaseStatus::Cancelled;
    }
    if (cancelled || anyCancelled)
        result.status = StudyRunStatus::Cancelled;
    else if (!anyPending && anyComplete && !anyFailed)
        result.status = StudyRunStatus::Complete;
    else if (!anyPending && !anyComplete && anyFailed)
        result.status = StudyRunStatus::Failed;
    else
        result.status = StudyRunStatus::Partial;
    return result;
}

SearchInputError::SearchInputError(const std::string& path)
    : std::invalid_argument("prototype search: " + path), path_(path) {}

SearchResult searchTradeoffs(const SearchRequest& request,
                             std::span<const SearchCandidate> registered,
                             const SearchRefiner& refiner) {
    if (request.requiredConstraints.empty())
        throw SearchInputError("requiredConstraints");
    if (request.objectives.empty())
        throw SearchInputError("objectives");

    std::set<std::string> constraintIds;
    for (std::size_t i = 0; i < request.requiredConstraints.size(); ++i) {
        if (request.requiredConstraints[i].find_first_not_of(" \t\r\n") ==
                std::string::npos ||
            !constraintIds.insert(request.requiredConstraints[i]).second)
            throw SearchInputError("requiredConstraints[" + std::to_string(i) + "]");
    }
    std::set<std::string> objectiveIds;
    for (std::size_t i = 0; i < request.objectives.size(); ++i) {
        const auto& objective = request.objectives[i];
        if (objective.id.find_first_not_of(" \t\r\n") == std::string::npos ||
            objective.unit.find_first_not_of(" \t\r\n") == std::string::npos ||
            !objectiveIds.insert(objective.id).second)
            throw SearchInputError("objectives[" + std::to_string(i) + "]");
    }

    std::vector<SearchCandidate> candidates(registered.begin(), registered.end());
    std::set<std::string> candidateIds;
    for (std::size_t i = 0; i < candidates.size(); ++i) {
        if (candidates[i].id.find_first_not_of(" \t\r\n") == std::string::npos ||
            !candidateIds.insert(candidates[i].id).second)
            throw SearchInputError("candidates[" + std::to_string(i) + "].id");
    }

    SearchResult result;
    std::set<std::string> refinedParents;
    for (;;) {
        std::vector<FeasiblePoint> feasible;
        result.infeasible.clear();
        result.unresolved.clear();
        result.firstConstraint.reset();

        for (std::size_t c = 0; c < candidates.size(); ++c) {
            const auto& candidate = candidates[c];
            bool excluded = false;
            for (const auto& required : request.requiredConstraints) {
                std::size_t matches = 0;
                const ConstraintResult* constraint = nullptr;
                for (const auto& value : candidate.constraints)
                    if (value.id == required) {
                        ++matches;
                        constraint = &value;
                    }
                if (matches != 1) {
                    addUnresolved(result, candidate.id,
                                  "candidate.constraints." + required,
                                  matches == 0 ? "required constraint missing"
                                               : "required constraint duplicated");
                    excluded = true;
                    break;
                }
                if (!constraint->required) {
                    addUnresolved(result, candidate.id,
                                  "candidate.constraints." + required,
                                  "requested required constraint is marked optional");
                    excluded = true;
                    break;
                }
                if (constraint->execution != ConstraintExecution::Complete) {
                    addUnresolved(result, candidate.id,
                                  "candidate.constraints." + required,
                                  "required constraint execution is not complete");
                    excluded = true;
                    break;
                }
                if (constraint->state == ConstraintState::Fail) {
                    SearchConstraintRejection rejection{
                        candidate.id, required, constraint->state,
                        constraint->execution, constraint->diagnostic};
                    result.infeasible.push_back(rejection);
                    if (!result.firstConstraint)
                        result.firstConstraint = std::move(rejection);
                    excluded = true;
                    break;
                }
                if (constraint->state != ConstraintState::Pass) {
                    addUnresolved(result, candidate.id,
                                  "candidate.constraints." + required,
                                  "required constraint is unknown/inapplicable");
                    excluded = true;
                    break;
                }
            }
            if (excluded)
                continue;

            FeasiblePoint point;
            point.candidate = c;
            for (const auto& objective : request.objectives) {
                std::size_t matches = 0;
                const StudyObjectiveValue* value = nullptr;
                for (const auto& metric : candidate.objectives)
                    if (metric.metric == objective.id) {
                        ++matches;
                        value = &metric;
                    }
                if (matches != 1) {
                    addUnresolved(result, candidate.id,
                                  "candidate.objectives." + objective.id,
                                  matches == 0 ? "objective missing"
                                               : "objective duplicated");
                    excluded = true;
                    break;
                }
                if (value->unit != objective.unit) {
                    addUnresolved(result, candidate.id,
                                  "candidate.objectives." + objective.id + ".unit",
                                  "objective unit mismatch");
                    excluded = true;
                    break;
                }
                if (!std::isfinite(value->value)) {
                    addUnresolved(result, candidate.id,
                                  "candidate.objectives." + objective.id,
                                  "objective is not finite");
                    excluded = true;
                    break;
                }
                point.objectives.push_back(value->value);
            }
            if (!excluded)
                feasible.push_back(std::move(point));
        }

        std::vector<std::size_t> front;
        for (std::size_t i = 0; i < feasible.size(); ++i) {
            bool dominated = false;
            for (std::size_t j = 0; j < feasible.size() && !dominated; ++j)
                if (i != j &&
                    dominates(feasible[j].objectives, feasible[i].objectives,
                              request.objectives))
                    dominated = true;
            if (!dominated)
                front.push_back(feasible[i].candidate);
        }
        std::sort(front.begin(), front.end(), [&](std::size_t a, std::size_t b) {
            return candidates[a].id < candidates[b].id;
        });
        result.front.clear();
        for (const auto index : front)
            result.front.push_back(candidates[index].id);

        if (!refiner || result.refinements >= request.maxRefinements || front.empty())
            break;
        bool added = false;
        for (const auto index : front) {
            if (result.refinements >= request.maxRefinements)
                break;
            const auto& parent = candidates[index];
            if (!refinedParents.insert(parent.id).second)
                continue;
            auto children = refiner(parent);
            ++result.refinements;
            for (auto& child : children) {
                if (child.id.find_first_not_of(" \t\r\n") == std::string::npos ||
                    candidateIds.contains(child.id))
                    throw SearchInputError("refiner.children.id");
                candidateIds.insert(child.id);
                candidates.push_back(std::move(child));
                added = true;
            }
        }
        if (!added)
            break;
    }

    if (!result.front.empty() && result.unresolved.empty())
        result.status = SearchStatus::Enumerated;
    else if (result.front.empty() && !result.infeasible.empty() &&
             result.unresolved.empty())
        result.status = SearchStatus::Infeasible;
    else
        result.status = SearchStatus::Incomplete;
    return result;
}

} // namespace vehicle::prototype
