#include "prototype_session_detail.hpp"
#include "prototype_import.hpp"
#include <limits>
#include <stdexcept>
#include <utility>

namespace vehicle::prototype_io::session_detail {
namespace {
using component::SourceRecord;

component::Parameter<double> parameter(double value, SourceRecord source) {
    return {value, std::move(source)};
}

component_suspension::TimeFunction constant(double value) {
    component_suspension::TimeFunction result;
    result.kind = component_suspension::FunctionKind::Constant;
    result.constant = value;
    return result;
}

unsigned readUnsigned(const Json& json, std::string_view key) {
    const auto value = json.at(key).uint64();
    if (value > std::numeric_limits<unsigned>::max())
        throw std::invalid_argument("prototype config: unsigned value overflow");
    return static_cast<unsigned>(value);
}

std::size_t readSize(const Json& json, std::string_view key) {
    const auto value = json.at(key).uint64();
    if (value > std::numeric_limits<std::size_t>::max())
        throw std::invalid_argument("prototype config: size value overflow");
    return static_cast<std::size_t>(value);
}

struct Rotor {
    double spinInertiaKgM2, massKg, transverseInertiaKgM2;
};

Rotor readRotor(const Json& wheelJson) {
    dynamic_io::keys(wheelJson,
                     {"spinInertiaKgM2", "springRateNpm", "damperNspm", "radialRateNpm",
                      "radialDamperNspm", "installationLengthM", "rotorMassKg",
                      "rotorTransverseInertiaKgM2", "temperatureK", "pressurePa"});
    return {wheelJson.at("spinInertiaKgM2").real(), wheelJson.at("rotorMassKg").real(),
            wheelJson.at("rotorTransverseInertiaKgM2").real()};
}

component_suspension::GuidedWheelDefinition readWheel(const Json& wheelJson, const Rotor& rotor,
                                                      const SourceRecord& baseSource) {
    const auto quantity = [&](double value, std::string unit) {
        return parameter(value, derivedSource(baseSource, std::move(unit), "B", "quantity_definition",
                                              baseSource.domainReference));
    };
    component_suspension::GuidedWheelDefinition wheel;
    wheel.springRateNpm = quantity(wheelJson.at("springRateNpm").real(), "N/m");
    wheel.damperNspm = quantity(wheelJson.at("damperNspm").real(), "N*s/m");
    wheel.radialRateNpm = quantity(wheelJson.at("radialRateNpm").real(), "N/m");
    wheel.radialDamperNspm = quantity(wheelJson.at("radialDamperNspm").real(), "N*s/m");
    wheel.installationLengthM = quantity(wheelJson.at("installationLengthM").real(), "m");
    wheel.rotorMassKg = quantity(rotor.massKg, "kg");
    wheel.rotorTransverseInertiaKgM2 = quantity(rotor.transverseInertiaKgM2, "kg*m^2");
    wheel.temperatureK = quantity(wheelJson.at("temperatureK").real(), "K");
    wheel.pressurePa = quantity(wheelJson.at("pressurePa").real(), "Pa");
    return wheel;
}

component_suspension::FullDefinition readBody(const Json& config, const std::string& configurationId,
                                              const SourceRecord& baseSource) {
    const auto& domainVersion = baseSource.domainReference;
    component_suspension::FullDefinition mechanical;
    mechanical.schema = prototype::dynamicsSchema;
    mechanical.configurationId = configurationId + "-mechanical";
    mechanical.kinematicsContract = prototype::dynamicsKinematics;
    mechanical.massContract = prototype::dynamicsMass;
    mechanical.suspensionContract = component_suspension::suspensionContract;
    mechanical.rotorContract = component_suspension::rotorContract;
    mechanical.otherMechanicalLosses = "explicitly-disabled-1";
    mechanical.kinematicsSource = derivedSource(baseSource, "1", "B", "quantity_definition",
                                                domainVersion);
    mechanical.massSource = mechanical.kinematicsSource;
    mechanical.suspensionSource = mechanical.kinematicsSource;
    mechanical.rotorSource = mechanical.kinematicsSource;
    mechanical.gravityMps2 =
        parameter(config.at("gravityMps2").real(),
                  derivedSource(baseSource, "m/s^2", "W", "quantity_definition",
                                domainVersion));
    mechanical.crossPreloadN =
        parameter(config.at("crossPreloadN").real(),
                  derivedSource(baseSource, "N", "B", "quantity_definition",
                                domainVersion));
    mechanical.ownership = {"state_radial", "wheel_center_carrier_spin_projection",
                            "eliminated_audit_only", "absent", "disabled"};
    return mechanical;
}

wheel_contact::TireDefinition readTire(const Json& tireJson, const std::string& configurationId,
                                       const SourceRecord& baseSource) {
    dynamic_io::keys(tireJson, {"coefficients", "domain"});
    const auto& coefficientJson = tireJson.at("coefficients");
    if (coefficientJson.kind != Json::Kind::Object)
        throw std::invalid_argument("prototype config: tire coefficients must be an object");
    const auto& tireDomainJson = tireJson.at("domain");
    dynamic_io::keys(tireDomainJson,
                     {"normalLoadN", "vxMps", "vyMps", "omegaRadS", "kappa", "alphaPublicRad",
                      "gammaRad", "temperatureK", "pressurePa", "currentLoadedRadiusM",
                      "effectiveRadiusM"});
    const auto tireDomainId = configurationId + "-tire";
    wheel_contact::ContactDomain tireDomain{
        tireDomainId,
        "1",
        baseSource.applicableIdentity,
        "inline:original-task19-cli-fixture",
        "assumed",
        readRange(tireDomainJson.at("normalLoadN")),
        readRange(tireDomainJson.at("vxMps")),
        readRange(tireDomainJson.at("vyMps")),
        readRange(tireDomainJson.at("omegaRadS")),
        readRange(tireDomainJson.at("kappa")),
        readRange(tireDomainJson.at("alphaPublicRad")),
        readRange(tireDomainJson.at("gammaRad")),
        readRange(tireDomainJson.at("temperatureK")),
        readRange(tireDomainJson.at("pressurePa")),
        readRange(tireDomainJson.at("currentLoadedRadiusM")),
        readRange(tireDomainJson.at("effectiveRadiusM"))};
    // The shared tire is checked on FL first, including the wheel ID in coefficient errors.
    wheel_contact::TireDefinition tire;
    tire.wheelId = component::WheelId::FL;
    tire.identity = baseSource.applicableIdentity;
    tire.model = vehicle::tire::TireModel{};
    tire.model->provenance = "assumed";
    tire.model->sourceFrame = wheel_contact::canonicalSide;
    tire.model->sourceSchema = wheel_contact::coefficientConvention;
    tire.coefficientConvention = wheel_contact::coefficientConvention;
    tire.canonicalSide = wheel_contact::canonicalSide;
    tire.installationWheelIds = {component::WheelId::FL, component::WheelId::FR,
                                 component::WheelId::RL, component::WheelId::RR};
    for (const auto& [name, value] : coefficientJson.object)
        wheel_contact::bindCoefficient(tire, name, value.real());
    tire.source =
        derivedSource(baseSource, std::string(wheel_contact::coefficientConvention),
                      "C", "P", tireDomainId + "/1", 100);
    tire.domain = std::move(tireDomain);
    return tire;
}

wheel_contact::ContactDefinition readContact(const Json& config, const std::string& configurationId,
                                             const prototype::PrototypeAssembly& assembly,
                                             const SourceRecord& baseSource) {

    const auto& contactJson = config.at("contact");
    dynamic_io::keys(contactJson, {"vEpsilonMps"});
    wheel_contact::ContactDefinition contact;
    contact.schema = wheel_contact::configSchema;
    contact.configurationId = configurationId + "-contact";
    contact.assembly = assembly;
    contact.lowSpeedContract = wheel_contact::lowSpeedContract;
    contact.kinematicsContract = wheel_contact::kinematicsContract;
    contact.radiusWrenchContract = wheel_contact::radiusWrenchContract;
    contact.vEpsilonMps =
        parameter(contactJson.at("vEpsilonMps").real(),
                  derivedSource(baseSource, "m/s", "C",
                                "contact_reference_line", "contact-contract/1"));
    contact.kinematicsSource =
        derivedSource(baseSource, "1", "B", "quantity_definition", "contact-contract/1");
    contact.radiusClosureSource = contact.kinematicsSource;
    const auto tire = readTire(config.at("tire"), configurationId, baseSource);
    for (std::size_t i = 0; i < contact.wheels.size(); ++i) {
        contact.wheels[i] = tire;
        contact.wheels[i]->wheelId = static_cast<component::WheelId>(i);
    }
    return contact;
}

component_suspension::FullDomain readDomain(const Json& domainJson, const SourceRecord& baseSource) {
    const auto& domainVersion = baseSource.domainReference;
    dynamic_io::keys(domainJson,
                     {"timeS", "q", "v", "wheel", "steerRad", "steerRateRadS",
                      "steerAccelerationRadS2", "roadHeightM", "roadRateMps",
                      "roadTangentVelocityMps", "driveTorqueNm", "brakeMagnitudeNm",
                      "aeroForceComponentN", "aeroMomentComponentNm"});
    const auto& wheelDomainJson = domainJson.at("wheel");
    dynamic_io::keys(wheelDomainJson,
                     {"lM", "ldotMps", "springCompressionM", "radialCompressionM",
                      "currentRadiusM", "normalLoadN", "spinRelativeRadS"});
    component_suspension::FullDomain domain;
    domain.version = domainVersion;
    domain.source =
        derivedSource(baseSource, "1", "B/W", "quantity_definition", domainVersion);
    domain.timeS = readRange(domainJson.at("timeS"));
    domain.q.fill(readRange(domainJson.at("q")));
    domain.v.fill(readRange(domainJson.at("v")));
    for (auto i : {0, 1}) {
        domain.q[i] = {-1000, 1000};
        domain.v[i] = {-60, 60};
    }
    for (auto i : {3, 6, 7, 8, 9})
        domain.q[i] = {0, 2};
    for (auto i : {4, 5}) {
        domain.q[i] = {-.08, .08};
        domain.v[i] = {-1, 1};
    }
    domain.v[2] = {-1.5, 1.5};
    for (auto i : {3, 6, 7, 8, 9})
        domain.v[i] = {-2, 2};
    domain.lM.fill(readRange(wheelDomainJson.at("lM")));
    domain.ldotMps.fill(readRange(wheelDomainJson.at("ldotMps")));
    domain.springCompressionM.fill(readRange(wheelDomainJson.at("springCompressionM")));
    domain.radialCompressionM.fill(readRange(wheelDomainJson.at("radialCompressionM")));
    domain.currentRadiusM.fill(readRange(wheelDomainJson.at("currentRadiusM")));
    domain.normalLoadN.fill(readRange(wheelDomainJson.at("normalLoadN")));
    domain.spinRelativeRadS.fill(readRange(wheelDomainJson.at("spinRelativeRadS")));
    domain.steerRad = readRange(domainJson.at("steerRad"));
    domain.steerRateRadS = readRange(domainJson.at("steerRateRadS"));
    domain.steerAccelerationRadS2 = readRange(domainJson.at("steerAccelerationRadS2"));
    domain.roadHeightM = readRange(domainJson.at("roadHeightM"));
    domain.roadRateMps = readRange(domainJson.at("roadRateMps"));
    domain.roadTangentVelocityMps = readRange(domainJson.at("roadTangentVelocityMps"));
    domain.driveTorqueNm = readRange(domainJson.at("driveTorqueNm"));
    domain.brakeMagnitudeNm = readRange(domainJson.at("brakeMagnitudeNm"));
    domain.aeroForceComponentN = readRange(domainJson.at("aeroForceComponentN"));
    domain.aeroMomentComponentNm = readRange(domainJson.at("aeroMomentComponentNm"));
    return domain;
}

component_suspension::FullDP54Settings readSolver(const Json& solverJson, const SourceRecord& baseSource) {
    const auto& domainVersion = baseSource.domainReference;
    dynamic_io::keys(solverJson,
                     {"relativeTolerance", "positionAbsoluteToleranceM", "angleAbsoluteToleranceRad",
                      "linearVelocityAbsoluteToleranceMps", "angularVelocityAbsoluteToleranceRadS",
                      "workAbsoluteToleranceJ", "initialInternalStepS", "maxInternalStepS",
                      "safetyFactor", "minimumFactor", "maximumFactor", "maxTrials",
                      "maxConsecutiveRejected", "resolutionDivisor", "rateTimeScaleS",
                      "rateCoordinateScaleM", "rateCoordinateScaleRad",
                      "rateLinearVelocityScaleMps", "rateAngularVelocityScaleRadS",
                      "eventSpinToleranceRadS", "eventTimeToleranceS", "eventMaxIterations",
                      "scratchLimitBytes", "trialLimitBytes"});
    component_suspension::FullDP54Settings solver;
    solver.integratorContract = component_suspension::integratorContract;
    solver.source =
        derivedSource(baseSource, "1", "B/W", "quantity_definition", domainVersion);
    solver.relativeTolerance = solverJson.at("relativeTolerance").real();
    solver.positionAbsoluteToleranceM = solverJson.at("positionAbsoluteToleranceM").real();
    solver.angleAbsoluteToleranceRad = solverJson.at("angleAbsoluteToleranceRad").real();
    solver.linearVelocityAbsoluteToleranceMps =
        solverJson.at("linearVelocityAbsoluteToleranceMps").real();
    solver.angularVelocityAbsoluteToleranceRadS =
        solverJson.at("angularVelocityAbsoluteToleranceRadS").real();
    solver.workAbsoluteToleranceJ = solverJson.at("workAbsoluteToleranceJ").real();
    solver.initialInternalStepS = solverJson.at("initialInternalStepS").real();
    solver.maxInternalStepS = solverJson.at("maxInternalStepS").real();
    solver.safetyFactor = solverJson.at("safetyFactor").real();
    solver.minimumFactor = solverJson.at("minimumFactor").real();
    solver.maximumFactor = solverJson.at("maximumFactor").real();
    solver.maxTrials = readUnsigned(solverJson, "maxTrials");
    solver.maxConsecutiveRejected = readUnsigned(solverJson, "maxConsecutiveRejected");
    solver.resolutionDivisor = readUnsigned(solverJson, "resolutionDivisor");
    solver.rateTimeScaleS = solverJson.at("rateTimeScaleS").real();
    solver.rateCoordinateScaleM = solverJson.at("rateCoordinateScaleM").real();
    solver.rateCoordinateScaleRad = solverJson.at("rateCoordinateScaleRad").real();
    solver.rateLinearVelocityScaleMps = solverJson.at("rateLinearVelocityScaleMps").real();
    solver.rateAngularVelocityScaleRadS =
        solverJson.at("rateAngularVelocityScaleRadS").real();
    solver.eventSpinToleranceRadS = solverJson.at("eventSpinToleranceRadS").real();
    solver.eventTimeToleranceS = solverJson.at("eventTimeToleranceS").real();
    solver.eventMaxIterations = readUnsigned(solverJson, "eventMaxIterations");
    solver.scratchLimitBytes = readSize(solverJson, "scratchLimitBytes");
    solver.trialLimitBytes = readSize(solverJson, "trialLimitBytes");
    return solver;
}

component_suspension::FullProgram readProgram(const Json& programJson, const SourceRecord& baseSource) {
    const auto& domainVersion = baseSource.domainReference;
    dynamic_io::keys(programJson, {"timeS", "wheel"});
    const auto programTime = readRange(programJson.at("timeS"));
    const auto& programWheelJson = programJson.at("wheel");
    dynamic_io::keys(programWheelJson,
                     {"steerRad", "driveTorqueNm", "brakeMagnitudeNm", "roadHeightM",
                      "roadTangentVelocityWorldMps"});
    const double programSteer = programWheelJson.at("steerRad").real();
    const double programDrive = programWheelJson.at("driveTorqueNm").real();
    const double programBrake = programWheelJson.at("brakeMagnitudeNm").real();
    const double programRoadHeight = programWheelJson.at("roadHeightM").real();
    const auto programRoadVelocity =
        readNumbers(programWheelJson.at("roadTangentVelocityWorldMps"), 2);
    component_suspension::FullProgram program;
    program.version = component_suspension::programContract;
    program.source =
        derivedSource(baseSource, "1", "B/W", "quantity_definition", domainVersion);
    program.timeS = programTime;
    program.aero.mode = component_suspension::AeroMode::Disabled;
    program.quantitySources["timeS.lo"] =
        derivedSource(baseSource, "s", "W", "quantity_definition", domainVersion);
    program.quantitySources["timeS.hi"] = program.quantitySources.at("timeS.lo");
    const auto addSource = [&](const std::string& path, const std::string& unit,
                               const std::string& frame) {
        program.quantitySources[path] =
            derivedSource(baseSource, unit, frame, "quantity_definition", domainVersion);
    };
    for (std::size_t i = 0; i < 4; ++i) {
        auto& wheel = program.wheels[i];
        wheel.steerRad = constant(programSteer);
        wheel.driveTorqueNm = constant(programDrive);
        wheel.brakeMagnitudeNm = constant(programBrake);
        wheel.roadHeightM = constant(programRoadHeight);
        wheel.roadTangentVelocityWorldMps = {constant(programRoadVelocity[0]),
                                             constant(programRoadVelocity[1])};
        const auto prefix = "wheels[" + std::to_string(i) + "].";
        addSource(prefix + "steerRad.constant", "rad", "B");
        addSource(prefix + "driveTorqueNm.constant", "N*m", "B");
        addSource(prefix + "brakeMagnitudeNm.constant", "N*m", "B");
        addSource(prefix + "roadHeightM.constant", "m", "W");
        addSource(prefix + "roadTangentVelocityWorldMps[0].constant", "m/s", "W");
        addSource(prefix + "roadTangentVelocityWorldMps[1].constant", "m/s", "W");
    }
    return program;
}

component_suspension::FullInitial readInitial(const Json& initialJson,
                                              const prototype::PrototypeAssembly& assembly,
                                              const SourceRecord& baseSource) {
    const auto& domainVersion = baseSource.domainReference;
    dynamic_io::keys(initialJson,
                     {"timeS", "excitationScaleJ", "longitudinalSpeedMps", "pitchRateRadS",
                      "wheelSpinRelativeRadS"});
    const auto wheelSpin = readNumbers(initialJson.at("wheelSpinRelativeRadS"), 4);
    component_suspension::FullInitial initial;
    initial.mode = component_suspension::InitialMode::CheckedDynamic;
    initial.timeS =
        parameter(initialJson.at("timeS").real(),
                  derivedSource(baseSource, "s", "W", "initial_state",
                                domainVersion));
    initial.excitationScaleJ =
        parameter(initialJson.at("excitationScaleJ").real(),
                  derivedSource(baseSource, "J", "W", "initial_state",
                                domainVersion));
    for (std::size_t i = 0; i < 14; ++i) {
        const bool length = i < 2 || i == 3 || (i >= 6 && i < 10);
        double q = 0, v = 0;
        if (i < 2)
            q = assembly.total().cgM[i];
        if (i == 3)
            q = assembly.groups()[0].cgM[2];
        if (i >= 6 && i < 10)
            q = assembly.groups()[i - 5].cgM[2];
        if (i == 0)
            v = initialJson.at("longitudinalSpeedMps").real();
        if (i == 5)
            v = initialJson.at("pitchRateRadS").real();
        if (i >= 10)
            v = wheelSpin[i - 10];
        initial.q[i] =
            parameter(q, derivedSource(baseSource, length ? "m" : "rad",
                                       "W", "initial_state", domainVersion));
        initial.v[i] =
            parameter(v, derivedSource(baseSource, length ? "m/s" : "rad/s",
                                       "W", "initial_state", domainVersion));
    }
    return initial;
}
} // namespace

app::PrototypeSessionDefinition mechanicalSession(const Json& config, std::string_view definitionBytes,
                                                  const SourceRecord& baseSource) {
    const auto configurationId = config.at("configurationId").str();
    const auto& domainVersion = baseSource.domainReference;
    const double stepS = config.at("stepS").real();
    const double endTimeS = config.at("endTimeS").real();
    auto definitionInput = importDefinition(definitionBytes).input();
    const auto& wheelJson = config.at("wheel");
    const auto rotor = readRotor(wheelJson);
    for (auto& wheel : definitionInput.assembly.wheels) {
        wheel.spinInertiaKgM2 =
            parameter(rotor.spinInertiaKgM2,
                      derivedSource(baseSource, "kg*m^2", "body", "O_body",
                                    domainVersion));
        wheel.rotor = prototype::RotorPartition{
            parameter(rotor.massKg,
                      derivedSource(baseSource, "kg", "body", "O_body",
                                    domainVersion)),
            parameter(rotor.transverseInertiaKgM2,
                      derivedSource(baseSource, "kg*m^2", "body", "O_body",
                                    domainVersion))};
    }
    prototype::PrototypeDefinition declaration(std::move(definitionInput));
    auto mechanical = readBody(config, configurationId, baseSource);
    mechanical.contact = readContact(config, configurationId, declaration.assembly(), baseSource);
    const auto wheel = readWheel(wheelJson, rotor, baseSource);
    for (std::size_t i = 0; i < mechanical.wheels.size(); ++i) {
        mechanical.wheels[i] = wheel;
        mechanical.wheels[i].wheelId = static_cast<component::WheelId>(i);
    }
    mechanical.domain = readDomain(config.at("domain"), baseSource);
    mechanical.solver = readSolver(config.at("solver"), baseSource);
    mechanical.program = readProgram(config.at("program"), baseSource);
    auto initial = readInitial(config.at("initial"), declaration.assembly(), baseSource);
    return {.declaration = std::move(declaration),
            .mechanical = std::move(mechanical),
            .initial = std::move(initial),
            .stepS = stepS,
            .endTimeS = endTimeS,
            .battery = {},
            .electricalInitial = {},
            .batteryTemperatureK = {},
            .thermal = {},
            .thermalInitial = {},
            .jointSolver = {}};
}
} // namespace vehicle::prototype_io::session_detail
