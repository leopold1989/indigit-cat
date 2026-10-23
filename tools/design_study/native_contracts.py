from typing import Final

LEGACY_COLUMNS: Final = tuple("time_s position_x_m speed_x_m_s acceleration_x_m_s2 drive_x_N brake_x_N aero_x_N rolling_x_N normal_z_N gravity_z_N shaft_rad_s shaft_Nm wheel_angle_rad mechanical_W kinetic_J work_J dissipated_J energy_residual_J".split())
EXTENDED_COLUMNS: Final = tuple("time_s position_x_m speed_x_m_s acceleration_x_m_s2 contact_x_N aero_x_N relative_air_m_s density_kg_m3 normal_z_N gravity_z_N gear shift_phase boost_fraction engine_K engine_heat_W engine_cooling_W engine_torque_factor shaft_rad_s shaft_Nm wheel_source_W drive_torque_Nm engine_brake_Nm front_drive_torque_fraction front_wheel_rad_s front_wheel_angle_rad front_force_x_N front_normal_z_N front_slip_ratio front_slip_velocity_m_s front_slip_W front_tire_K front_mu front_drive_Nm front_engine_brake_Nm front_brake_Nm front_rolling_Nm front_heat_W front_cooling_W rear_wheel_rad_s rear_wheel_angle_rad rear_force_x_N rear_normal_z_N rear_slip_ratio rear_slip_velocity_m_s rear_slip_W rear_tire_K rear_mu rear_drive_Nm rear_engine_brake_Nm rear_brake_Nm rear_rolling_Nm rear_heat_W rear_cooling_W body_kinetic_J wheel_kinetic_J source_work_J aero_work_J slip_J brake_J rolling_J engine_brake_J mechanical_residual_J tire_heat_J tire_cooling_J engine_heat_J engine_cooling_J thermal_residual_J domain_reaction_N internal_substeps yaw_rate_rad_s lateral_velocity_m_s lateral_accel_m_s2 path_radius_m heading_rad lateral_pos_m steer_rad world_x_m front_left_normal_z_N front_right_normal_z_N rear_left_normal_z_N rear_right_normal_z_N".split())
DP54: Final = "Dormand_Prince_5_4_error_control_stiffness_microsteps_zero_events;load=contact_root_v1;contact=strict_positive_v1;ay=force_endpoint_v1;terminal=representable_v1"
ELECTRIC_EMPTY: Final = frozenset("gear shift_phase boost_fraction engine_K engine_heat_W engine_cooling_W engine_torque_factor".split())

EXTENDED_DEFAULTS: Final = (
    ("payload", 0.0), ("ambient-k", 293.15), ("road-temperature-k", 293.15), ("altitude", 0.0),
    ("tire-pressure-pa", 240000.0), ("accessory", 1000.0), ("roof-drag-area-m2", 0.0),
    ("initial-engine-temperature-k", 313.15), ("initial-tire-temperature-k", 293.15),
    ("tire-heat-capacity-j-k", 18000.0), ("engine-heat-capacity-j-k", 85000.0),
    ("tire-optimal-temperature-k", 333.15), ("engine-derate-temperature-k", 383.15),
    ("wheel-inertia-kg-m2", 2.4), ("tire-stiffness-n", 70000.0), ("slip-regularization-m-s", 1.0),
    ("turbo-rise-s", 0.7), ("turbo-fall-s", 0.3), ("shift-duration-s", 0.18), ("final-drive-ratio", 3.46),
    ("wheelbase-m", 2.85), ("cg-height-m", 0.5), ("front-static-load-fraction", 0.5),
    ("front-track-m", 1.6), ("rear-track-m", 1.6), ("front-roll-stiffness-fraction", 0.5),
    ("steer-rad", 0.0), ("crosswind", 0.0), ("crosswind-drag-area-m2", 1.6),
    ("lateral-mass-kg", 1500.0), ("yaw-inertia-kg-m2", 2500.0), ("front-axle-to-cg-m", 1.2),
    ("rear-axle-to-cg-m", 1.5), ("front-cornering-stiffness-n-rad", 60000.0), ("rear-cornering-stiffness-n-rad", 60000.0),
    *((f"gear-ratio-{index}", ratio) for index, ratio in enumerate((4.8, 3.1, 2.2, 1.7, 1.3, 1.0, 0.82, 0.68), 1)),
)


def columns(extended: bool, grade: bool) -> tuple[str, ...]:
    result = EXTENDED_COLUMNS if extended else LEGACY_COLUMNS
    if not grade:
        return result
    aliases = {"position_x_m": "road_distance_m", "speed_x_m_s": "speed_t_m_s",
               "acceleration_x_m_s2": "acceleration_t_m_s2", "relative_air_m_s": "relative_air_t_m_s",
               "gravity_z_N": "gravity_world_z_N"}
    result = tuple(aliases.get(name, name.replace("_x_N", "_t_N").replace("_z_N", "_n_N")) for name in result)
    return result + (("grade", "road_angle_rad", "world_z_m", "gravity_t_N", "potential_J") if extended else
                     ("grade", "road_angle_rad", "world_x_m", "world_z_m", "gravity_t_N", "potential_J", "domain_reaction_N"))
