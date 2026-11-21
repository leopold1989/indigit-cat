#include "prototype_session_fixture.hpp"
#include "vehicle/common/sha256.hpp"
#include "vehicle/prototype_recording.hpp"
#include <cmath>
#include <iostream>
#include <sstream>
#include <string>
#include <string_view>

namespace prototype_session_test {
namespace app = vehicle::app;

namespace {
app::PrototypeSessionDefinition fixedAt(double kelvin) {
    auto definition = prototype_session_test::definition();
    definition.thermal.reset();
    definition.batteryTemperatureK = kelvin;
    definition.battery->resistanceOhm = {0.1, 0.1, 0.2, 0.2};
    return definition;
}

std::string field(const std::string& bytes, const std::string& key) {
    const auto token = std::to_string(key.size()) + ":" + key;
    const auto pos = bytes.find(token);
    require(pos != std::string::npos, "missing identity field " + key);
    const auto sizePos = pos + token.size();
    const auto colon = bytes.find(':', sizePos);
    require(colon != std::string::npos, "truncated identity field " + key);
    const auto size = std::stoul(bytes.substr(sizePos, colon - sizePos));
    require(colon + 1 + size <= bytes.size(), "truncated identity value " + key);
    return bytes.substr(colon + 1, size);
}

std::string acceptedRows(const std::string& journal) {
    const auto first = journal.find('\n');
    require(first != std::string::npos, "journal header missing");
    const auto second = journal.find('\n', first + 1);
    require(second != std::string::npos, "journal hash line missing");
    return journal.substr(second + 1);
}

struct Run {
    app::PrototypeFrozenIdentity identity;
    std::string journal;
    std::string initialSnapshot;
    double ohmic{};
    double soc{};
    bool hasThermal = true;
};

Run runAt(double kelvin, bool legacy) {
    auto prepared = app::preparePrototype(fixedAt(kelvin));
    const auto legacyBytes = prepared.identity().legacyCanonical;
    const auto legacySha = prepared.identity().legacyCanonicalSha256;
    if (legacy)
        prepared.admitRecordedIdentity(std::string(app::prototypeSessionSchema), legacyBytes, legacySha);
    app::PrototypeInteractiveSession session(std::move(prepared), 4);
    finish(session);
    const auto& snapshot = *session.state().snapshot;
    return {session.identity(), session.journal().bytes(), session.journal().samples().front()->canonicalBytes(),
            snapshot.electrical().ohmicLossJ, snapshot.electrical().soc, snapshot.hasThermal()};
}

void rejects(app::PreparedPrototypeRun& prepared, std::string_view backend, std::string_view bytes,
             std::string_view sha, const std::string& fragment) {
    try {
        prepared.admitRecordedIdentity(backend, bytes, sha);
    } catch (const std::invalid_argument& error) {
        require(std::string(error.what()).find(fragment) != std::string::npos, error.what());
        return;
    }
    throw std::runtime_error("recorded identity was accepted");
}

void requireSameIdentity(const app::PrototypeSessionDefinition& left, const app::PrototypeSessionDefinition& right,
                         const std::string& message) {
    const auto a = app::preparePrototype(left).identity();
    const auto b = app::preparePrototype(right).identity();
    require(a.canonical == b.canonical && a.identitySchema == std::string(app::prototypeSessionSchema) &&
                !a.fixedTemperatureCanonical && a.legacyCanonical.empty() &&
                a.canonical.find("battery.fixedTemperature.K") == std::string::npos,
            message);
}
} // namespace

void fixedTemperatureIdentity() {
    const auto cold = runAt(290, false);
    const auto hot = runAt(310, false);
    const auto coldAgain = runAt(290, false);
    const auto coldLegacy = runAt(290, true);
    const std::string key = "battery.fixedTemperature.K";
    require(cold.journal == coldAgain.journal && cold.identity.canonical == coldAgain.identity.canonical,
            "fixed-temperature run is not deterministic");
    require(cold.identity.fixedTemperatureCanonical && hot.identity.fixedTemperatureCanonical,
            "fixed temperature was not marked on the current identity");
    require(cold.identity.identitySchema == app::prototypeFixedTemperatureSessionSchema &&
                hot.identity.identitySchema == app::prototypeFixedTemperatureSessionSchema,
            "current fixed-temperature schema drifted");
    require(cold.identity.canonical.starts_with(app::prototypeFixedTemperatureSessionSchema) &&
                cold.identity.legacyCanonical.starts_with(app::prototypeSessionSchema),
            "canonical schema prefix drifted");
    require(field(cold.identity.canonical, key) == "290" && field(hot.identity.canonical, key) == "310",
            "fixed temperature encoding is not the exact decimal");
    require(cold.identity.legacyCanonical.find(key) == std::string::npos &&
                hot.identity.legacyCanonical.find(key) == std::string::npos,
            "historical encoding gained a fixed temperature");
    require(cold.identity.legacyCanonical == hot.identity.legacyCanonical &&
                cold.identity.legacyCanonicalSha256 == hot.identity.legacyCanonicalSha256,
            "historical identity depends on the fixed temperature");
    require(cold.identity.canonical != hot.identity.canonical &&
                cold.identity.canonicalSha256 != hot.identity.canonicalSha256,
            "current identity did not fork across fixed temperature");
    require(cold.identity.initialSnapshotSha256 == hot.identity.initialSnapshotSha256 &&
                cold.initialSnapshot == hot.initialSnapshot &&
                cold.initialSnapshot.find(key) == std::string::npos,
            "fixed temperature changed or entered the initial snapshot");
    require(cold.identity.sourceSha256 == hot.identity.sourceSha256 &&
                cold.identity.electricalSha256 == hot.identity.electricalSha256 &&
                cold.identity.mechanicalSha256 == hot.identity.mechanicalSha256 &&
                cold.identity.thermalSha256.empty() && hot.identity.thermalSha256.empty(),
            "source or module bindings moved with the fixed temperature");
    require(!cold.hasThermal && !hot.hasThermal, "fixed-temperature session published a thermal state");
    require(acceptedRows(cold.journal) == acceptedRows(coldLegacy.journal),
            "historical identity changed accepted rows");
    const auto legacyHeader = coldLegacy.journal.substr(0, coldLegacy.journal.find("accepted_step"));
    require(legacyHeader.find(cold.identity.legacyCanonicalSha256) != std::string::npos &&
                legacyHeader.find(cold.identity.canonicalSha256) == std::string::npos,
            "historical journal header did not keep the session-1 hash");
    require(cold.journal != hot.journal && cold.ohmic > 0 && hot.ohmic > cold.ohmic && hot.soc < cold.soc && cold.soc < 0.5,
            "temperature-sensitive ohmic or SOC observable did not fork");

    // SOC-flat bilinear grid R = 0.1 at 273.15 K and 0.2 at 333.15 K.
    // Over this 3 ms horizon the mechanical map sets DC power and Voc is constant,
    // so ohmic energy scales with R. This is the independent short-horizon expectation.
    const auto resistance = [](double temperature) {
        return 0.1 + 0.1 * (temperature - 273.15) / 60.0;
    };
    const double resistanceRatio = resistance(310) / resistance(290);
    const double ohmicRatio = hot.ohmic / cold.ohmic;
    std::ostringstream observed;
    observed.precision(17);
    observed << "R290=" << resistance(290) << " R310=" << resistance(310) << " ohmic290=" << cold.ohmic
             << " ohmic310=" << hot.ohmic << " ohmicRatio=" << ohmicRatio << " resistanceRatio=" << resistanceRatio
             << " soc290=" << cold.soc << " soc310=" << hot.soc
             << " current290=" << cold.identity.canonicalSha256 << " current310=" << hot.identity.canonicalSha256
             << " legacy=" << cold.identity.legacyCanonicalSha256
             << " initial=" << cold.identity.initialSnapshotSha256 << " source=" << cold.identity.sourceSha256;
    require(std::abs(ohmicRatio - resistanceRatio) / resistanceRatio < 0.02, observed.str());
    std::cout << observed.str() << '\n';

    {
        auto prepared = app::preparePrototype(fixedAt(290));
        const auto& id = prepared.identity();
        prepared.admitRecordedIdentity(id.identitySchema, id.canonical, id.canonicalSha256);
        require(prepared.identity().canonicalSha256 == id.canonicalSha256, "current admission changed the identity");
    }
    {
        auto prepared = app::preparePrototype(fixedAt(290));
        const auto& id = prepared.identity();
        auto forged = id.canonical;
        forged.back() = forged.back() == '0' ? '1' : '0';
        rejects(prepared, id.identitySchema, forged, vehicle::common::sha256(forged),
                "forged or mixed fixed-temperature identity");
    }
    {
        auto prepared = app::preparePrototype(fixedAt(290));
        const auto& id = prepared.identity();
        auto sha = id.canonicalSha256;
        sha.front() = sha.front() == 'a' ? 'b' : 'a';
        rejects(prepared, id.identitySchema, id.canonical, sha,
                "configuration_sha256 does not match configuration_canonical_hex");
    }
    {
        auto prepared = app::preparePrototype(fixedAt(290));
        const auto& id = prepared.identity();
        rejects(prepared, app::prototypeSessionSchema, id.canonical, id.canonicalSha256,
                "forged or mixed fixed-temperature identity");
        auto again = app::preparePrototype(fixedAt(290));
        const auto& current = again.identity();
        rejects(again, app::prototypeFixedTemperatureSessionSchema, current.legacyCanonical,
                current.legacyCanonicalSha256, "forged or mixed fixed-temperature identity");
    }

    auto mechanical = definition();
    mechanical.battery.reset();
    mechanical.thermal.reset();
    auto mechanicalHot = mechanical;
    mechanicalHot.batteryTemperatureK = 310;
    requireSameIdentity(mechanical, mechanicalHot, "mechanical-only identity drifted");

    auto thermal = definition();
    thermal.battery.reset();
    auto thermalHot = thermal;
    thermalHot.batteryTemperatureK = 310;
    requireSameIdentity(thermal, thermalHot, "thermal-module identity drifted");

    auto both = definition();
    auto bothHot = both;
    bothHot.batteryTemperatureK = 290;
    requireSameIdentity(both, bothHot, "battery-plus-thermal identity included the fixed temperature");
}
} // namespace prototype_session_test
