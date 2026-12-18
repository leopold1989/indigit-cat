# DES-036 engineering fixture on the prototype CLI

This entry point accepts a **prescribed, constant six-component body wrench** from an explicit assumed fixture. It does not consume versioned interpolation grids, qualify real CFD, validate a vehicle, or change any science gates. The existing extended-model map path is unchanged.

```text
vehicle_cli --model prototype --prototype-config prototype.json \
  --stage-aeromap sealed-assumed-wrench.json --output new.csv
```

The argument is a JSON envelope with `fixtureBytes` (a string containing the inner JSON exactly as sealed) and `sha256` (the lowercase SHA-256 of those UTF-8 bytes). The same envelope can be embedded in a prototype configuration as `stageAero`, but not used together with the flag. The complete sealed fixture is part of the embedded prototype replay input; replay does not read the original fixture file.

Example inner payload used by the end-to-end regression:

```json
{
  "schema": "prototype-stage-aero-wrench-fixture-1",
  "provenance": "assumed",
  "qualityProfile": "fixture_only",
  "frame": "BODY_X_FORWARD_Y_LEFT_Z_UP",
  "pointBodyFromO_m": [0.5, -0.2, 0.8],
  "forceB_N": [-20, 7, -11],
  "momentAtQ_B_Nm": [2, 3, -4],
  "uniformWindWorld_mps": [2, 0, 0],
  "domain": {
    "U_mps": [4, 5], "beta_rad": [-0.1, 0.1], "height_m": [0.1, 2],
    "pitch_rad": [-0.1, 0.1], "roll_rad": [-0.1, 0.1], "alpha_rad": [-0.1, 0.1]
  }
}
```

All six force/moment values are required, including intentional zeros. At each solver stage, relative velocity is evaluated at the body-fixed reference point Q after subtracting the uniform world-frame wind. Clearance is the height of Q above the common horizontal road. The six query bounds are closed, with no clamping or extrapolation; unsupported attitude or out-of-domain stage queries reject the run without publishing a completed record. The mechanics consumes force and moment at Q once. Only mechanical body power enters its work ledger.
