#include "vehicle/prototype_surrogate_admission.hpp"

#include <iostream>
#include <stdexcept>
#include <string>

namespace {
void require(bool ok, const char* message) {
    if (!ok)
        throw std::runtime_error(message);
}
} // namespace

int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    try {
        if (std::string(argv[1]) != "reject_unadmitted")
            throw std::invalid_argument("unknown case");

        const vehicle::prototype::SurrogateRequest request{
            "6f2f14e99e3b6cda0be4f3d0c96df22a90c652f770f3181e97cb554e109fdd5"};
        const auto missing =
            vehicle::prototype::surrogateAdmission(request, std::nullopt);
        require(!missing.proxyAdmitted && missing.verdict == "NO-GO" &&
                    !missing.reason.empty(),
                "missing admission card must reject with NO-GO");

        vehicle::prototype::SurrogateAdmissionCard emptyIdCard{"",
                                                               request.requestSha256};
        const auto emptyId =
            vehicle::prototype::surrogateAdmission(request, emptyIdCard);
        require(!emptyId.proxyAdmitted && emptyId.verdict == "NO-GO" &&
                    !emptyId.reason.empty(),
                "empty admission-card id must reject with NO-GO");

        vehicle::prototype::SurrogateAdmissionCard mismatchedCard{
            "other-request", "00000000000000000000000000000000"};
        const auto mismatched =
            vehicle::prototype::surrogateAdmission(request, mismatchedCard);
        require(!mismatched.proxyAdmitted && mismatched.verdict == "NO-GO" &&
                    !mismatched.reason.empty(),
                "unbound admission card must reject with NO-GO");
        std::cout << "reject_unadmitted passed\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
