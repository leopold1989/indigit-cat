#pragma once

#include "vehicle/simulation.hpp"
#include "vehicle/road.hpp"
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <locale>
#include <string>

namespace vehicle::storage {

class CsvWriter {
  public:
    CsvWriter(const std::filesystem::path& path, const Config& config)
        : stream_(file_), grade_(config.roadGrade != 0) {
        file_.imbue(std::locale::classic());
        file_.exceptions(std::ios::failbit | std::ios::badbit);
        file_.open(path, std::ios::out | std::ios::trunc);
        header(config);
    }
    CsvWriter(std::ostream& stream, const Config& config)
        : stream_(stream), grade_(config.roadGrade != 0) {
        stream_.imbue(std::locale::classic());
        header(config);
    }
    CsvWriter(CsvWriter&&) = delete;

  private:
    void header(const Config& config) {
        stream_ << std::setprecision(17);
        if (grade_) {
            stream_ << "# schema=" << gradeCsvSchema << "; model=" << gradeModelVersion << "; validation=unvalidated\n"
                    << "# road_geometry=constant-grade-1; provenance=assumed; grade_domain=[-0.30,+0.30]; road_grade=" << config.roadGrade << '\n'
                    << "# distance_speed_acceleration_forces=road_tangent; support=road_normal; gravity=world_Z_at_CG;"
                       " wind=air_velocity_along_road_tangent; potential=mg_delta_height; forward_only_domain_support_zero_work\n";
        } else
            stream_ << "# schema=" << identity::legacy.csvSchema << "; model=" << identity::legacy.version << "; validation=unvalidated\n";
        stream_
            << (grade_ ? "# frame=road_tangent_and_normal; world_Z=up; attitude=rotation_about_Y_minus_atan_grade; contact=aggregate_unresolved\n" : "# frame=world; X=forward,Y=left,Z=up; attitude=[1,0,0,0]; forces_at=CG\n")
            << "# provenance=assumed; source=explicit demonstration configuration; not manufacturer data\n"
            << "# powertrain=" << (config.powertrain == Powertrain::Electric ? "electric" : "combustion")
            << "; mass_kg=" << config.massKg << "; wheel_radius_m=" << config.wheelRadiusM
            << "; drag_area_m2=" << config.dragAreaM2 << "; rolling_coefficient=" << config.rollingCoefficient
            << "; friction_coefficient=" << config.frictionCoefficient << "; air_density_kg_m3=" << config.airDensityKgM3
            << "; wind_m_s=" << config.windMps << "; throttle=" << config.throttle << "; brake=" << config.brake
            << "; initial_speed_m_s=" << config.initialSpeedMps << "; duration_s=" << config.durationS
            << "; step_s=" << config.stepS << "; integrator=" << identity::legacy.integrator << "; seed=none; solver_threads=1\n"
            << "# Fuel consumption, battery, tire slip, suspension, CFD and full experiment packages unavailable\n"
            << (grade_ ? "time_s,road_distance_m,speed_t_m_s,acceleration_t_m_s2,drive_t_N,brake_t_N,aero_t_N,rolling_t_N,normal_n_N,gravity_world_z_N,"
                       : "time_s,position_x_m,speed_x_m_s,acceleration_x_m_s2,drive_x_N,brake_x_N,aero_x_N,rolling_x_N,normal_z_N,gravity_z_N,")
            << "shaft_rad_s,shaft_Nm,wheel_angle_rad,mechanical_W,kinetic_J,work_J,dissipated_J,energy_residual_J";
        if (grade_)
            stream_ << ",grade,road_angle_rad,world_x_m,world_z_m,gravity_t_N,potential_J,domain_reaction_N";
        stream_ << '\n';
    }

  public:
    void write(const Snapshot& s) {
        stream_ << s.timeS << ',' << s.positionM << ',' << s.speedMps << ',' << s.accelerationMps2 << ','
                << s.driveForceN << ',' << s.brakeForceN << ',' << s.aeroForceN << ',' << s.rollingForceN << ','
                << s.normalForceN << ',' << s.gravityForceN << ',' << s.shaftSpeedRadS << ','
                << s.shaftTorqueNm << ',' << s.wheelAngleRad << ',' << s.mechanicalPowerW << ','
                << s.kineticEnergyJ << ',' << s.workJ << ',' << s.dissipatedEnergyJ << ',' << s.energyResidualJ;
        if (grade_)
            stream_ << ',' << s.roadGrade << ',' << s.roadAngleRad << ',' << s.worldXPositionM << ',' << s.worldZPositionM
                    << ',' << s.gravityAlongRoadForceN << ',' << s.potentialEnergyJ << ',' << s.domainReactionN;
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
    bool grade_;
};
} // namespace vehicle::storage
