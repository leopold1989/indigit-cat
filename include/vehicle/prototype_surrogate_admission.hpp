#pragma once

#include <optional>
#include <string>

namespace vehicle::prototype {

struct SurrogateRequest {
    std::string requestSha256;
};

struct SurrogateAdmissionCard {
    std::string id;
    std::string requestSha256;
};

struct SurrogateAdmissionDecision {
    bool proxyAdmitted{};
    std::string verdict;
    std::string reason;
};

// Source-plan task 30 failure gate: binding is necessary and assumed only.
// This is not a trained model and creates no confidence interval.
[[nodiscard]] SurrogateAdmissionDecision surrogateAdmission(
    const SurrogateRequest& request,
    const std::optional<SurrogateAdmissionCard>& card);

} // namespace vehicle::prototype
