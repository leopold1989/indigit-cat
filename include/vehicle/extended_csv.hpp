#pragma once

#include "vehicle/extended.hpp"
#include "vehicle/road.hpp"
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <locale>
#include <string_view>

namespace vehicle::storage {

class ExtendedCsvWriter {
  public:
    ExtendedCsvWriter(const std::filesystem::path& path, const ExtendedConfig& config)
        : stream_(file_), ice_(config.base.powertrain == Powertrain::Combustion), mapped_(config.mappedAero.has_value()), grade_(config.base.roadGrade != 0) {
        file_.imbue(std::locale::classic());
        file_.exceptions(std::ios::failbit | std::ios::badbit);
        file_.open(path, std::ios::out | std::ios::trunc);
        header(config);
    }
    ExtendedCsvWriter(std::ostream& stream, const ExtendedConfig& config)
        : stream_(stream), ice_(config.base.powertrain == Powertrain::Combustion), mapped_(config.mappedAero.has_value()), grade_(config.base.roadGrade != 0) {
        stream_.imbue(std::locale::classic());
        header(config);
    }
    ExtendedCsvWriter(ExtendedCsvWriter&&) = delete;

  private:
    void header(const ExtendedConfig& config) {
        const auto& c = config.base;
        stream_ << std::setprecision(17)
                << "# schema=" << (grade_ ? extendedGradeCsvSchema : mapped_ ? mappedCsvSchema
                                                                             : identity::extended.csvSchema)
                << "; model=" << (grade_ ? extendedGradeModelVersion : mapped_ ? mappedModelVersion
                                                                               : identity::extended.version)
                << "; validation=unvalidated\n"
                << "# provenance=assumed; vehicle_identity=unfrozen; original_demo="
                << (ice_ ? "G80-inspired combustion AWD/eight-speed; no manufacturer ratios\n" : "electric RWD/fixed-ratio; no manufacturer parameters\n")
                << (grade_ ? "# frame=road_tangent_and_normal; gravity=world_Z_at_CG; attitude=rotation_about_Y_minus_atan_grade; contact=aggregate_unresolved\n" : mapped_ ? "# frame=world_position/body_velocity_force; body_X=forward,Y=left,Z=up; CG_moment=body_Nm;"
                                                                                                                                                                              " shaft=1D; tire_points=aggregate_front/rear_contact; spatial_contact_coordinates=unresolved;"
                                                                                                                                                                              " attitude=yaw_heading_rad_only_no_roll_pitch\n"
                                                                                                                                                                            : "# frame=world; X=forward,Y=left,Z=up; shaft=1D; tire_points=aggregate_front/rear_contact;"
                                                                                                                                                                              " spatial_contact_coordinates=unresolved; attitude=[1,0,0,0]\n")
                << "# seed=none; solver_threads=1; public_step_s=" << c.stepS
                << "; numerical_method=" << (mapped_ ? mappedIntegrator : identity::extended.integrator)
                << "; thermal_source=explicit_assumed_external_heat\n"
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
                << "; lateral_ay=endpoint_contact_plus_actual_interval_CG_input_over_total_mass"
                << "; lateral_ay_zero=t0_no_interval_or_below_speed_floor"
                << "; lateral_load_transfer=quasi_static_endpoint_contact_force_diagnostic_only_axle_grip_unchanged\n"
                << "# No physical center differential, fuel chemistry, battery, regeneration, suspension, dynamic clutch or CFD."
                   " Lateral layer is the linear bicycle model with assumed cornering stiffness/inertia, not a validated handling model.\n"
                << "# axle torques=aggregate_two_wheels_Nm; positive_drive=forward_rotation_about_body_+Y;"
                   " positive_engine_brake=subtracted_resistance; application_coordinates=unresolved;"
                   " engine_idle_floor=lookup_heat_surrogate_only_not_coupled_shaft_speed.\n"
                << "# contact_x_N is actual tire force; wheel_source_W is delivered wheel power;"
                   " source_work_J is not fuel/electrical energy; EV engine fields are empty/unavailable.\n";
        if (mapped_) {
            const auto& a = *config.mappedAero;
            stream_ << "# aeromap_schema=" << a.map.sourceSchema << "; aeromap_provenance=" << a.map.provenance
                    << "; aero_policy=" << (a.policy == aero::LookupPolicy::Scientific ? "scientific" : "exploratory")
                    << "; ride_height_m=" << a.rideHeightM
                    << "; unsupported_components=load_rejected; validation=unvalidated\n"
                    << "# split=DP5_vx_stages_hold_previous_published_vy_heading;"
                       " RK4_Fy_Mz_constant_from_hold_endpoint; published_aero=final_published_vx_vy_heading;"
                       " aero_work_J=DP5_integral_Fx_vx_only_not_Fy_vy_or_Mz_yaw;"
                       " beta_defined=0_numeric_beta_is_undefined_placeholder;"
                       " lateral_unapplied_reason=0_active/1_below_0.5mps/2_no_interval\n";
            if (a.policy == aero::LookupPolicy::Exploratory)
                stream_ << "# WARNING: explicit exploratory AeroMap; clamping flags are not valid-domain predictions;"
                           " import/replay is not CFD or vehicle validation.\n";
        }
        if (grade_)
            stream_ << "# road_geometry=constant-grade-1; provenance=assumed; grade_domain=[-0.30,+0.30]; road_grade=" << c.roadGrade
                    << "; wind=air_velocity_along_road_tangent; potential=mg_delta_height; forward_only_support_zero_work\n";
        stream_ << (grade_ ? "time_s,road_distance_m,speed_t_m_s,acceleration_t_m_s2,contact_t_N,aero_t_N,relative_air_t_m_s,density_kg_m3,normal_n_N,gravity_world_z_N,"
                           : "time_s,position_x_m,speed_x_m_s,acceleration_x_m_s2,contact_x_N,aero_x_N,relative_air_m_s,density_kg_m3,normal_z_N,gravity_z_N,")
                << "gear,shift_phase,boost_fraction,engine_K,engine_heat_W,engine_cooling_W,"
                   "engine_torque_factor,shaft_rad_s,shaft_Nm,wheel_source_W,drive_torque_Nm,engine_brake_Nm,front_drive_torque_fraction";
        for (const char* axle : {"front", "rear"})
            for (const char* field : {"wheel_rad_s", "wheel_angle_rad", "force_x_N", "normal_z_N", "slip_ratio",
                                      "slip_velocity_m_s", "slip_W", "tire_K", "mu", "drive_Nm", "engine_brake_Nm",
                                      "brake_Nm", "rolling_Nm", "heat_W", "cooling_W"})
                stream_ << ',' << axle << '_' << (grade_ && std::string_view(field) == "normal_z_N" ? "normal_n_N" : grade_ && std::string_view(field) == "force_x_N" ? "force_t_N"
                                                                                                                                                                      : field);
        stream_ << ",body_kinetic_J,wheel_kinetic_J,source_work_J,aero_work_J,slip_J,brake_J,rolling_J,"
                   "engine_brake_J,mechanical_residual_J,tire_heat_J,tire_cooling_J,engine_heat_J,engine_cooling_J,"
                   "thermal_residual_J,domain_reaction_N,internal_substeps,yaw_rate_rad_s,lateral_velocity_m_s,"
                   "lateral_accel_m_s2,path_radius_m,heading_rad,lateral_pos_m,steer_rad,world_x_m,"
                << (grade_ ? "front_left_normal_n_N,front_right_normal_n_N,rear_left_normal_n_N,rear_right_normal_n_N" : "front_left_normal_z_N,front_right_normal_z_N,rear_left_normal_z_N,rear_right_normal_z_N");
        if (grade_)
            stream_ << ",grade,road_angle_rad,world_z_m,gravity_t_N,potential_J";
        if (mapped_)
            stream_ << ",relative_air_x_m_s,relative_air_y_m_s,aero_beta_rad,aero_beta_defined,"
                       "aero_y_N,aero_mz_cg_Nm,aero_z_N,aero_mx_cg_Nm,aero_my_cg_Nm,"
                       "aero_ride_height_m,aero_lookup_warnings,aero_step_warnings,"
                       "aero_interval_defined,aero_lateral_unapplied,aero_lateral_unapplied_reason,"
                       "aero_longitudinal_hold_vy_m_s,aero_longitudinal_hold_heading_rad,"
                       "aero_hold_endpoint_relative_air_m_s,aero_hold_endpoint_beta_rad,"
                       "aero_hold_endpoint_beta_defined,aero_hold_endpoint_fx_N,"
                       "aero_hold_endpoint_fy_N,aero_hold_endpoint_mz_cg_Nm,"
                       "aero_hold_endpoint_warnings,aero_interval_applied_y_N,"
                       "aero_interval_applied_mz_cg_Nm";
        stream_ << '\n';
    }

  public:
    void write(const ExtendedSnapshot& s) {
        if (!std::holds_alternative<FuelNotSelected>(s.fuel))
            throw std::invalid_argument("dynamic fuel: StageAHasNoLegacyCsvFormat");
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
                << ',' << s.axles[1].leftNormalForceN << ',' << s.axles[1].rightNormalForceN;
        if (grade_)
            stream_ << ',' << m.roadGrade << ',' << m.roadAngleRad << ',' << m.worldZPositionM << ',' << m.gravityAlongRoadForceN << ',' << m.potentialEnergyJ;
        if (mapped_) {
            const auto& a = s.mappedAero;
            const auto& b = s.mappedAeroStep;
            const auto& e = b.holdEndpoint;
            stream_ << ',' << a.relativeX << ',' << a.relativeY << ',' << a.betaRad << ',' << a.betaDefined
                    << ',' << a.wrench.forceN[1] << ',' << a.wrench.momentAtCgNm[2]
                    << ',' << a.wrench.forceN[2] << ',' << a.wrench.momentAtCgNm[0] << ',' << a.wrench.momentAtCgNm[1]
                    << ',' << a.rideHeightM << ',' << a.warnings << ',' << b.warnings
                    << ',' << b.intervalDefined << ',' << b.lateralUnapplied << ',' << b.unappliedReason
                    << ',' << b.longitudinalHold.lateralVelocityMps << ',' << b.longitudinalHold.headingRad
                    << ',' << e.speedMps << ',' << e.betaRad << ',' << e.betaDefined
                    << ',' << e.wrench.forceN[0] << ',' << e.wrench.forceN[1] << ',' << e.wrench.momentAtCgNm[2]
                    << ',' << e.warnings << ',' << b.appliedY << ',' << b.appliedMz;
        }
        stream_ << '\n';
    }
    void close() {
        stream_.flush();
        if (file_.is_open())
            file_.close();
    }

  private:
    std::ofstream file_;
    std::ostream& stream_;
    bool ice_;
    bool mapped_;
    bool grade_;
};
} // namespace vehicle::storage
