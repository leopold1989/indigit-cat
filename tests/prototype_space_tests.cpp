#include "vehicle/prototype_design_space.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <cmath>
#include <functional>
#include <iostream>
#include <limits>
#include <set>
#include <type_traits>

namespace {
using namespace vehicle::prototype;
using namespace vehicle::component;
void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}
void near(double actual, double expected) {
    require(std::isfinite(actual) && std::abs(actual - expected) <= 1e-10 * std::max(1., std::abs(expected)), "independent mass/CG/inertia oracle differs");
}
template <class F>
void rejects(F action, SpaceErrorCode code) {
    try {
        action();
    } catch (const SpaceError& e) {
        require(e.code() == code && !e.path().empty(), "wrong space diagnostic: " + std::string(e.what()));
        std::cout << "rejected code=" << static_cast<int>(e.code()) << " path=" << e.path() << '\n';
        return;
    }
    throw std::runtime_error("accepted forbidden space input");
}
template <class T>
Parameter<T> parameter(T value, std::string unit, std::string identity, std::string frame, std::string point) {
    SourceRecord s;
    s.source = Source::Assumed;
    s.sourceReference = "inline:task11/" + identity;
    s.sourceHash = vehicle::common::sha256(s.sourceReference);
    s.applicableIdentity = std::move(identity);
    s.sourceVersion = "1";
    s.originalUnits = s.siUnits = std::move(unit);
    s.conversionReference = "identity SI";
    s.frame = std::move(frame);
    s.referencePoint = std::move(point);
    s.quantityDefinition = "original engineering fixture; not measured or OEM";
    s.extractionDate = "2026-11-10";
    s.licenseStatus = "original mathematical fixture";
    s.uncertainty = "missing";
    s.domainReference = "space-math/1";
    if constexpr (std::is_same_v<T, double>)
        s.valueRangeSI = {{-10000, 10000}};
    else
        s.valueRangeSI.assign(value.size(), {-10000, 10000});
    return {value, s};
}
ComponentModel model(const std::string& id, double mass) {
    ComponentModel m;
    m.key = {id, "1"};
    m.kind = ComponentKind::Body;
    m.domain = {"space-math", "1", "enumeration only", "no dynamics or science claim"};
    m.parameters[ParameterId::MassKg] = {"kg", parameter(mass, "kg", id, "F", "quantity_definition")};
    m.parameters[ParameterId::PeakPowerW] = {"W", {}};
    return m;
}
ComponentChoice choice(const ModelKey& key) {
    return {key, parameter(Vector3{}, "m", key.modelId, "F", "O_F"), parameter(identityRotation, "kg*m^2", key.modelId, "F", "CG_F")};
}
DesignSpaceInput fixture() {
    DesignSpaceInput f;
    f.assembly = {"space-math", "task11", "reference", {}, {}, {}};
    f.assembly.mounts.push_back({"body", "", parameter(identityRotation, "1", "space-math", "B", "O"), parameter(Vector3{}, "m", "space-math", "B", "O")});
    f.assembly.mounts.push_back({"module", "", parameter(identityRotation, "1", "space-math", "B", "O"), parameter(Vector3{0, 0, 1}, "m", "space-math", "B", "O")});
    for (std::size_t k = 0; k < 4; ++k) {
        const auto id = "wheel" + std::to_string(k);
        const Vector3 c{k < 2 ? 2. : -2., k % 2 == 0 ? 2. : -2., .5};
        const auto m = model(id, 1);
        f.catalog.importModels({m});
        f.catalog.importInstances({{id, m.key}});
        f.assembly.elements.push_back({id, id, "body", static_cast<MassGroup>(k + 1), MassShape::Rigid, parameter(c, "m", id, "F", "O_F"), parameter(identityRotation, "kg*m^2", id, "F", "CG_F"), {}});
        f.assembly.wheels[k] = {"body", parameter(c, "m", "space-math", "body", "O_body"), parameter(Vector3{c[0], c[1], 0}, "m", "space-math", "body", "O_body"), parameter(.5, "m", "space-math", "body", "O_body"), parameter(.5, "m", "space-math", "body", "O_body"), parameter(.5, "kg*m^2", "space-math", "body", "O_body"), {}};
    }
    f.catalog.importModels({model("light", 2), model("heavy", 4)});
    f.catalog.importInstances({{"payload", {"light", "1"}}});
    const auto c = choice({"light", "1"});
    f.assembly.elements.push_back({"payload", "payload", "module", MassGroup::Sprung, MassShape::Rigid, c.localCgM, c.inertiaAtLocalCgKgM2, {}});
    f.components = {{"payload", {choice({"heavy", "1"}), c}}};
    f.placements = {{"module", SpaceTarget::TranslationY, "m", Range{0, 1}, 2}};
    f.uncertainInputs = {{{"light", "1"}, ParameterId::PeakPowerW}};
    f.models = {{"light-dynamics", "1", vehicle::common::sha256("light dynamics 1"), {"light"}}};
    for (const std::string id : {"light", "heavy", "wheel0", "wheel1", "wheel2", "wheel3", "space-math"})
        f.sourceFamilies.push_back({id, "1", vehicle::common::sha256("family " + id), {"inline:task11/" + id}});
    return f;
}
const SpaceRequest request{42, 4, {}};
void deterministic() {
    static_assert(std::is_same_v<decltype(std::declval<const DesignCase&>().assembly().total()), const AssemblyGroupProperties&>);
    auto input = fixture();
    PrototypeDesignSpace space(input);
    const auto& cases = space.expand(request);
    require(space.caseCount() == 4 && cases.size() == 4, "two components x two positions must give exactly four cases");
    std::set<std::string> ids;
    for (std::size_t i = 0; i < cases.size(); ++i) {
        const bool heavy = i < 2;
        const double mass = heavy ? 4 : 2, y = i % 2;
        const auto& a = cases[i].assembly();
        require(a.catalog().instance("payload").model.modelId == (heavy ? "heavy" : "light"), "stable ModelKey order");
        near(a.mountTransform("module").t[1], y);
        near(a.total().massKg, mass + 4);
        near(a.total().cgM[1], mass * y / (mass + 4));
        near(a.total().cgM[2], (mass + 2) / (mass + 4));
        near(a.total().inertiaAtCgKgM2[0], 21 + mass / (mass + 4) + 4 * mass * y * y / (mass + 4));
        require(ids.insert(cases[i].caseId()).second && cases[i].caseId().size() == 64, "independent nonempty case IDs");
        require(cases[i].acceptsResult(cases[i].resultBinding()), "same revision result must be current");
        std::cout << "case[" << i << "]=" << cases[i].caseId() << " model=" << (heavy ? "heavy" : "light") << " y=" << y << " mass=" << a.total().massKg << " cgY=" << a.total().cgM[1] << '\n';
    }
    PrototypeDesignSpace replay(input);
    const auto& again = replay.expand(request);
    for (std::size_t i = 0; i < cases.size(); ++i)
        require(again[i].caseId() == cases[i].caseId() && again[i].canonicalBytes() == cases[i].canonicalBytes(), "exact ordered replay");
    input.components[0].choices[0].localCgM.value = Vector3{100, 100, 100};
    (*input.assembly.mounts[1].translationM.value)[1] = 99;
    near(cases[0].assembly().total().cgM[1], 0);
    near(cases[1].assembly().total().cgM[1], .5);
    require(!cases[0].acceptsResult(cases[1].resultBinding()), "result cannot cross independent positions");
    for (int edit = 0; edit < 7; ++edit) {
        auto changed = fixture();
        if (edit == 0) {
            auto revised = model("light", 2);
            revised.key.version = "2";
            changed.catalog.importModels({revised});
            changed.components[0].choices[1] = choice(revised.key);
        }
        if (edit == 1)
            changed.models[0].version = "2";
        if (edit == 2)
            changed.models[0].sha256 = vehicle::common::sha256("revised algorithm");
        if (edit == 3)
            changed.sourceFamilies[0].version = "measurement-2";
        if (edit == 4)
            changed.sourceFamilies[0].sha256 = vehicle::common::sha256("new measurement");
        if (edit == 5)
            changed.catalog.importModels({model("unused", 100)});
        if (edit == 6) {
            ComponentCatalog measured;
            for (const auto& key : changed.catalog.findModels(ComponentKind::Body)) {
                auto item = changed.catalog.model(key);
                if (key.modelId == "light") {
                    auto& source = *item.parameters.at(ParameterId::MassKg).data.source;
                    source.source = Source::Measured;
                    source.sourceVersion = "measurement-2";
                    source.sourceHash = vehicle::common::sha256("new mass measurement");
                }
                measured.importModels({item});
            }
            for (const auto& e : changed.assembly.elements)
                measured.importInstances({changed.catalog.instance(e.instanceId)});
            changed.catalog = std::move(measured);
        }
        PrototypeDesignSpace next(std::move(changed));
        const auto& revisions = next.expand(request);
        for (std::size_t i = 0; i < 4; ++i) {
            const bool current = edit == 5 || i < 2;
            require(revisions[i].acceptsResult(cases[i].resultBinding()) == current, "selective component/model/source-family invalidation");
        }
        std::cout << "revision=" << edit << " heavy current=true light current=" << (edit == 5) << '\n';
    }
    auto reversed = fixture();
    std::reverse(reversed.components[0].choices.begin(), reversed.components[0].choices.end());
    std::reverse(reversed.sourceFamilies.begin(), reversed.sourceFamilies.end());
    std::reverse(reversed.assembly.elements.begin(), reversed.assembly.elements.end());
    PrototypeDesignSpace reordered(reversed);
    const auto& ordered = reordered.expand(request);
    for (std::size_t i = 0; i < 4; ++i)
        require(ordered[i].caseId() == cases[i].caseId(), "insertion order changed identity");
    PrototypeDesignSpace newSeed(fixture());
    require(newSeed.expand({43, 4, {}})[0].caseId() != cases[0].caseId(), "fixed seed belongs to identity");
    auto signedZero = fixture();
    signedZero.placements[0].bounds->lo = -0.;
    PrototypeDesignSpace normalized(signedZero);
    require(normalized.expand(request)[0].caseId() == cases[0].caseId(), "finite canonical identity must normalize signed zero");
    const auto& unknown = space.input().catalog.model({"light", "1"}).parameters.at(ParameterId::PeakPowerW);
    require(!unknown.data.value && !unknown.data.source, "unknown uncertain parameter hidden or invented");
}
void rejectDerived() {
    for (const auto target : {SpaceTarget::TotalMass, SpaceTarget::CgX, SpaceTarget::CgY, SpaceTarget::CgZ, SpaceTarget::Inertia, SpaceTarget::SourceParameter, SpaceTarget::Component}) {
        auto bad = fixture();
        bad.placements[0].target = target;
        rejects([&] { PrototypeDesignSpace s(bad); }, SpaceErrorCode::ReadOnlyTarget);
    }
    struct Row {
        std::function<void(DesignSpaceInput&)> edit;
        SpaceErrorCode code;
    };
    const std::vector<Row> rows{
        {[](auto& x) { x.placements[0].unit = "mm"; }, SpaceErrorCode::InvalidUnits},
        {[](auto& x) { x.placements[0].bounds.reset(); }, SpaceErrorCode::UnboundedDimension},
        {[](auto& x) { x.placements[0].bounds = Range{2, 1}; }, SpaceErrorCode::InvalidDomain},
        {[](auto& x) { x.placements[0].bounds = Range{0, INFINITY}; }, SpaceErrorCode::InvalidDomain},
        {[](auto& x) { x.placements[0].bounds = Range{NAN, 1}; }, SpaceErrorCode::InvalidDomain},
        {[](auto& x) { x.placements[0].samples = 0; }, SpaceErrorCode::UnboundedDimension},
        {[](auto& x) { x.placements[0].samples = 1; }, SpaceErrorCode::InvalidDomain},
        {[](auto& x) { x.placements[0].bounds = Range{0, 10001}; }, SpaceErrorCode::InvalidDomain},
        {[](auto& x) { x.placements.push_back(x.placements[0]); }, SpaceErrorCode::DuplicateTarget},
        {[](auto& x) { x.components.push_back(x.components[0]); }, SpaceErrorCode::DuplicateTarget},
        {[](auto& x) { x.components[0].choices.push_back(x.components[0].choices[0]); }, SpaceErrorCode::DuplicateTarget},
        {[](auto& x) { x.components[0].choices.clear(); }, SpaceErrorCode::UnboundedDimension},
        {[](auto& x) { x.placements[0].mountId = "missing"; }, SpaceErrorCode::InvalidInput},
        {[](auto& x) { x.placements[0].target = static_cast<SpaceTarget>(99); }, SpaceErrorCode::InvalidInput},
        {[](auto& x) { x.sourceFamilies.pop_back(); }, SpaceErrorCode::InvalidInput},
        {[](auto& x) { x.sourceFamilies[0].sha256 = "bad"; }, SpaceErrorCode::InvalidInput},
        {[](auto& x) { x.sourceFamilies[0].version.clear(); }, SpaceErrorCode::InvalidInput},
        {[](auto& x) { x.sourceFamilies.push_back(x.sourceFamilies[0]); }, SpaceErrorCode::DuplicateTarget},
        {[](auto& x) { x.sourceFamilies[0].sourceReferences = {"unknown source"}; }, SpaceErrorCode::InvalidInput},
        {[](auto& x) { x.models[0].componentModelIds = {"unknown model"}; }, SpaceErrorCode::InvalidInput},
        {[](auto& x) { x.models[0].version.clear(); }, SpaceErrorCode::InvalidInput},
        {[](auto& x) { x.models.push_back(x.models[0]); }, SpaceErrorCode::DuplicateTarget},
        {[](auto& x) { x.uncertainInputs.push_back(x.uncertainInputs[0]); }, SpaceErrorCode::DuplicateTarget},
        {[](auto& x) { x.uncertainInputs[0].parameter = ParameterId::ChargeC; }, SpaceErrorCode::InvalidInput},
        {[](auto& x) { x.placements[0].samples = std::numeric_limits<std::size_t>::max(); }, SpaceErrorCode::CartesianOverflow}};
    for (const auto& row : rows) {
        auto bad = fixture();
        row.edit(bad);
        rejects([&] { PrototypeDesignSpace s(bad); }, row.code);
    }
    PrototypeDesignSpace limited(fixture());
    rejects([&] { limited.expand({42, 0, {}}); }, SpaceErrorCode::BudgetExceeded);
    rejects([&] { limited.expand({42, 3, {}}); }, SpaceErrorCode::BudgetExceeded);
    require(limited.usage() == SpaceUsage{}, "rejected preflight reserved/allocated cases");
    const auto& cases = limited.expand(request);
    const auto receipt = limited.usage();
    require(receipt == SpaceUsage{4, true}, "explicit expansion usage not charged");
    const auto id = cases[0].caseId();
    for (const auto resume : {SpaceResume{id, 4}, SpaceResume{"mismatch", 0}, SpaceResume{id, 0}}) {
        rejects([&] { limited.expand({42, 4, resume}); }, SpaceErrorCode::ResumeUnsupported);
        require(limited.usage() == receipt && cases[0].caseId() == id, "resume reset usage or mutated accepted cases");
    }
    rejects([&] { limited.expand(request); }, SpaceErrorCode::ResumeUnsupported);
    rejects([&] { limited.expand({43, 100, {}}); }, SpaceErrorCode::ResumeUnsupported);
    require(limited.usage() == receipt, "study restart bypass reset usage");
    PrototypeDesignSpace fresh(fixture());
    rejects([&] { fresh.expand({42, 4, SpaceResume{id, 4}}); }, SpaceErrorCode::ResumeUnsupported);
    require(fresh.usage() == SpaceUsage{}, "unsupported fresh resume charged or cleared usage");
    auto overflow = fixture();
    overflow.assembly.mounts[1].translationM.source->valueRangeSI[1] = {0, 1e308};
    overflow.placements[0].bounds = Range{0, 1e308};
    PrototypeDesignSpace lateFailure(overflow);
    bool failed = false;
    try {
        lateFailure.expand(request);
    } catch (const ComponentError& e) {
        require(e.code() == ErrorCode::DerivedOverflow, "wrong late assembly failure");
        failed = true;
        std::cout << "late materialization rejected: " << e.what() << '\n';
    }
    require(failed && lateFailure.usage() == SpaceUsage{4, true}, "failed expansion must retain reserved budget");
    rejects([&] { lateFailure.expand(request); }, SpaceErrorCode::ResumeUnsupported);
    auto parent = model("official", 2);
    parent.parameters.at(ParameterId::MassKg).data.source->source = Source::OfficialSpec;
    auto scaled = model("custom", 4);
    scaled.key.version = "2";
    scaled.parameters.at(ParameterId::MassKg).data.source->sourceVersion = "2";
    const auto accepted = revisedComponent(parent, scaled);
    require(accepted.parameters.at(ParameterId::MassKg).data.value == 4 && accepted.parameters.at(ParameterId::MassKg).data.source->source == Source::Assumed, "custom revision lost value/provenance");
    for (int edit = 0; edit < 5; ++edit) {
        auto bad = scaled;
        auto& s = *bad.parameters.at(ParameterId::MassKg).data.source;
        if (edit == 0)
            s.source = Source::OfficialSpec;
        if (edit == 1)
            s.sourceHash = parent.parameters.at(ParameterId::MassKg).data.source->sourceHash;
        if (edit == 2)
            s.sourceVersion = "1";
        if (edit == 3) {
            bad.key = parent.key;
            s.applicableIdentity = "official";
        }
        if (edit == 4) {
            bad.key.modelId = parent.key.modelId;
            s.applicableIdentity = "official";
        }
        rejects([&] { (void)revisedComponent(parent, bad); }, SpaceErrorCode::InvalidRevision);
    }
    std::cout << "resume rejected; reservedCases=" << limited.usage().reservedCases << "; OEM modifications require new identity/hash/version and non-official provenance\n";
}
} // namespace
int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    try {
        const std::string name = argv[1];
        if (name == "deterministic")
            deterministic();
        else if (name == "reject_derived")
            rejectDerived();
        else
            return 2;
        std::cout << "prototype_space." << name << " passed\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
