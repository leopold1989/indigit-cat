#include "../adapters/aero/aero_import.hpp"

#include <cmath>
#include <functional>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace {
using namespace vehicle::aero;

void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}

void near(double actual, double expected, double tolerance, double scale, const std::string& message) {
    const double error = std::abs(actual - expected) / std::max(scale, std::abs(expected));
    require(std::isfinite(actual) && error <= tolerance,
            message + ": actual=" + std::to_string(actual) + " expected=" + std::to_string(expected));
}

template <class Exception, class F>
void throws(F action, const std::string& message) {
    try {
        action();
    } catch (const Exception&) {
        return;
    }
    throw std::runtime_error("expected exception: " + message);
}

struct Node {
    double cx, cy, cz, cmx, cmy, cmz;
};

// Physical coefficient field written once, in body frame (X fwd, Y left, Z up).
Node bodyField(double speed, double beta, double ride) {
    return {-0.30 + 0.001 * speed + 0.05 * beta * beta, -1.7 * beta + 0.02 * ride,
            -0.10 + 0.4 * ride + 0.03 * beta, 0.05 * beta + 0.01, 0.02 + 0.1 * ride, -0.3 * beta + 0.004};
}

std::string header(std::string_view frame, std::string_view units, const std::string& betaAxis,
                   const std::string& betaValid, const std::string& refPoint) {
    std::ostringstream out;
    out << "schema=aeromap-1\n";
    if (!units.empty())
        out << "units=" << units << '\n';
    out << "frame=" << frame << "\norigin=CG\ncoefficient_definition=signed_force_on_vehicle\n"
        << "reference_area_m2=2.2\nreference_length_m=2.85\nmoment_reference_point_m=" << refPoint << '\n'
        << "speed_axis_m_s=10,30,50\nbeta_axis_rad=" << betaAxis << "\nride_height_axis_m=0.1,0.15\n"
        << "speed_valid_m_s=10,50\nbeta_valid_rad=" << betaValid << "\nride_height_valid_m=0.1,0.15\n"
        << "pitch_valid_rad=0,0\nroll_valid_rad=0,0\nprovenance=assumed\n"
        << "source_reference=test fixture\nquality_evidence_reference=none\nhash_algorithm=fnv1a64\n"
        << "[table]\nspeed_m_s,beta_rad,ride_height_m,Cx,Cy,Cz,CMx,CMy,CMz\n";
    return out.str();
}

std::string bodyText(std::string_view units = requiredUnits) {
    std::ostringstream out;
    out.precision(17);
    out << header("BODY_X_FORWARD_Y_LEFT_Z_UP", units, "-0.2,0,0.1,0.3", "-0.2,0.3", "1.1,0.05,0.3");
    for (double s : {10., 30., 50.})
        for (double b : {-0.2, 0., 0.1, 0.3})
            for (double h : {0.1, 0.15}) {
                const auto n = bodyField(s, b, h);
                out << s << ',' << b << ',' << h << ',' << n.cx << ',' << n.cy << ',' << n.cz << ','
                    << n.cmx << ',' << n.cmy << ',' << n.cmz << '\n';
            }
    return out.str();
}

// Same physics authored in SAE (X fwd, Y right, Z down): y/z components and
// beta change sign; rows deliberately in a different order.
std::string saeText() {
    std::ostringstream out;
    out.precision(17);
    out << header("SAE_X_FORWARD_Y_RIGHT_Z_DOWN", requiredUnits, "-0.3,-0.1,0,0.2", "-0.3,0.2", "1.1,-0.05,-0.3");
    for (double h : {0.15, 0.1})
        for (double betaSae : {0.2, 0., -0.1, -0.3})
            for (double s : {50., 30., 10.}) {
                const auto n = bodyField(s, -betaSae, h);
                out << s << ',' << betaSae << ',' << h << ',' << n.cx << ',' << -n.cy << ',' << -n.cz << ','
                    << n.cmx << ',' << -n.cmy << ',' << -n.cmz << '\n';
            }
    return out.str();
}

void importRejectMissingUnits() {
    throws<std::invalid_argument>([] { parseAeroMap(bodyText("")); }, "missing units line");
    throws<std::invalid_argument>([] { parseAeroMap(bodyText("SI")); }, "incomplete units");
    throws<std::invalid_argument>([] { parseAeroMap(bodyText("SI;speed=km/h;angle=deg;length=m;area=m2;coefficients=dimensionless")); },
                                  "non-SI units");
    auto text = bodyText();
    text.replace(text.find("frame=BODY_X_FORWARD_Y_LEFT_Z_UP"), 32, "frame=ISO_UNKNOWN");
    throws<std::invalid_argument>([&] { parseAeroMap(text); }, "unknown frame");
    auto noRef = bodyText();
    noRef.replace(noRef.find("moment_reference_point_m="), 25, "moment_reference_point_x=");
    throws<std::invalid_argument>([&] { parseAeroMap(noRef); }, "missing moment reference point");
    auto badProv = bodyText();
    badProv.replace(badProv.find("provenance=assumed"), 18, "provenance=guess");
    throws<std::invalid_argument>([&] { parseAeroMap(badProv); }, "unknown provenance");
    auto incomplete = bodyText();
    incomplete.erase(incomplete.rfind("50,"));
    throws<std::invalid_argument>([&] { parseAeroMap(incomplete); }, "incomplete grid");
    auto dup = bodyText();
    dup += dup.substr(dup.rfind("50,"));
    throws<std::invalid_argument>([&] { parseAeroMap(dup); }, "duplicate node");
    // Valid file parses; byte-level hash is sensitive to any change.
    const auto ok = parseAeroMap(bodyText());
    require(ok.provenance == "assumed", "valid fixture accepted");
    require(fnv1a64(bodyText()) != fnv1a64(bodyText() + " "), "hash sensitive to bytes");
    require(fnv1a64("") == 14695981039346656037ull && fnv1a64("a") == 0xaf63dc4c8601ec8cull,
            "FNV-1a 64 reference vectors");
    const auto demo = importAeroMap(VEHICLE_AERO_EXAMPLE);
    require(demo.provenance == "assumed" && demo.fileHashFnv1a64 != 0, "assumed example imports with hash");
}

void frameConversionEquivalence() {
    const auto body = parseAeroMap(bodyText());
    const auto sae = parseAeroMap(saeText());
    near(sae.momentReferencePointBodyM[1], 0.05, 1e-15, 1, "reference point y converted");
    near(sae.momentReferencePointBodyM[2], 0.3, 1e-15, 1, "reference point z converted");
    for (double s : {10., 17.5, 30., 44.})
        for (double b : {-0.2, -0.13, 0., 0.05, 0.22, 0.3})
            for (double h : {0.1, 0.12, 0.15}) {
                const Query q{s, b, h, 0, 0};
                const auto a = bodyWrench(body, lookup(body, q, LookupPolicy::Scientific).coefficients, 1.2, s);
                const auto c = bodyWrench(sae, lookup(sae, q, LookupPolicy::Scientific).coefficients, 1.2, s);
                for (int i = 0; i < 3; ++i) {
                    near(c.forceN[i], a.forceN[i], 1e-10, 1, "force equivalence");
                    near(c.momentAtCgNm[i], a.momentAtCgNm[i], 1e-10, 1, "moment-at-CG equivalence");
                }
            }
    // Independent oracle at a node: F = q*A*C, M_CG = q*A*L*CM + r x F.
    const auto n = bodyField(30, 0.1, 0.15);
    const double qa = 0.5 * 1.2 * 30 * 30 * 2.2;
    const auto w = bodyWrench(body, lookup(body, {30, 0.1, 0.15, 0, 0}, LookupPolicy::Scientific).coefficients, 1.2, 30);
    const double fx = qa * n.cx, fy = qa * n.cy, fz = qa * n.cz;
    near(w.forceN[1], fy, 1e-12, 1, "node force oracle");
    near(w.momentAtCgNm[2], qa * 2.85 * n.cmz + (1.1 * fy - 0.05 * fx), 1e-12, 1, "node yaw moment oracle");
    near(w.momentAtCgNm[0], qa * 2.85 * n.cmx + (0.05 * fz - 0.3 * fy), 1e-12, 1, "node roll moment oracle");
    // Trilinear oracle at a cell midpoint (field is not multilinear in beta:
    // compare against explicit average of the 8 corner nodes).
    const auto mid = lookup(body, {20, 0.05, 0.125, 0, 0}, LookupPolicy::Scientific).coefficients;
    double avg = 0;
    for (double s : {10., 30.})
        for (double b : {0., 0.1})
            for (double h : {0.1, 0.15})
                avg += bodyField(s, b, h).cx / 8;
    near(mid.cx, avg, 1e-12, 1, "trilinear midpoint oracle");
}

void outOfDomain() {
    const auto map = parseAeroMap(bodyText());
    throws<std::domain_error>([&] { lookup(map, {60, 0, 0.12, 0, 0}, LookupPolicy::Scientific); }, "speed above domain");
    throws<std::domain_error>([&] { lookup(map, {20, -0.25, 0.12, 0, 0}, LookupPolicy::Scientific); }, "beta below domain");
    throws<std::domain_error>([&] { lookup(map, {20, 0, 0.2, 0, 0}, LookupPolicy::Scientific); }, "ride height above domain");
    throws<std::domain_error>([&] { lookup(map, {20, 0, 0.12, 0.01, 0}, LookupPolicy::Scientific); }, "pitch outside validity");
    throws<std::domain_error>([&] { lookup(map, {std::nan(""), 0, 0.12, 0, 0}, LookupPolicy::Exploratory); }, "non-finite query");
    const auto clamped = lookup(map, {60, -0.25, 0.2, 0.01, 0}, LookupPolicy::Exploratory);
    require(clamped.warnings == (SpeedClamped | BetaClamped | RideHeightClamped | AttitudeOutsideValidity),
            "exploratory reports every clamped axis");
    const auto boundary = lookup(map, {50, -0.2, 0.15, 0, 0}, LookupPolicy::Scientific);
    near(clamped.coefficients.cy, boundary.coefficients.cy, 1e-15, 1, "exploratory clamps to boundary value");
    require(lookup(map, {50, -0.2, 0.15, 0, 0}, LookupPolicy::Exploratory).warnings == NoWarning,
            "in-domain exploratory has no warning");
}

void unsupportedAttitude() {
    const auto original = parseAeroMap(bodyText());
    auto map = original;
    map.validity.pitchRad = {-0.1, 0.1};
    map.validity.rollRad = {-0.1, 0.1};
    validate(map);
    const Query zero{20, 0.05, 0.125, 0, 0};
    const auto reference = lookup(original, zero, LookupPolicy::Scientific);
    const auto compare = [&](const Lookup& result) {
        const auto& a = result.coefficients;
        const auto& b = reference.coefficients;
        const std::array<double, 6> actual{a.cx, a.cy, a.cz, a.cmx, a.cmy, a.cmz};
        const std::array<double, 6> expected{b.cx, b.cy, b.cz, b.cmx, b.cmy, b.cmz};
        for (std::size_t i = 0; i < actual.size(); ++i)
            near(actual[i], expected[i], 1e-15, 1, "attitude policy preserves coefficients");
        require(result.warnings == NoWarning, "in-domain exploratory warnings unchanged");
    };
    compare(lookup(map, zero, LookupPolicy::Scientific));
    unsigned rejected = 0;
    for (const Query q : {Query{20, 0.05, 0.125, 0.01, 0}, Query{20, 0.05, 0.125, -0.01, 0},
                          Query{20, 0.05, 0.125, 0, 0.01}, Query{20, 0.05, 0.125, 0, -0.01}}) {
        // All queries lie inside declared validity, but the table has no attitude axes.
        try {
            (void)lookup(map, q, LookupPolicy::Scientific);
        } catch (const std::domain_error&) {
            ++rejected;
        }
        compare(lookup(map, q, LookupPolicy::Exploratory));
    }
    require(rejected == 4, "scientific mode must reject both signs of pitch and roll; rejected=" +
                               std::to_string(rejected));
}
std::string stageText(std::string_view schema = "aeromap-component-cell-2",
                      std::string_view sourceType = "synthetic_fixture", std::string_view provenance = "assumed",
                      bool mapEligible = false, std::string_view qualityStatus = "fixture_only",
                      std::string_view scientificState = "unvalidated", int nodeCount = 2,
                      int coefficientCount = 6, int betaCount = 2) {
    std::ostringstream out;
    out << "{\"schema\":\"" << schema << "\",\"id\":\"stage-fixture-1\",\"synthetic\":"
        << (sourceType == "synthetic_fixture" ? "true" : "false") << ",\"provenance\":\"" << provenance
        << "\",\"sourceType\":\"" << sourceType << "\",\"geometryId\":\"" << std::string(64, 'a')
        << "\",\"configId\":\"" << std::string(64, 'b') << "\",\"reference\":{\"frame\":\"BODY_X_FORWARD_Y_LEFT_Z_UP\","
        << "\"origin\":\"O\",\"referenceArea_m2\":2.2,\"referenceLength_m\":2.85,"
        << "\"referencePointBodyFromO_m\":[0.5,-0.2,0.8]},\"fluid\":{\"rho_kg_m3\":1.225,\"nu_m2_s\":1.5e-5},"
        << "\"coefficientOrder\":[\"Cx\",\"Cy\",\"Cz\",\"CMx\",\"CMy\",\"CMz\"],\"domain\":{\"axes\":{";
    const char* names[] = {"U", "beta", "h", "theta", "phi", "alpha"};
    const char* units[] = {"m/s", "rad", "m", "rad", "rad", "rad"};
    for (int axis = 0; axis < 6; ++axis) {
        if (axis)
            out << ',';
        const bool active = axis == 1;
        const int values = active ? betaCount : 1;
        out << '"' << names[axis] << "\":{\"mode\":\"" << (active ? "active" : "fixed") << "\",\"unit\":\""
            << units[axis] << "\",\"values\":[";
        for (int i = 0; i < values; ++i) {
            if (i)
                out << ',';
            if (active)
                out << (-0.1 + 0.2 * i);
            else if (axis == 0)
                out << 20.0;
            else if (axis == 2)
                out << 0.15;
            else
                out << 0.0;
        }
        out << "]}";
    }
    out << "},\"height\":{\"groundPointWorld_m\":[0,0,0],\"groundNormalWorld\":[0,0,1],"
           "\"pointBodyFromO_m\":[0.5,-0.2,0.8],\"pointMeaning\":\"Q\"}},\"nodes\":[";
    for (int node = 0; node < nodeCount; ++node) {
        if (node)
            out << ',';
        const double beta = node == 0 ? -0.1 : 0.1;
        out << "{\"id\":\"node_" << node << "\",\"condition\":{\"U\":20,\"beta\":" << beta
            << ",\"h\":0.15,\"theta\":0,\"phi\":0,\"alpha\":0},\"coefficients\":[";
        for (int i = 0; i < coefficientCount; ++i) {
            if (i)
                out << ',';
            out << (0.1 * (node + 1) + 0.01 * i);
        }
        out << "],\"evidence\":{\"schema\":\"cfd-sixwrench-evidence-1\",\"id\":\"ev_" << node
            << "\",\"synthetic\":" << (sourceType == "synthetic_fixture" ? "true" : "false")
            << ",\"condition\":{\"U\":20,\"beta\":" << beta << ",\"h\":0.15,\"theta\":0,\"phi\":0,\"alpha\":0},"
                                                               "\"artifacts\":[{\"id\":\"raw_"
            << node << "\",\"path\":null,\"inlineUtf8\":\"{}\",\"bytes\":2,"
                       "\"sha256\":\""
            << std::string(64, 'c') << "\",\"role\":\"raw\"}]}}";
    }
    out << "],\"cells\":[{\"id\":\"cell_0\",\"bounds\":{\"U\":[20,20],\"beta\":[-0.1,0.1],\"h\":[0.15,0.15],"
           "\"theta\":[0,0],\"phi\":[0,0],\"alpha\":[0,0]},\"nodeIds\":[\"node_0\",\"node_1\"]}],"
           "\"qualityProfile\":{\"profileId\":\"fixture-only-quality-1\",\"status\":\""
        << qualityStatus
        << "\",\"approvalRef\":null,\"reason\":\"fixture\"},\"quality\":{},\"mapEligible\":"
        << (mapEligible ? "true" : "false") << ",\"scientificState\":\"" << scientificState
        << "\",\"rights\":{\"localUse\":\"unknown\",\"redistribute\":\"unknown\"},\"artifacts\":[{\"id\":\"map\","
           "\"path\":null,\"inlineUtf8\":\"{}\",\"bytes\":2,\"sha256\":\""
        << std::string(64, 'd')
        << "\",\"role\":\"map\"}],\"consumerContract\":\"ComponentAeroStageProvider\"}";
    return out.str();
}

void stageParse() {
    const auto map = parseStageAeromap(stageText());
    require(map.schema == "aeromap-component-cell-2", "stage schema");
    require(map.nodes.size() == 2, "stage node count");
    require(map.axes[1].active && map.axes[0].values.size() == 1, "stage fixed/active axes");
    require(map.nodes[0].evidenceId == "ev_0", "stage evidence id");
    require(map.artifactSha256.size() == 3, "stage artifact hash collection");
    require(!map.mapEligible && map.synthetic, "stage fixture admission flags");
    near(map.momentReferencePointBodyM[0], 0.5, 1e-15, 1, "stage Q point");
}

void stageReject() {
    throws<std::invalid_argument>([] { parseStageAeromap(stageText("aeromap-1")); }, "unknown schema");
    throws<std::invalid_argument>([] { parseStageAeromap(stageText("aeromap-component-cell-2", "synthetic_fixture", "assumed", true)); },
                                  "fixture mapEligible");
    throws<std::invalid_argument>([] { parseStageAeromap(stageText("aeromap-component-cell-2", "synthetic_fixture", "assumed", false, "fixture_only", "unvalidated", 1)); },
                                  "incomplete node lattice");
    throws<std::invalid_argument>([] { parseStageAeromap(stageText("aeromap-component-cell-2", "CFD", "assumed")); },
                                  "source/provenance mismatch");
    throws<std::invalid_argument>([] { parseStageAeromap(stageText("aeromap-component-cell-2", "synthetic_fixture", "assumed", false, "fixture_only", "unvalidated", 2, 5)); },
                                  "coefficient count");
    throws<std::invalid_argument>([] { parseStageAeromap(stageText("aeromap-component-cell-2", "synthetic_fixture", "assumed", false, "fixture_only", "validated")); },
                                  "validated scientific state");
    throws<std::invalid_argument>([] { parseStageAeromap(stageText("aeromap-component-cell-2", "synthetic_fixture", "assumed", false, "fixture_only", "unvalidated", 2, 6, 1)); },
                                  "active axis with one value");
    auto wrongUnit = stageText();
    const std::string unit = "\"unit\":\"m/s\"";
    wrongUnit.replace(wrongUnit.find(unit), unit.size(), "\"unit\":\"km/h\"");
    throws<std::invalid_argument>([&] { parseStageAeromap(wrongUnit); }, "axis unit mismatch");
    auto wrongOrder = stageText();
    const std::string order = "\"Cx\",\"Cy\",\"Cz\",\"CMx\",\"CMy\",\"CMz\"";
    wrongOrder.replace(wrongOrder.find(order), order.size(), "\"Cx\",\"Cz\",\"Cy\",\"CMx\",\"CMy\",\"CMz\"");
    throws<std::invalid_argument>([&] { parseStageAeromap(wrongOrder); }, "coefficient order mismatch");
    auto negativeRho = stageText();
    const std::string rho = "\"rho_kg_m3\":1.225";
    negativeRho.replace(negativeRho.find(rho), rho.size(), "\"rho_kg_m3\":-1.225");
    throws<std::invalid_argument>([&] { parseStageAeromap(negativeRho); }, "negative fluid density");
    auto duplicateArtifact = stageText();
    const std::string raw1 = "\"raw_1\"";
    duplicateArtifact.replace(duplicateArtifact.find(raw1), raw1.size(), "\"map\"");
    throws<std::invalid_argument>([&] { parseStageAeromap(duplicateArtifact); }, "duplicate artifact id");
}

void stageLookup() {
    const auto map = parseStageAeromap(stageText());
    const auto mid = lookupStage(map, {20, 0.0, 0.15, 0, 0, 0}, LookupPolicy::Scientific);
    near(mid.coefficients.cx, 0.5 * (0.10 + 0.20), 1e-12, 1, "stage active-axis interpolation");
    throws<std::domain_error>([&] { lookupStage(map, {21, 0.0, 0.15, 0, 0, 0}, LookupPolicy::Scientific); },
                              "fixed axis mismatch in scientific mode");
    throws<std::domain_error>([&] { lookupStage(map, {20, 0.5, 0.15, 0, 0, 0}, LookupPolicy::Scientific); },
                              "active axis outside domain in scientific mode");
    const auto clamped = lookupStage(map, {21, 0.5, 0.15, 0, 0, 0}, LookupPolicy::Exploratory);
    require(clamped.warnings == (FixedAxisMismatch | BetaClamped), "exploratory stage warnings");
    near(clamped.coefficients.cx, 0.20, 1e-12, 1, "exploratory clamps to boundary node");
    throws<std::domain_error>([&] { lookupStage(map, {std::nan(""), 0, 0.15, 0, 0, 0}, LookupPolicy::Exploratory); },
                              "stage non-finite query");
}

struct Case {
    std::string_view name;
    void (*run)();
};
constexpr Case cases[]{{"aero.import_reject_missing_units", importRejectMissingUnits},
                       {"aero.frame_conversion_equivalence", frameConversionEquivalence},
                       {"aero.out_of_domain", outOfDomain},
                       {"aero.unsupported_attitude", unsupportedAttitude},
                       {"aero.stage_parse", stageParse},
                       {"aero.stage_reject", stageReject},
                       {"aero.stage_lookup", stageLookup}};
} // namespace

int main(int argc, char** argv) {
    int failures = 0;
    bool selected = false;
    for (const auto& c : cases) {
        if (argc == 2 && c.name != argv[1])
            continue;
        selected = true;
        try {
            c.run();
            std::cout << "PASS " << c.name << '\n';
        } catch (const std::exception& e) {
            ++failures;
            std::cerr << "FAIL " << c.name << ": " << e.what() << '\n';
        }
    }
    if (!selected) {
        std::cerr << "Unknown aero test\n";
        return 2;
    }
    return failures ? 1 : 0;
}
