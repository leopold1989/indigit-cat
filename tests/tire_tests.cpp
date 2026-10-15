#include "vehicle/tire.hpp"

#include <cmath>
#include <cstdio>
#include <string>
#include <stdexcept>
#include <iostream>
#include <sstream>

namespace {
using namespace vehicle::tire;
// allow: SIZE_OK - task requires this standalone tire regression suite to remain self-contained.

// Local helpers permit standalone verification without Qt/manifest builds.
void require(bool value, const std::string& message) {
    if (!value)
        throw std::runtime_error(message);
}

void near(double value, double expected, double tolerance = 1e-10, double scale = 1) {
    const double magnitude = std::abs(expected);
    const double divisor = magnitude > scale ? magnitude : scale;
    std::ostringstream message;
    message.precision(17);
    message << "normalized mismatch: " << value << " vs " << expected;
    require(std::isfinite(value) && std::abs(value - expected) / divisor <= tolerance,
            message.str());
}

template <class Error, class Function>
std::string rejects(Function function) {
    try {
        function();
    } catch (const Error& e) {
        return e.what();
    }
    throw std::runtime_error("expected explicit exception");
}

TireModel synthetic() {
    // Explicit OCD default values, assumed synthetic data, NOT a target tire.
    Parameters p{
        1.6, 1.5, -0.04, 0.1, 0.7, -0.17, 0.023, -0.14, 30.7, 0.27, 0.13,
        0, 0, 0, 0, 17.4, 12.9, 0, 1.1, 0, 0, 0.001, 0.75, 0.007, -0.013,
        1.5, 1.2, -0.09, 0.1, 0.1, -1.2, 0.05, -8.1, -75.5, 4.65, -0.6,
        0.003, -0.0006, 0.004, 0.04, -0.02, -0.97, -0.41,
        20.6, -23.5, 0.001, 1, 0, 0, -0.02, 0, 0.16, 0.03, 27.5, -29.7,
        0.03, 0, 3.8, 4.7, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        1, 1, 0.97, 1, 1, 1, 1, 1, 1, 0.97, 1, 1, 1, 1, 1, 1,
        1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
        3000};
    return {p, "assumed", 0, "DES-008 contact frame; synthetic canonical side",
            "OCD MF5.2 94f8fb187fb0ed22bba1d809bd74f66d1ff75af4 defaults"};
}

TireModel goldenModel() {
    auto m = synthetic();
    auto& p = m.parameters;
    p.PDY3 = 0.8;
    p.PEY5 = 0.3;
    p.PKY5 = 0.2;
    p.PKY6 = 0.7;
    p.PKY7 = -0.1;
    p.RBX3 = 1.2;
    p.RBY4 = 2;
    p.RVY6 = 7.5; // Nonzero additive SVyk, unlike OCD defaults.
    return m;
}

void golden() {
    const auto m = goldenModel();
    // Independent DES-008 derivation: tools/tire_golden_derive.py.
    // Contact frame C, forces on vehicle at P [N]; assumed, not tire fidelity.
    constexpr double scale = 1; // N; same declared scale for every force comparison.
    struct Case {
        double Fz, kappa, alpha_public, gamma, Fx0, Fy0, Fx, Fy, Gxa, Gyk, SVyk;
    };
    const Case cases[] = {
        {4200, 0, 0.12, 0.21, 0, 3680.9357317326894, 0, 3680.9357317326894,
         0.33028439361397177, 1, 0},
        {2400, 0.08, 0, 0, 3145.1377877922723, -133.1442729505311,
         3145.1377877922723, -83.506685943110682, 1, 0.68035886670414458, 7.0792007096599532},
        {3900, 0.11, 0.09, 0.18, 5495.7908988030913, 3708.3667591476342,
         3819.4565532604079, 3117.0694660627873, 0.69497850693195651,
         0.79747391104860132, 159.74372304269681},
        {2700, -0.07, -0.08, -0.16, -3477.9955613734242, -2601.5252139932122,
         -2190.2723909867882, -1914.9907007124227, 0.62975134738868743,
         0.76445275369055976, 73.752412920111084}};
    for (const auto& c : cases) {
        const double alpha_MF = -c.alpha_public;
        near(long_force_pure_slip(m, c.Fz, c.kappa), c.Fx0, 1e-10, scale);
        near(lat_force_pure_slip(m, c.Fz, alpha_MF, c.gamma), c.Fy0, 1e-10, scale);
        const auto out = evaluate(m, c.Fz, c.kappa, c.alpha_public, c.gamma);
        near(out.FxN, c.Fx, 1e-10, scale);
        near(out.FyN, c.Fy, 1e-10, scale);
        near(long_force_combined_slip(m, c.Fz, c.kappa, alpha_MF, 1, c.gamma), c.Gxa, 1e-10, 1);
        // Fy0=0 isolates additive SVyk; difference at Fy0=1 isolates Gyk.
        const double SVyk = lat_force_combined_slip(m, c.Fz, c.kappa, alpha_MF, 0, c.gamma);
        near(SVyk, c.SVyk, 1e-10, scale);
        near(lat_force_combined_slip(m, c.Fz, c.kappa, alpha_MF, 1, c.gamma) - SVyk,
             c.Gyk, 1e-10, 1);
    }
}

void combinedSlip() {
    const auto m = goldenModel();
    for (double gamma : {0.0, 0.18, -0.21}) {
        for (double slip : {-0.11, 0.0, 0.09}) {
            require(long_force_combined_slip(m, 3900, slip, 0, 1, gamma) == 1,
                    "Gxa(alpha_MF=0) must equal 1 exactly");
            require(lat_force_combined_slip(m, 3900, 0, slip, 1, gamma) == 1,
                    "Gyk(kappa=0) must equal 1 exactly; SVyk=0");
        }
    }
    // Shifted cosine normalization can exceed 1: no global force-reduction bound.
    auto shifted = m;
    shifted.parameters.RVY6 = 0; // Isolate Gyk from additive force.
    const double Gyk = lat_force_combined_slip(shifted, 3000, 0.02, -0.08, 1, 0);
    require(Gyk > 1, "shifted Gyk counterexample must remain above 1");
}

void combinedDenominator() {
    auto m = synthetic();
    auto& p = m.parameters;
    p.RBX1 = p.RBY1 = p.LXAL = p.LYKA = 1;
    p.RBX2 = p.RBY2 = p.RBY3 = 0;
    p.RCX1 = p.RCY1 = 2;
    p.REX1 = p.REX2 = p.REY1 = p.REY2 = p.RHY2 = 0;
    p.RVY6 = 0; // Isolate Gyk from the additive force.
    // B=1, C=2, E=0, shift=1 gives phase=2*atan(1), rounded pi/2.
    // cos(rounded pi/2) is NOT zero. The exact-zero G guard has no finite
    // binary64 root with ordinary libm: cosine roots are odd multiples of
    // irrational pi/2, not representable doubles. Do not invent an epsilon
    // or count an earlier phase overflow rejection as zero-G coverage.
    for (double shift : {std::nextafter(1.0, 0.0), 1.0, std::nextafter(1.0, 2.0)}) {
        p.RHX1 = p.RHY1 = shift;
        const double normalizer = std::cos(2 * std::atan(shift));
        require(std::isfinite(normalizer) && normalizer != 0,
                "rounded pi/2 G normalizer must remain finite and nonzero");
        validate(m); // Structural validation cannot reject state-dependent G.
        require(long_force_combined_slip(m, 3000, 0, 0, 1, 0) == 1,
                "nonzero near-root Gxa normalizer must not be epsilon-rejected");
        require(lat_force_combined_slip(m, 3000, 0, 0, 1, 0) == 1,
                "nonzero near-root Gyk normalizer must not be epsilon-rejected");
    }
    std::cout << "Gxa0=Gyk0 at phase=2*atan(1): " << std::cos(2 * std::atan(1.0))
              << " (nonzero; exact-zero rejection unreachable)\n";
}

void pac02Smoke() {
    // Parser/mapping smoke ONLY. Project Chrono sample: BSD-3-Clause (car-data/README.md:15).
    // MISSING: PKY4-7, PEY5, PPY1-5, LKYG, combined R-block, PDX3.
    // Retain explicit assumed synthetic values for missing fields; never infer fidelity.
    // Unsupported: dimensions, vertical/contact, ranges, aligning/moment coefficients.
    // PHY3 and PTY1-2 are mapped but unused by frozen steady-state formulas.
    // Sample units are newton/radian, TYRESIDE='LEFT'; no automatic side mirroring.
    auto m = synthetic();
    m.sourceFrame = "Pac02 LEFT/newton/radian; smoke only, canonical interpretation assumed";
    m.sourceSchema = "PAC2002 lateral overlay on explicit synthetic MF5.2; NOT fidelity";
    struct Field {
        const char* key;
        double Parameters::* member;
    };
    const Field fields[] = {
        {"FNOMIN", &Parameters::FNOMIN}, {"LFZO", &Parameters::LFZO}, {"LCY", &Parameters::LCY}, {"LMUY", &Parameters::LMUY}, {"LEY", &Parameters::LEY}, {"LKY", &Parameters::LKY}, {"LHY", &Parameters::LHY}, {"LVY", &Parameters::LVY}, {"PCY1", &Parameters::PCY1}, {"PDY1", &Parameters::PDY1}, {"PDY2", &Parameters::PDY2}, {"PDY3", &Parameters::PDY3}, {"PEY1", &Parameters::PEY1}, {"PEY2", &Parameters::PEY2}, {"PEY3", &Parameters::PEY3}, {"PEY4", &Parameters::PEY4}, {"PKY1", &Parameters::PKY1}, {"PKY2", &Parameters::PKY2}, {"PKY3", &Parameters::PKY3}, {"PHY1", &Parameters::PHY1}, {"PHY2", &Parameters::PHY2}, {"PHY3", &Parameters::PHY3}, {"PVY1", &Parameters::PVY1}, {"PVY2", &Parameters::PVY2}, {"PVY3", &Parameters::PVY3}, {"PVY4", &Parameters::PVY4}, {"PTY1", &Parameters::PTY1}, {"PTY2", &Parameters::PTY2}};
    std::string path = "car-data/chrono/Sedan_Pac02Tire.tir";
    struct File {
        std::FILE* handle;
        ~File() {
            if (handle)
                std::fclose(handle);
        }
    } file{std::fopen(path.c_str(), "r")};
    if (!file.handle) {
        const std::string source = __FILE__;
        const auto slash = source.find_last_of("/\\");
        path = source.substr(0, slash == std::string::npos ? 0 : slash + 1) + "../" + path;
        file.handle = std::fopen(path.c_str(), "r");
    }
    require(file.handle != nullptr, "cannot read Pac02 fixture: " + path);
    char buffer[1024];
    int mapped = 0;
    while (std::fgets(buffer, sizeof(buffer), file.handle)) {
        std::string line(buffer);
        const auto comment = line.find_first_of("$!");
        if (comment != std::string::npos)
            line.erase(comment);
        const auto equals = line.find('=');
        if (equals == std::string::npos)
            continue;
        std::string key;
        std::istringstream(line.substr(0, equals)) >> key;
        for (const auto& field : fields) {
            if (key != field.key)
                continue;
            double value;
            std::istringstream input(line.substr(equals + 1));
            require(bool(input >> value) && std::isfinite(value), "invalid Pac02 numeric field: " + key);
            input >> std::ws;
            require(input.eof(), "trailing Pac02 numeric data: " + key);
            m.parameters.*field.member = value;
            ++mapped;
        }
    }
    require(!std::ferror(file.handle), "Pac02 fixture read failed");
    require(mapped == 28, "Pac02 lateral mapping count");
    near(m.parameters.FNOMIN, 4850);
    near(m.parameters.LFZO, 0.81);
    near(m.parameters.PDY3, -2.8821);
    near(m.parameters.PKY1, -21.92);
    validate(m);
    for (double alpha_public : {-0.05, 0.05}) {
        const auto out = evaluate(m, 4850, 0, alpha_public, 0);
        require(std::isfinite(out.FxN) && std::isfinite(out.FyN), "finite Pac02 smoke output");
        require(out.FyN * alpha_public > 0, "Pac02 smoke contact +Y/public alpha sign");
    }
}

void analytic() {
    auto m = synthetic();
    auto& p = m.parameters;
    p.PHX1 = p.PHX2 = p.PHY1 = p.PHY2 = p.PHY3 = 0;
    p.PVX1 = p.PVX2 = p.PVY1 = p.PVY2 = p.PVY3 = p.PVY4 = 0;
    p.RHX1 = p.RHY1 = p.RHY2 = p.RVY1 = p.RVY2 = p.RVY3 = 0;
    p.PKY6 = p.PKY7 = 0;
    p.LFZO = 0.81;
    p.PKY4 = 1.7;
    p.PKY5 = 0.23;
    p.LKY = 0.92;
    constexpr double Fz = 4200, alpha_public = 1e-8, scale = 1; // N, declared before comparison
    for (double gamma : {0.0, 0.13}) {
        const double s = std::sin(gamma), F0 = p.LFZO * p.FNOMIN;
        const double Ky = p.PKY1 * F0 * (1 - p.PKY3 * std::abs(s)) *
                          std::sin(p.PKY4 * std::atan(Fz / ((p.PKY2 + p.PKY5 * s * s) * F0))) * p.LKY;
        const double alpha_MF = -alpha_public;
        const double Fy_raw = lat_force_pure_slip(m, Fz, alpha_MF, gamma);
        const double Fy = evaluate(m, Fz, 0, alpha_public, gamma).FyN;
        near(Fy_raw, Ky * alpha_MF, 1e-10, scale);
        near(Fy, -Ky * alpha_public, 1e-10, scale);
        require(Ky < 0 && Fy > 0, "positive public alpha must produce contact +Y");
        near(evaluate(m, Fz, 0, -alpha_public, gamma).FyN, -Fy, 1e-10, scale);
    }
    near(evaluate(m, Fz, 0, 0, 0).FxN, 0, 1e-10, scale);
    near(evaluate(m, Fz, 0, 0, 0).FyN, 0, 1e-10, scale);
    golden();
    combinedSlip();
}

void invalidInputs() {
    const auto m = synthetic();
    const double nan = NAN;
    const double inf = INFINITY;
    for (double Fz : {0.0, -1.0, nan, inf})
        rejects<std::invalid_argument>([&] { evaluate(m, Fz, 0, 0, 0); });
    for (double bad : {nan, inf}) {
        rejects<std::invalid_argument>([&] { evaluate(m, 3000, bad, 0, 0); });
        rejects<std::invalid_argument>([&] { evaluate(m, 3000, 0, bad, 0); });
        rejects<std::invalid_argument>([&] { evaluate(m, 3000, 0, 0, bad); });
        rejects<std::invalid_argument>([&] { long_force_pure_slip(m, 3000, bad); });
        rejects<std::invalid_argument>([&] { lat_force_pure_slip(m, 3000, bad, 0); });
        rejects<std::invalid_argument>([&] { long_force_combined_slip(m, 3000, 0, 0, bad, 0); });
        rejects<std::invalid_argument>([&] { lat_force_combined_slip(m, 3000, 0, 0, bad, 0); });
    }
    for (const std::string name : {"", "unknown", "Assumed"}) {
        auto bad = m;
        bad.provenance = name;
        rejects<std::invalid_argument>([&] { validate(bad); });
    }
    rejects<std::invalid_argument>([] { validate(TireModel{}); }); // missing is not zero/default
    for (auto member : {&Parameters::FNOMIN, &Parameters::LFZO, &Parameters::PCX1,
                        &Parameters::PDX1, &Parameters::PCY1, &Parameters::PDY1,
                        &Parameters::PKY1, &Parameters::PKY2}) {
        auto bad = m;
        bad.parameters.*member = 0;
        rejects<std::invalid_argument>([&] { evaluate(bad, 3000, 0, 0, 0); });
    }
    auto bad = m;
    bad.parameters.FNOMIN = -1;
    rejects<std::invalid_argument>([&] { validate(bad); });
    bad = m;
    bad.parameters.PDX3 = nan; // unused coefficients still must be finite
    rejects<std::invalid_argument>([&] { validate(bad); });
    bad = m;
    constexpr double gamma = 0.7;
    const double s2 = std::pow(std::sin(gamma), 2);
    bad.parameters.PKY5 = 1;
    bad.parameters.PKY2 = -s2;
    rejects<std::invalid_argument>([&] { evaluate(bad, 3000, 0, 0, gamma); });
    bad = m;
    bad.parameters.PDY3 = -1; // sin(pi/2) == 1: combined mu denominator exactly zero
    rejects<std::invalid_argument>([&] { evaluate(bad, 3000, 0, 0, std::acos(-1.0) / 2); });
    bad.parameters.PDY3 = 1; // pure Cy*Dy exactly zero
    rejects<std::invalid_argument>([&] { evaluate(bad, 3000, 0, 0, std::acos(-1.0) / 2); });
    const double max = std::nextafter(inf, 0.0);
    for (auto member : {&Parameters::LFZO, &Parameters::PKX3, &Parameters::PHX1,
                        &Parameters::PVY1, &Parameters::RHX1, &Parameters::RHY1}) {
        bad = m;
        bad.parameters.*member = max;
        rejects<std::invalid_argument>([&] { evaluate(bad, 6000, 0.1, 0.1, 0); });
    }
    bad = m;
    bad.parameters.PKX1 = max;
    rejects<std::invalid_argument>([&] { evaluate(bad, 3000, 0, 0, 0); });
    rejects<std::invalid_argument>([&] { evaluate(m, max, 0, 0, 0); });
}

void provenance() {
    for (const std::string name : {"official_spec", "measured", "calibrated", "estimated", "assumed"}) {
        auto m = synthetic();
        m.provenance = name; // literal recognition only; no claim about synthetic data source
        m.fileHashFnv1a64 = 123;
        validate(m);
        const TireModel copy = m;
        require(isKnownProvenance(copy.provenance) && copy.provenance == name, "provenance round-trip");
        require(copy.fileHashFnv1a64 == 123 && copy.sourceFrame == m.sourceFrame &&
                    copy.sourceSchema == m.sourceSchema,
                "source identity round-trip");
        const auto out = evaluate(copy, 3000, 0.02, 0.03, 0);
        require(std::isfinite(out.FxN) && std::isfinite(out.FyN), "finite evaluation");
        require(m.provenance == name, "evaluation must not mutate provenance");
    }
    pac02Smoke();
}
} // namespace

int main(int argc, char** argv) {
    try {
        if (argc == 1) {
            analytic();
            invalidInputs();
            combinedDenominator();
            provenance();
            std::cout << "analytic, invalid_inputs, provenance, golden, combined_slip, combined_denominator, pac02_smoke passed (UNVALIDATED tire)\n";
            return 0;
        }
        require(argc == 2, "expected zero arguments or one case name");
        const std::string name = argv[1];
        if (name == "analytic")
            analytic();
        else if (name == "invalid_inputs")
            invalidInputs();
        else if (name == "provenance")
            provenance();
        else if (name == "golden")
            golden();
        else if (name == "combined_slip")
            combinedSlip();
        else if (name == "combined_denominator")
            combinedDenominator();
        else if (name == "pac02_smoke")
            pac02Smoke();
        else
            throw std::invalid_argument("unknown case " + name);
        std::cout << name << " passed (UNVALIDATED tire)\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
