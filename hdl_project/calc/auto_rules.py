"""
auto_rules.py - Derive design rules automatically from a HardwareProject IR
                using Saturn PCB calculations.

Input:  HardwareProject + StackupConfig + DesignTargets
Output: List of fully-quantified DesignRule with provenance trace back to
        either an explicit Requirement or a default IPC standard.

This is the missing link between "the user declared 3.3V supply" and
"the PCB router knows trace width, clearance, impedance, and via count."
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional
from hdl_project.calc import saturn as sc


@dataclass
class StackupConfig:
    """Physical PCB stackup needed for impedance calculations."""
    layer_count: int = 4
    total_thickness_mm: float = 1.6
    outer_copper_oz: float = 1.0
    inner_copper_oz: float = 0.5
    # Distance from top signal layer to first reference plane
    h1_mm: float = 0.21
    # Core thickness between inner planes
    core_mm: float = 1.065
    # Dielectric constants
    prepreg_er: float = 4.4
    core_er: float = 4.4

    def signal_height_mm(self, layer: str = "top") -> float:
        """Distance from signal layer to nearest reference plane."""
        return self.h1_mm

    def copper_thickness_mm(self, layer: str = "top") -> float:
        if layer in ("top", "bottom"):
            return self.outer_copper_oz * sc.OZ_TO_MM
        return self.inner_copper_oz * sc.OZ_TO_MM


@dataclass
class DesignTargets:
    """Project-level design targets that drive rule derivation."""
    ambient_temp_c: float = 25
    target_temp_rise_c: float = 10              # Conservative
    pcb_class: str = "B4"                        # IPC-2221B class
    safety_margin_pct: float = 30
    # Per-net-class targets
    impedance_targets_ohm: dict = field(default_factory=lambda: {
        "HighSpeedDigital": 50,    # single-ended SPI
        "USB":              90,     # diff
        "Ethernet":         100,    # diff
        "LVDS":             100,    # diff
    })
    # Power supply current expectations (A) per power-net name
    power_currents_a: dict = field(default_factory=lambda: {
        "VBAT": 0.5, "+3V3_A": 0.05, "+1V8": 0.1, "GND": 1.0,
    })


@dataclass
class DerivedRule:
    """Computed rule with full provenance."""
    rule_id: str
    rule_type: str              # clearance/width/impedance/length_match
    scope: str                  # Altium-style query expression
    value_mm: float
    unit: str
    formula: str
    standard: str
    derived_from: List[str]     # requirement IDs or default
    inputs: dict


def derive_all_rules(
    components: dict,                # refdes -> Component
    nets: dict,                      # name -> Net
    power_nets: dict,                # name -> PowerNet
    net_classes: dict,               # name -> NetClass
    requirements: list,
    stackup: StackupConfig,
    targets: DesignTargets,
) -> List[DerivedRule]:
    """
    Walk the project model and derive a fully-quantified design rule set.
    """
    derived = []
    req_lookup = {r.req_id: r for r in requirements}

    # ---- 1) Clearance from voltage ----
    # Find max voltage on the board → set global clearance
    max_v = 0
    for pn in power_nets.values():
        if pn.nominal_v > max_v:
            max_v = pn.nominal_v

    cl_mm = sc.ipc2221_min_clearance_mm(max_v, targets.pcb_class)
    cl_with_margin = cl_mm * (1 + targets.safety_margin_pct / 100)
    derived.append(DerivedRule(
        rule_id="clearance_global",
        rule_type="clearance",
        scope="All",
        value_mm=round(cl_with_margin, 3),
        unit="mm",
        formula="IPC-2221B Table 6-1 + safety margin",
        standard="IPC-2221B §6.3",
        derived_from=["max_voltage_in_design"],
        inputs={
            "max_voltage_v": max_v,
            "pcb_class": targets.pcb_class,
            "base_clearance_mm": round(cl_mm, 3),
            "safety_margin_pct": targets.safety_margin_pct,
        },
    ))

    # ---- 2) Power trace widths (one rule per power net) ----
    MIN_FAB_WIDTH_MM = 0.127  # JLCPCB / standard PCB minimum (5 mil)
    for pname, pn in power_nets.items():
        if pname == "GND":
            # GND uses copper pour, not a fixed-width trace
            continue
        current_a = targets.power_currents_a.get(pname, pn.max_current_a)
        if current_a <= 0:
            continue
        w_mm = sc.ipc2221_min_trace_width_mm(
            current_a, targets.target_temp_rise_c,
            stackup.outer_copper_oz, "external"
        )
        w_with_margin = w_mm * (1 + targets.safety_margin_pct / 100)
        # Floor at fab minimum — never recommend something unbuildable
        w_final = max(w_with_margin, MIN_FAB_WIDTH_MM)
        floored = w_final > w_with_margin

        # Find requirements derived from this net
        derived_from = [
            r.req_id for r in requirements
            if pname in r.derives or f"power_width_{pname}" in r.derives
        ] or ["IPC-2221A default"]

        derived.append(DerivedRule(
            rule_id=f"width_{pname.replace('+','').replace('.','_')}",
            rule_type="width",
            scope=f"InNet('{pname}')",
            value_mm=round(w_final, 3),
            unit="mm",
            formula=(
                f"max(W_IPC2221, fab_min={MIN_FAB_WIDTH_MM}mm); "
                f"W = (I/(0.048·ΔT^0.44))^(1/0.725)/(oz·1.378)·(1+margin)"
            ),
            standard="IPC-2221A §6.2 + fab constraint",
            derived_from=derived_from,
            inputs={
                "current_a": current_a,
                "temp_rise_c": targets.target_temp_rise_c,
                "copper_oz": stackup.outer_copper_oz,
                "layer": "external",
                "computed_min_width_mm": round(w_mm, 3),
                "with_margin_mm": round(w_with_margin, 3),
                "fab_minimum_mm": MIN_FAB_WIDTH_MM,
                "floored_to_fab_min": floored,
                "safety_margin_pct": targets.safety_margin_pct,
            },
        ))

    # ---- 3) Impedance rules per net class ----
    for nc_name, nc in net_classes.items():
        if nc_name not in targets.impedance_targets_ohm:
            continue
        target_z = targets.impedance_targets_ohm[nc_name]

        # Heuristic: if class name contains diff-related keyword, use diff pair
        is_diff = any(k in nc_name.lower() for k in ["usb", "ethernet", "lvds", "diff"])

        h = stackup.signal_height_mm("top")
        t = stackup.copper_thickness_mm("top")
        er = stackup.prepreg_er

        if is_diff:
            w = sc.diff_pair_geometry_for_z(target_z, h, t, er, 0.15)
            mode = "differential"
        else:
            w = sc.microstrip_width_for_impedance_mm(target_z, h, t, er)
            mode = "single_ended"

        # Find provenance
        derived_from = [
            r.req_id for r in requirements
            if nc_name in r.derives or f"impedance_{int(target_z)}" in r.derives
        ] or [f"IPC-2141A default for {nc_name}"]

        derived.append(DerivedRule(
            rule_id=f"impedance_{int(target_z)}_{nc_name}",
            rule_type="impedance",
            scope=f"InNetClass('{nc_name}')",
            value_mm=round(w, 3),
            unit="mm (trace width)",
            formula=("Wadell differential bisection" if is_diff
                     else "IPC-2141A microstrip bisection"),
            standard="IPC-2141A / Wadell 1991",
            derived_from=derived_from,
            inputs={
                "target_z_ohm": target_z,
                "mode": mode,
                "stackup_h_mm": h,
                "stackup_t_mm": t,
                "stackup_er": er,
            },
        ))

    # ---- 4) Length matching for same-class diff/parallel buses ----
    # Heuristic: any net class containing "Diff" or matching SPI/DDR pattern
    bus_classes = [nc for nc in net_classes.values()
                   if any(b in nc.name for b in ["DDR", "RGMII", "Camera", "QSPI"])
                   or "diff" in nc.name.lower()]
    for nc in bus_classes:
        if len(nc.members) < 2:
            continue
        # Default tolerance: 5mm for general bus, 0.5mm for DDR
        tol_mm = 0.5 if any("DDR" in m or "Mem" in m for m in nc.members) else 5.0
        derived.append(DerivedRule(
            rule_id=f"length_match_{nc.name}",
            rule_type="length_match",
            scope=f"InNetClass('{nc.name}')",
            value_mm=tol_mm,
            unit="mm (max delta)",
            formula="Heuristic per net class type (DDR=0.5mm, bus=5mm)",
            standard="industry practice",
            derived_from=[f"net_class_{nc.name}_membership"],
            inputs={"member_count": len(nc.members)},
        ))

    # ---- 5) Via current capacity rule ----
    max_power_current = max(targets.power_currents_a.values(), default=1.0)
    n_vias = sc.vias_required_for_current(
        max_power_current, 0.3, 25, targets.target_temp_rise_c
    )
    if n_vias > 1:
        derived.append(DerivedRule(
            rule_id="via_count_power",
            rule_type="via_count",
            scope="InNetClass('Power')",
            value_mm=float(n_vias),
            unit="vias (count)",
            formula="ceil(I_max / I_per_via_IPC2221_internal)",
            standard="IPC-2221A (via interpretation)",
            derived_from=["max_power_current"],
            inputs={
                "max_current_a": max_power_current,
                "drill_mm": 0.3,
                "plating_um": 25,
                "temp_rise_c": targets.target_temp_rise_c,
                "per_via_capacity_a": round(
                    sc.via_current_capacity_a(0.3, 25, targets.target_temp_rise_c), 2),
            },
        ))

    # ---- 6) I²C pull-up validation ----
    # Identify I²C nets and check that 4.7kΩ is in valid range for stackup capacitance
    i2c_nets = [n for name, n in nets.items() if "I2C" in (n.netclass or "")]
    if i2c_nets:
        # Estimate bus capacitance: ~10pF per device + 50pF trace
        device_count = max(
            len(set(c[0] for n in i2c_nets for c in n.connections)) // 2, 1
        )
        cb_pf = device_count * 10 + 50
        # Detect Vdd from power nets: prefer 1V8 if present, then 3V3
        vdd = 1.8 if "+1V8" in power_nets else 3.3
        r_min, r_max = sc.i2c_pullup_min_max_ohm(cb_pf, 300, vdd)

        # Check if 4.7k fits
        recommended = 4700 if r_min <= 4700 <= r_max else round((r_min + r_max) / 2 / 100) * 100
        derived.append(DerivedRule(
            rule_id="i2c_pullup_R",
            rule_type="component_value",
            scope="I2C pull-up resistors",
            value_mm=float(recommended),
            unit="ohm",
            formula="R_min = (Vdd-Vol)/Iol; R_max = tr/(0.8473·Cb)",
            standard="I²C-bus specification UM10204",
            derived_from=["device_count", "fast_mode_assumption"],
            inputs={
                "vdd_v": vdd,
                "device_count": device_count,
                "estimated_cb_pf": cb_pf,
                "rise_time_ns": 300,
                "r_min_ohm": round(r_min, 0),
                "r_max_ohm": round(r_max, 0),
                "fits_4k7": r_min <= 4700 <= r_max,
            },
        ))

    return derived


def render_rules_report(rules: List[DerivedRule]) -> str:
    """Markdown report with full provenance for traceability audit."""
    lines = ["# Auto-Derived Design Rules\n"]
    lines.append(f"_{len(rules)} rules computed from project IR using IPC standards._\n")

    by_type = {}
    for r in rules:
        by_type.setdefault(r.rule_type, []).append(r)

    for rule_type, items in sorted(by_type.items()):
        lines.append(f"## {rule_type.replace('_', ' ').title()} rules")
        lines.append("")
        for r in items:
            lines.append(f"### `{r.rule_id}`")
            lines.append("")
            lines.append(f"| Field | Value |")
            lines.append(f"|---|---|")
            lines.append(f"| **Computed value** | **{r.value_mm} {r.unit}** |")
            lines.append(f"| Scope | `{r.scope}` |")
            lines.append(f"| Standard | {r.standard} |")
            lines.append(f"| Formula | `{r.formula}` |")
            df = ", ".join(f"`{x}`" for x in r.derived_from)
            lines.append(f"| Derived from | {df} |")
            lines.append("")
            lines.append("**Inputs:**\n")
            lines.append("```json")
            import json
            lines.append(json.dumps(r.inputs, indent=2))
            lines.append("```")
            lines.append("")
    return "\n".join(lines) + "\n"
