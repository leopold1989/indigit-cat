#include "prototype_import.hpp"
#include "strict_json.hpp"
#include "vehicle/common/io.hpp"
#include <algorithm>
#include <fstream>
#include <type_traits>

namespace vehicle::prototype_io {
namespace {
using namespace prototype;
using namespace component;
using J = dynamic_io::Json;
void require(bool ok, std::string_view why) {
    if (!ok)
        throw std::invalid_argument("prototype import: " + std::string(why));
}
template <class E>
auto labels();
template <>
auto labels<Source>() {
    return std::to_array<std::string_view>({"official_spec", "measured", "calibrated", "estimated", "assumed"});
}
template <>
auto labels<ComponentKind>() {
    return std::to_array<std::string_view>({"body", "ice", "electric_drive", "battery", "transmission", "suspension", "tire", "brake", "aero", "thermal"});
}
template <>
auto labels<ParameterId>() {
    return std::to_array<std::string_view>({"massKg", "peakPowerW", "continuousPowerW", "peakTorqueNm", "energyJ", "chargeC", "voltageV", "resistanceOhm", "heatCapacityJK", "conductanceWK", "ratio", "efficiency", "springRateNm", "dampingNsM", "radiusM", "frictionCoefficient"});
}
template <>
auto labels<MassGroup>() {
    return std::to_array<std::string_view>({"sprung", "FL", "FR", "RL", "RR"});
}
template <>
auto labels<MassShape>() {
    return std::to_array<std::string_view>({"rigid", "point_mass", "aggregate"});
}
template <>
auto labels<CapabilityState>() {
    return std::to_array<std::string_view>({"supported", "unsupported", "unverified"});
}
template <>
auto labels<PortKind>() {
    return std::to_array<std::string_view>({"shaft", "dc", "thermal", "wrench"});
}
template <class T>
struct Codec;
class Fields {
    const J* input_;
    J output_;
    std::vector<std::string> seen_;

  public:
    explicit Fields(const J* input)
        : input_(input) {
        require(!input || input->kind == J::Kind::Object, "expected object");
    }
    template <class T>
    void field(const char* key, T& v) {
        seen_.emplace_back(key);
        auto j = Codec<T>::value(input_ ? &input_->at(key) : nullptr, v);
        if (!input_)
            output_.object.emplace(key, std::move(j));
    }
    J done() {
        if (input_)
            for (const auto& [key, v] : input_->object) {
                (void)v;
                require(std::find(seen_.begin(), seen_.end(), key) != seen_.end(), "unknown field: " + key);
            }
        return output_;
    }
};
#define F(x) f.field(#x, v.x)
void bind(Fields& f, Range& v) {
    F(lo);
    F(hi);
}
void bind(Fields& f, CalibrationRecord& v) {
    F(method);
    F(calibrationGroup);
    F(calibrationHash);
    F(calibrationRuns);
    F(holdoutGroup);
    F(holdoutHash);
    F(holdoutRuns);
}
void bind(Fields& f, SourceRecord& v) {
    F(source);
    F(sourceReference);
    F(sourceHash);
    F(applicableIdentity);
    F(sourceVersion);
    F(originalUnits);
    F(siUnits);
    F(conversionReference);
    F(frame);
    F(referencePoint);
    F(quantityDefinition);
    F(extractionDate);
    F(licenseStatus);
    F(uncertainty);
    F(domainReference);
    F(valueRangeSI);
    F(calibration);
    F(fixedConstraint);
}
template <class T>
void bind(Fields& f, Parameter<T>& v) {
    F(value);
    F(source);
}
void bind(Fields& f, ModelKey& v) {
    F(modelId);
    F(version);
}
void bind(Fields& f, CatalogDomain& v) {
    F(id);
    F(version);
    F(purpose);
    F(limitations);
}
void bind(Fields& f, CatalogParameter& v) {
    F(unit);
    F(data);
}
void bind(Fields& f, CatalogPrice& v) {
    F(amount);
    F(currency);
    F(year);
    F(basis);
}
void bind(Fields& f, ComponentModel& v) {
    F(key);
    F(kind);
    F(domain);
    F(parameters);
    F(price);
}
void bind(Fields& f, ComponentInstance& v) {
    F(instanceId);
    F(model);
}
void bind(Fields& f, AssemblyMount& v) {
    F(id);
    F(parentId);
    F(rotation);
    F(translationM);
}
void bind(Fields& f, AssemblyMassElement& v) {
    F(instanceId);
    F(massElementId);
    F(mountId);
    F(group);
    F(shape);
    F(localCgM);
    F(inertiaAtLocalCgKgM2);
    F(coveredInstanceIds);
}
void bind(Fields& f, RotorPartition& v) {
    F(massKg);
    F(transverseInertiaKgM2);
}
void bind(Fields& f, AssemblyWheel& v) {
    F(mountId);
    F(centerM);
    F(contactM);
    F(loadedRadiusM);
    F(effectiveRadiusM);
    F(spinInertiaKgM2);
    F(rotor);
}
void bind(Fields& f, AssemblyDefinition& v) {
    F(identity);
    F(configurationId);
    F(loadingId);
    F(mounts);
    F(elements);
    F(wheels);
}
void bind(Fields& f, DefinitionContracts& v) {
    F(geometry);
    F(mass);
    F(state);
    F(jointEvaluation);
    F(commit);
}
void bind(Fields& f, DefinitionPort& v) {
    F(id);
    F(instanceId);
    F(version);
    F(frame);
    F(referencePoint);
    F(positiveDirection);
    F(kind);
    F(effortUnit);
    F(flowUnit);
    F(domainReference);
    F(connectedPortId);
    F(includedLossIds);
}
void bind(Fields& f, StateTolerance& v) {
    F(id);
    F(unit);
    F(absolute);
    F(relative);
}
void bind(Fields& f, DefinitionSolver& v) {
    F(id);
    F(version);
    F(stateContract);
    F(maxStepS);
    F(eventTimeToleranceS);
    F(eventStateTolerance);
    F(maxTrials);
    F(maxRejects);
    F(tolerances);
}
void bind(Fields& f, DefinitionCapability& v) {
    F(id);
    F(version);
    F(reason);
    F(state);
    F(dependencies);
}
void bind(Fields& f, DefinitionInput& v) {
    std::string schema(prototypeDefinitionSchema);
    f.field("schema", schema);
    require(schema == prototypeDefinitionSchema, "unknown schema");
    F(domain);
    F(models);
    F(instances);
    F(assembly);
    F(contracts);
    F(ports);
    F(solver);
    F(capabilities);
}
#undef F
template <class T>
struct Codec {
    static J value(const J* j, T& v) {
        if constexpr (std::is_same_v<T, std::string>) {
            if (j)
                v = j->str();
            require(v.find('\0') == std::string::npos, "NUL metadata");
            return J::string(v);
        } else if constexpr (std::is_same_v<T, double>) {
            if (j)
                v = j->real();
            return J::number(v);
        } else if constexpr (std::is_same_v<T, std::uint64_t>) {
            if (j)
                v = j->uint64();
            return J::integer(v);
        } else if constexpr (std::is_enum_v<T>) {
            const auto names = labels<T>();
            if (j) {
                const auto s = j->str();
                const auto it = std::find(names.begin(), names.end(), s);
                require(it != names.end(), "unknown enum: " + s);
                v = static_cast<T>(it - names.begin());
            }
            const auto index = static_cast<std::size_t>(v);
            require(index < names.size(), "unknown enum");
            return J::string(std::string(names[index]));
        } else {
            Fields f(j);
            bind(f, v);
            return f.done();
        }
    }
};
template <class T>
struct Codec<std::optional<T>> {
    static J value(const J* j, std::optional<T>& v) {
        if (j) {
            if (j->kind == J::Kind::Null)
                v.reset();
            else
                v.emplace();
        }
        if (v)
            return Codec<T>::value(j, *v);
        J null;
        null.kind = J::Kind::Null;
        return null;
    }
};
template <class T>
struct Codec<std::vector<T>> {
    static J value(const J* j, std::vector<T>& v) {
        if (j) {
            require(j->kind == J::Kind::Array, "expected array");
            v.resize(j->array.size());
        }
        std::vector<J> a;
        for (std::size_t i = 0; i < v.size(); ++i)
            a.push_back(Codec<T>::value(j ? &j->array[i] : nullptr, v[i]));
        return J::list(std::move(a));
    }
};
template <class T, std::size_t N>
struct Codec<std::array<T, N>> {
    static J value(const J* j, std::array<T, N>& v) {
        require(!j || (j->kind == J::Kind::Array && j->array.size() == N), "array dimension mismatch");
        std::vector<J> a;
        for (std::size_t i = 0; i < N; ++i)
            a.push_back(Codec<T>::value(j ? &j->array[i] : nullptr, v[i]));
        return J::list(std::move(a));
    }
};
template <>
struct Codec<std::map<ParameterId, CatalogParameter>> {
    static J value(const J* j, std::map<ParameterId, CatalogParameter>& v) {
        J out;
        if (j) {
            require(j->kind == J::Kind::Object, "expected parameter object");
            for (const auto& [name, p] : j->object) {
                auto key = ParameterId{};
                const auto label = J::string(name);
                (void)Codec<ParameterId>::value(&label, key);
                (void)Codec<CatalogParameter>::value(&p, v[key]);
            }
        } else
            for (auto& [key, p] : v)
                out.object.emplace(parameterName(key), Codec<CatalogParameter>::value(nullptr, p));
        return out;
    }
};
} // namespace
PrototypeDefinition importDefinition(std::string_view bytes) {
    require(bytes.size() <= definitionByteLimit, "input byte budget exceeded");
    const auto j = dynamic_io::parse(bytes);
    DefinitionInput input{};
    (void)Codec<DefinitionInput>::value(&j, input);
    return PrototypeDefinition(std::move(input));
}
PrototypeDefinition readDefinition(std::istream& input) {
    return importDefinition(common::readBounded(input, definitionByteLimit));
}
PrototypeDefinition readDefinition(const std::filesystem::path& path) {
    return importDefinition(common::readFileBounded(path, definitionByteLimit));
}
std::string exportDefinition(const PrototypeDefinition& definition) {
    auto copy = definition.input();
    const auto result = dynamic_io::compact(Codec<DefinitionInput>::value(nullptr, copy)) + '\n';
    require(result.size() <= definitionByteLimit, "export exceeds reader byte budget");
    return result;
}
void writeDefinition(const PrototypeDefinition& definition, const std::filesystem::path& path) {
    const auto bytes = exportDefinition(definition);
    const auto output = std::filesystem::absolute(path);
    const auto parent = std::filesystem::canonical(output.parent_path());
    common::ScratchDirectory staging(parent);
    const auto file = staging.file("definition.json");
    std::ofstream stream;
    stream.exceptions(std::ios::badbit | std::ios::failbit);
    stream.open(file, std::ios::binary | std::ios::trunc);
    stream << bytes;
    stream.flush();
    stream.close();
    std::filesystem::create_hard_link(file, parent / output.filename());
}
} // namespace vehicle::prototype_io
