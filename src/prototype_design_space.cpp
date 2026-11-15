#include "vehicle/prototype_design_space.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>
#include <limits>
#include <set>
#include <tuple>

namespace vehicle::prototype {
namespace {
using namespace component;
[[noreturn]] void fail(SpaceErrorCode code, const std::string& path) {
    throw SpaceError(code, path);
}
void required(const std::string& value, const std::string& path) {
    if (value.find_first_not_of(" \t\r\n") == std::string::npos)
        fail(SpaceErrorCode::InvalidInput, path);
}
void hashCheck(const std::string& hash) {
    if (hash.size() != 64 || hash == std::string(64, '0') || !std::all_of(hash.begin(), hash.end(), [](char c) { return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'); }))
        fail(SpaceErrorCode::InvalidInput, "dependency.sha256");
}
void text(std::string& bytes, std::string_view value) {
    bytes += std::to_string(value.size()) + ":" + std::string(value);
}
std::size_t axis(SpaceTarget target) {
    switch (target) {
    case SpaceTarget::TranslationX:
        return 0;
    case SpaceTarget::TranslationY:
        return 1;
    case SpaceTarget::TranslationZ:
        return 2;
    default:
        fail(SpaceErrorCode::ReadOnlyTarget, "placement.target");
    }
}
void multiply(std::size_t& count, std::size_t dimension) {
    if (dimension == 0)
        fail(SpaceErrorCode::UnboundedDimension, "cartesian.dimension");
    if (dimension > std::numeric_limits<std::size_t>::max() / count)
        fail(SpaceErrorCode::CartesianOverflow, "cartesian.product");
    count *= dimension;
}
using Selections = std::map<std::string, ModelKey>;
ComponentCatalog selectedCatalog(const DesignSpaceInput& input, const Selections& selections) {
    std::set<std::string> instances;
    for (const auto& element : input.assembly.elements) {
        instances.insert(element.instanceId);
        if (element.coveredInstanceIds)
            instances.insert(element.coveredInstanceIds->begin(), element.coveredInstanceIds->end());
    }
    ComponentCatalog result;
    std::set<ModelKey> imported;
    for (const auto& id : instances) {
        const auto found = selections.find(id);
        const auto key = found == selections.end() ? input.catalog.instance(id).model : found->second;
        if (imported.insert(key).second)
            result.importModels({input.catalog.model(key)});
        result.importInstances({{id, key}});
    }
    return result;
}
template <class T>
void sourceRef(std::set<std::string>& refs, const Parameter<T>& p) {
    if (p.source)
        refs.insert(p.source->sourceReference);
}
std::set<std::string> sourceReferences(const ComponentCatalog& catalog, const AssemblyDefinition& definition) {
    std::set<std::string> refs;
    for (const auto& e : definition.elements) {
        const auto& model = catalog.model(catalog.instance(e.instanceId).model);
        for (const auto& [id, p] : model.parameters) {
            (void)id;
            sourceRef(refs, p.data);
        }
        sourceRef(refs, model.price.amount);
        sourceRef(refs, e.localCgM);
        sourceRef(refs, e.inertiaAtLocalCgKgM2);
    }
    for (const auto& m : definition.mounts) {
        sourceRef(refs, m.rotation);
        sourceRef(refs, m.translationM);
    }
    for (const auto& w : definition.wheels) {
        sourceRef(refs, w.centerM);
        sourceRef(refs, w.contactM);
        sourceRef(refs, w.loadedRadiusM);
        sourceRef(refs, w.effectiveRadiusM);
        sourceRef(refs, w.spinInertiaKgM2);
        if (w.rotor) {
            sourceRef(refs, w.rotor->massKg);
            sourceRef(refs, w.rotor->transverseInertiaKgM2);
        }
    }
    return refs;
}
AssemblyMassElement& element(AssemblyDefinition& definition, const std::string& id) {
    const auto found = std::find_if(definition.elements.begin(), definition.elements.end(), [&](const auto& e) { return e.instanceId == id; });
    if (found == definition.elements.end())
        fail(SpaceErrorCode::InvalidInput, "components." + id);
    return *found;
}
AssemblyMount& mount(AssemblyDefinition& definition, const std::string& id) {
    const auto found = std::find_if(definition.mounts.begin(), definition.mounts.end(), [&](const auto& m) { return m.id == id; });
    if (found == definition.mounts.end())
        fail(SpaceErrorCode::InvalidInput, "placements." + id);
    return *found;
}
void designSource(Parameter<Vector3>& p) {
    auto& s = *p.source;
    const auto parentHash = s.sourceHash;
    std::string bytes;
    text(bytes, parentHash);
    for (double value : *p.value) {
        char buffer[64];
        const auto result = std::to_chars(buffer, buffer + sizeof(buffer), value == 0 ? 0. : value, std::chars_format::general, std::numeric_limits<double>::max_digits10);
        text(bytes, std::string_view(buffer, result.ptr));
    }
    s.source = Source::Assumed;
    s.calibration.reset();
    s.sourceVersion += "/design-placement-1";
    s.sourceHash = common::sha256(bytes);
    s.originalUnits = s.siUnits = "m";
    s.conversionReference = "SI design placement; parent source SHA256=" + parentHash;
}
} // namespace
SpaceError::SpaceError(SpaceErrorCode code, std::string path)
    : std::invalid_argument("design space: " + path), code_(code), path_(std::move(path)) {}
SpaceRole spaceRole(SpaceTarget target) {
    switch (target) {
    case SpaceTarget::Component:
        return SpaceRole::DiscreteComponent;
    case SpaceTarget::TranslationX:
    case SpaceTarget::TranslationY:
    case SpaceTarget::TranslationZ:
        return SpaceRole::ContinuousPlacement;
    case SpaceTarget::TotalMass:
    case SpaceTarget::CgX:
    case SpaceTarget::CgY:
    case SpaceTarget::CgZ:
    case SpaceTarget::Inertia:
        return SpaceRole::ReadOnlyDerived;
    case SpaceTarget::SourceParameter:
        return SpaceRole::UncertainSource;
    }
    fail(SpaceErrorCode::InvalidInput, "target");
}
ComponentModel revisedComponent(const ComponentModel& parent, ComponentModel candidate) {
    if (candidate.key == parent.key)
        fail(SpaceErrorCode::InvalidRevision, "revision.key");
    for (const auto& [id, original] : parent.parameters) {
        const auto found = candidate.parameters.find(id);
        if (found == candidate.parameters.end() || !original.data.value || !found->second.data.value || original.data.value == found->second.data.value)
            continue;
        const auto& revised = found->second.data.source;
        const auto& prior = original.data.source;
        if (!prior || !revised || revised->sourceHash == prior->sourceHash || revised->sourceVersion == prior->sourceVersion || revised->source == Source::OfficialSpec || (prior->source == Source::OfficialSpec && candidate.key.modelId == parent.key.modelId))
            fail(SpaceErrorCode::InvalidRevision, "revision." + std::string(parameterName(id)));
    }
    ComponentCatalog before, after;
    before.importModels({parent});
    after.importModels({candidate});
    return candidate;
}
DesignCase::DesignCase(PrototypeAssembly assembly, std::map<std::string, std::string> dependencies, std::uint64_t seed)
    : assembly_(std::move(assembly)), binding_{"", std::move(dependencies)} {
    text(canonical_, "prototype-design-case-1");
    text(canonical_, std::to_string(seed));
    text(canonical_, assembly_.canonicalBytes());
    for (const auto& [id, version] : binding_.dependencies) {
        text(canonical_, id);
        text(canonical_, version);
    }
    binding_.caseId = common::sha256(canonical_);
}
PrototypeDesignSpace::PrototypeDesignSpace(DesignSpaceInput input)
    : input_(std::move(input)) {
    std::sort(input_.components.begin(), input_.components.end(), [](const auto& a, const auto& b) { return a.instanceId < b.instanceId; });
    std::sort(input_.placements.begin(), input_.placements.end(), [](const auto& a, const auto& b) { return std::tie(a.mountId, a.target) < std::tie(b.mountId, b.target); });
    std::set<std::string> componentIds;
    std::set<std::pair<std::string, SpaceTarget>> targets;
    for (auto& c : input_.components) {
        if (!componentIds.insert(c.instanceId).second)
            fail(SpaceErrorCode::DuplicateTarget, "components." + c.instanceId);
        std::sort(c.choices.begin(), c.choices.end(), [](const auto& a, const auto& b) { return a.model < b.model; });
        std::set<ModelKey> choices;
        for (const auto& choice : c.choices)
            if (!choices.insert(choice.model).second)
                fail(SpaceErrorCode::DuplicateTarget, "components.choices");
        multiply(count_, c.choices.size());
    }
    for (const auto& p : input_.placements) {
        if (spaceRole(p.target) != SpaceRole::ContinuousPlacement)
            fail(SpaceErrorCode::ReadOnlyTarget, "placements.target");
        if (!targets.emplace(p.mountId, p.target).second)
            fail(SpaceErrorCode::DuplicateTarget, "placements." + p.mountId);
        if (p.unit != "m")
            fail(SpaceErrorCode::InvalidUnits, "placements.unit");
        if (!p.bounds)
            fail(SpaceErrorCode::UnboundedDimension, "placements.bounds");
        multiply(count_, p.samples);
        const auto r = *p.bounds;
        if (!std::isfinite(r.lo) || !std::isfinite(r.hi) || r.lo > r.hi || (p.samples == 1 ? r.lo != r.hi : r.lo == r.hi))
            fail(SpaceErrorCode::InvalidDomain, "placements.bounds");
    }
    if (count_ > cases_.max_size())
        fail(SpaceErrorCode::CartesianOverflow, "cartesian.storage");
    const PrototypeAssembly base(selectedCatalog(input_, {}), input_.assembly);
    auto knownRefs = sourceReferences(base.catalog(), input_.assembly);
    std::set<std::string> knownModels;
    for (const auto& e : input_.assembly.elements)
        knownModels.insert(base.catalog().instance(e.instanceId).model.modelId);
    for (const auto& c : input_.components) {
        for (const auto& choice : c.choices) {
            auto d = input_.assembly;
            auto& e = element(d, c.instanceId);
            if (input_.catalog.model(choice.model).kind != input_.catalog.model(input_.catalog.instance(c.instanceId).model).kind)
                fail(SpaceErrorCode::InvalidInput, "components.kind");
            e.localCgM = choice.localCgM;
            e.inertiaAtLocalCgKgM2 = choice.inertiaAtLocalCgKgM2;
            const auto catalog = selectedCatalog(input_, {{c.instanceId, choice.model}});
            const PrototypeAssembly checked(catalog, d);
            const auto refs = sourceReferences(catalog, d);
            knownRefs.insert(refs.begin(), refs.end());
            knownModels.insert(choice.model.modelId);
        }
    }
    for (const auto& p : input_.placements) {
        const auto& translation = mount(input_.assembly, p.mountId).translationM;
        const auto& domain = translation.source->valueRangeSI.at(axis(p.target));
        if (p.bounds->lo < domain.lo || p.bounds->hi > domain.hi)
            fail(SpaceErrorCode::InvalidDomain, "placements.sourceDomain");
        if (p.samples > 1) {
            const double step = 1. / static_cast<double>(p.samples - 1);
            if (std::lerp(p.bounds->lo, p.bounds->hi, step) <= p.bounds->lo || std::lerp(p.bounds->lo, p.bounds->hi, 1 - step) >= p.bounds->hi)
                fail(SpaceErrorCode::InvalidDomain, "placements.gridResolution");
        }
    }
    std::set<std::pair<ModelKey, ParameterId>> uncertain;
    for (const auto& u : input_.uncertainInputs) {
        if (!uncertain.emplace(u.model, u.parameter).second)
            fail(SpaceErrorCode::DuplicateTarget, "uncertainInputs");
        if (!input_.catalog.model(u.model).parameters.contains(u.parameter))
            fail(SpaceErrorCode::InvalidInput, "uncertainInputs.parameter");
    }
    std::set<std::string> modelIds, familyIds, familyRefs;
    for (auto& model : input_.models) {
        required(model.id, "models.id");
        required(model.version, "models.version");
        hashCheck(model.sha256);
        if (!modelIds.insert(model.id).second)
            fail(SpaceErrorCode::DuplicateTarget, "models.id");
        std::set<std::string> scope;
        for (const auto& id : model.componentModelIds)
            if (!knownModels.contains(id) || !scope.insert(id).second)
                fail(SpaceErrorCode::InvalidInput, "models.scope");
        std::sort(model.componentModelIds.begin(), model.componentModelIds.end());
    }
    for (auto& family : input_.sourceFamilies) {
        required(family.id, "families.id");
        required(family.version, "families.version");
        hashCheck(family.sha256);
        if (!familyIds.insert(family.id).second)
            fail(SpaceErrorCode::DuplicateTarget, "families.id");
        if (family.sourceReferences.empty())
            fail(SpaceErrorCode::InvalidInput, "families.members");
        for (const auto& ref : family.sourceReferences)
            if (!knownRefs.contains(ref) || !familyRefs.insert(ref).second)
                fail(SpaceErrorCode::InvalidInput, "families.members");
        std::sort(family.sourceReferences.begin(), family.sourceReferences.end());
    }
    if (familyRefs != knownRefs)
        fail(SpaceErrorCode::InvalidInput, "families.missingSourceMembership");
}
DesignCase PrototypeDesignSpace::materialize(std::size_t ordinal, std::uint64_t seed) const {
    auto definition = input_.assembly;
    std::set<std::string> editedMounts;
    for (auto it = input_.placements.rbegin(); it != input_.placements.rend(); ++it) {
        const auto index = ordinal % it->samples;
        ordinal /= it->samples;
        const double fraction = it->samples == 1 ? 0 : static_cast<double>(index) / static_cast<double>(it->samples - 1);
        (*mount(definition, it->mountId).translationM.value)[axis(it->target)] = std::lerp(it->bounds->lo, it->bounds->hi, fraction);
        editedMounts.insert(it->mountId);
    }
    for (const auto& id : editedMounts)
        designSource(mount(definition, id).translationM);
    Selections selections;
    for (auto it = input_.components.rbegin(); it != input_.components.rend(); ++it) {
        const auto& choice = it->choices[ordinal % it->choices.size()];
        ordinal /= it->choices.size();
        selections.emplace(it->instanceId, choice.model);
        auto& e = element(definition, it->instanceId);
        e.localCgM = choice.localCgM;
        e.inertiaAtLocalCgKgM2 = choice.inertiaAtLocalCgKgM2;
    }
    auto catalog = selectedCatalog(input_, selections);
    std::map<std::string, std::string> dependencies;
    std::set<std::string> modelIds;
    for (const auto& e : definition.elements) {
        const auto key = catalog.instance(e.instanceId).model;
        dependencies.emplace("component:" + e.instanceId, catalog.modelSha256(key));
        modelIds.insert(key.modelId);
    }
    for (const auto& model : input_.models)
        if (model.componentModelIds.empty() || std::any_of(model.componentModelIds.begin(), model.componentModelIds.end(), [&](const auto& id) { return modelIds.contains(id); })) {
            std::string bytes;
            text(bytes, model.version);
            text(bytes, model.sha256);
            dependencies.emplace("model:" + model.id, common::sha256(bytes));
        }
    const auto refs = sourceReferences(catalog, definition);
    for (const auto& family : input_.sourceFamilies)
        if (std::any_of(family.sourceReferences.begin(), family.sourceReferences.end(), [&](const auto& ref) { return refs.contains(ref); })) {
            std::string bytes;
            text(bytes, family.version);
            text(bytes, family.sha256);
            for (const auto& ref : family.sourceReferences)
                text(bytes, ref);
            dependencies.emplace("family:" + family.id, common::sha256(bytes));
        }
    return DesignCase(PrototypeAssembly(std::move(catalog), std::move(definition)), std::move(dependencies), seed);
}
const std::vector<DesignCase>& PrototypeDesignSpace::expand(const SpaceRequest& request) {
    if (request.resume || usage_.expansionStarted)
        fail(SpaceErrorCode::ResumeUnsupported, "expand.resumeOrRestart");
    if (request.maxCases == 0 || count_ > request.maxCases)
        fail(SpaceErrorCode::BudgetExceeded, "expand.maxCases");
    usage_ = {count_, true};
    std::vector<DesignCase> next;
    next.reserve(count_);
    for (std::size_t i = 0; i < count_; ++i)
        next.push_back(materialize(i, request.seed));
    cases_ = std::move(next);
    return cases_;
}
} // namespace vehicle::prototype
