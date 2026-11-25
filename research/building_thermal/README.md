# Building thermal transfer: first analytic screen

**Status:** exploratory, assumed data, no real building comparison. Vehicle repo baseline `d6bf6223e0b2576592cbde7fd5a5b1133c42241b`. No product change.

A vehicle thermal test discipline transfers: explicit power/energy sign, stored-energy state, bounded inputs, independent oracle, time-step refinement and honest holdout. Vehicle component values and validation thresholds do not transfer. Ventilation, solar gains, humidity and HVAC control need new contracts and data. Background: [EnergyPlus Engineering Reference](https://energyplus.net/assets/nrel_custom/pdfs/pdfs_v24.2.0/EngineeringReference.pdf), zone-air heat balance.

## Worked 1R1C check

Assume resistance 2 K/kW, capacitance 0.5 kWh/K, outdoor air 10 °C, initial zone 20 °C, constant heating 3 kW. With positive heat entering the zone, C·dT/dt = Q − (T−T_out)/R. The time constant is 1 h and equilibrium is 16 °C. At one hour: **17.471518 °C** with heat; **13.678794 °C** without heat. In the heated case storage changes **-1.264241 kWh**; 3 kWh input minus **4.264241 kWh** heat loss gives the same change. Input energy is delivered heat, not electrical consumption.

## Falsifiers and next work

Steady-state data alone cannot identify C. A switching HVAC case is not a smooth order test unless switch times are represented consistently. Verify the analytic check, add h/h/2/h/4 and units/sign faults, then design a held-out measured transient (outdoor temperature, delivered heat, zone air temperature and timing), separate from calibration. No claim about energy savings or comfort.
