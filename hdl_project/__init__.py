"""
hdl_project — Schematic-as-Code language for PCB design with Altium/KiCad output.

A YAML-based hardware description language with:
  - Strict pin-type ERC (Electrical Rule Checker)
  - Auto-derivation of design rules from IPC standards (Saturn-style)
  - Dual emission: KiCad s-expression + Altium Protel .NET
  - DelphiScript generation for Altium .RUL and stackup automation
  - Full requirements traceability for IEC 62304 / FDA audit

Public API:
    from hdl_project import parse, ERC, build
    from hdl_project.calc import saturn, auto_rules
    from hdl_project.emitters import altium

Quick start:
    project = parse("my_design.yaml")
    issues  = ERC(project).run()
    build(project, output_dir="./build")

Author: Edison E. Enríquez-Calpa
        EFE Edge AI Lab, Universidad del Valle, Cali, Colombia
License: MIT (see LICENSE)
"""
__version__ = "0.1.0"
__author__  = "Edison E. Enríquez-Calpa"

from hdl_project.core.ir import (
    # Dataclasses
    Pin, Component, Net, PowerNet, DiffPair, Bus,
    HarnessMember, Harness, SheetPort, Sheet, SheetSymbol,
    NetClass, DesignRule, Variant, Requirement, HardwareProject,
    # Parser
    parse, ParseError,
    # ERC
    ERC, ERCIssue,
    # Basic emitters
    emit_kicad_netlist, emit_protel_netlist, emit_traceability_report,
    # Constants
    VALID_PIN_TYPES,
)

__all__ = [
    "__version__", "__author__",
    # Dataclasses
    "Pin", "Component", "Net", "PowerNet", "DiffPair", "Bus",
    "HarnessMember", "Harness", "SheetPort", "Sheet", "SheetSymbol",
    "NetClass", "DesignRule", "Variant", "Requirement", "HardwareProject",
    # Parser/ERC/Emitters
    "parse", "ParseError",
    "ERC", "ERCIssue",
    "emit_kicad_netlist", "emit_protel_netlist", "emit_traceability_report",
    "VALID_PIN_TYPES",
    # High-level driver
    "build",
]


def build(project, output_dir, *, derive_rules=True,
          stackup=None, targets=None):
    """
    End-to-end build: ERC + auto-rule-derivation + emission of all artifacts.

    Args:
        project:      HardwareProject (from parse())
        output_dir:   Path or str — directory to write artifacts
        derive_rules: If True, run Saturn-style rule derivation
        stackup:      StackupConfig (defaults to JLCPCB 4-layer 1.6mm)
        targets:      DesignTargets (defaults are sensible for low-power digital)

    Returns:
        dict with keys: components, nets, errors, warnings, rules,
                        artifacts (list of Path)
    """
    from pathlib import Path
    from hdl_project.calc.auto_rules import (
        StackupConfig, DesignTargets, derive_all_rules, render_rules_report,
    )
    from hdl_project.emitters.altium import emit_all_altium_artifacts
    import json

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. ERC
    erc = ERC(project)
    issues = erc.run()
    errors = [i for i in issues if i.severity == "error"]

    # 2. Auto-derive rules
    derived = []
    if derive_rules:
        stackup = stackup or StackupConfig()
        targets = targets or DesignTargets()
        derived = derive_all_rules(
            project.components, project.nets, project.power_nets,
            project.net_classes, project.requirements, stackup, targets,
        )
        # Inject into project for downstream emitters
        for r in derived:
            if r.rule_type in ("clearance", "width", "impedance", "length_match"):
                project.design_rules.append(DesignRule(
                    rule_id=r.rule_id, type=r.rule_type, scope=r.scope,
                    params={"computed_mm": r.value_mm, **r.inputs},
                ))

    # 3. Netlists
    artifacts = []
    p = output_dir / f"{project.name}.net"
    p.write_text(emit_kicad_netlist(project)); artifacts.append(p)
    p = output_dir / f"{project.name}.NET"
    p.write_text(emit_protel_netlist(project)); artifacts.append(p)

    # 4. Reports
    p = output_dir / f"{project.name}_traceability.md"
    p.write_text(emit_traceability_report(project, issues))
    artifacts.append(p)

    if derived:
        p = output_dir / f"{project.name}_rules.md"
        p.write_text(render_rules_report(derived)); artifacts.append(p)
        p = output_dir / f"{project.name}_rules.json"
        p.write_text(json.dumps([{
            "rule_id": r.rule_id, "type": r.rule_type, "scope": r.scope,
            "value_mm": r.value_mm, "unit": r.unit, "formula": r.formula,
            "standard": r.standard, "derived_from": r.derived_from,
            "inputs": r.inputs,
        } for r in derived], indent=2))
        artifacts.append(p)

    # 5. Altium + KiCad project files
    altium_files = emit_all_altium_artifacts(project, output_dir)
    artifacts.extend(altium_files)

    return {
        "components": len(project.components),
        "nets": len(project.nets),
        "errors": len(errors),
        "warnings": len([i for i in issues if i.severity == "warning"]),
        "rules": len(derived),
        "artifacts": artifacts,
        "issues": issues,
        "derived_rules": derived,
    }
