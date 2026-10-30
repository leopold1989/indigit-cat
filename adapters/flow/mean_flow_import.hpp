#pragma once
#include <cstddef>
#include <filesystem>
#include <optional>
#include <string>
#include <vector>

namespace vehicle::flow_io {
struct Point2 {
    double x, z;
}; // source coordinates, m; X downstream, Z up
struct Velocity2 {
    double u, w;
}; // source X/Z components, m/s
// Immutable, validated rectangular grid. Direct construction is an assumed
// software fixture; measured admission is exclusively loadMeanFlow().
class MeanFlow {
  public:
    MeanFlow(std::vector<double> x, std::vector<double> z, std::vector<double> u,
             std::vector<double> w, std::vector<bool> valid, double yM = 0);
    const std::vector<double> x, z, u, w; // x-fast: iz*x.size()+ix
    const std::vector<bool> valid;
    const double yM;
    const std::string sourceMember, sourceHash, sourceId, bodyIdentity, packageHash;
    const bool sourceBytesVerified;
    const double minSpacing, maxSpeed;

  private:
    MeanFlow(std::vector<double>, std::vector<double>, std::vector<double>,
             std::vector<double>, std::vector<bool>, double, std::string,
             std::string, std::string, std::string, bool);
    friend MeanFlow loadMeanFlow(const std::filesystem::path&);
};
enum class TraceStatus { Complete,
                         OutsideDomain,
                         Masked,
                         BudgetExceeded };
struct TraceResult {
    std::vector<Point2> points;
    double elapsedS = 0;
    TraceStatus status = TraceStatus::Complete;
    std::vector<double> timesS; // one actual elapsed time per point, starting at 0 s
};
MeanFlow loadMeanFlow(const std::filesystem::path&);
std::optional<Velocity2> sample(const MeanFlow&, Point2);
TraceResult trace(const MeanFlow&, Point2, double durationS, std::size_t maxSteps = 2048);
} // namespace vehicle::flow_io
