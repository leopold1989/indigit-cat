#pragma once

#include "vehicle/simulation.hpp"
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <string>

namespace vehicle::storage {

class CsvWriter {
  public:
    CsvWriter(const std::filesystem::path& path, const Config& config) {
        stream_.exceptions(std::ios::failbit | std::ios::badbit);
        stream_.open(path, std::ios::out | std::ios::trunc);
        stream_ << std::setprecision(17)
                << "# schema=longitudinal-demo-1; model=assumed-1d-v0.1; validation=unvalidated\n"
                << "# frame=world; X=forward,Y=left,Z=up; attitude=[1,0,0,0]; forces_at=CG\n"
                << "# provenance=assumed; source=explicit demonstration configuration; not manufacturer data\n"
                << "# powertrain=" << (config.powertrain == Powertrain::Electric ? "electric" : "combustion")
                << "; mass_kg=" << config.massKg << "; wheel_radius_m=" << config.wheelRadiusM
                << "; drag_area_m2=" << config.dragAreaM2 << "; rolling_coefficient=" << config.rollingCoefficient
                << "; friction_coefficient=" << config.frictionCoefficient << "; air_density_kg_m3=" << config.airDensityKgM3
                << "; wind_m_s=" << config.windMps << "; throttle=" << config.throttle << "; brake=" << config.brake
                << "; initial_speed_m_s=" << config.initialSpeedMps << "; duration_s=" << config.durationS
                << "; step_s=" << config.stepS << "; integrator=implicit-midpoint; seed=none; solver_threads=1\n"
                << "# Fuel consumption, battery, tire slip, suspension, CFD and full experiment packages unavailable\n"
                << "time_s,position_x_m,speed_x_m_s,acceleration_x_m_s2,drive_x_N,brake_x_N,aero_x_N,rolling_x_N,"
                   "normal_z_N,gravity_z_N,shaft_rad_s,shaft_Nm,wheel_angle_rad,mechanical_W,kinetic_J,work_J,"
                   "dissipated_J,energy_residual_J\n";
    }
    void write(const Snapshot& s) {
        stream_ << s.timeS << ',' << s.positionM << ',' << s.speedMps << ',' << s.accelerationMps2 << ','
                << s.driveForceN << ',' << s.brakeForceN << ',' << s.aeroForceN << ',' << s.rollingForceN << ','
                << s.normalForceN << ',' << s.gravityForceN << ',' << s.shaftSpeedRadS << ','
                << s.shaftTorqueNm << ',' << s.wheelAngleRad << ',' << s.mechanicalPowerW << ','
                << s.kineticEnergyJ << ',' << s.workJ << ',' << s.dissipatedEnergyJ << ',' << s.energyResidualJ << '\n';
    }
    void close() {
        stream_.flush();
        stream_.close();
    }

  private:
    std::ofstream stream_;
};
} // namespace vehicle::storage
