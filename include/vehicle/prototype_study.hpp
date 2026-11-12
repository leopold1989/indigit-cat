#pragma once

#include "vehicle/prototype_constraints.hpp"

#include <atomic>
#include <chrono>
#include <cstdint>
#include <functional>
#include <memory>
#include <optional>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

// REQ-038 study scheduling and deterministic trade-off search. The study owns
// accounting across resumes; the single-use design-space expansion is only an
// enumeration input. Results prove bounded execution, not scientific validity.
namespace vehicle::prototype {

inline constexpr std::string_view prototypeStudySchema = "prototype-study-checkpoint-1";

enum class StudyCaseStatus { Pending,
                             Complete,
                             Failed,
                             Cancelled };
enum class StudyRunStatus { Complete,
                            Partial,
                            Failed,
                            Cancelled };
enum class StudyDirective { Accept,
                            Retry,
                            Refine,
                            Fail,
                            Cancel };
enum class StudyErrorCode {
    None,
    InvalidInput,
    CheckpointMismatch,
    BudgetExceeded,
    AttemptLimit,
    ExecutionFailed,
    ExecutorException,
    Cancelled
};

struct StudyError {
    StudyErrorCode code = StudyErrorCode::None;
    std::string path, diagnostic;
    bool operator==(const StudyError&) const = default;
};

struct StudyCharge {
    // Conservative maximum reserved before each launch. The executor must stay
    // within this estimate and terminate its child at the launch deadline.
    std::uint64_t evaluations = 1;
    std::uint64_t modelCalls = 1;
    std::uint64_t diskBytes = 0;
    std::uint64_t wallTimeMilliseconds = 0;
};

struct StudyLimits {
    std::uint64_t evaluations = 0;
    std::uint64_t modelCalls = 0;
    std::uint64_t retries = 0;
    std::uint64_t refinements = 0;
    std::uint64_t diskBytes = 0;
    std::uint64_t wallTimeMilliseconds = 0;
};

struct StudyUsage {
    std::uint64_t evaluations = 0;
    std::uint64_t modelCalls = 0;
    std::uint64_t retries = 0;
    std::uint64_t refinements = 0;
    std::uint64_t diskBytes = 0;
    std::uint64_t wallTimeMilliseconds = 0;
    bool operator==(const StudyUsage&) const = default;
};

struct StudyCandidate {
    std::string id;
};

struct StudyScenario {
    std::string id;
};

struct StudyUncertaintySample {
    std::string id;
};

struct StudyMatrix {
    std::vector<StudyCandidate> candidates;
    std::vector<StudyScenario> scenarios;
    std::vector<StudyUncertaintySample> samples;
};

struct StudyCase {
    std::string id;
    std::string candidateId;
    std::string scenarioId;
    std::string sampleId;
    std::size_t candidateIndex = 0;
    std::size_t scenarioIndex = 0;
    std::size_t sampleIndex = 0;
    StudyCharge charge;
};

struct StudyLaunch {
    std::string caseId;
    std::size_t attempt = 1;
    bool retry = false;
    bool refinement = false;
    std::chrono::steady_clock::time_point reservationDeadline;
};

struct StudyObjectiveValue {
    std::string metric, unit;
    double value = 0;
};

struct StudyAttemptResult {
    StudyDirective directive = StudyDirective::Accept;
    std::vector<StudyObjectiveValue> objectives;
    std::vector<ConstraintResult> constraints;
    StudyError error;
    std::string diagnostic;
};

class StudyCancellation final {
  public:
    StudyCancellation();
    void cancel() noexcept;
    bool cancelled() const noexcept;

  private:
    std::shared_ptr<std::atomic<bool>> cancelled_;
};

using StudyExecutor = std::function<StudyAttemptResult(
    const StudyCase&, const StudyLaunch&, StudyCancellation&)>;

struct StudyAttemptReceipt {
    std::string caseId;
    StudyLaunch launch;
    StudyCharge reserved;
    StudyDirective directive = StudyDirective::Accept;
    StudyError error;
};

struct StudyCaseRecord {
    StudyCase studyCase;
    StudyCaseStatus status = StudyCaseStatus::Pending;
    std::vector<StudyObjectiveValue> objectives;
    std::vector<ConstraintResult> constraints;
    StudyError error;
    std::size_t attempts = 0;
};

struct StudyCheckpoint {
    std::string schema, studyId;
    StudyUsage usage;
    std::vector<StudyCaseRecord> cases;
};

struct StudyRunResult {
    StudyRunStatus status = StudyRunStatus::Partial;
    StudyCheckpoint checkpoint;
    std::vector<StudyAttemptReceipt> receipts;
    std::optional<StudyError> terminalError;
};

class StudyConfigurationError final : public std::invalid_argument {
  public:
    StudyConfigurationError(StudyErrorCode code, std::string path, std::string diagnostic);
    StudyErrorCode code() const noexcept { return code_; }
    const std::string& path() const noexcept { return path_; }

  private:
    StudyErrorCode code_;
    std::string path_;
};

class PrototypeStudy final {
  public:
    PrototypeStudy(StudyMatrix matrix, StudyCharge charge, StudyLimits limits, std::uint64_t seed);
    const std::string& id() const noexcept { return id_; }
    const std::vector<StudyCase>& cases() const noexcept { return cases_; }
    StudyCheckpoint initialCheckpoint() const;
    // A checkpoint is accepted only for this exact study. Its usage is copied,
    // never reset; terminal cases are not launched again.
    StudyRunResult run(const StudyExecutor& executor, StudyCancellation& cancellation,
                       const StudyCheckpoint* resume = nullptr) const;

  private:
    StudyCheckpoint checkpoint(const StudyUsage&, std::vector<StudyCaseRecord>) const;
    std::string id_;
    StudyCharge charge_;
    StudyLimits limits_;
    std::vector<StudyCase> cases_;
};

enum class SearchStatus { Enumerated,
                          Incomplete,
                          Infeasible };

struct SearchObjective {
    std::string id, unit;
    TargetDirection direction = TargetDirection::Minimize;
};

struct SearchCandidate {
    std::string id;
    std::vector<StudyObjectiveValue> objectives;
    std::vector<ConstraintResult> constraints;
};

struct SearchConstraintRejection {
    std::string candidateId, constraintId;
    ConstraintState state = ConstraintState::Unknown;
    ConstraintExecution execution = ConstraintExecution::Failed;
    std::string diagnostic;
};

struct SearchUnresolved {
    std::string candidateId, path, diagnostic;
};

struct SearchRequest {
    std::vector<std::string> requiredConstraints;
    std::vector<SearchObjective> objectives;
    std::size_t maxRefinements = 0;
};

struct SearchResult {
    SearchStatus status = SearchStatus::Incomplete;
    std::vector<std::string> front;
    std::vector<SearchConstraintRejection> infeasible;
    std::vector<SearchUnresolved> unresolved;
    std::optional<SearchConstraintRejection> firstConstraint;
    std::size_t refinements = 0;
};

using SearchRefiner = std::function<std::vector<SearchCandidate>(const SearchCandidate&)>;

class SearchInputError final : public std::invalid_argument {
  public:
    explicit SearchInputError(const std::string& path);
    const std::string& path() const noexcept { return path_; }

  private:
    std::string path_;
};

// Candidates are enumerated in registration order; each expansion first
// filters constraints and unresolved required data, then computes the exact
// non-dominated set. Refinement calls are bounded by request.maxRefinements;
// the result is not a global-optimum claim outside this enumerated surface.
SearchResult searchTradeoffs(const SearchRequest&, std::span<const SearchCandidate>,
                             const SearchRefiner& refiner = {});

} // namespace vehicle::prototype
