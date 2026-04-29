"""IPC-standard calculations and auto-rule derivation (Saturn-style)."""
from hdl_project.calc import saturn, auto_rules  # noqa: F401
from hdl_project.calc.saturn import (
    ipc2221_min_trace_width_mm,
    ipc2221_max_current_a,
    ipc2221_min_clearance_mm,
    ipc2152_conservative_trace_width_mm,
    microstrip_impedance_ipc2141,
    microstrip_width_for_impedance_mm,
    stripline_impedance_ipc2141,
    differential_pair_microstrip_z0,
    diff_pair_geometry_for_z,
    trace_resistance_ohm,
    voltage_drop_v,
    power_dissipation_w,
    onderdonk_fusing_current_a,
    via_current_capacity_a,
    vias_required_for_current,
    signal_bandwidth_ghz,
    critical_length_mm,
    propagation_delay_ps_per_mm,
    crosstalk_voltage_v,
    padstack_outer_pad_mm,
    bga_max_trace_between_pads_mm,
    pdn_target_impedance_ohm,
    i2c_pullup_min_max_ohm,
    junction_temp_c,
    compute_power_trace_width,
    compute_signal_clearance,
    compute_impedance_trace,
    DesignRuleCalcResult,
)
from hdl_project.calc.auto_rules import (
    StackupConfig, DesignTargets, DerivedRule,
    derive_all_rules, render_rules_report,
)

__all__ = [
    # Saturn formulas
    "ipc2221_min_trace_width_mm", "ipc2221_max_current_a",
    "ipc2221_min_clearance_mm", "ipc2152_conservative_trace_width_mm",
    "microstrip_impedance_ipc2141", "microstrip_width_for_impedance_mm",
    "stripline_impedance_ipc2141", "differential_pair_microstrip_z0",
    "diff_pair_geometry_for_z", "trace_resistance_ohm", "voltage_drop_v",
    "power_dissipation_w", "onderdonk_fusing_current_a",
    "via_current_capacity_a", "vias_required_for_current",
    "signal_bandwidth_ghz", "critical_length_mm",
    "propagation_delay_ps_per_mm", "crosstalk_voltage_v",
    "padstack_outer_pad_mm", "bga_max_trace_between_pads_mm",
    "pdn_target_impedance_ohm", "i2c_pullup_min_max_ohm",
    "junction_temp_c",
    "compute_power_trace_width", "compute_signal_clearance",
    "compute_impedance_trace", "DesignRuleCalcResult",
    # Auto-rules
    "StackupConfig", "DesignTargets", "DerivedRule",
    "derive_all_rules", "render_rules_report",
]
