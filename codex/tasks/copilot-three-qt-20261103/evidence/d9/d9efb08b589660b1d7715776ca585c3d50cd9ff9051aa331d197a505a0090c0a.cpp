#include "dynamic_config.hpp"
#include <algorithm>
#include <stdexcept>

namespace vehicle::dynamic_io {
namespace {
void require(bool b, std::string_view why) {
    if (!b)
        throw std::invalid_argument("dynamic config: " + std::string(why));
}
std::string nonempty(const Json& j) {
    auto s = j.str();
    require(s.find_first_not_of(" \t\r\n") != std::string::npos && s.find('\0') == std::string::npos, "empty/invalid metadata");
    return s;
}
// One exhaustive bidirectional field binding. On import every field is read;
// on export the actual experiment definition is visited, never the raw JSON.
class Fields {
    const Json* input;
    Json output;
    std::vector<std::string> seen;
    std::string identity_;
    const Json& get(const char* k) {
        seen.emplace_back(k);
        return input->at(k);
    }

  public:
    explicit Fields(const Json* j, std::string identity = syntheticIdentity) : input(j), identity_(std::move(identity)) {
        if (j)
            require(j->kind == Json::Kind::Object, "expected object");
    }
    void identity(const std::string& value) { identity_ = value; }
    const std::string& identity() const { return identity_; }
    void field(const char* k, double& d) {
        if (input)
            d = get(k).real();
        else
            output.object[k] = Json::number(d == 0 ? 0.0 : d);
    }
    void field(const char* k, bool& b) {
        if (input)
            b = get(k).bit();
        else
            output.object[k] = Json::flag(b);
    }
    void field(const char* k, std::string& s) {
        if (input)
            s = nonempty(get(k));
        else
            output.object[k] = Json::string(s);
    }
    void fixed(const char* k, const char* s) {
        if (input)
            require(get(k).str() == s, std::string(k) + " mismatch");
        else
            output.object[k] = Json::string(s);
    }
    void field(const char* k, fuel::Range& r) {
        if (input) {
            const auto& a = get(k);
            require(a.kind == Json::Kind::Array && a.array.size() == 2, "range size");
            r = {a.array[0].real(), a.array[1].real()};
        } else
            output.object[k] = Json::list({Json::number(r.lo == 0 ? 0.0 : r.lo), Json::number(r.hi == 0 ? 0.0 : r.hi)});
    }
    void field(const char* k, std::vector<double>& v) {
        if (input) {
            const auto& a = get(k);
            require(a.kind == Json::Kind::Array, "expected numeric array");
            v.clear();
            for (const auto& n : a.array)
                v.push_back(n.real());
        } else {
            std::vector<Json> a;
            for (double n : v)
                a.push_back(Json::number(n == 0 ? 0.0 : n));
            output.object[k] = Json::list(std::move(a));
        }
    }
    template <class F>
    void child(const char* k, F fn) {
        Fields c(input ? &get(k) : nullptr, identity_);
        fn(c);
        auto j = c.done();
        if (!input)
            output.object[k] = std::move(j);
    }
    template <class T, class F>
    void optional(const char* k, std::optional<T>& v, F fn) {
        if (input) {
            if (!input->object.contains(k)) {
                v.reset();
                return;
            }
            v.emplace();
            child(k, [&](Fields& c) { fn(c, *v); });
        } else if (v)
            child(k, [&](Fields& c) { fn(c, *v); });
    }
    Json done() {
        if (input)
            for (const auto& [k, v] : input->object) {
                (void)v;
                require(std::find(seen.begin(), seen.end(), k) != seen.end(), "unknown field: " + k);
            }
        return output;
    }
};
const char* provenance(fuel::Provenance p) {
    switch (p) {
    case fuel::Provenance::Assumed:
        return "assumed";
    case fuel::Provenance::Estimated:
        return "estimated";
    case fuel::Provenance::OfficialSpec:
        return "official_spec";
    case fuel::Provenance::Measured:
        return "measured";
    case fuel::Provenance::Calibrated:
        return "calibrated";
    }
    throw std::invalid_argument("invalid provenance");
}
void metadata(Fields& f, fuel::Metadata& m) {
    std::string p = provenance(m.provenance);
    f.field("provenance", p);
    require(p == "assumed" || p == "estimated", "synthetic policy rejects provenance: " + p);
    m.provenance = p == "assumed" ? fuel::Provenance::Assumed : fuel::Provenance::Estimated;
    f.field("sourceReference", m.sourceReference);
    f.field("modelVersion", m.modelVersion);
    f.field("applicableIdentity", m.applicableIdentity);
    f.field("originalUnits", m.originalUnits);
    f.field("siUnits", m.siUnits);
    f.field("extractionDate", m.extractionDate);
    f.field("licenseStatus", m.licenseStatus);
    f.field("uncertainty", m.uncertainty);
    f.field("dataIdentity", m.dataIdentity);
    require(m.applicableIdentity == f.identity(), "source applicableIdentity mismatch");
    require(m.sourceReference.find("bmw-330i-sedan-rwd-2024-us.params") == std::string::npos &&
                m.dataIdentity.find("bmw-330i-sedan-rwd-2024-us.params") == std::string::npos,
            "real baseline source is forbidden in synthetic configuration");
}
void source(Fields& f, fuel::Metadata& m, const char* units) {
    f.child("source", [&](Fields& s) { metadata(s, m); });
    require(m.siUnits == units, "source SI units mismatch");
    require(m.originalUnits == units, "source originalUnits must equal exact SI units");
}
void scalar(Fields& f, fuel::DeclaredScalar& s, const char* units) {
    f.field("value", s.value);
    source(f, s.source, units);
}
void station(Fields& f, fuel::MapStation& s) {
    f.fixed("station", "EngineBrakeOutputBeforeExternalAccessories");
    s = fuel::MapStation::EngineBrakeOutputBeforeExternalAccessories;
}
void bind(Fields& f, DynamicFuelConfig& d) {
    std::string schema = schemaFor(d);
    f.field("schema", schema);
    f.field("configurationId", d.configurationId);
    f.field("applicableIdentity", d.applicableIdentity);
    const bool direct = schema == rateConfigSchema;
    require(schema == configSchema || direct, "unsupported dynamic config schema");
    require(d.applicableIdentity == (direct ? genericRateIdentity : syntheticIdentity), "schema/applicable identity mismatch");
    f.identity(d.applicableIdentity);
    f.fixed("sourcePolicy", "Exploratory");
    d.sourcePolicy = fuel::SourcePolicy::Exploratory;
    std::string mode = d.mode == fuel::Mode::Overrun ? "Overrun" : "FiredCoupled";
    f.field("mode", mode);
    require(mode == "FiredCoupled" || mode == "Overrun", "unsupported mode");
    d.mode = mode == "Overrun" ? fuel::Mode::Overrun : fuel::Mode::FiredCoupled;
    require(!direct || d.mode == fuel::Mode::FiredCoupled, "direct-rate config supports positive fired mode only");
    f.child("chassis", [&](Fields& a) {
        auto& c = d.chassis;
        a.child("base", [&](Fields& b) {
            auto& v = c.base;
#define N(x) b.field(#x, v.x)
            N(massKg);
            N(wheelRadiusM);
            N(dragAreaM2);
            N(rollingCoefficient);
            N(frictionCoefficient);
            N(durationS);
            N(stepS);
            N(throttle);
            N(brake);
            N(windMps);
#undef N
        });
        a.child("lateralAssumed", [&](Fields& b) {
            auto& v = c.lateralAssumed;
#define N(x) b.field(#x, v.x)
            N(massKg);
            N(yawInertiaKgM2);
            N(frontAxleToCgM);
            N(rearAxleToCgM);
            N(frontCorneringStiffnessNPerRad);
            N(rearCorneringStiffnessNPerRad);
#undef N
        });
#define N(x) a.field(#x, c.x)
        N(ambientTemperatureK);
        N(roadTemperatureK);
        N(altitudeM);
        N(tirePressurePa);
        N(tireHeatCapacityJPerK);
        N(tireGripOptimalTemperatureK);
        N(wheelInertiaKgM2);
        N(tireStiffnessN);
        N(slipRegularizationMps);
        N(wheelbaseM);
        N(cgHeightM);
        N(frontStaticLoadFraction);
        N(frontTrackM);
        N(rearTrackM);
        N(frontRollStiffnessFraction);
        N(steerAngleRad);
        N(crossWindMps);
        N(crossWindDragAreaM2);
#undef N
        source(a, c.source, "kg;m;m^2;1;s;K;m;Pa;J/K;kg*m^2;N;m/s;rad;kg*m^2;N/rad");
    });
    f.child("initial", [&](Fields& a) {
        auto& i = d.initial;
#define N(x) a.field(#x, i.x)
        N(positionM);
        N(speedMps);
        N(frontOmegaRadS);
        N(rearOmegaRadS);
        N(frontAngleRad);
        N(rearAngleRad);
        N(frontTemperatureK);
        N(rearTemperatureK);
        N(engineMapTemperatureK);
        N(headingRad);
        N(worldXM);
        N(worldYM);
#undef N
        a.child("lateral", [&](Fields& b) { b.field("lateralVelocityMps",i.lateral.lateralVelocityMps); b.field("yawRateRadS",i.lateral.yawRateRadS); });
        source(a, i.source, "m;m/s;rad/s;rad;K;rad;m;m/s;rad/s");
    });
    f.child("transmission", [&](Fields& a) {
        auto& t = d.transmission;
        a.field("configurationId", t.configurationId);
        a.field("applicableIdentity", t.applicableIdentity);
        a.field("modelVersion", t.modelVersion);
        a.fixed("sourcePolicy", "Exploratory");
        t.sourcePolicy = fuel::SourcePolicy::Exploratory;
        a.child("gear", [&](Fields& b) { b.field("label",t.gear.label); source(b,t.gear.source,"1"); });
#define S(x) a.child(#x, [&](Fields& b) { scalar(b, t.x, "1"); })
        S(gearRatio);
        S(finalDriveRatio);
        S(driveEfficiency);
        S(backdriveEfficiency);
#undef S
        a.child("wheelSpeed", [&](Fields& b) { b.fixed("capability","ActualWithSlip");
            t.wheelSpeed.capability = rwd::WheelSpeedCapability::ActualWithSlip; source(b,t.wheelSpeed.source,"1"); });
    });
    f.child("mechanicalMap", [&](Fields& a) {
        auto& m = d.mechanicalMap;
        a.field("speedAxisRadS", m.speedAxisRadS);
        a.field("controlAxis", m.controlAxis);
        a.field("torqueNm", m.torqueNm);
        a.field("temperatureK", m.temperatureK);
        station(a, m.station);
        source(a, m.source, "rad/s;1;N*m;K");
    });
    f.child("fuelModel", [&](Fields& a) {
        auto& m = d.fuelModel;
        a.field("configurationId", m.configurationId);
        a.field("applicableIdentity", m.applicableIdentity);
        a.fixed("sourcePolicy", "Exploratory");
        m.sourcePolicy = fuel::SourcePolicy::Exploratory;
        if (!m.idleSpeedRadS)
            m.idleSpeedRadS.emplace();
        a.child("idleSpeedRadS", [&](Fields& b) { scalar(b, *m.idleSpeedRadS, "rad/s"); });
        if (direct) {
            m.bsfc.reset();
            if (!m.directRate)
                m.directRate.emplace();
            a.child("directRate", [&](Fields& b) {
                auto& v = *m.directRate;
                b.field("speedAxisRadS", v.speedAxisRadS);
                b.field("torqueAxisNm", v.torqueAxisNm);
                b.field("fuelRateKgS", v.fuelRateKgS);
                b.field("temperatureK", v.temperatureK);
                station(b, v.station);
                source(b, v.source, "rad/s;N*m;K;kg/s");
            });
        } else {
            m.directRate.reset();
            a.optional("bsfc", m.bsfc, [](Fields& b, fuel::BsfcMap& v) {
                b.field("speedAxisRadS", v.speedAxisRadS);
                b.field("torqueAxisNm", v.torqueAxisNm);
                b.field("bsfcKgJ", v.bsfcKgJ);
                b.field("temperatureK", v.temperatureK);
                station(b, v.station);
                source(b, v.source, "rad/s;N*m;K;kg/J");
            });
        }
        a.optional("idle", m.idle, [](Fields& b, fuel::IdleMap& v) {
            b.field("idleSpeedRadS", v.idleSpeedRadS);
            b.field("accessoryAxisW", v.accessoryAxisW);
            b.field("fuelRateKgS", v.fuelRateKgS);
            b.field("temperatureK", v.temperatureK);
            source(b, v.source, "rad/s;W;K;kg/s");
        });
        a.optional("dfco", m.dfco, [](Fields& b, fuel::DfcoRule& v) {
            b.field("speedRadS", v.speedRadS);
            b.field("enginePowerW", v.enginePowerW);
            b.field("accessoryPowerW", v.accessoryPowerW);
            b.field("temperatureK", v.temperatureK);
            b.field("requiredThrottleClosed", v.requiredThrottleClosed);
            source(b, v.source, "rad/s;W;K;1");
        });
    });
    f.child("accessory", [&](Fields& a) {
        auto& v = d.accessory;
        a.field("powerW", v.powerW);
        a.fixed("ownership", "ExternalCrankshaftMechanical");
        v.ownership = fuel::AccessoryOwnership::ExternalCrankshaftMechanical;
        source(a, v.source, "W");
    });
    f.child("inventory", [&](Fields& a) { auto& v = d.inventory; a.field("timeS",v.timeS); a.field("fuelKg",v.fuelKg); source(a,v.source,"kg"); });
    f.optional("dfcoControl", d.dfcoControl, [](Fields& a, fuel::DfcoControl& v) { a.field("throttleClosed",v.throttleClosed); source(a,v.source,"1"); });
    f.child("numerics", [&](Fields& a) {
        auto& n = d.numerics;
        a.field("speedMps", n.speedMps);
        a.field("frontOmegaRadS", n.frontOmegaRadS);
        a.field("rearOmegaRadS", n.rearOmegaRadS);
        a.field("tireTemperatureK", n.tireTemperatureK);
        std::vector<double> scales(n.scales.begin(), n.scales.end());
        a.field("scales", scales);
        require(scales.size() == 5, "five scales required");
        std::copy(scales.begin(), scales.end(), n.scales.begin());
        a.field("maxInternalStepS", n.maxInternalStepS);
        a.field("fuelAtolKg", n.fuelAtolKg);
        a.field("workAtolJ", n.workAtolJ);
        a.field("relativeTolerance", n.relativeTolerance);
        a.field("captureStageAudit", n.captureStageAudit);
        source(a, n.source, "m/s;rad/s;K;s;kg;J;1");
    });
    require(d.fuelModel.dfco.has_value() == d.dfcoControl.has_value(), "DFCO/control must be paired");
    require(d.transmission.applicableIdentity == d.applicableIdentity && d.fuelModel.applicableIdentity == d.applicableIdentity, "nested identity mismatch");
    require(!direct || (!d.fuelModel.idle && !d.fuelModel.dfco && !d.dfcoControl), "direct-rate config has no idle/DFCO capability");
}
} // namespace
DynamicFuelConfig decodeConfig(const Json& j) {
    // Value initialization is only object lifetime setup. Exhaustive binding
    // reads every required field before validation/construction can observe it.
    DynamicFuelConfig d{};
    Fields f(&j);
    bind(f, d);
    (void)f.done();
    validateDynamicFuel(d);
    return d;
}
Json encodeConfig(const DynamicFuelConfig& d) {
    auto copy = d;
    Fields f(nullptr);
    bind(f, copy);
    return f.done();
}
Json encodeMetadata(const fuel::Metadata& m) {
    auto copy = m;
    require(m.applicableIdentity == syntheticIdentity || m.applicableIdentity == genericRateIdentity, "unsupported source identity");
    Fields f(nullptr, m.applicableIdentity);
    metadata(f, copy);
    return f.done();
}
} // namespace vehicle::dynamic_io
