#include "vehicle/prototype_catalog.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>
#include <limits>

namespace vehicle::prototype {
namespace {
using namespace component;
constexpr std::array<std::string_view, 10> kinds{"body", "ice", "electric_drive", "battery", "transmission", "suspension", "tire", "brake", "aero", "thermal"};
constexpr std::array<std::string_view, 16> names{"massKg", "peakPowerW", "continuousPowerW", "peakTorqueNm", "energyJ", "chargeC", "voltageV", "resistanceOhm", "heatCapacityJK", "conductanceWK", "ratio", "efficiency", "springRateNm", "dampingNsM", "radiusM", "frictionCoefficient"};
constexpr std::array<std::string_view, 16> units{"kg", "W", "W", "N*m", "J", "C", "V", "ohm", "J/K", "W/K", "1", "1", "N/m", "N*s/m", "m", "1"};
constexpr std::size_t maxBytes = 16 * 1024 * 1024;
[[noreturn]] void fail(ErrorCode code, const std::string& path, const std::string& reason) {
    throw ComponentError(code, path, reason);
}
bool blank(std::string_view s) {
    return s.find_first_not_of(" \t\r\n") == std::string_view::npos;
}
void required(std::string_view s, const std::string& path, ErrorCode code = ErrorCode::MissingParameter) {
    if (blank(s))
        fail(code, path, "missing");
}
std::string pathOf(const ModelKey& key) {
    return "models." + key.modelId + "@" + key.version;
}
void hashCheck(const std::string& s, const std::string& path) {
    if (s.size() != 64 || s == std::string(64, '0') || !std::all_of(s.begin(), s.end(), [](char c) { return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'); }))
        fail(ErrorCode::InvalidSourceHash, path, "expected non-placeholder lowercase SHA256");
}
void finite(double x, const std::string& path) {
    if (!std::isfinite(x))
        fail(ErrorCode::NonFiniteParameter, path, "non-finite");
}
constexpr auto sourceFields = std::to_array<std::pair<std::string SourceRecord::*, const char*>>({{&SourceRecord::sourceReference, "sourceReference"}, {&SourceRecord::sourceHash, "sourceHash"}, {&SourceRecord::applicableIdentity, "applicableIdentity"}, {&SourceRecord::sourceVersion, "sourceVersion"}, {&SourceRecord::originalUnits, "originalUnits"}, {&SourceRecord::siUnits, "siUnits"}, {&SourceRecord::conversionReference, "conversionReference"}, {&SourceRecord::frame, "frame"}, {&SourceRecord::referencePoint, "referencePoint"}, {&SourceRecord::quantityDefinition, "quantityDefinition"}, {&SourceRecord::extractionDate, "extractionDate"}, {&SourceRecord::licenseStatus, "licenseStatus"}, {&SourceRecord::uncertainty, "uncertainty"}, {&SourceRecord::domainReference, "domainReference"}});
void validateSource(const SourceRecord& s, const ComponentModel& m, const std::string& path) {
    if (!s.source)
        fail(ErrorCode::MissingSource, path + ".source", "missing");
    (void)sourceName(*s.source);
    for (const auto& [member, name] : sourceFields)
        required(s.*member, path + "." + name, ErrorCode::MissingSource);
    hashCheck(s.sourceHash, path + ".sourceHash");
    if (s.applicableIdentity != m.key.modelId)
        fail(ErrorCode::SourceIdentityMismatch, path + ".applicableIdentity", "model identity conflict");
    if (s.domainReference != m.domain.id + "/" + m.domain.version)
        fail(ErrorCode::InvalidDomain, path + ".domainReference", "domain identity conflict");
    if (s.valueRangeSI.size() != 1)
        fail(ErrorCode::MissingDomain, path + ".valueRangeSI", "one scalar interval required");
    const auto r = s.valueRangeSI.front();
    if (!std::isfinite(r.lo) || !std::isfinite(r.hi) || r.lo > r.hi || (r.lo == r.hi && blank(s.fixedConstraint)))
        fail(ErrorCode::InvalidDomain, path + ".valueRangeSI", "invalid or undeclared fixed interval");
    if (*s.source == Source::Calibrated && !s.calibration)
        fail(ErrorCode::MissingSource, path + ".calibration", "missing");
    if (s.calibration) {
        const auto& c = *s.calibration;
        const auto p = path + ".calibration";
        for (const auto* text : {&c.method, &c.calibrationGroup, &c.holdoutGroup})
            required(*text, p, ErrorCode::MissingSource);
        hashCheck(c.calibrationHash, p);
        hashCheck(c.holdoutHash, p);
        if (c.calibrationRuns.empty() || c.holdoutRuns.empty())
            fail(ErrorCode::MissingSource, p, "missing run groups");
        bool overlap = c.calibrationGroup == c.holdoutGroup || c.calibrationHash == c.holdoutHash;
        for (const auto& rId : c.calibrationRuns) {
            required(rId, p, ErrorCode::MissingSource);
            overlap = overlap || std::find(c.holdoutRuns.begin(), c.holdoutRuns.end(), rId) != c.holdoutRuns.end();
        }
        for (const auto& rId : c.holdoutRuns)
            required(rId, p, ErrorCode::MissingSource);
        if (overlap)
            fail(ErrorCode::InvalidSource, p, "calibration/holdout share original input");
    }
}
void validateParameter(const Parameter<double>& p, const ComponentModel& model, const std::string& path) {
    if (!p.value) {
        if (p.source)
            fail(ErrorCode::InvalidSource, path + ".source", "missing value cannot have supplied-value provenance");
        return;
    }
    finite(*p.value, path);
    if (!p.source)
        fail(ErrorCode::MissingSource, path + ".source", "missing");
    validateSource(*p.source, model, path + ".source");
    const auto r = p.source->valueRangeSI.front();
    if (*p.value < r.lo || *p.value > r.hi)
        fail(ErrorCode::OutOfParameterDomain, path, "outside supplied interval");
}
void validateModel(const ComponentModel& m) {
    required(m.key.modelId, "modelId");
    required(m.key.version, "version");
    const auto path = pathOf(m.key);
    if (!m.kind)
        fail(ErrorCode::MissingParameter, path + ".kind", "missing");
    (void)kindName(*m.kind);
    for (const auto* s : {&m.domain.id, &m.domain.version, &m.domain.purpose, &m.domain.limitations})
        required(*s, path + ".domain", ErrorCode::MissingDomain);
    const auto mass = m.parameters.find(ParameterId::MassKg);
    if (mass == m.parameters.end() || !mass->second.data.value)
        fail(ErrorCode::MissingParameter, path + ".parameters.massKg", "mass missing");
    for (const auto& [id, p] : m.parameters) {
        const auto pp = path + ".parameters." + std::string(parameterName(id));
        if (p.unit != parameterUnit(id))
            fail(ErrorCode::InvalidUnits, pp + ".unit", "expected SI unit");
        if (p.data.value) {
            const double x = *p.data.value;
            finite(x, pp);
            if (id == ParameterId::MassKg && x <= 0)
                fail(ErrorCode::InvalidMass, pp, "mass must be positive");
            if (x < 0 || ((id == ParameterId::ChargeC || id == ParameterId::VoltageV || id == ParameterId::HeatCapacityJK || id == ParameterId::Ratio || id == ParameterId::RadiusM) && x == 0) || (id == ParameterId::Efficiency && x > 1))
                fail(ErrorCode::InvalidParameter, pp, "outside physical scalar range");
        }
        validateParameter(p.data, m, pp);
        if (p.data.source && p.data.source->siUnits != p.unit)
            fail(ErrorCode::InvalidUnits, pp + ".source.siUnits", "unit mismatch");
    }
    const auto& price = m.price;
    const auto pp = path + ".price";
    if (price.amount.value) {
        finite(*price.amount.value, pp);
        if (*price.amount.value < 0)
            fail(ErrorCode::InvalidParameter, pp, "negative price");
        for (const auto* s : {&price.currency, &price.year, &price.basis})
            required(*s, pp);
        if (price.currency.size() != 3 || !std::all_of(price.currency.begin(), price.currency.end(), [](char c) { return c >= 'A' && c <= 'Z'; }) || price.year.size() != 4 || !std::all_of(price.year.begin(), price.year.end(), [](char c) { return c >= '0' && c <= '9'; }))
            fail(ErrorCode::InvalidParameter, pp, "expected currency code and four-digit year");
    } else if (!price.currency.empty() || !price.year.empty() || !price.basis.empty())
        fail(ErrorCode::InvalidParameter, pp, "missing price has no comparison basis");
    validateParameter(price.amount, m, pp);
    if (price.amount.source && price.amount.source->siUnits != price.currency)
        fail(ErrorCode::InvalidUnits, pp + ".source.siUnits", "currency mismatch");
}
class Archive {
  public:
    bool reading = false;
    std::string output;
    Archive() = default;
    explicit Archive(std::string_view bytes)
        : reading(true), input_(bytes) {
        if (bytes.size() > maxBytes)
            bad();
    }
    [[noreturn]] static void bad() { fail(ErrorCode::InvalidParameter, "canonicalBytes", "malformed, noncanonical or oversized encoding"); }
    void text(std::string& value) {
        if (!reading) {
            output += std::to_string(value.size()) + ":" + value;
            return;
        }
        const auto colon = input_.find(':', position_);
        if (colon == std::string_view::npos)
            bad();
        std::size_t size = 0;
        const auto result = std::from_chars(input_.data() + position_, input_.data() + colon, size);
        if (result.ec != std::errc{} || result.ptr != input_.data() + colon || size > input_.size() - colon - 1)
            bad();
        value = input_.substr(colon + 1, size);
        position_ = colon + 1 + size;
    }
    void count(std::size_t& n) {
        std::string textValue = std::to_string(n);
        text(textValue);
        if (reading) {
            const auto r = std::from_chars(textValue.data(), textValue.data() + textValue.size(), n);
            if (r.ec != std::errc{} || r.ptr != textValue.data() + textValue.size() || n > input_.size() / 2)
                bad();
        }
    }
    void number(double& n) {
        char buffer[64];
        const auto r = std::to_chars(buffer, buffer + sizeof(buffer), n == 0 ? 0. : n, std::chars_format::general, std::numeric_limits<double>::max_digits10);
        if (r.ec != std::errc{})
            bad();
        std::string value(buffer, r.ptr);
        text(value);
        if (reading) {
            const auto parsed = std::from_chars(value.data(), value.data() + value.size(), n, std::chars_format::general);
            if (parsed.ec != std::errc{} || parsed.ptr != value.data() + value.size() || !std::isfinite(n))
                bad();
        }
    }
    template <class T, class F>
    void optional(std::optional<T>& item, F fields) {
        std::string flag = item ? "present" : "absent";
        text(flag);
        if (reading) {
            if (flag == "present")
                item.emplace();
            else if (flag == "absent")
                item.reset();
            else
                bad();
        }
        if (item)
            fields(*item);
    }
    void strings(std::vector<std::string>& v) {
        auto n = v.size();
        count(n);
        if (reading)
            v.resize(n);
        for (auto& s : v)
            text(s);
    }
    bool finished() const { return position_ == input_.size(); }

  private:
    std::string_view input_;
    std::size_t position_ = 0;
};
void sourceFieldsIO(Archive& a, SourceRecord& s) {
    a.optional(s.source, [&](Source& source) {
        std::string name = a.reading ? "" : std::string(sourceName(source));
        a.text(name);
        if (a.reading)
            source = sourceFromString(name);
    });
    for (const auto& [member, name] : sourceFields) {
        (void)name;
        a.text(s.*member);
    }
    auto n = s.valueRangeSI.size();
    a.count(n);
    if (a.reading)
        s.valueRangeSI.resize(n);
    for (auto& r : s.valueRangeSI) {
        a.number(r.lo);
        a.number(r.hi);
    }
    a.text(s.fixedConstraint);
    a.optional(s.calibration, [&](CalibrationRecord& c) {
        a.text(c.method);
        a.text(c.calibrationGroup);
        a.text(c.calibrationHash);
        a.strings(c.calibrationRuns);
        a.text(c.holdoutGroup);
        a.text(c.holdoutHash);
        a.strings(c.holdoutRuns);
    });
}
void parameterIO(Archive& a, Parameter<double>& p) {
    a.optional(p.value, [&](double& x) { a.number(x); });
    a.optional(p.source, [&](SourceRecord& s) { sourceFieldsIO(a, s); });
}
template <class E, std::size_t N>
void enumIO(Archive& a, E& value, const std::array<std::string_view, N>& labels) {
    std::string name;
    if (!a.reading)
        name = labels.at(static_cast<std::size_t>(value));
    a.text(name);
    if (a.reading) {
        const auto found = std::find(labels.begin(), labels.end(), name);
        if (found == labels.end())
            Archive::bad();
        value = static_cast<E>(found - labels.begin());
    }
}
void keyIO(Archive& a, ModelKey& key) {
    a.text(key.modelId);
    a.text(key.version);
}
void modelIO(Archive& a, ComponentModel& m) {
    keyIO(a, m.key);
    a.optional(m.kind, [&](ComponentKind& kind) { enumIO(a, kind, kinds); });
    a.text(m.domain.id);
    a.text(m.domain.version);
    a.text(m.domain.purpose);
    a.text(m.domain.limitations);
    auto n = m.parameters.size();
    a.count(n);
    if (a.reading) {
        for (std::size_t i = 0; i < n; ++i) {
            ParameterId id{};
            enumIO(a, id, names);
            CatalogParameter p;
            a.text(p.unit);
            parameterIO(a, p.data);
            if (!m.parameters.emplace(id, std::move(p)).second)
                Archive::bad();
        }
    } else
        for (auto& [id, p] : m.parameters) {
            auto key = id;
            enumIO(a, key, names);
            a.text(p.unit);
            parameterIO(a, p.data);
        }
    parameterIO(a, m.price.amount);
    a.text(m.price.currency);
    a.text(m.price.year);
    a.text(m.price.basis);
}
std::string encodeModel(ComponentModel m) {
    Archive a;
    std::string schema = "prototype-component-model-1";
    a.text(schema);
    modelIO(a, m);
    return a.output;
}
} // namespace
std::string_view kindName(ComponentKind kind) {
    const auto i = static_cast<std::size_t>(kind);
    if (i >= kinds.size())
        fail(component::ErrorCode::InvalidParameter, "kind", "unknown component kind");
    return kinds[i];
}
std::string_view parameterName(ParameterId id) {
    const auto i = static_cast<std::size_t>(id);
    if (i >= names.size())
        fail(component::ErrorCode::InvalidParameter, "parameter", "unknown parameter kind");
    return names[i];
}
std::string_view parameterUnit(ParameterId id) {
    (void)parameterName(id);
    return units[static_cast<std::size_t>(id)];
}
void ComponentCatalog::importModels(const std::vector<ComponentModel>& models) {
    for (const auto& m : models)
        validateModel(m);
    auto next = models_;
    for (const auto& m : models) {
        for (const auto& [key, existing] : next)
            if (key.modelId == m.key.modelId && existing.kind != m.kind)
                fail(component::ErrorCode::InvalidParameter, pathOf(m.key), "model kind changed across versions");
        if (!next.emplace(m.key, m).second)
            fail(component::ErrorCode::InvalidParameter, pathOf(m.key), "duplicate model/version");
    }
    models_.swap(next);
}
void ComponentCatalog::importInstances(const std::vector<ComponentInstance>& instances) {
    auto next = instances_;
    for (const auto& i : instances) {
        required(i.instanceId, "instanceId");
        (void)model(i.model);
        if (!next.emplace(i.instanceId, i).second)
            fail(component::ErrorCode::InvalidParameter, "instances." + i.instanceId, "duplicate instance ID");
    }
    instances_.swap(next);
}
const ComponentModel& ComponentCatalog::model(const ModelKey& key) const {
    const auto found = models_.find(key);
    if (found == models_.end())
        fail(component::ErrorCode::MissingParameter, pathOf(key), "unknown model/version");
    return found->second;
}
const ComponentInstance& ComponentCatalog::instance(std::string_view id) const {
    const auto found = instances_.find(id);
    if (found == instances_.end())
        fail(component::ErrorCode::MissingParameter, "instances." + std::string(id), "unknown instance");
    return found->second;
}
std::vector<ModelKey> ComponentCatalog::findModels(ComponentKind kind) const {
    (void)kindName(kind);
    std::vector<ModelKey> result;
    for (const auto& [key, m] : models_)
        if (m.kind == kind)
            result.push_back(key);
    return result;
}
std::vector<ModelKey> ComponentCatalog::costOrder(ComponentKind kind) const {
    auto result = findModels(kind);
    for (const auto& key : result) {
        const auto& price = model(key).price;
        if (!price.amount.value)
            fail(component::ErrorCode::MissingParameter, pathOf(key) + ".price", "cost order requires every price");
        const auto& first = model(result.front()).price;
        if (price.currency != first.currency || price.year != first.year || price.basis != first.basis)
            fail(component::ErrorCode::InvalidUnits, pathOf(key) + ".price", "incomparable price basis");
    }
    std::stable_sort(result.begin(), result.end(), [&](const ModelKey& a, const ModelKey& b) { return *model(a).price.amount.value < *model(b).price.amount.value; });
    return result;
}
std::string ComponentCatalog::modelSha256(const ModelKey& key) const {
    return common::sha256(encodeModel(model(key)));
}
std::string ComponentCatalog::canonicalBytes() const {
    Archive a;
    std::string schema = "prototype-component-catalog-1";
    a.text(schema);
    auto count = models_.size();
    a.count(count);
    for (const auto& [key, model] : models_) {
        (void)key;
        auto copy = model;
        modelIO(a, copy);
    }
    count = instances_.size();
    a.count(count);
    for (const auto& [id, instance] : instances_) {
        auto copy = instance;
        (void)id;
        a.text(copy.instanceId);
        keyIO(a, copy.model);
    }
    return a.output;
}
std::string ComponentCatalog::sha256() const {
    return common::sha256(canonicalBytes());
}
ComponentCatalog ComponentCatalog::fromCanonical(std::string_view bytes) {
    Archive a(bytes);
    std::string schema;
    a.text(schema);
    if (schema != "prototype-component-catalog-1")
        fail(component::ErrorCode::UnknownSchema, "schema", "unsupported catalog version");
    std::size_t n = 0;
    a.count(n);
    std::vector<ComponentModel> models;
    for (std::size_t i = 0; i < n; ++i) {
        ComponentModel m{};
        modelIO(a, m);
        models.push_back(std::move(m));
    }
    a.count(n);
    std::vector<ComponentInstance> instances;
    for (std::size_t i = 0; i < n; ++i) {
        ComponentInstance instance;
        a.text(instance.instanceId);
        keyIO(a, instance.model);
        instances.push_back(std::move(instance));
    }
    if (!a.finished())
        Archive::bad();
    ComponentCatalog result;
    result.importModels(models);
    result.importInstances(instances);
    if (result.canonicalBytes() != bytes)
        Archive::bad();
    return result;
}
} // namespace vehicle::prototype
