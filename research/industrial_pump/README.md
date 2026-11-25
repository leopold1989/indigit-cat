# Industrial pump transfer: first energy audit

**Status:** exploratory, assumed data, not equipment recommendation. Vehicle repo baseline `d6bf6223e0b2576592cbde7fd5a5b1133c42241b`. No product change.

The vehicle power-port pattern transfers to a driven pump: identify the electrical input, shaft transmission, and hydraulic output with explicit units and a single owner for each loss. Replay, map bounds and independent oracles transfer; vehicle drivetrain maps, tires and acceptance tolerances do not. Background: [U.S. DOE pumping system sourcebook](https://www.energy.gov/sites/prod/files/2014/05/f16/pump.pdf).

## Worked SI balance

For an assumed forward point, Q = 0.020 m³/s, pressure rise = 150 kPa, constant pump efficiency 0.75 and motor efficiency 0.90. Hydraulic power is 3.000 kW. Shaft input is 4.000 kW and electrical input is 4.444444 kW. Pump loss 1.000 kW plus motor loss 0.444444 kW equals the input-to-output difference. Write the whole boundary once; do not add aggregate loss to the two component terms again.

## Falsifiers and next work

The normal efficiency model does not authorize zero-flow, reverse-flow, or extrapolation to new operating modes. Make an assumed Q/Δp/efficiency map with explicit bounds and add zero-flow, sign, unit and double-counting counterexamples. Real validation needs synchronized electrical power, speed, flow, inlet/outlet pressure and separate calibration/holdout points. Missing transient or cavitation data remains unsupported, not assumed safe.
