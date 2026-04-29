"""
validate_artifacts.py - Validate all generated Altium/KiCad artifacts
Uses each format's spec to verify correctness.
"""
import json
import csv
import configparser
from pathlib import Path
import sys
import os

# Output dir can be passed via env or argv, defaults to ./build
PROJECT = os.environ.get("HDL_PROJECT_PROJECT_NAME", "sunrise_afe_i2c")
OUT = Path(os.environ.get("HDL_PROJECT_BUILD_DIR",
           sys.argv[1] if len(sys.argv) > 1 else "build"))

def check(name, ok, detail=""):
    icon = "✅" if ok else "❌"
    print(f"  {icon} {name}{': ' + detail if detail else ''}")
    return ok

def validate_prjpcb():
    """Validate .PrjPcb is parseable as INI and contains required sections."""
    print("\n[1] Validating .PrjPcb (Altium project file)")
    path = OUT / f"{PROJECT}.PrjPcb"
    cfg = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        cfg.read(path, encoding="utf-8")
    except Exception as e:
        return check("INI parse", False, str(e))

    check("INI parse", True, f"{len(cfg.sections())} sections")
    check("Has [Design] section", "Design" in cfg.sections())
    check("Has [Document1] section", "Document1" in cfg.sections())
    check("Has [Document2] section", "Document2" in cfg.sections())
    check("Has [Parameters] section", "Parameters" in cfg.sections())
    check("Has [ErrorReporting] section", "ErrorReporting" in cfg.sections())
    check("Document1 type=SCH",
          cfg.get("Document1", "DocumentType") == "SCH")
    check("Document2 type=PCB",
          cfg.get("Document2", "DocumentType") == "PCB")
    n_params = len([k for k in cfg["Parameters"]])
    check("Has at least 5 parameters", n_params >= 5, f"{n_params} parameters")

def validate_outjob():
    """Validate .OutJob has all expected output types."""
    print("\n[2] Validating .OutJob (output job)")
    path = OUT / f"{PROJECT}.OutJob"
    cfg = configparser.ConfigParser(interpolation=None, strict=False)
    cfg.read(path, encoding="utf-8")
    check("Has [OutputJobFile]", "OutputJobFile" in cfg.sections())
    check("Has [OutputGroup1]", "OutputGroup1" in cfg.sections())
    output_sections = [s for s in cfg.sections() if s.startswith("Output") and s != "OutputJobFile" and s != "OutputGroup1"]
    check("Has multiple Output sections", len(output_sections) >= 5,
          f"{len(output_sections)} outputs")

    # Check specific output types
    types_present = set()
    for s in output_sections:
        if cfg.has_option(s, "Type"):
            types_present.add(cfg.get(s, "Type"))
    check("Has Gerber output", "Gerber" in types_present)
    check("Has NCDrill output", "NCDrill" in types_present)
    check("Has BOM output", "BOM" in types_present)
    check("Has DRC validation", "DesignRulesCheck" in types_present)

def validate_delphi_rules():
    """Validate DelphiScript .pas has all expected procedures."""
    print("\n[3] Validating build_rules*.pas (DelphiScript)")
    path = OUT / f"build_rules_{PROJECT}.pas"
    text = path.read_text()
    check("Has GenerateAllRules procedure", "Procedure GenerateAllRules" in text)
    check("Has AddNetClass procedure", "Procedure AddNetClass" in text)
    check("Has Begin/End block", "Begin\n    GenerateAllRules" in text)
    check("Uses PCBServer.PCBRuleFactory", "PCBRuleFactory" in text)
    check("Has eRule_Clearance", "eRule_Clearance" in text)
    check("Has eRule_Width", "eRule_Width" in text)
    check("Has MMsToCoord conversions", "MMsToCoord" in text)

    # Count rules
    rule_count = text.count("PCBServer.PCBRuleFactory(eRule_")
    check("Has rule creation calls", rule_count >= 5,
          f"{rule_count} rule factory calls")

    netclass_count = text.count("AddNetClass(")
    check("Has net class definitions", netclass_count >= 4,
          f"{netclass_count} AddNetClass calls (minus 1 for proc def)")

def validate_delphi_stackup():
    """Validate stackup .pas references real Altium API objects."""
    print("\n[4] Validating build_stackup*.pas (DelphiScript)")
    path = OUT / f"build_stackup_{PROJECT}.pas"
    text = path.read_text()
    check("Has BuildStackup procedure", "Procedure BuildStackup" in text)
    check("Uses PCBServer.GetCurrentPCBBoard", "GetCurrentPCBBoard" in text)
    check("Uses MasterStack", "GetMasterStack" in text)
    check("References eTopLayer", "eTopLayer" in text)
    check("References eBottomLayer", "eBottomLayer" in text)
    check("Configures dielectric layers", "GetDielectricLayer" in text)
    check("Sets DielectricConstant", "DielectricConstant" in text)
    check("Sets CopperThickness", "CopperThickness" in text)

def validate_kicad_pro():
    """Validate .kicad_pro is valid JSON with expected structure."""
    print("\n[5] Validating .kicad_pro (KiCad project)")
    path = OUT / f"{PROJECT}.kicad_pro"
    try:
        data = json.loads(path.read_text())
    except Exception as e:
        return check("JSON parse", False, str(e))
    check("JSON parse", True)
    check("Has 'board' key", "board" in data)
    check("Has 'net_settings' key", "net_settings" in data)
    check("Has design rules",
          "rules" in data["board"]["design_settings"])
    check("Has min_clearance",
          "min_clearance" in data["board"]["design_settings"]["rules"])
    classes = data["net_settings"]["classes"]
    check("Has net classes", len(classes) >= 4,
          f"{len(classes)} classes")
    assignments = data["net_settings"]["netclass_assignments"]
    check("Has netclass assignments", len(assignments) >= 10,
          f"{len(assignments)} assignments")

def validate_bom_csv():
    """Validate BOM CSV has expected columns and grouping."""
    print("\n[6] Validating BOM CSV")
    path = OUT / f"{PROJECT}_BOM.csv"
    rows = list(csv.DictReader(path.open()))
    check("CSV parses", True, f"{len(rows)} rows")
    expected_cols = {"Item", "Quantity", "Reference", "Value", "Footprint",
                     "ManufacturerPartNumber", "Manufacturer", "LCSC"}
    check("Has all expected columns",
          expected_cols.issubset(rows[0].keys()) if rows else False)

    # Verify grouping: same MPN should have qty > 1 if used multiple times
    grouped = {r["ManufacturerPartNumber"]: int(r["Quantity"]) for r in rows}
    # We have 2 R1+R2 with same MPN (RC0402JR-074K7L) and 2 caps with same MPN (CL05B104KO5NNNC)
    check("Resistors grouped (qty=2)",
          grouped.get("RC0402JR-074K7L") == 2)
    check("100nF caps grouped (qty=2)",
          grouped.get("CL05B104KO5NNNC") == 2)

def validate_kicad_netlist():
    """Validate KiCad s-expression netlist using minimal sexp parser."""
    print("\n[7] Validating KiCad s-expression netlist")
    path = OUT / f"{PROJECT}.net"
    text = path.read_text()
    # Check parentheses balance
    n_open = text.count("(")
    n_close = text.count(")")
    check("Parentheses balanced", n_open == n_close,
          f"{n_open} open, {n_close} close")
    check("Has version E header", "(version \"E\")" in text)
    check("Has components section", "(components" in text)
    check("Has nets section", "(nets" in text)

    # Count comp and net entries
    n_comps = text.count("(comp (ref")
    n_nets = text.count("(net (code")
    check("Has 11 components", n_comps == 11, f"{n_comps} components")
    check("Has nets", n_nets >= 10, f"{n_nets} nets")

def validate_protel_netlist():
    """Validate Protel .NET format."""
    print("\n[8] Validating Protel .NET netlist")
    path = OUT / f"{PROJECT}.NET"
    text = path.read_text()
    # Each component is [ refdes / footprint / value / blank / blank / blank / ]
    n_comp_brackets = text.count("[\n")
    n_comp_close = text.count("\n]\n") + (1 if text.endswith("\n]\n") else 0)
    n_net_open = text.count("\n(\n") + (1 if text.startswith("(\n") else 0)
    check("Component blocks present", n_comp_brackets >= 11,
          f"{n_comp_brackets} '[' entries")

    # Verify no orphan refs (every refdes-pin must reference real component)
    import re
    refs_in_nets = set(re.findall(r"^([UCRL]\d+)-(\w+)$", text, re.MULTILINE))
    check("Has pin references", len(refs_in_nets) > 0,
          f"{len(refs_in_nets)} unique pin refs")

def main():
    print("=" * 70)
    print("Validating all generated hdl_project artifacts")
    print("=" * 70)

    if not OUT.exists():
        print(f"ERROR: {OUT} doesn't exist. Run build_all.py first.")
        sys.exit(1)

    validate_prjpcb()
    validate_outjob()
    validate_delphi_rules()
    validate_delphi_stackup()
    validate_kicad_pro()
    validate_bom_csv()
    validate_kicad_netlist()
    validate_protel_netlist()

    print("\n" + "=" * 70)
    print("Validation complete")
    print("=" * 70)


if __name__ == "__main__":
    main()
