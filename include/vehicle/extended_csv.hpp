#pragma once

#include "vehicle/extended.hpp"
#include <filesystem>
#include <fstream>
#include <iomanip>

namespace vehicle::storage {

class ExtendedCsvWriter {
  public:
    ExtendedCsvWriter(const std::filesystem::path& path, const ExtendedConfig& config)
        : ice_(config.base.powertrain == Powertrain::Combustion) {
        stream_.exceptions(std::ios::failbit | std::ios::badbit);
        stream_.open(path, std::ios::out | std::ios::trunc);
        const auto& c = config.base;
        stream_ << std::setprecision(17)
                << "# schema=longitudinal-slip-thermal-4; model=assumed-fixed-split-slip-thermal-v0.4; validation=unvalidated\n"
                << "# provenance=assumed; vehicle_identity=unfrozen; original_demo="
                << (ice_ ? "G80-inspired combustion AWD/eight-speed; no manufacturer ratios\n" : "electric RWD/fixed-ratio; no manufacturer parameters\n")
                << "# frame=world; X=forward,Y=left,Z=up; shaft=1D; tire_points=aggregate_front/rear_contact;"
                   " spatial_contact_coordinates=unresolved; attitude=[1,0,0,0]\n"
                << "# seed=none; solver_threads=1; public_step_s=" << c.stepS
                << "; numerical_method=Dormand_Prince_5_4_error_control_stiffness_microsteps_zero_events;"
                   " thermal_source=explicit_assumed_external_heat\n"
                << "# powertrain=" << (ice_ ? "combustion" : "electric") << "; mass_kg=" << c.massKg
                << "; payload_kg=" << config.payloadKg << "; wheel_radius_m=" << c.wheelRadiusM
                << "; drag_area_m2=" << c.dragAreaM2 << "; roof_drag_area_m2=" << config.roofDragAreaM2
                << "; rolling_coefficient=" << c.rollingCoefficient << "; friction_coefficient=" << c.frictionCoefficient
                << "; air_density_policy=dry_standard_pressure_ideal_gas; legacy_density_unused=" << c.airDensityKgM3
                << "; initial_speed_m_s=" << c.initialSpeedMps << "; duration_s=" << c.durationS
                << "; throttle=" << c.throttle << "; brake=" << c.brake << "; wind_m_s=" << c.windMps << '\n'
                << "# road=" << static_cast<int>(config.road) << "; ambient_K=" << config.ambientTemperatureK
                << "; road_K=" << config.roadTemperatureK << "; altitude_m=" << config.altitudeM
                << "; tire_pressure_Pa=" << config.tirePressurePa << "; accessory_W=" << config.accessoryPowerW
                << "; initial_engine_K=" << config.initialEngineTemperatureK << "; initial_tire_K=" << config.initialTireTemperatureK
                << "; tire_capacity_J_K=" << config.tireHeatCapacityJPerK << "; engine_capacity_J_K=" << config.engineHeatCapacityJPerK
                << "; tire_optimal_K=" << config.tireGripOptimalTemperatureK << "; engine_derate_K=" << config.engineDerateTemperatureK
                << "; axle_inertia_kg_m2=" << config.wheelInertiaKgM2 << "; axle_stiffness_N=" << config.tireStiffnessN
                << "; slip_regularization_m_s=" << config.slipRegularizationMps
                << "; turbo_rise_s=" << config.turboRiseTimeS << "; turbo_fall_s=" << config.turboFallTimeS
                << "; front_drive_torque_fraction=" << config.frontDriveTorqueFraction
                << "; torque_split=memoryless_fixed_ideal_same_drive_and_engine_drag"
                << "; shaft_speed=gearing_times_split_weighted_axle_speed"
                << "; shift_duration_s=" << config.shiftDurationS << "; final_drive=" << config.finalDriveRatio << "; ratios=";
        for (const auto ratio : config.gearRatios)
            stream_ << ratio << '/';
        stream_ << "; steer_rad=" << config.steerAngleRad << "; crosswind_m_s=" << config.crossWindMps
                << "; crosswind_drag_area_m2=" << config.crossWindDragAreaM2
                << "; lateral=linear_bicycle_layer_at_accepted_public_steps_parameters_assumed"
                << "; front_track_m=" << config.frontTrackM << "; rear_track_m=" << config.rearTrackM
                << "; cg_height_m=" << config.cgHeightM << "; front_roll_stiffness_fraction=" << config.frontRollStiffnessFraction
                << "; lateral_load_transfer=quasi_static_endpoint_ay_diagnostic_only_axle_grip_unchanged\n"
                << "# No physical center differential, fuel chemistry, battery, regeneration, suspension, dynamic clutch or CFD."
                   " Lateral layer is the linear bicycle model with assumed cornering stiffness/inertia, not a validated handling model.\n"
                << "# axle torques=aggregate_two_wheels_Nm; positive_drive=forward_rotation_about_body_+Y;"
                   " positive_engine_brake=subtracted_resistance; application_coordinates=unresolved;"
                   " engine_idle_floor=lookup_heat_surrogate_only_not_coupled_shaft_speed.\n"
                << "# contact_x_N is actual tire force; wheel_source_W is delivered wheel power;"
                   " source_work_J is not fuel/electrical energy; EV engine fields are empty/unavailable.\n"
                << "time_s,position_x_m,speed_x_m_s,acceleration_x_m_s2,contact_x_N,aero_x_N,relative_air_m_s,density_kg_m3,"
                   "normal_z_N,gravity_z_N,gear,shift_phase,boost_fraction,engine_K,engine_heat_W,engine_cooling_W,"
                   "engine_torque_factor,shaft_rad_s,shaft_Nm,wheel_source_W,drive_torque_Nm,engine_brake_Nm,front_drive_torque_fraction";
        for (const char* axle : {"front", "rear"})
            for (const char* field : {"wheel_rad_s", "wheel_angle_rad", "force_x_N", "normal_z_N", "slip_ratio",
                                      "slip_velocity_m_s", "slip_W", "tire_K", "mu", "drive_Nm", "engine_brake_Nm",
                                      "brake_Nm", "rolling_Nm", "heat_W", "cooling_W"})
                stream_ << ',' << axle << '_' << field;
        stream_ << ",body_kinetic_J,wheel_kinetic_J,source_work_J,aero_work_J,slip_J,brake_J,rolling_J,"
                   "engine_brake_J,mechanical_residual_J,tire_heat_J,tire_cooling_J,engine_heat_J,engine_cooling_J,"
                   "thermal_residual_J,domain_reaction_N,internal_substeps,yaw_rate_rad_s,lateral_velocity_m_s,"
                   "lateral_accel_m_s2,path_radius_m,heading_rad,lateral_pos_m,steer_rad,world_x_m,"
                   "front_left_normal_z_N,front_right_normal_z_N,rear_left_normal_z_N,rear_right_normal_z_N\n";
    }
    void write(const ExtendedSnapshot& s) {
        const auto& m = s.motion;
        stream_ << m.timeS << ',' << m.positionM << ',' << m.speedMps << ',' << m.accelerationMps2 << ','
                << s.axles[0].longitudinalForceN + s.axles[1].longitudinalForceN << ',' << m.aeroForceN << ','
                << s.relativeAirSpeedMps << ',' << s.airDensityKgM3 << ',' << m.normalForceN << ',' << m.gravityForceN << ',';
        if (ice_)
            stream_ << s.gear << ',' << static_cast<int>(s.shiftPhase) << ',' << s.boostFraction << ','
                    << s.engineTemperatureK << ',' << s.engineHeatInputW << ',' << s.engineCoolingW << ',' << s.engineTorqueFactor;
        else
            stream_ << ",,,,,,";
        stream_ << ',' << m.shaftSpeedRadS << ',' << m.shaftTorqueNm << ',' << s.sourcePowerW << ','
                << s.driveTorqueNm << ',' << s.engineBrakeTorqueNm << ',' << s.frontDriveTorqueFraction;
        for (const auto& a : s.axles)
            stream_ << ',' << a.wheelSpeedRadS << ',' << a.wheelAngleRad << ',' << a.longitudinalForceN
                    << ',' << a.normalForceN << ',' << a.slipRatio << ',' << a.slipVelocityMps << ',' << a.slipPowerW
                    << ',' << a.tireTemperatureK << ',' << a.effectiveFriction << ',' << a.driveTorqueNm
                    << ',' << a.engineBrakeTorqueNm << ',' << a.brakeTorqueNm
                    << ',' << a.rollingTorqueNm << ',' << a.tireHeatInputW << ',' << a.tireCoolingW;
        stream_ << ',' << m.kineticEnergyJ << ',' << s.wheelKineticEnergyJ << ',' << s.sourceWorkJ << ',' << s.aeroWorkJ
                << ',' << s.slipEnergyJ << ',' << s.brakeEnergyJ << ',' << s.rollingEnergyJ << ',' << s.engineBrakeEnergyJ
                << ',' << s.mechanicalEnergyResidualJ << ',' << s.tireHeatInputJ << ',' << s.tireCoolingJ
                << ',' << s.engineHeatInputJ << ',' << s.engineCoolingJ << ',' << s.thermalEnergyResidualJ
                << ',' << s.domainReactionN << ',' << s.internalSubsteps
                << ',' << s.yawRateRadS << ',' << s.lateralVelocityMps << ',' << s.lateralAccelerationMps2
                << ',' << s.pathRadiusM << ',' << s.headingRad << ',' << s.lateralPositionM
                << ',' << s.steerAngleRad << ',' << s.worldXPositionM
                << ',' << s.axles[0].leftNormalForceN << ',' << s.axles[0].rightNormalForceN
                << ',' << s.axles[1].leftNormalForceN << ',' << s.axles[1].rightNormalForceN << '\n';
    }
    void close() {
        stream_.flush();
        stream_.close();
    }

  private:
    std::ofstream stream_;
    bool ice_;
};
} // namespace vehicle::storage
