#include "vehicle/prototype_aero.hpp"
#include "vehicle/common/sha256.hpp"
#include <cmath>
#include <functional>
#include <iomanip>
#include <iostream>
#include <limits>

namespace {
namespace p = vehicle::prototype;
namespace c = vehicle::component;
namespace f = vehicle::component_suspension;
using c::Vector3;
constexpr c::Tensor3 identity{1, 0, 0, 0, 1, 0, 0, 0, 1};
void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}
void near(double a, double b) {
    require(std::isfinite(a) && std::abs(a - b) <= 1e-10 * std::max(1., std::abs(b)), "actual=" + std::to_string(a) + " expected=" + std::to_string(b));
}
void near(const Vector3& a, const Vector3& b) {
    for (std::size_t i = 0; i < 3; ++i)
        near(a[i], b[i]);
}
void seal(p::AeroDefinition& d) {
    for (auto& node : d.nodes)
        for (auto& grid : node.grids)
            grid.historySha256 = vehicle::common::sha256(p::aeroHistoryBytes(grid.history));
}
p::AeroDefinition fixture(bool cell = false) {
    p::AeroDefinition d;
    d.schema = p::aeroSchema;
    d.modelId = "original-task17-fixture";
    d.version = "1";
    d.geometrySha256 = vehicle::common::sha256("task17 geometry");
    d.configurationSha256 = vehicle::common::sha256("task17 flow boundary");
    d.dataKind = p::AeroDataKind::AssumedFixture;
    d.qualityProfile = p::aeroFixtureProfile;
    d.units = "SI;m;rad;m/s;kg/m3;m2;m2/s;dimensionless";
    d.sourceBytes = "Original assumed DES036 W/I/G/C numerical fixture; no real CFD or scientific approval";
    auto& s = d.source;
    s.source = c::Source::Assumed;
    s.sourceReference = "inline:DES036-task17";
    s.sourceHash = vehicle::common::sha256(d.sourceBytes);
    s.applicableIdentity = d.modelId;
    s.sourceVersion = d.version;
    s.originalUnits = s.siUnits = d.units;
    s.conversionReference = "explicit source to B rotation";
    s.frame = "explicit_RH_source";
    s.referencePoint = "Q";
    s.quantityDefinition = "air on sprung body at fixed Q from O";
    s.extractionDate = "2026-11-10";
    s.licenseStatus = "original assumed fixture";
    s.uncertainty = "missing";
    s.domainReference = "DES036-fixture-only-1";
    d.densityKgM3 = 1.2;
    d.kinematicViscosityM2S = 1.5e-5;
    d.areaM2 = 2;
    d.lengthM = 2;
    d.sourceToBody = cell ? identity : c::Tensor3{1, 0, 0, 0, -1, 0, 0, 0, -1};
    d.sourceOriginBodyM = Vector3{};
    d.referencePointSourceM = Vector3{.5, .2, -.8};
    d.referencePointId = "Q";
    d.heightPointBodyM = Vector3{0, 0, .2};
    d.heightPointId = "D";
    d.maxReducedAngularRate = .02;
    d.axes = cell ? std::array<std::vector<double>, 6>{{{10, 20}, {-.1, .1}, {.15, .25}, {-.02, .02}, {-.02, .02}, {0}}}
                  : std::array<std::vector<double>, 6>{{{20}, {0}, {.2}, {0}, {0}, {0}}};
    std::size_t count = cell ? 32 : 1;
    constexpr p::AeroSix base{-.4, .02, -.1, .001, -.002, .003};
    constexpr std::array<p::AeroSix, 5> deltas{{{-.02, .004, -.01, .0002, .0003, -.0004}, {.01, .02, .004, .002, -.001, .003}, {.005, -.002, .02, -.0003, .0005, -.0002}, {-.01, .003, -.015, .0001, .004, .0006}, {.002, -.005, .006, .003, .0002, -.0008}}};
    for (std::size_t n = 0; n < count; ++n) {
        p::AeroNode node;
        node.id = "node" + std::to_string(n);
        std::size_t index = n;
        for (std::size_t a = 6; a-- > 0;) {
            node.condition[a] = d.axes[a][index % d.axes[a].size()];
            index /= d.axes[a].size();
        }
        p::AeroSix coefficients{-.5, .1, .2, .02, -.03, .04};
        if (cell) {
            coefficients = base;
            for (std::size_t a = 0; a < 5; ++a)
                if (node.condition[a] == d.axes[a].back())
                    for (std::size_t j = 0; j < 6; ++j)
                        coefficients[j] += deltas[a][j];
        }
        for (std::size_t g = 0; g < 3; ++g) {
            auto& grid = node.grids[g];
            grid.id = node.id + "/grid" + std::to_string(g);
            grid.familyId = node.id + "/family";
            grid.configurationSha256 = d.configurationSha256;
            grid.cellSizeM = .04 / std::pow(2., static_cast<double>(g));
            for (unsigned k = 1; k <= 2000; ++k)
                grid.history.push_back({k, p::AeroSix{k <= 50 ? .01 : 1e-7, k <= 50 ? .01 : 1e-7, k <= 50 ? .01 : 1e-7, k <= 50 ? .01 : 1e-7, k <= 50 ? .01 : 1e-7, k <= 50 ? .01 : 1e-7}, coefficients, 1., 1e-5});
        }
        d.nodes.push_back(std::move(node));
    }
    seal(d);
    return d;
}
f::FullKinematics motion() {
    f::FullKinematics k;
    k.bodyToWorld = identity;
    k.S.positionWorldM = {0, 0, .5};
    k.G.positionWorldM = {.1, 0, .6};
    k.O.linearVelocityWorldMps = {3.01, 1.005, .2};
    k.S.linearVelocityWorldMps = {3, 1, .2};
    k.G.linearVelocityWorldMps = {2.998, 1.002, .19};
    k.body.velocityWorldRadS = {.01, -.02, .03};
    return k;
}
p::AeroEnvironment environment(const p::AeroDefinition& d) {
    return {"current-stage", d.geometrySha256, Vector3{-17, 1.005 + (.03 * .5 - .01 * .8), .2 + (.01 * -.2 - -.02 * .5)}, Vector3{}, Vector3{0, 0, 1}, 1.2, 1.5e-5};
}
void rejects(const std::function<void()>& action, p::AeroErrorCode expected, const std::string& label) {
    try {
        action();
    } catch (const p::AeroError& e) {
        require(e.code() == expected, label + ": wrong typed error: " + e.what());
        std::cout << label << " rejected code=" << static_cast<int>(e.code()) << " path=" << e.path() << '\n';
        return;
    }
    throw std::runtime_error(label + ": unexpectedly admitted");
}
void transformEvaluation() {
    const auto d = fixture();
    const p::PrototypeAero map(d);
    const auto result = map.evaluate(motion(), environment(d));
    near(result.pointBodyM, {.5, -.2, .8});
    near(result.forceBodyN, {-240, -48, -96});
    near(result.momentAtPointBodyNm, {19.2, 28.8, -38.4});
    near(result.momentAtSprungBodyNm, {52.8, 4.8, -110.4});
    near(result.momentAtTotalCgBodyNm, {48, 19.2, -105.6});
    near(result.pointVelocityWorldMps, {3, 1.012, .208});
    near(result.bodyPowerW, -790.08);
    near(result.airReferencePowerW, -4801.536);
    near(result.windTranslationPowerW, 4011.456);
    near(result.totalCgSlipPowerW, -1.152);
    std::cout << "assumed evaluation only force=-240,-48,-96 momentQ=19.2,28.8,-38.4 power=" << result.bodyPowerW << " air=" << result.airReferencePowerW << " wind=" << result.windTranslationPowerW << " G-slip=" << result.totalCgSlipPowerW << '\n';
}
void rejectUnconverged() {
    const auto base = fixture();
    using Mutate = std::function<void(p::AeroDefinition&)>;
    struct Case {
        const char* name;
        p::AeroErrorCode code;
        Mutate change;
        bool reseal = true;
    };
    const std::vector<Case> cases{
        {"iterationfail_grid_small", p::AeroErrorCode::IterationNotEstablished, [](auto& d) { (*d.nodes[0].grids[0].history.back().outerInitialResidual)[0] = .1; }},
        {"checkpoint_drift", p::AeroErrorCode::IterationNotEstablished, [](auto& d) {for(auto& row:d.nodes[0].grids[0].history)if(row.iteration>1000)(*row.coefficients)[0]+=.01; }},
        {"zero_mean_moment_oscillation", p::AeroErrorCode::IterationNotEstablished, [](auto& d) {for(auto& row:d.nodes[0].grids[0].history)(*row.coefficients)[3]=row.iteration%2?1e-4:-1e-4; }},
        {"truncated_history", p::AeroErrorCode::IterationNotEstablished, [](auto& d) { d.nodes[0].grids[2].history.resize(1000); }},
        {"missing_component", p::AeroErrorCode::IterationNotEstablished, [](auto& d) { d.nodes[0].grids[0].history[100].coefficients.reset(); }},
        {"missing_residual", p::AeroErrorCode::IterationNotEstablished, [](auto& d) { d.nodes[0].grids[0].history[100].outerInitialResidual.reset(); }},
        {"mass_imbalance", p::AeroErrorCode::IterationNotEstablished, [](auto& d) { d.nodes[0].grids[0].history.back().netBoundaryKgS = .1; }},
        {"nearzero_moment_grid_2p5_percent", p::AeroErrorCode::GridNotQualified, [](auto& d) {for(std::size_t g=0;g<3;++g)for(auto& row:d.nodes[0].grids[g].history)(*row.coefficients)[3]=g==0?.001:g==1?.00025:0; }},
        {"mixed_grid_configuration", p::AeroErrorCode::GridNotQualified, [](auto& d) { d.nodes[0].grids[2].configurationSha256 = vehicle::common::sha256("other"); }},
        {"real_cfd_profile_unapproved", p::AeroErrorCode::QualityProfileUnapproved, [](auto& d) {d.dataKind=p::AeroDataKind::RealCfd;d.source.source=c::Source::Estimated; }},
        {"source_hash_mismatch", p::AeroErrorCode::HashMismatch, [](auto& d) { d.sourceBytes += "tampered"; }, false},
        {"history_hash_mismatch", p::AeroErrorCode::HashMismatch, [](auto& d) { (*d.nodes[0].grids[0].history[50].coefficients)[1] += .00001; }, false},
        {"reflection", p::AeroErrorCode::InvalidFrame, [](auto& d) { (*d.sourceToBody)[0] = -1; }},
        {"wrong_units", p::AeroErrorCode::InvalidUnits, [](auto& d) { d.units = "degrees"; }},
        {"missing_reference", p::AeroErrorCode::MissingData, [](auto& d) { d.referencePointSourceM.reset(); }},
        {"missing_provenance", p::AeroErrorCode::MissingData, [](auto& d) { d.source.licenseStatus.clear(); }}};
    for (const auto& test : cases) {
        auto d = base;
        test.change(d);
        if (test.reseal)
            seal(d);
        rejects([&] { p::PrototypeAero map(d); }, test.code, test.name);
    }
}
void cellDomain() {
    auto d = fixture(true);
    const p::PrototypeAero map(d);
    auto k = motion();
    k.O.linearVelocityWorldMps = {15, 0, 0};
    k.body.velocityWorldRadS = {0, 0, 0};
    auto env = environment(d);
    env.uniformWindWorldMps = Vector3{};
    const auto result = map.evaluate(k, env);
    near(result.forceBodyN, {-109.755, 8.1, -26.325});
    near(result.momentAtPointBodyNm, {1.89, 0, 2.214});
    constexpr p::AeroSix speedDerivative{-15.174, 1.188, -3.78, .2628, .0162, .2736};
    constexpr p::AeroSix betaDerivative{13.5, 27, 5.4, 5.4, -2.7, 8.1};
    for (std::size_t j = 0; j < 6; ++j) {
        near(result.wrenchJacobianCondition[6 * j], speedDerivative[j]);
        near(result.wrenchJacobianCondition[6 * j + 1], betaDerivative[j]);
        near(result.wrenchJacobianRelativeWindBody[3 * j], speedDerivative[j]);
        near(result.wrenchJacobianRelativeWindBody[3 * j + 1], betaDerivative[j] / 15);
    }
    require(result.nodeIds.size() == 32, "full five-dimensional cell must use 32 corners");
    near(result.bodyPowerJacobianCondition[0], -227.61);
    near(result.bodyPowerJacobianCondition[1], 202.5);
    near(result.bodyPowerJacobianPointVelocityBody, {-109.755, 8.1, -26.325});
    k.O.linearVelocityWorldMps = {20.000001, 0, 0};
    rejects([&] { map.evaluate(k, env); }, p::AeroErrorCode::OutsideCell, "speed outside");
    k.O.linearVelocityWorldMps = {15, 0, 0};
    k.O.positionWorldM[2] = .050001;
    rejects([&] { map.evaluate(k, env); }, p::AeroErrorCode::OutsideCell, "height outside");
    k.O.positionWorldM[2] = 0;
    k.O.linearVelocityWorldMps[2] = .001;
    rejects([&] { map.evaluate(k, env); }, p::AeroErrorCode::UnsupportedAttitude, "fixed alpha");
    d.nodes.pop_back();
    rejects([&] { p::PrototypeAero incomplete(d); }, p::AeroErrorCode::OutsideCell, "missing corner");
    std::cout << "32-corner midpoint force=" << result.forceBodyN[0] << "," << result.forceBodyN[1] << "," << result.forceBodyN[2] << '\n';
}
void identityTest() {
    auto d = fixture();
    const p::PrototypeAero a(d);
    const p::PrototypeAero b(d);
    require(a.configurationSha256() == b.configurationSha256(), "same semantic model identity");
    (*d.referencePointSourceM)[0] += .1;
    const p::PrototypeAero c(d);
    require(a.configurationSha256() != c.configurationSha256(), "reference point must change model hash");
    d.nodes.clear();
    near(a.evaluate(motion(), environment(a.definition())).bodyPowerW, -790.08);
    auto env = environment(a.definition());
    env.geometrySha256 = vehicle::common::sha256("foreign");
    rejects([&] { a.evaluate(motion(), env); }, p::AeroErrorCode::IdentityMismatch, "stage geometry mismatch");
    env = environment(a.definition());
    env.densityKgM3 = 1.;
    rejects([&] { a.evaluate(motion(), env); }, p::AeroErrorCode::UnsupportedAir, "density mismatch");
    std::cout << "immutable identity=" << a.configurationSha256() << '\n';
}
} // namespace
int main(int argc, char** argv) {
    std::cout << std::setprecision(17);
    try {
        require(argc == 2, "one selector required");
        const std::string selector = argv[1];
        if (selector == "transform_evaluation")
            transformEvaluation();
        else if (selector == "reject_unconverged")
            rejectUnconverged();
        else if (selector == "cell_domain")
            cellDomain();
        else if (selector == "identity")
            identityTest();
        else
            return 2;
        std::cout << "PASS " << selector << "; numerical assumed fixture; runtime binding pending\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "FAIL " << e.what() << '\n';
        return 1;
    }
}
