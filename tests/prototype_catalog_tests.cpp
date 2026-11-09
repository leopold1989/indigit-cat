#include "vehicle/prototype_catalog.hpp"
#include "vehicle/common/sha256.hpp"
#include <functional>
#include <iostream>
#include <limits>

namespace {
using namespace vehicle::prototype;
using namespace vehicle::component;
void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}
template <class F>
void rejects(F action, ErrorCode code, const std::string& path) {
    try {
        action();
    } catch (const ComponentError& e) {
        require(e.code() == code && e.fieldPath() == path, "wrong diagnostic: " + std::string(e.what()));
        return;
    }
    throw std::runtime_error("accepted invalid input at " + path);
}
SourceRecord source(const ComponentModel& m, std::string unit, Range range) {
    SourceRecord s;
    s.source = Source::Assumed;
    s.sourceReference = "inline:original task7 supplier metadata; not a real vehicle";
    s.sourceHash = vehicle::common::sha256("original assumed task7 input, SI");
    s.applicableIdentity = m.key.modelId;
    s.sourceVersion = "assumption-1";
    s.originalUnits = s.siUnits = std::move(unit);
    s.conversionReference = "identity SI";
    s.frame = "component-local";
    s.referencePoint = "supplier quantity definition";
    s.quantityDefinition = "assumed catalog scalar, no running capability claim";
    s.extractionDate = "2026-11-10";
    s.licenseStatus = "original fixture";
    s.uncertainty = "missing";
    s.domainReference = m.domain.id + "/" + m.domain.version;
    s.valueRangeSI = {range};
    return s;
}
ComponentModel fixture(ComponentKind kind = ComponentKind::Ice) {
    ComponentModel m;
    m.key = {kind == ComponentKind::Ice ? "math-ice" : "math-ev", "1"};
    m.kind = kind;
    m.domain = {"catalog-bench", "1", "metadata import exercise", "no assembly, dynamics or vehicle validation"};
    m.parameters[ParameterId::MassKg] = {"kg", {kind == ComponentKind::Ice ? 120. : 80., source(m, "kg", {1, 1000})}};
    m.parameters[ParameterId::PeakPowerW] = {"W", {std::nullopt, std::nullopt}};
    if (kind == ComponentKind::Ice)
        m.price = {{900., source(m, "USD", {0, 10000})}, "USD", "2026", "one unit, tax excluded"};
    return m;
}
std::string prefix(const ComponentModel& m) {
    return "models." + m.key.modelId + "@" + m.key.version;
}
void roundtrip() {
    auto ice = fixture(), ev = fixture(ComponentKind::ElectricDrive);
    ComponentCatalog catalog;
    catalog.importModels({ev, ice});
    catalog.importInstances({{"motor-left", ev.key}, {"motor-right", ev.key}, {"engine", ice.key}});
    const auto hash = catalog.sha256(), bytes = catalog.canonicalBytes(), modelHash = catalog.modelSha256(ev.key);
    require(catalog.findModels(ComponentKind::Ice) == std::vector<ModelKey>{ice.key}, "ICE query exact set");
    require(catalog.findModels(ComponentKind::ElectricDrive) == std::vector<ModelKey>{ev.key}, "EV query exact set");
    require(catalog.findModels(ComponentKind::Battery).empty(), "empty kind query");
    require(catalog.instance("motor-left").model == ev.key && catalog.instance("motor-right").model == ev.key, "same model, distinct instances");
    const auto restored = ComponentCatalog::fromCanonical(bytes);
    require(restored.sha256() == hash && restored.canonicalBytes() == bytes, "canonical roundtrip");
    require(hash == vehicle::common::sha256(bytes) && restored.modelSha256(ev.key) == modelHash, "content identities");
    const auto& mass = restored.model(ev.key).parameters.at(ParameterId::MassKg);
    require(mass.data.value == 80. && mass.unit == "kg" && mass.data.source->source == Source::Assumed, "typed SI value and provenance");
    require(mass.data.source->sourceHash == vehicle::common::sha256("original assumed task7 input, SI"), "original hash preserved");
    require(mass.data.source->valueRangeSI == std::vector<Range>{{1, 1000}} && mass.data.source->domainReference == "catalog-bench/1", "domain retained");
    require(!restored.model(ev.key).price.amount.value && !restored.model(ev.key).price.amount.source, "missing price remains absent");
    require(!restored.model(ev.key).parameters.at(ParameterId::PeakPowerW).data.value, "missing optional power remains absent");
    require(restored.model(ice.key).price.amount.value == 900. && restored.model(ice.key).price.year == "2026", "price retained");
    rejects([&] { (void)restored.costOrder(ComponentKind::ElectricDrive); }, ErrorCode::MissingParameter, prefix(ev) + ".price");
    require(restored.costOrder(ComponentKind::Ice) == std::vector<ModelKey>{ice.key}, "priced kind sortable");
    ComponentCatalog reordered;
    reordered.importModels({ice, ev});
    reordered.importInstances({{"engine", ice.key}, {"motor-right", ev.key}, {"motor-left", ev.key}});
    require(reordered.canonicalBytes() == bytes, "insertion order independent");
    ice.parameters.at(ParameterId::MassKg).data.value = 999.;
    require(catalog.model(ice.key).parameters.at(ParameterId::MassKg).data.value == 120., "catalog owns imported data");
    catalog.importInstances({{"motor-spare", ev.key}});
    require(catalog.modelSha256(ev.key) == modelHash && catalog.sha256() != hash, "instance identity separate from model hash");
    for (int edit = 0; edit != 4; ++edit) {
        auto changed = ev;
        if (edit == 0)
            changed.parameters.at(ParameterId::MassKg).data.value = 81.;
        if (edit == 1)
            changed.key.version = "2";
        if (edit == 2)
            changed.parameters.at(ParameterId::MassKg).data.source->sourceHash = vehicle::common::sha256("revised source");
        if (edit == 3)
            changed.domain.limitations += "; revised domain";
        ComponentCatalog other;
        other.importModels({changed});
        require(other.modelSha256(changed.key) != modelHash, "value/version/source/domain changes model identity");
    }
    auto version2 = ev;
    version2.key.version = "2";
    catalog.importModels({version2});
    require(catalog.findModels(ComponentKind::ElectricDrive) == std::vector<ModelKey>{ev.key, version2.key}, "model versions coexist");
    auto zero = ev;
    zero.parameters[ParameterId::ResistanceOhm] = {"ohm", {0., source(zero, "ohm", {0, 10})}};
    ComponentCatalog explicitZero;
    explicitZero.importModels({zero});
    require(ComponentCatalog::fromCanonical(explicitZero.canonicalBytes()).model(zero.key).parameters.at(ParameterId::ResistanceOhm).data.value == 0., "explicit zero retained");
    for (auto provenance : {Source::OfficialSpec, Source::Measured, Source::Calibrated, Source::Estimated, Source::Assumed}) {
        auto item = ev;
        auto& s = *item.parameters.at(ParameterId::MassKg).data.source;
        s.source = provenance;
        s.sourceReference += "\n: embedded delimiters";
        if (provenance == Source::Calibrated)
            s.calibration = CalibrationRecord{"fixture method", "fit", vehicle::common::sha256("fit"), {"fit-run"}, "holdout", vehicle::common::sha256("holdout"), {"holdout-run"}};
        ComponentCatalog c;
        c.importModels({item});
        const auto back = ComponentCatalog::fromCanonical(c.canonicalBytes());
        require(back.canonicalBytes() == c.canonicalBytes() && back.model(item.key).parameters.at(ParameterId::MassKg).data.source->source == provenance, "all five sources and complete records roundtrip");
    }
    auto cheaper = fixture();
    cheaper.key.version = "2";
    cheaper.price.amount.value = 500.;
    ComponentCatalog priced;
    priced.importModels({fixture(), cheaper});
    require(priced.costOrder(ComponentKind::Ice) == std::vector<ModelKey>{cheaper.key, fixture().key}, "ascending numeric price");
    require(ComponentCatalog::fromCanonical(ComponentCatalog{}.canonicalBytes()).sha256() == ComponentCatalog{}.sha256(), "empty catalog roundtrip");
}
void rejectInvalid() {
    const auto ice = fixture();
    ComponentCatalog catalog;
    catalog.importModels({ice});
    catalog.importInstances({{"engine", ice.key}});
    const auto bytes = catalog.canonicalBytes(), hash = catalog.sha256();
    const auto unchanged = [&] { require(catalog.canonicalBytes() == bytes && catalog.sha256() == hash, "rejected batch mutated catalog"); };
    struct Invalid {
        std::function<void(ComponentModel&)> edit;
        ErrorCode code;
        std::string path;
    };
    const auto massPath = prefix(ice) + ".parameters.massKg";
    const std::vector<Invalid> invalid{
        {[](auto& m) { m.parameters.at(ParameterId::MassKg).data.value = -1.; }, ErrorCode::InvalidMass, massPath},
        {[](auto& m) { m.parameters.at(ParameterId::MassKg).data.value = 0.; }, ErrorCode::InvalidMass, massPath},
        {[](auto& m) { m.parameters.erase(ParameterId::MassKg); }, ErrorCode::MissingParameter, massPath},
        {[](auto& m) { m.parameters.at(ParameterId::MassKg).data.value.reset(); m.parameters.at(ParameterId::MassKg).data.source.reset(); }, ErrorCode::MissingParameter, massPath},
        {[](auto& m) { m.parameters.at(ParameterId::MassKg).data.source->source = static_cast<Source>(99); }, ErrorCode::UnknownSource, "source"},
        {[](auto& m) { m.parameters.at(ParameterId::MassKg).data.source.reset(); }, ErrorCode::MissingSource, massPath + ".source"},
        {[](auto& m) { m.parameters.at(ParameterId::MassKg).unit = "g"; }, ErrorCode::InvalidUnits, massPath + ".unit"},
        {[](auto& m) { m.parameters.at(ParameterId::MassKg).data.source->siUnits = "m"; }, ErrorCode::InvalidUnits, massPath + ".source.siUnits"},
        {[](auto& m) { m.parameters.at(ParameterId::MassKg).data.source->sourceHash = std::string(64, '0'); }, ErrorCode::InvalidSourceHash, massPath + ".source.sourceHash"},
        {[](auto& m) { m.parameters.at(ParameterId::MassKg).data.source->applicableIdentity = "other"; }, ErrorCode::SourceIdentityMismatch, massPath + ".source.applicableIdentity"},
        {[](auto& m) { m.parameters.at(ParameterId::MassKg).data.source->valueRangeSI = {{1, 100}}; }, ErrorCode::OutOfParameterDomain, massPath},
        {[](auto& m) { m.parameters.at(ParameterId::MassKg).data.source->valueRangeSI = {{100, 1}}; }, ErrorCode::InvalidDomain, massPath + ".source.valueRangeSI"},
        {[](auto& m) { m.domain.id.clear(); }, ErrorCode::MissingDomain, prefix(ice) + ".domain"},
        {[](auto& m) { m.kind = static_cast<ComponentKind>(99); }, ErrorCode::InvalidParameter, "kind"},
        {[](auto& m) { m.kind.reset(); }, ErrorCode::MissingParameter, prefix(ice) + ".kind"},
        {[](auto& m) { m.parameters[static_cast<ParameterId>(99)] = {}; }, ErrorCode::InvalidParameter, "parameter"},
        {[](auto& m) { m.price.amount.value = -1.; }, ErrorCode::InvalidParameter, prefix(ice) + ".price"},
        {[](auto& m) { m.price.currency.clear(); }, ErrorCode::MissingParameter, prefix(ice) + ".price"}};
    for (const auto& row : invalid) {
        auto bad = ice;
        row.edit(bad);
        rejects([&] { catalog.importModels({fixture(ComponentKind::ElectricDrive), bad}); }, row.code, row.path);
        unchanged();
    }
    for (double x : {std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity(), -std::numeric_limits<double>::infinity()}) {
        auto bad = ice;
        bad.parameters.at(ParameterId::MassKg).data.value = x;
        rejects([&] { catalog.importModels({bad}); }, ErrorCode::NonFiniteParameter, massPath);
        unchanged();
    }
    rejects([&] { catalog.importModels({ice}); }, ErrorCode::InvalidParameter, prefix(ice));
    unchanged();
    ComponentCatalog empty;
    rejects([&] { empty.importModels({ice, ice}); }, ErrorCode::InvalidParameter, prefix(ice));
    require(empty.canonicalBytes() == ComponentCatalog{}.canonicalBytes(), "duplicate batch is atomic");
    rejects([&] { catalog.importInstances({{"new", ice.key}, {"engine", ice.key}}); }, ErrorCode::InvalidParameter, "instances.engine");
    unchanged();
    rejects([&] { catalog.importInstances({{"new", ice.key}, {"new", ice.key}}); }, ErrorCode::InvalidParameter, "instances.new");
    unchanged();
    rejects([&] { catalog.importInstances({{"new", {"unknown", "1"}}}); }, ErrorCode::MissingParameter, "models.unknown@1");
    unchanged();
    rejects([&] { catalog.importInstances({{" ", ice.key}}); }, ErrorCode::MissingParameter, "instanceId");
    unchanged();
    rejects([&] { (void)catalog.model({"absent", "1"}); }, ErrorCode::MissingParameter, "models.absent@1");
    rejects([&] { (void)catalog.instance("absent"); }, ErrorCode::MissingParameter, "instances.absent");
    rejects([&] { (void)sourceFromString("synthetic"); }, ErrorCode::UnknownSource, "source");
    auto conflict = ice;
    conflict.key.version = "2";
    conflict.kind = ComponentKind::Battery;
    rejects([&] { catalog.importModels({conflict}); }, ErrorCode::InvalidParameter, prefix(conflict));
    unchanged();
    auto missing = ice;
    missing.key.version = "2";
    missing.price = {};
    ComponentCatalog partial;
    partial.importModels({ice, missing});
    rejects([&] { (void)partial.costOrder(ComponentKind::Ice); }, ErrorCode::MissingParameter, prefix(missing) + ".price");
    auto incomparable = ice;
    incomparable.key.version = "2";
    incomparable.price.year = "2025";
    partial = {};
    partial.importModels({ice, incomparable});
    rejects([&] { (void)partial.costOrder(ComponentKind::Ice); }, ErrorCode::InvalidUnits, prefix(incomparable) + ".price");
    for (const auto& malformed : {std::string{}, bytes.substr(0, bytes.size() - 1), bytes + "junk", std::string("999999999999999999999999999999:x")})
        rejects([&] { (void)ComponentCatalog::fromCanonical(malformed); }, ErrorCode::InvalidParameter, "canonicalBytes");
    unchanged();
}
} // namespace
int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    try {
        const std::string name = argv[1];
        if (name == "roundtrip")
            roundtrip();
        else if (name == "reject_invalid")
            rejectInvalid();
        else
            return 2;
        std::cout << "prototype_catalog." << name << " passed\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
