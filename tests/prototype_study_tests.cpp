#include "vehicle/prototype_study.hpp"

#include <iostream>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <tuple>
#include <utility>

namespace {
using namespace vehicle::prototype;

void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}

ConstraintResult passed(std::string id) {
    return {std::move(id), ConstraintState::Pass, ConstraintExecution::Complete, ConstraintIssue::None, "", true, false, {}, {}};
}

StudyAttemptResult accepted() {
    StudyAttemptResult result;
    result.objectives = {{"power", "W", 1000}, {"mass", "kg", 1200}};
    result.constraints = {passed("power"), passed("mass")};
    return result;
}

void budgetCancelResume() {
    StudyMatrix matrix;
    matrix.candidates = {{"light"}, {"heavy"}};
    matrix.scenarios = {{"flat"}, {"grade"}};
    matrix.samples = {{"nominal"}, {"edge"}};
    const StudyCharge charge{1, 2, 128, 7};
    const StudyLimits limits{64, 128, 8, 8, 8192, 448};
    const PrototypeStudy study(matrix, charge, limits, 42);

    require(study.cases().size() == 8, "candidate x scenario x sample enumeration");
    std::set<std::string> ids;
    std::set<std::tuple<std::string, std::string, std::string>> tuples;
    for (const auto& value : study.cases()) {
        require(ids.insert(value.id).second && value.id.size() == 64,
                "case IDs must be independent and deterministic");
        require(tuples.emplace(value.candidateId, value.scenarioId, value.sampleId).second,
                "case triples must be unique");
    }

    const auto& retryCase = study.cases()[0];
    const auto& cancelCase = study.cases()[2];
    const auto& refineCase = study.cases()[7];
    std::map<std::string, std::size_t> launches;
    std::map<std::string, std::size_t> acceptedCases;
    StudyExecutor executor = [&](const StudyCase& value, const StudyLaunch& launch,
                                 StudyCancellation& cancellation) {
        ++launches[value.id];
        if (value.id == retryCase.id && launch.attempt == 1)
            return StudyAttemptResult{StudyDirective::Retry};
        if (value.id == cancelCase.id) {
            cancellation.cancel();
            return StudyAttemptResult{StudyDirective::Cancel};
        }
        if (value.id == refineCase.id && launch.attempt == 1)
            return StudyAttemptResult{StudyDirective::Refine};
        ++acceptedCases[value.id];
        return accepted();
    };

    StudyCancellation firstCancellation;
    auto partial = study.run(executor, firstCancellation);
    require(partial.status == StudyRunStatus::Cancelled,
            "cancel run must remain explicitly cancelled/partial");
    require(partial.checkpoint.usage.evaluations == 4,
            "retry and cancelled launch are both charged before launch");
    require(partial.checkpoint.usage.retries == 1,
            "retry reservations persist");
    require(partial.checkpoint.usage.modelCalls == 8 &&
                partial.checkpoint.usage.diskBytes == 512 &&
                partial.checkpoint.usage.wallTimeMilliseconds == 28,
            "model, disk and time reservations persist");
    require(partial.checkpoint.cases[0].status == StudyCaseStatus::Complete,
            "retried case has one terminal completion");
    require(partial.checkpoint.cases[2].status == StudyCaseStatus::Cancelled &&
                partial.checkpoint.cases[2].error.code == StudyErrorCode::Cancelled,
            "cancelled case retains its own error");
    bool cancelReceipt = false;
    for (const auto& receipt : partial.receipts)
        cancelReceipt = cancelReceipt ||
                        (receipt.caseId == cancelCase.id &&
                         receipt.directive == StudyDirective::Cancel &&
                         receipt.reserved.evaluations == 1);
    require(cancelReceipt, "cancel leaves a charged launch receipt");
    require(acceptedCases[retryCase.id] == 1,
            "a retry cannot commit the same case twice");

    const auto persisted = partial.checkpoint.usage;
    StudyCancellation resumeCancellation;
    auto resumed = study.run(executor, resumeCancellation, &partial.checkpoint);
    require(resumed.status != StudyRunStatus::Complete,
            "a run containing a terminal cancellation cannot be relabelled complete");
    require(resumed.checkpoint.usage.evaluations > persisted.evaluations &&
                resumed.checkpoint.usage.diskBytes > persisted.diskBytes &&
                resumed.checkpoint.usage.wallTimeMilliseconds >
                    persisted.wallTimeMilliseconds,
            "resume continues from, rather than resets, the persistent budget");
    require(launches[retryCase.id] == 2 && launches[cancelCase.id] == 1,
            "idempotent resume skips terminal cases");
    require(resumed.checkpoint.usage.refinements == 1,
            "refinement reservation persists");
    require(acceptedCases[refineCase.id] == 1 &&
                acceptedCases[retryCase.id] == 1,
            "refined and retried cases each commit once");

    const auto beforeIdempotentResume = resumed.checkpoint.usage;
    const auto launchesBeforeIdempotentResume = launches;
    StudyCancellation repeatedCancellation;
    auto repeated = study.run(executor, repeatedCancellation, &resumed.checkpoint);
    require(repeated.checkpoint.usage == beforeIdempotentResume &&
                launches == launchesBeforeIdempotentResume,
            "repeated resume has no duplicate launches or budget reset");
    require(repeated.status == StudyRunStatus::Cancelled &&
                repeated.checkpoint.cases[2].status == StudyCaseStatus::Cancelled,
            "terminal cancelled state remains terminal");
    for (const auto& record : repeated.checkpoint.cases)
        if (record.status == StudyCaseStatus::Complete)
            require(acceptedCases[record.studyCase.id] == 1,
                    "same completed case commits once");
    require(repeated.checkpoint.usage.evaluations ==
                launches[retryCase.id] + launches[cancelCase.id] + 7,
            "all retry/refinement/model launches consume the persistent counter");

    StudyMatrix boundedMatrix;
    boundedMatrix.candidates = {{"one"}, {"two"}};
    boundedMatrix.scenarios = {{"flat"}};
    boundedMatrix.samples = {{"nominal"}};
    const StudyLimits oneLaunch{1, 2, 0, 0, 128, 7};
    const PrototypeStudy bounded(boundedMatrix, charge, oneLaunch, 9);
    std::size_t boundedLaunches = 0;
    StudyExecutor boundedExecutor =
        [&](const StudyCase&, const StudyLaunch&, StudyCancellation&) {
            ++boundedLaunches;
            return accepted();
        };
    StudyCancellation boundedCancellation;
    auto exhausted = bounded.run(boundedExecutor, boundedCancellation);
    require(exhausted.status == StudyRunStatus::Partial &&
                exhausted.terminalError &&
                exhausted.terminalError->code == StudyErrorCode::BudgetExceeded,
            "budget exhaustion must leave a partial study");
    require(exhausted.checkpoint.usage.evaluations == 1 && boundedLaunches == 1,
            "an over-budget case is not launched");
    StudyCancellation exhaustedResume;
    auto stillExhausted =
        bounded.run(boundedExecutor, exhaustedResume, &exhausted.checkpoint);
    require(stillExhausted.checkpoint.usage == exhausted.checkpoint.usage &&
                boundedLaunches == 1 && stillExhausted.status != StudyRunStatus::Complete,
            "resume cannot reset an exhausted total budget");

    StudyMatrix failedMatrix;
    failedMatrix.candidates = {{"failed"}};
    failedMatrix.scenarios = {{"flat"}};
    failedMatrix.samples = {{"nominal"}};
    const PrototypeStudy failedStudy(failedMatrix, charge, limits, 10);
    StudyCancellation failedCancellation;
    auto failed = failedStudy.run(
        [](const StudyCase&, const StudyLaunch&, StudyCancellation&) {
            StudyAttemptResult value;
            value.directive = StudyDirective::Fail;
            value.error = {StudyErrorCode::ExecutionFailed, "case.executor",
                           "deliberate terminal failure"};
            return value;
        },
        failedCancellation);
    require(failed.status == StudyRunStatus::Failed &&
                failed.checkpoint.cases.front().status == StudyCaseStatus::Failed,
            "failed case remains independently terminal");
    StudyCancellation failedResumeCancellation;
    auto failedResume = failedStudy.run(
        [](const StudyCase&, const StudyLaunch&, StudyCancellation&) -> StudyAttemptResult {
            throw std::runtime_error("failed case must not launch again");
        },
        failedResumeCancellation, &failed.checkpoint);
    require(failedResume.status == StudyRunStatus::Failed &&
                failedResume.receipts.empty() &&
                failedResume.checkpoint.usage == failed.checkpoint.usage,
            "terminal failure cannot become complete on resume");

    std::cout << "persistent_usage evaluations="
              << repeated.checkpoint.usage.evaluations
              << " model_calls=" << repeated.checkpoint.usage.modelCalls
              << " retries=" << repeated.checkpoint.usage.retries
              << " refinements=" << repeated.checkpoint.usage.refinements
              << " disk_bytes=" << repeated.checkpoint.usage.diskBytes
              << " wall_ms=" << repeated.checkpoint.usage.wallTimeMilliseconds
              << " terminal_status=" << static_cast<int>(repeated.status) << '\n';
}

} // namespace

int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    try {
        const std::string name = argv[1];
        if (name == "budget_cancel_resume")
            budgetCancelResume();
        else
            return 2;
        std::cout << "prototype_study." << name << " passed\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
