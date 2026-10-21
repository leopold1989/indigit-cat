from .examples_build import scenario
from .schema_build import CHECKS


def set_values(data, **values):
    for name, value in values.items():
        parameter = data["parameters"][name]
        parameter.update(value=value, range=[value, value])
        parameter["sensitivity"]["levels"] = [value]
    return data


def frozen_fixtures():
    fixtures = {}
    for power in ("electric", "combustion"):
        fixtures["L0-" + power] = set_values(scenario("legacy", power), initialSpeedMps=12, durationS=10,
            stepS=.002, throttle=0, brake=0, windMps=0, roadGrade=0, dragAreaM2=0, rollingCoefficient=0)
        fixtures["W0-" + power] = set_values(scenario("legacy", power), initialSpeedMps=5, durationS=1,
            stepS=.002, throttle=0, brake=0, windMps=20, roadGrade=0, dragAreaM2=.65, rollingCoefficient=0)
    fixtures["L1"] = set_values(scenario(), initialSpeedMps=1, durationS=2, stepS=.002, throttle=.65,
        dragAreaM2=0, rollingCoefficient=0, windMps=0, roadGrade=0, brake=0)
    fixtures["G0"] = set_values(scenario(), initialSpeedMps=0, durationS=2, stepS=.002, throttle=0,
        dragAreaM2=0, rollingCoefficient=0, windMps=0, roadGrade=-.1, brake=0)
    fixtures["E0"] = scenario("extended", "electric")
    fixtures["E1"] = set_values(scenario("extended", "combustion"), throttle=.4, durationS=.2)
    for template in ("d1", "d2"):
        fixtures[template.upper()] = scenario("dynamic", "combustion", template)
    for suffix, step in (("h", .004), ("h2", .002), ("h4", .001)):
        fixtures["C0-" + suffix] = set_values(scenario(), initialSpeedMps=1, throttle=.65, durationS=1.013, stepS=step)
    for data in fixtures.values():
        data["checks"] = list(CHECKS)
    return fixtures
