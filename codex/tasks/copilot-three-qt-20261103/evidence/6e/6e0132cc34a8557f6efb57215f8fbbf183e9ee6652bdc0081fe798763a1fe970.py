"""Reject weakened native cell descriptors before interpreting any CSV token."""
from __future__ import annotations
from dataclasses import dataclass
from enum import StrEnum
import json
from pathlib import Path
from typing import Final
from .wire import Rejected

TYPES: Final = json.loads((Path(__file__).parent / 'data/dynamic-column-types.json').read_bytes())
OPTIONAL: Final = frozenset({'input_efficiency', 'reported_efficiency', 'minimum_internal_step_s',
                            'chemical_energy_J', 'exhaust_energy_J', 'engine_thermal_energy_J'})
ENGINE: Final = frozenset({'gear', 'shift_phase', 'boost_fraction', 'engine_K', 'engine_heat_W',
                          'engine_cooling_W', 'engine_torque_factor'})
FLAGS: Final = frozenset({'aero_beta_defined', 'aero_interval_defined', 'aero_lateral_unapplied',
                         'aero_hold_endpoint_beta_defined'})
UNSIGNED: Final = frozenset({'gear', 'shift_phase', 'internal_substeps', 'aero_lookup_warnings',
                            'aero_step_warnings', 'aero_lateral_unapplied_reason', 'aero_hold_endpoint_warnings'})


class CellKind(StrEnum):
    TEXT = 'text'
    BOOL = 'bool'
    UINT = 'uint'
    NUMBER = 'number'
    TIME = 'time'


@dataclass(frozen=True, slots=True)
class Column:
    name: str
    kind: CellKind
    optional: bool


def require_native_columns(columns: tuple[Column, ...], model: str, powertrain: str) -> None:
    for column in columns:
        if model == 'dynamic':
            kind = {'Continuous': CellKind.NUMBER, 'Exact': CellKind.TEXT, 'UInt': CellKind.UINT,
                    'Bool': CellKind.BOOL, 'Time': CellKind.TIME}[TYPES[column.name]]
            optional = column.name in OPTIONAL
        else:
            kind = CellKind.BOOL if column.name in FLAGS else CellKind.UINT if column.name in UNSIGNED else CellKind.TIME if column.name == 'time_s' else CellKind.NUMBER
            optional = model == 'extended' and powertrain == 'electric' and column.name in ENGINE
        if column.kind != kind or column.optional is not optional:
            raise Rejected('native-column-type-optionality')
