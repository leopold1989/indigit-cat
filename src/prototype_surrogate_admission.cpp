#include "vehicle/prototype_surrogate_admission.hpp"

#include <string_view>
#include <utility>

namespace vehicle::prototype {
namespace {

bool hasVisibleBytes(std::string_view value) {
    return value.find_first_not_of(" \t\r\n") != std::string_view::npos;
}

SurrogateAdmissionDecision noGo(std::string reason) {
    return {false, "NO-GO", std::move(reason)};
}

} // namespace

SurrogateAdmissionDecision surrogateAdmission(
    const SurrogateRequest& request,
    const std::optional<SurrogateAdmissionCard>& card) {
    if (!hasVisibleBytes(request.requestSha256))
        return noGo("empty surrogate request hash");
    if (!card)
        return noGo("missing surrogate admission card");
    if (!hasVisibleBytes(card->id))
        return noGo("empty surrogate admission card id");
    if (card->requestSha256 != request.requestSha256)
        return noGo("admission card does not bind the surrogate request hash");
    return {true, "GO", "assumed admission card request-hash binding matched"};
}

} // namespace vehicle::prototype
