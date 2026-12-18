# P2 numerical summary

scientific_validation: unvalidated
study_identity: not an RD72 study
source_sha: 3ab1d6a6bf98509ceabc7d4fd198e961cc7f424a
lateral_publication_floor_mps: 0.5
mass_kg: 1600
lateral_a_m: 1.2 lateral_b_m: 1.5 lateral_wheelbase_m: 2.7000000000000002
cf_N_per_rad: 60000 cr_N_per_rad: 60000 iz_kg_m2: 2500
steady_understeer_rad_per_mps2: 0.002962962962962965
steady_ay_at_20mps_p003_mps2: 3.0886558627264056
extended_wheelbase_m: 2.8500000000000001 cg_height_m: 0.5 front_static_fraction: 0.5
bicycle_static_front_fraction_b_over_L: 0.55555555555555547
tracks_m: 1.6000000000000001 1.6000000000000001 roll_stiffness_front_fraction: 0.5
friction_coefficient: 0.90000000000000002 tire_stiffness_N: 70000 wheel_radius_m: 0.32000000000000001
road_factor_dry: 1 road_factor_ice: 0.12
road_factor_wet_not_run: 0.65000000000000002 road_factor_snow_not_run: 0.29999999999999999

## Case residuals

dry_steer_p003 status=Completed time_s=2 steps=2000 substeps=12000 stop=none max_|ay-ay_ind|_mps2=7.1054273576010019e-15 max_|r-r_ind|=4.163336342344337e-16 max_|vy-vy_ind|=1.7763568394002505e-15 final_v=20 final_ay=3.0894581744515364 final_r=0.15438929061227483 final_mu_f=0.62962544041701862 final_mu_r=0.62962544041701862
ice_steer_p003 status=Completed time_s=2 steps=2000 substeps=8000 stop=none max_|ay-ay_ind|_mps2=7.1054273576010019e-15 max_|r-r_ind|=4.163336342344337e-16 max_|vy-vy_ind|=1.7763568394002505e-15 final_v=20 final_ay=3.0894581744515364 final_r=0.15438929061227483 final_mu_f=0.075555052850042229 final_mu_r=0.075555052850042229
dry_steer_0 status=Completed time_s=2 steps=2000 substeps=12000 stop=none max_|ay-ay_ind|_mps2=0 max_|r-r_ind|=0 max_|vy-vy_ind|=0 final_v=20 final_ay=0 final_r=0 final_mu_f=0.62962544041701862 final_mu_r=0.62962544041701862
ice_steer_0 status=Completed time_s=2 steps=2000 substeps=8000 stop=none max_|ay-ay_ind|_mps2=0 max_|r-r_ind|=0 max_|vy-vy_ind|=0 final_v=20 final_ay=0 final_r=0 final_mu_f=0.075555052850042229 final_mu_r=0.075555052850042229
dry_steer_m003 status=Completed time_s=2 steps=2000 substeps=12000 stop=none max_|ay-ay_ind|_mps2=7.1054273576010019e-15 max_|r-r_ind|=4.163336342344337e-16 max_|vy-vy_ind|=1.7763568394002505e-15 final_v=20 final_ay=-3.0894581744515364 final_r=-0.15438929061227483 final_mu_f=0.62962544041701862 final_mu_r=0.62962544041701862
ice_steer_m003 status=Completed time_s=2 steps=2000 substeps=8000 stop=none max_|ay-ay_ind|_mps2=7.1054273576010019e-15 max_|r-r_ind|=4.163336342344337e-16 max_|vy-vy_ind|=1.7763568394002505e-15 final_v=20 final_ay=-3.0894581744515364 final_r=-0.15438929061227483 final_mu_f=0.075555052850042229 final_mu_r=0.075555052850042229
dry_steer_p003_brake status=Completed time_s=2 steps=2000 substeps=14000 stop=none max_|ay-ay_ind|_mps2=4.8849813083506888e-15 max_|r-r_ind|=4.7184478546569153e-16 max_|vy-vy_ind|=1.1657341758564144e-15 final_v=17.434974913270906 final_ay=2.6143854944492295 final_r=0.14469018635106382 final_mu_f=0.62987164327253153 final_mu_r=0.62982918444174729
ice_steer_p003_brake status=Completed time_s=2 steps=2000 substeps=10000 stop=none max_|ay-ay_ind|_mps2=7.5495165674510645e-15 max_|r-r_ind|=4.4408920985006262e-16 max_|vy-vy_ind|=1.8873791418627661e-15 final_v=19.692311681056186 final_ay=3.0335683220297751 final_r=0.15333010694538396 final_mu_f=0.075555468464878844 final_mu_r=0.075555459141113043

## Surface and steer contrasts

coast_p003_dry_minus_ice max_|ay|_mps2=0 final_ay_delta=0 max_|v|_mps=0 final_v_delta=0 final_mu_front_delta=0.55407038756697635
coast_zero_dry_minus_ice max_|ay|_mps2=0 final_ay_delta=0 max_|v|_mps=0 final_v_delta=0 final_mu_front_delta=0.55407038756697635
coast_m003_dry_minus_ice max_|ay|_mps2=0 final_ay_delta=0 max_|v|_mps=0 final_v_delta=0 final_mu_front_delta=0.55407038756697635
brake_p003_dry_minus_ice max_|ay|_mps2=0.41918282758054559 final_ay_delta=-0.41918282758054559 max_|v|_mps=2.2573367677852794 final_v_delta=-2.2573367677852794 final_mu_front_delta=0.55431617480765272
dry_mirror_final_ay_sum=0 dry_mirror_final_yaw_sum=0
dry_zero_steer_final_ay=0 final_yaw=0

Isotropic mu_y:=mu_x is an internal screen only. A screen result is not a measured ice error.
Missing calibration remains: no measured ice Magic Formula, no measured cornering stiffness, no measured load sensitivity.
z_closed_form_preconditions=met
wheel_contact_configuration_sha256=a657ca3e6abd874cbac4163647ccf61a99f62835e5afac242227610daf472945
contact_wheel_spread_pure_longitudinal_positive_fx_N=0 fy_N=0
contact_wheel_spread_pure_longitudinal_negative_fx_N=0 fy_N=0
contact_wheel_spread_pure_sideslip_fx_N=0 fy_N=0
contact_wheel_spread_combined_fx_N=0 fy_N=0
planar_configuration_sha256=415e0e3f9e2228ed9c610bb1eafd3ba64c63ee6a5c5fe8e759b3baae1608b5a0
probe_failures: 0
