"""
hdl_project.py - hdl_project compiler prototype

Reads YAML schematic-as-code spec, validates ERC, emits:
  - KiCad s-expression netlist (.net)
  - Protel .NET netlist for Altium import
  - Requirements traceability report (.md)

Usage: python hdl_project.py <input.yaml> <output_dir>
"""
from __future__ import annotations
import sys
import yaml
import json
from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Set
from collections import defaultdict


# ---------- IR dataclasses ----------

@dataclass
class Pin:
    number: str
    name: str
    type: str  # power_in/power_out/ground/digital_in/digital_out/digital_bidir/
               # analog_in/analog_out/passive/nc/open_collector

VALID_PIN_TYPES = {
    "power_in", "power_out", "ground", "digital_in", "digital_out",
    "digital_bidir", "analog_in", "analog_out", "passive", "nc",
    "open_collector",
}

@dataclass
class Component:
    refdes: str
    mpn: str
    value: str
    footprint: str
    pins: Dict[str, Pin] = field(default_factory=dict)

@dataclass
class PowerNet:
    name: str
    nominal_v: float
    max_current_a: float
    parent: Optional[str] = None
    regulator: Optional[str] = None

@dataclass
class Net:
    name: str
    netclass: Optional[str] = None
    connections: List[Tuple[str, str]] = field(default_factory=list)  # (refdes, pin_num)

@dataclass
class DiffPair:
    name: str
    pos: str
    neg: str
    impedance_ohm: float
    length_match_mm: float

@dataclass
class Bus:
    name: str
    members: List[str]

@dataclass
class HarnessMember:
    name: str
    type: str  # wire/bus/sub-harness

@dataclass
class Harness:
    name: str
    members: List[HarnessMember]

@dataclass
class SheetPort:
    name: str
    direction: str  # input/output/bidir

@dataclass
class Sheet:
    filename: str
    title: str
    parent: Optional[str]
    ports: List[SheetPort]
    components: List[str]

@dataclass
class SheetSymbol:
    designator: str
    target: str
    parent_sheet: str

@dataclass
class NetClass:
    name: str
    members: List[str]

@dataclass
class DesignRule:
    rule_id: str
    type: str  # clearance/width/impedance/length_match/supply_net
    scope: str
    params: Dict

@dataclass
class Variant:
    name: str
    assignments: Dict[str, Dict]

@dataclass
class Requirement:
    req_id: str
    description: str
    derives: List[str]

@dataclass
class HardwareProject:
    name: str
    description: str
    requirements: List[Requirement]
    components: Dict[str, Component]
    power_nets: Dict[str, PowerNet]
    nets: Dict[str, Net]
    diff_pairs: Dict[str, DiffPair]
    buses: Dict[str, Bus]
    harnesses: Dict[str, Harness]
    sheets: Dict[str, Sheet]
    sheet_symbols: List[SheetSymbol]
    net_classes: Dict[str, NetClass]
    design_rules: List[DesignRule]
    variants: Dict[str, Variant]


# ---------- Parser ----------

class ParseError(Exception):
    pass

def parse(yaml_path: Path) -> HardwareProject:
    with open(yaml_path) as f:
        data = yaml.safe_load(f)

    if "project" not in data:
        raise ParseError("Missing 'project' section")

    p = data["project"]
    name = p.get("name", "untitled")
    description = p.get("description", "")

    requirements = [
        Requirement(r["id"], r["description"], r.get("derives", []))
        for r in data.get("requirements", [])
    ]

    components: Dict[str, Component] = {}
    for c in data.get("components", []):
        pins = {}
        for pn, pdata in c.get("pins", {}).items():
            pn_str = str(pn)
            if pdata["type"] not in VALID_PIN_TYPES:
                raise ParseError(
                    f"Component {c['refdes']} pin {pn_str}: "
                    f"invalid type '{pdata['type']}'. "
                    f"Valid: {sorted(VALID_PIN_TYPES)}"
                )
            pins[pn_str] = Pin(pn_str, pdata["name"], pdata["type"])
        components[c["refdes"]] = Component(
            c["refdes"], c["mpn"], c["value"], c["footprint"], pins
        )

    power_nets: Dict[str, PowerNet] = {}
    for pn in data.get("power_nets", []):
        power_nets[pn["name"]] = PowerNet(
            pn["name"], pn["nominal_v"], pn["max_current_a"],
            pn.get("parent"), pn.get("regulator")
        )

    nets: Dict[str, Net] = {}
    for n in data.get("nets", []):
        conns = [(c["refdes"], str(c["pin"])) for c in n.get("connections", [])]
        nets[n["name"]] = Net(n["name"], n.get("netclass"), conns)

    # Power nets are also nets — promote them
    for pname, pn in power_nets.items():
        if pname not in nets:
            nets[pname] = Net(pname, "Power", [])

    diff_pairs: Dict[str, DiffPair] = {}
    for dp in data.get("diff_pairs", []):
        diff_pairs[dp["name"]] = DiffPair(
            dp["name"], dp["pos"], dp["neg"],
            dp["impedance_ohm"], dp["length_match_mm"]
        )

    buses: Dict[str, Bus] = {}
    for b in data.get("buses", []):
        buses[b["name"]] = Bus(b["name"], b["members"])

    harnesses: Dict[str, Harness] = {}
    for h in data.get("harnesses", []):
        members = [HarnessMember(m["name"], m["type"]) for m in h.get("members", [])]
        harnesses[h["name"]] = Harness(h["name"], members)

    sheets: Dict[str, Sheet] = {}
    for s in data.get("sheets", []):
        ports = [SheetPort(po["name"], po["direction"]) for po in s.get("ports", [])]
        sheets[s["filename"]] = Sheet(
            s["filename"], s["title"], s.get("parent"),
            ports, s.get("components", [])
        )

    sheet_symbols: List[SheetSymbol] = [
        SheetSymbol(ss["designator"], ss["target"], ss["parent_sheet"])
        for ss in data.get("sheet_symbols", [])
    ]

    net_classes: Dict[str, NetClass] = {}
    for nc in data.get("net_classes", []):
        net_classes[nc["name"]] = NetClass(nc["name"], nc.get("members", []))

    design_rules: List[DesignRule] = []
    for i, r in enumerate(data.get("design_rules", [])):
        rule_id = r.get("id", f"rule_{i:03d}")
        design_rules.append(DesignRule(rule_id, r["type"], r["scope"], r["params"]))

    variants: Dict[str, Variant] = {}
    for v in data.get("variants", []):
        variants[v["name"]] = Variant(v["name"], v.get("assignments", {}))

    return HardwareProject(
        name, description, requirements, components, power_nets, nets,
        diff_pairs, buses, harnesses, sheets, sheet_symbols, net_classes,
        design_rules, variants
    )


# ---------- ERC: Electrical Rule Checker ----------

@dataclass
class ERCIssue:
    severity: str  # error/warning/info
    code: str
    message: str

class ERC:
    """Validates the IR before emitting netlists."""

    # rules: which pin-type pairs are illegal (error) or suspicious (warning)
    ERROR_PAIRS = {
        ("digital_out", "digital_out"),
        ("power_out", "power_out"),
        ("analog_out", "analog_out"),
    }
    WARNING_PAIRS = {
        ("digital_in", "digital_in"),  # both inputs floating
        ("power_in", "digital_out"),    # voltage mismatch likely
        ("ground", "power_in"),          # short circuit
    }

    def __init__(self, project: HardwareProject):
        self.p = project
        self.issues: List[ERCIssue] = []

    def run(self) -> List[ERCIssue]:
        self._check_undefined_pin_refs()
        self._check_pin_type_compatibility()
        self._check_unconnected_nc()
        self._check_floating_open_collector()
        self._check_power_tree_consistency()
        self._check_requirements_coverage()
        self._check_orphan_components()
        self._check_diff_pair_existence()
        return self.issues

    def _add(self, sev, code, msg):
        self.issues.append(ERCIssue(sev, code, msg))

    def _check_undefined_pin_refs(self):
        for net in self.p.nets.values():
            for refdes, pin_num in net.connections:
                if refdes not in self.p.components:
                    self._add("error", "ERC001",
                              f"Net '{net.name}': undefined component '{refdes}'")
                    continue
                comp = self.p.components[refdes]
                if pin_num not in comp.pins:
                    self._add("error", "ERC002",
                              f"Net '{net.name}': component '{refdes}' "
                              f"has no pin '{pin_num}' (available: {list(comp.pins)})")

    def _check_pin_type_compatibility(self):
        for net in self.p.nets.values():
            pin_types = []
            for refdes, pin_num in net.connections:
                comp = self.p.components.get(refdes)
                if comp and pin_num in comp.pins:
                    pin_types.append(comp.pins[pin_num].type)
            # check pairs
            for i, t1 in enumerate(pin_types):
                for t2 in pin_types[i+1:]:
                    pair = tuple(sorted([t1, t2]))
                    if pair in {tuple(sorted(p)) for p in self.ERROR_PAIRS}:
                        self._add("error", "ERC003",
                                  f"Net '{net.name}': illegal pin pairing "
                                  f"({t1} + {t2})")
                    elif pair in {tuple(sorted(p)) for p in self.WARNING_PAIRS}:
                        self._add("warning", "ERC004",
                                  f"Net '{net.name}': suspicious pin pairing "
                                  f"({t1} + {t2})")

    def _check_unconnected_nc(self):
        # NC pins should not be in any net
        connected_pins: Set[Tuple[str, str]] = set()
        for net in self.p.nets.values():
            for c in net.connections:
                connected_pins.add(c)
        for refdes, comp in self.p.components.items():
            for pin_num, pin in comp.pins.items():
                if pin.type == "nc" and (refdes, pin_num) in connected_pins:
                    self._add("warning", "ERC005",
                              f"NC pin {refdes}.{pin_num} ({pin.name}) "
                              f"is connected (should be left open)")

    def _check_floating_open_collector(self):
        # OC pins need a pull-up — heuristic: the net must contain a passive
        for refdes, comp in self.p.components.items():
            for pin_num, pin in comp.pins.items():
                if pin.type == "open_collector":
                    # find which net this pin is in
                    for net in self.p.nets.values():
                        if (refdes, pin_num) in net.connections:
                            has_passive = any(
                                self.p.components[r].pins.get(p, Pin("","","")).type
                                == "passive"
                                for r, p in net.connections
                                if r in self.p.components and p in self.p.components[r].pins
                            )
                            if not has_passive:
                                self._add("warning", "ERC006",
                                          f"Open-collector pin {refdes}.{pin_num} "
                                          f"on net '{net.name}' has no pull-up")

    def _check_power_tree_consistency(self):
        # every power_net.parent must exist
        for pname, pn in self.p.power_nets.items():
            if pn.parent and pn.parent not in self.p.power_nets:
                self._add("error", "ERC007",
                          f"Power net '{pname}': parent '{pn.parent}' undefined")
            if pn.regulator and pn.regulator not in self.p.components:
                self._add("error", "ERC008",
                          f"Power net '{pname}': regulator '{pn.regulator}' undefined")
        # no cycles
        for pname in self.p.power_nets:
            visited = set()
            cur = pname
            while cur:
                if cur in visited:
                    self._add("error", "ERC009",
                              f"Power tree cycle detected involving '{pname}'")
                    break
                visited.add(cur)
                cur = self.p.power_nets[cur].parent if cur in self.p.power_nets else None

    def _check_requirements_coverage(self):
        for req in self.p.requirements:
            for d in req.derives:
                # d should be either a rule_id or a net_name
                rule_ids = {r.rule_id for r in self.p.design_rules}
                if d not in rule_ids and d not in self.p.nets and d not in self.p.power_nets:
                    self._add("warning", "ERC010",
                              f"Requirement '{req.req_id}' derives "
                              f"unknown target '{d}'")

    def _check_orphan_components(self):
        connected_refdes: Set[str] = set()
        for net in self.p.nets.values():
            for r, _ in net.connections:
                connected_refdes.add(r)
        for refdes in self.p.components:
            if refdes not in connected_refdes:
                self._add("warning", "ERC011",
                          f"Component '{refdes}' has no net connections")

    def _check_diff_pair_existence(self):
        for dp in self.p.diff_pairs.values():
            if dp.pos not in self.p.nets:
                self._add("error", "ERC012",
                          f"Diff pair '{dp.name}': positive net '{dp.pos}' undefined")
            if dp.neg not in self.p.nets:
                self._add("error", "ERC013",
                          f"Diff pair '{dp.name}': negative net '{dp.neg}' undefined")


# ---------- Emitters ----------

def emit_kicad_netlist(project: HardwareProject) -> str:
    """Emits KiCad s-expression netlist (format version E)."""
    lines = ['(export (version "E")']
    lines.append("  (components")
    for refdes, c in sorted(project.components.items()):
        lines.append(f'    (comp (ref "{refdes}")')
        lines.append(f'      (value "{c.value}")')
        lines.append(f'      (footprint "{c.footprint}")')
        if c.mpn:
            lines.append(f'      (property (name "MPN") (value "{c.mpn}")))')
        else:
            lines.append("      )")
    lines.append("  )")
    lines.append("  (nets")
    code = 1
    for nname, net in sorted(project.nets.items()):
        if not net.connections:
            continue
        lines.append(f'    (net (code "{code}") (name "{nname}")')
        for refdes, pin in net.connections:
            pin_type = "passive"
            if refdes in project.components and pin in project.components[refdes].pins:
                pin_type = project.components[refdes].pins[pin].type
            # map our types to KiCad pin types
            kc_type = {
                "power_in": "power_in", "power_out": "power_out",
                "ground": "power_in", "digital_in": "input",
                "digital_out": "output", "digital_bidir": "bidirectional",
                "analog_in": "input", "analog_out": "output",
                "passive": "passive", "nc": "no_connect",
                "open_collector": "open_collector",
            }.get(pin_type, "passive")
            lines.append(f'      (node (ref "{refdes}") (pin "{pin}") (pintype "{kc_type}"))')
        lines.append("    )")
        code += 1
    lines.append("  )")
    lines.append(")")
    return "\n".join(lines) + "\n"


def emit_protel_netlist(project: HardwareProject) -> str:
    """Emits Protel/Tango .NET format for Altium import."""
    lines = []
    # Components: [refdes / footprint / value / blank / blank / blank / ]
    for refdes, c in sorted(project.components.items()):
        lines.append("[")
        lines.append(refdes)
        lines.append(c.footprint)
        lines.append(c.value)
        lines.append("")
        lines.append("")
        lines.append("")
        lines.append("]")
    # Nets: ( netname / refdes-pin / refdes-pin / ... )
    for nname, net in sorted(project.nets.items()):
        if not net.connections:
            continue
        lines.append("(")
        lines.append(nname)
        for refdes, pin in net.connections:
            lines.append(f"{refdes}-{pin}")
        lines.append(")")
    return "\n".join(lines) + "\n"


def emit_traceability_report(project: HardwareProject, erc_issues: List[ERCIssue]) -> str:
    """Emits markdown report of requirements traceability and ERC results."""
    lines = [f"# Traceability and ERC Report: {project.name}\n"]
    lines.append(f"_{project.description}_\n")
    lines.append("## Requirements coverage\n")
    if not project.requirements:
        lines.append("_No requirements defined._\n")
    for req in project.requirements:
        lines.append(f"### {req.req_id}\n")
        lines.append(f"**Description:** {req.description}\n")
        lines.append(f"**Derives:**")
        if not req.derives:
            lines.append("- _(none — orphan requirement)_")
        for d in req.derives:
            lines.append(f"- `{d}`")
        lines.append("")
    lines.append("## Power tree\n")
    if project.power_nets:
        # find roots
        roots = [p for p in project.power_nets.values() if not p.parent]
        def render_tree(node_name, depth=0):
            n = project.power_nets[node_name]
            indent = "  " * depth
            line = (f"{indent}- **{n.name}** ({n.nominal_v}V, "
                    f"max {n.max_current_a}A)")
            if n.regulator:
                line += f" — regulator: `{n.regulator}`"
            lines.append(line)
            children = [pn for pn in project.power_nets.values()
                        if pn.parent == node_name]
            for c in children:
                render_tree(c.name, depth+1)
        for root in roots:
            render_tree(root.name)
    lines.append("\n## ERC results\n")
    if not erc_issues:
        lines.append("✅ No ERC issues.\n")
    else:
        errors = [i for i in erc_issues if i.severity == "error"]
        warnings = [i for i in erc_issues if i.severity == "warning"]
        lines.append(f"- Errors: **{len(errors)}**")
        lines.append(f"- Warnings: **{len(warnings)}**\n")
        for issue in erc_issues:
            icon = "❌" if issue.severity == "error" else "⚠️"
            lines.append(f"- {icon} `{issue.code}` {issue.message}")
    lines.append("\n## Component count\n")
    lines.append(f"- Total components: {len(project.components)}")
    lines.append(f"- Total nets: {len(project.nets)}")
    lines.append(f"- Power nets: {len(project.power_nets)}")
    lines.append(f"- Differential pairs: {len(project.diff_pairs)}")
    lines.append(f"- Net classes: {len(project.net_classes)}")
    lines.append(f"- Design rules: {len(project.design_rules)}")
    return "\n".join(lines) + "\n"


# ---------- Main ----------

def main():
    if len(sys.argv) != 3:
        print("Usage: python hdl_project.py <input.yaml> <output_dir>")
        sys.exit(1)
    input_path = Path(sys.argv[1])
    output_dir = Path(sys.argv[2])
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"[1/4] Parsing {input_path}...")
    project = parse(input_path)
    print(f"      ✓ {len(project.components)} components, "
          f"{len(project.nets)} nets, "
          f"{len(project.requirements)} requirements")

    print("[2/4] Running ERC...")
    erc = ERC(project)
    issues = erc.run()
    errors = [i for i in issues if i.severity == "error"]
    warnings = [i for i in issues if i.severity == "warning"]
    print(f"      Errors: {len(errors)}, Warnings: {len(warnings)}")
    for issue in issues:
        icon = "❌" if issue.severity == "error" else "⚠️ "
        print(f"      {icon} {issue.code}: {issue.message}")

    print("[3/4] Emitting netlists...")
    kicad_path = output_dir / f"{project.name}.net"
    kicad_path.write_text(emit_kicad_netlist(project))
    print(f"      ✓ KiCad: {kicad_path}")
    protel_path = output_dir / f"{project.name}.NET"
    protel_path.write_text(emit_protel_netlist(project))
    print(f"      ✓ Protel: {protel_path}")

    print("[4/4] Emitting traceability report...")
    report_path = output_dir / f"{project.name}_report.md"
    report_path.write_text(emit_traceability_report(project, issues))
    print(f"      ✓ Report: {report_path}")

    print(f"\nDone. {len(errors)} errors, {len(warnings)} warnings.")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
