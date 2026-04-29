"""
altium_emitters.py - Emit Altium configuration files from hdl_project IR

Implements:
  - emit_prjpcb()        : .PrjPcb Altium project file (ASCII INI)
  - emit_outjob()        : .OutJob output job file (ASCII INI)
  - emit_delphi_rules()  : .pas DelphiScript that builds .RUL via Altium API
  - emit_delphi_stackup(): .pas DelphiScript that builds .PcbStackup via API
  - emit_kicad_pro()     : .kicad_pro JSON with design rules for KiCad 9
  - emit_bom_csv()       : production-ready BOM with MPN, refdes, qty

All emitters take a HardwareProject IR (from hdl_project.py) and write text
files that EITHER load directly into Altium / KiCad (.PrjPcb, .OutJob,
.kicad_pro) OR are scripts the user runs once (the .pas files).
"""
from __future__ import annotations
import json
import csv
import io
from datetime import datetime
from pathlib import Path
from collections import Counter

# Avoid hard import to keep this module testable independently
# from hdl_project import HardwareProject, DesignRule, NetClass, PowerNet

# ---------------------------------------------------------------------------
# 1) .PrjPcb — ASCII project file
# ---------------------------------------------------------------------------

def emit_prjpcb(project, sch_filename: str, pcb_filename: str) -> str:
    """
    Generates a minimal but valid .PrjPcb file. The format is INI-style with
    [Design] header, [Document] sections per file, and [Parameters] section
    holding project-level constants (which can be referenced from schematic
    title blocks via =ParamName).
    """
    timestamp = datetime.utcnow().isoformat() + "Z"
    lines = []
    lines.append("[Design]")
    lines.append("Version=1.0")
    lines.append(f"HierarchyView=0")
    lines.append("ProjectStructureMode=0")
    lines.append("")

    # Documents — schematic and PCB
    lines.append("[Document1]")
    lines.append(f"DocumentPath={sch_filename}")
    lines.append("DocumentType=SCH")
    lines.append("AnnotateStartValue=1")
    lines.append("AnnotateOrder=0")
    lines.append("AnnotateSuffix=")
    lines.append("AnnotationScope=AllAnnotations")
    lines.append("DoLibraryUpdate=-1")
    lines.append("DoDatabaseUpdate=-1")
    lines.append("ClassGenCCAutoEnabled=-1")
    lines.append("")

    lines.append("[Document2]")
    lines.append(f"DocumentPath={pcb_filename}")
    lines.append("DocumentType=PCB")
    lines.append("")

    # Project-level parameters (visible in schematic title blocks via =Name)
    # Strip newlines to keep INI format valid
    def _clean(s):
        return " ".join(s.split())[:80]
    lines.append("[Parameters]")
    lines.append(f"Parameter1=ProjectName|{project.name}")
    lines.append(f"Parameter2=Description|{_clean(project.description)}")
    lines.append(f"Parameter3=Author|EFE Edge AI Lab")
    lines.append(f"Parameter4=Generated|{timestamp}")
    lines.append(f"Parameter5=Tool|hdl_project")
    # Surface requirement IDs as parameters so they appear in title blocks
    for i, req in enumerate(project.requirements, start=6):
        lines.append(f"Parameter{i}={req.req_id}|{_clean(req.description)[:60]}")
    lines.append("")

    # Class Generation — auto-create net classes from schematic
    lines.append("[ClassGen]")
    lines.append("AddSheetClasses=-1")
    lines.append("GenSheetClasses=-1")
    lines.append("GenBusClasses=0")
    lines.append("RoomFromSheet=-1")
    lines.append("")

    # ERC settings — map our pin-type errors to Altium ERC severity
    lines.append("[ErrorReporting]")
    lines.append("UnconnectedNetLabels=Warning")
    lines.append("DuplicateNetNames=Error")
    lines.append("FloatingPowerObjects=Error")
    lines.append("PowerObjectScopeChanges=Warning")
    lines.append("DuplicateNetIdentifiers=Error")
    lines.append("OffSheetConnectorNotConnected=Error")
    lines.append("PortNotConnected=Warning")
    lines.append("SheetEntryNotConnected=Error")
    lines.append("ConflictingPowerObjects=Error")
    lines.append("MissingPowerObject=Warning")
    lines.append("DriverNetMultipleDrivers=Warning")
    lines.append("InputDrivenByInput=Warning")
    lines.append("UnconnectedInputPins=Warning")
    lines.append("UnconnectedOutputPins=Info")
    lines.append("UnconnectedPassivePins=Info")
    lines.append("")

    # Comparator — what to check during schematic-to-PCB sync
    lines.append("[Comparator]")
    lines.append("AdditionalNets=Error")
    lines.append("AdditionalComponents=Error")
    lines.append("DifferentDesignators=Warning")
    lines.append("DifferentFootprints=Error")
    lines.append("DifferentValues=Warning")
    lines.append("DifferentNetNames=Warning")
    lines.append("")

    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 2) .OutJob — ASCII output job file
# ---------------------------------------------------------------------------

def emit_outjob(project, pcb_filename: str, sch_filename: str) -> str:
    """
    Emits a complete OutJob file with:
      - Gerber output
      - NC Drill output
      - Pick and place CSV
      - BOM CSV
      - PDF schematic
      - DRC validation
      - 3D STEP export
    All targeting a Folder Structure container.
    """
    lines = []
    lines.append("[OutputJobFile]")
    lines.append("Version=1.0")
    lines.append(f"DocumentName={project.name}_outputs")
    lines.append("")

    # ---- Output Container ----
    lines.append("[OutputGroup1]")
    lines.append("Name=Folder Structure")
    lines.append("Type=HardCopyFolder")
    lines.append(f"OutputFolder=Outputs\\{project.name}")
    lines.append("UseProjectFolder=-1")
    lines.append("UseSeparateFolders=-1")
    lines.append("UseTimestampFolder=0")
    lines.append("")

    # ---- Outputs ----
    output_id = 1

    # 1. Gerber X2
    lines.append(f"[Output{output_id}]")
    lines.append("Name=Gerber Files")
    lines.append("Type=Gerber")
    lines.append(f"DocumentName={pcb_filename}")
    lines.append("Format=Gerber X2")
    lines.append("Units=Millimeters")
    lines.append("Precision=4:3")
    lines.append("EmbeddedApertures=-1")
    lines.append("ContainerName=Folder Structure")
    lines.append("")
    output_id += 1

    # 2. NC Drill
    lines.append(f"[Output{output_id}]")
    lines.append("Name=NC Drill Files")
    lines.append("Type=NCDrill")
    lines.append(f"DocumentName={pcb_filename}")
    lines.append("Units=Millimeters")
    lines.append("Format=4:3")
    lines.append("ReferenceToRelativeOrigin=-1")
    lines.append("ContainerName=Folder Structure")
    lines.append("")
    output_id += 1

    # 3. Pick and Place CSV
    lines.append(f"[Output{output_id}]")
    lines.append("Name=Pick and Place")
    lines.append("Type=PickPlace")
    lines.append(f"DocumentName={pcb_filename}")
    lines.append("Format=CSV")
    lines.append("Units=Millimeters")
    lines.append("IncludeAllComponents=-1")
    lines.append("ContainerName=Folder Structure")
    lines.append("")
    output_id += 1

    # 4. BOM
    lines.append(f"[Output{output_id}]")
    lines.append("Name=Bill of Materials")
    lines.append("Type=BOM")
    lines.append(f"DocumentName={sch_filename}")
    lines.append("Format=CSV")
    lines.append("ColumnList=Designator,Quantity,Description,Manufacturer,ManufacturerPartNumber,Footprint,LcscPartNumber")
    lines.append("ContainerName=Folder Structure")
    lines.append("")
    output_id += 1

    # 5. PDF schematic
    lines.append(f"[Output{output_id}]")
    lines.append("Name=Schematic PDF")
    lines.append("Type=PDF")
    lines.append(f"DocumentName={sch_filename}")
    lines.append("ZoomLevel=Fit")
    lines.append("PageSize=A3")
    lines.append("Orientation=Landscape")
    lines.append("ColorMode=Color")
    lines.append("ContainerName=Folder Structure")
    lines.append("")
    output_id += 1

    # 6. DRC validation
    lines.append(f"[Output{output_id}]")
    lines.append("Name=DRC Validation")
    lines.append("Type=DesignRulesCheck")
    lines.append(f"DocumentName={pcb_filename}")
    lines.append("VerifyShortingCopper=-1")
    lines.append("VerifyUnroutedNets=-1")
    lines.append("ReportFormat=HTML")
    lines.append("ContainerName=Folder Structure")
    lines.append("")
    output_id += 1

    # 7. 3D STEP export
    lines.append(f"[Output{output_id}]")
    lines.append("Name=3D STEP")
    lines.append("Type=STEP")
    lines.append(f"DocumentName={pcb_filename}")
    lines.append("IncludeComponents=-1")
    lines.append("ContainerName=Folder Structure")
    lines.append("")

    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 3) DelphiScript for design rules
# ---------------------------------------------------------------------------

def emit_delphi_rules(project) -> str:
    """
    Emits a DelphiScript .pas that, when run inside Altium with a PcbDoc open,
    creates all design rules from the IR — clearances, widths, length match,
    impedance, supply nets — using the Altium PCB API.

    User runs: File > Run Script... > select this .pas
    """
    pas = []
    pas.append("// Auto-generated by hdl_project")
    pas.append(f"// Project: {project.name}")
    pas.append(f"// Generated: {datetime.utcnow().isoformat()}Z")
    pas.append("// Run inside Altium Designer with a .PcbDoc as active document.")
    pas.append("")
    pas.append("Procedure CreateRule(RuleKind: TRuleKind; RuleName: String; ")
    pas.append("                     ScopeExpr: String);")
    pas.append("Var")
    pas.append("    Board    : IPCB_Board;")
    pas.append("    Rule     : IPCB_Rule;")
    pas.append("Begin")
    pas.append("    Board := PCBServer.GetCurrentPCBBoard;")
    pas.append("    If Board = Nil Then Exit;")
    pas.append("    Rule := PCBServer.PCBRuleFactory(RuleKind);")
    pas.append("    Rule.Name := RuleName;")
    pas.append("    Rule.Scope1Expression := ScopeExpr;")
    pas.append("    Board.AddPCBObject(Rule);")
    pas.append("End;")
    pas.append("")

    pas.append("Procedure SetClearance(Rule: IPCB_Rule; ClearanceMM: Real);")
    pas.append("Begin")
    pas.append("    Rule.MinimumClearance := MMsToCoord(ClearanceMM);")
    pas.append("End;")
    pas.append("")

    pas.append("Procedure SetWidth(Rule: IPCB_Rule; MinMM, PrefMM, MaxMM: Real);")
    pas.append("Begin")
    pas.append("    Rule.MinWidth := MMsToCoord(MinMM);")
    pas.append("    Rule.PreferredWidth := MMsToCoord(PrefMM);")
    pas.append("    Rule.MaxWidth := MMsToCoord(MaxMM);")
    pas.append("End;")
    pas.append("")

    # Main entry point
    pas.append("Procedure GenerateAllRules;")
    pas.append("Var")
    pas.append("    Board : IPCB_Board;")
    pas.append("    Rule  : IPCB_Rule;")
    pas.append("Begin")
    pas.append("    Board := PCBServer.GetCurrentPCBBoard;")
    pas.append("    If Board = Nil Then")
    pas.append("    Begin")
    pas.append("        ShowMessage('No active PCB document. Open a .PcbDoc first.');")
    pas.append("        Exit;")
    pas.append("    End;")
    pas.append("")
    pas.append("    PCBServer.PreProcess;")

    # Net classes first
    for nc_name, nc in project.net_classes.items():
        members_str = ",".join(f"'{m}'" for m in nc.members)
        pas.append(f"    // -- Net Class: {nc_name} --")
        pas.append(f"    AddNetClass('{nc_name}', VarArrayOf([{members_str}]));")

    pas.append("")

    # Iterate design rules
    for rule in project.design_rules:
        rname = rule.rule_id
        rscope = rule.scope.replace("'", "''")
        rtype = rule.type
        # If rule was auto-derived, computed_mm holds the calculated value
        computed = rule.params.get("computed_mm")
        pas.append(f"    // -- Rule: {rname} (type={rtype}) --")
        if computed is not None:
            pas.append(f"    //    Auto-derived: {computed}mm "
                       f"(formula in {project.name}_rules.json)")
        if rtype == "clearance":
            # Prefer computed value from auto-derivation, then explicit param,
            # then fall back to default
            mm = computed if computed is not None else \
                 rule.params.get("min_clearance_mm", 0.15)
            pas.append(f"    Rule := PCBServer.PCBRuleFactory(eRule_Clearance);")
            pas.append(f"    Rule.Name := '{rname}';")
            pas.append(f"    Rule.Scope1Expression := '{rscope}';")
            pas.append(f"    Rule.Scope2Expression := 'All';")
            pas.append(f"    Rule.MinimumClearance := MMsToCoord({mm});")
            pas.append(f"    Board.AddPCBObject(Rule);")
        elif rtype == "width":
            # For width rules: computed_mm is the preferred width.
            # Min = preferred * 0.7 (allow some slack), Max = preferred * 3
            if computed is not None:
                pref_mm = computed
                min_mm = max(0.127, computed * 0.7)
                max_mm = computed * 3
            else:
                min_mm = rule.params.get("min_mm", 0.127)
                pref_mm = rule.params.get("preferred_mm", 0.2)
                max_mm = rule.params.get("max_mm", 1.0)
            pas.append(f"    Rule := PCBServer.PCBRuleFactory(eRule_Width);")
            pas.append(f"    Rule.Name := '{rname}';")
            pas.append(f"    Rule.Scope1Expression := '{rscope}';")
            pas.append(f"    Rule.MinWidth := MMsToCoord({round(min_mm, 3)});")
            pas.append(f"    Rule.PreferredWidth := MMsToCoord({round(pref_mm, 3)});")
            pas.append(f"    Rule.MaxWidth := MMsToCoord({round(max_mm, 3)});")
            pas.append(f"    Board.AddPCBObject(Rule);")
        elif rtype == "impedance":
            # For auto-derived impedance rules, the params have:
            #   target_z_ohm, mode (single_ended/differential),
            #   stackup_h_mm, stackup_t_mm, stackup_er, computed_mm (= trace width)
            target = rule.params.get("target_z_ohm",
                                      rule.params.get("target_ohm", 50))
            tol = rule.params.get("tolerance_pct", 10)
            width_mm = computed   # trace width that yields target impedance
            pas.append(f"    Rule := PCBServer.PCBRuleFactory(eRule_Impedance);")
            pas.append(f"    Rule.Name := '{rname}';")
            pas.append(f"    Rule.Scope1Expression := '{rscope}';")
            pas.append(f"    Rule.TargetImpedance := {target};")
            pas.append(f"    Rule.ImpedanceTolerance := {tol};")
            if width_mm is not None:
                pas.append(f"    //    Computed trace width for "
                           f"{target}Ω: {width_mm}mm")
            pas.append(f"    Board.AddPCBObject(Rule);")
        elif rtype == "length_match":
            tol = rule.params.get("tolerance_mm", 5.0)
            pas.append(f"    Rule := PCBServer.PCBRuleFactory(eRule_MatchedNetLengths);")
            pas.append(f"    Rule.Name := '{rname}';")
            pas.append(f"    Rule.Scope1Expression := '{rscope}';")
            pas.append(f"    Rule.Tolerance := MMsToCoord({tol});")
            pas.append(f"    Board.AddPCBObject(Rule);")
        elif rtype == "supply_net":
            tol_pct = rule.params.get("tolerance_pct", 5.0)
            ripple = rule.params.get("max_ripple_mv", 50)
            pas.append(f"    Rule := PCBServer.PCBRuleFactory(eRule_PowerPlaneConnect);")
            pas.append(f"    Rule.Name := '{rname}';")
            pas.append(f"    Rule.Scope1Expression := '{rscope}';")
            pas.append(f"    // tolerance_pct={tol_pct}, max_ripple_mv={ripple}")
            pas.append(f"    Board.AddPCBObject(Rule);")
        else:
            pas.append(f"    // WARNING: rule type '{rtype}' not yet supported")
        pas.append("")

    pas.append("    PCBServer.PostProcess;")
    pas.append("    Board.ViewManager_FullUpdate;")
    pas.append(f"    ShowMessage('Created {len(project.design_rules)} design rules and "
                f"{len(project.net_classes)} net classes from hdl_project.');")
    pas.append("End;")
    pas.append("")

    pas.append("Procedure AddNetClass(ClassName: String; NetNames: Variant);")
    pas.append("Var")
    pas.append("    Board    : IPCB_Board;")
    pas.append("    NetClass : IPCB_ObjectClass;")
    pas.append("    i        : Integer;")
    pas.append("Begin")
    pas.append("    Board := PCBServer.GetCurrentPCBBoard;")
    pas.append("    NetClass := PCBServer.PCBObjectFactory(eClassObject, eNoDimension, eCreate_Default);")
    pas.append("    NetClass.MemberKind := eClassMemberKind_Net;")
    pas.append("    NetClass.Name := ClassName;")
    pas.append("    For i := 0 To VarArrayHighBound(NetNames, 1) Do")
    pas.append("        NetClass.AddMemberByName(NetNames[i]);")
    pas.append("    Board.AddPCBObject(NetClass);")
    pas.append("End;")
    pas.append("")

    pas.append("// Entry point — Altium calls this when script runs")
    pas.append("Begin")
    pas.append("    GenerateAllRules;")
    pas.append("End.")

    return "\n".join(pas)


# ---------------------------------------------------------------------------
# 4) DelphiScript for layer stackup
# ---------------------------------------------------------------------------

def emit_delphi_stackup(project, stackup_config: dict | None = None) -> str:
    """
    Emits a DelphiScript that builds the PCB layer stackup. The stackup_config
    dict (optional) selects a preset; otherwise a sensible 4-layer JLCPCB
    1.6mm default is used.

    Default 4-layer stackup (JLCPCB JLC04161H-3313 compatible):
       1. Top Solder Mask    (0.0152mm)
       2. Top Copper          (0.035mm, 1oz finished)
       3. Prepreg              (0.21mm, FR-4, Dk=4.4)
       4. Inner Layer 1 (GND)  (0.0152mm, 1/2oz)
       5. Core                 (1.065mm, FR-4, Dk=4.4)
       6. Inner Layer 2 (PWR)  (0.0152mm, 1/2oz)
       7. Prepreg              (0.21mm, FR-4)
       8. Bottom Copper        (0.035mm, 1oz)
       9. Bottom Solder Mask   (0.0152mm)
    """
    if stackup_config is None:
        stackup_config = {
            "layer_count": 4,
            "thickness_mm": 1.6,
            "outer_copper_oz": 1,
            "inner_copper_oz": 0.5,
            "core_dk": 4.4,
            "prepreg_dk": 4.4,
        }

    pas = []
    pas.append("// Auto-generated by hdl_project")
    pas.append(f"// Project: {project.name}")
    pas.append(f"// Generated: {datetime.utcnow().isoformat()}Z")
    pas.append("// 4-layer JLCPCB-compatible stackup")
    pas.append("")
    pas.append("Procedure BuildStackup;")
    pas.append("Var")
    pas.append("    Board    : IPCB_Board;")
    pas.append("    Layer    : IPCB_LayerObject_V7;")
    pas.append("    i        : Integer;")
    pas.append("Begin")
    pas.append("    Board := PCBServer.GetCurrentPCBBoard;")
    pas.append("    If Board = Nil Then")
    pas.append("    Begin")
    pas.append("        ShowMessage('No active PCB document.');")
    pas.append("        Exit;")
    pas.append("    End;")
    pas.append("")
    pas.append("    PCBServer.PreProcess;")
    pas.append("")

    pas.append("    // -- Top Solder Mask --")
    pas.append("    Layer := Board.GetMasterStack.GetLayer(eTopSolder);")
    pas.append("    Layer.CopperThickness := MMsToCoord(0.0152);")
    pas.append("    Layer.DielectricConstant := 3.5;")
    pas.append("")

    pas.append("    // -- Top Copper (signal) --")
    pas.append("    Layer := Board.GetMasterStack.GetLayer(eTopLayer);")
    pas.append(f"    Layer.CopperThickness := MMsToCoord(0.035);   // {stackup_config['outer_copper_oz']}oz")
    pas.append("")

    pas.append("    // -- Prepreg between Top and Inner1 --")
    pas.append("    Layer := Board.GetMasterStack.GetDielectricLayer(1);")
    pas.append("    Layer.DielectricThickness := MMsToCoord(0.21);")
    pas.append(f"    Layer.DielectricConstant := {stackup_config['prepreg_dk']};")
    pas.append("    Layer.LossTangent := 0.020;")
    pas.append("    Layer.MaterialName := 'FR-4';")
    pas.append("")

    pas.append("    // -- Inner Layer 1 (Ground Plane) --")
    pas.append("    Layer := Board.GetMasterStack.GetLayer(eMidLayer1);")
    pas.append(f"    Layer.CopperThickness := MMsToCoord(0.0152);  // {stackup_config['inner_copper_oz']}oz")
    pas.append("    Layer.PlaneType := eGroundPlane;")
    pas.append("")

    pas.append("    // -- Core (between inner planes) --")
    pas.append("    Layer := Board.GetMasterStack.GetDielectricLayer(2);")
    pas.append("    Layer.DielectricThickness := MMsToCoord(1.065);")
    pas.append(f"    Layer.DielectricConstant := {stackup_config['core_dk']};")
    pas.append("    Layer.LossTangent := 0.020;")
    pas.append("    Layer.MaterialName := 'FR-4';")
    pas.append("")

    pas.append("    // -- Inner Layer 2 (Power Plane) --")
    pas.append("    Layer := Board.GetMasterStack.GetLayer(eMidLayer2);")
    pas.append(f"    Layer.CopperThickness := MMsToCoord(0.0152);")
    pas.append("    Layer.PlaneType := ePowerPlane;")
    pas.append("")

    pas.append("    // -- Prepreg between Inner2 and Bottom --")
    pas.append("    Layer := Board.GetMasterStack.GetDielectricLayer(3);")
    pas.append("    Layer.DielectricThickness := MMsToCoord(0.21);")
    pas.append(f"    Layer.DielectricConstant := {stackup_config['prepreg_dk']};")
    pas.append("")

    pas.append("    // -- Bottom Copper --")
    pas.append("    Layer := Board.GetMasterStack.GetLayer(eBottomLayer);")
    pas.append(f"    Layer.CopperThickness := MMsToCoord(0.035);")
    pas.append("")

    pas.append("    // -- Bottom Solder Mask --")
    pas.append("    Layer := Board.GetMasterStack.GetLayer(eBottomSolder);")
    pas.append("    Layer.CopperThickness := MMsToCoord(0.0152);")
    pas.append("    Layer.DielectricConstant := 3.5;")
    pas.append("")

    pas.append("    PCBServer.PostProcess;")
    pas.append("    Board.ViewManager_FullUpdate;")
    layers = stackup_config["layer_count"]
    thickness = stackup_config["thickness_mm"]
    pas.append(f"    ShowMessage('Stackup configured: {layers}-layer {thickness}mm');")
    pas.append("End;")
    pas.append("")
    pas.append("Begin")
    pas.append("    BuildStackup;")
    pas.append("End.")
    return "\n".join(pas)


# ---------------------------------------------------------------------------
# 5) KiCad design rules JSON
# ---------------------------------------------------------------------------

def emit_kicad_pro(project) -> str:
    """
    Emits a partial .kicad_pro JSON containing design rules and net classes.
    KiCad 9 reads this directly. Only the 'board' and 'net_settings' sections
    are populated — other sections preserve KiCad defaults.
    """
    # Map our rules to KiCad design rules
    track_widths = [0.2, 0.25, 0.5, 1.0]   # mm, defaults
    via_diameters = [0.6, 0.8]
    via_drills = [0.3, 0.4]
    diff_pair_widths = [0.2]
    diff_pair_gaps = [0.15]

    # Pull values from rules if present
    for rule in project.design_rules:
        if rule.type == "width":
            mm = rule.params.get("preferred_mm")
            if mm and mm not in track_widths:
                track_widths.append(mm)

    # Build net classes
    classes = []
    default_class = {
        "name": "Default",
        "clearance": 0.15,
        "track_width": 0.2,
        "via_diameter": 0.6,
        "via_drill": 0.3,
        "uvia_diameter": 0.3,
        "uvia_drill": 0.1,
        "diff_pair_width": 0.2,
        "diff_pair_gap": 0.15,
        "diff_pair_via_gap": 0.25,
        "wire_width": 6,
        "bus_width": 12,
    }
    classes.append(default_class)

    for nc_name, nc in project.net_classes.items():
        if nc_name == "Default":
            continue
        cls = dict(default_class)
        cls["name"] = nc_name

        # Apply rules scoped to this net class
        for rule in project.design_rules:
            if f"InNetClass('{nc_name}')" in rule.scope:
                if rule.type == "clearance":
                    cls["clearance"] = rule.params.get("min_clearance_mm", 0.15)
                elif rule.type == "width":
                    cls["track_width"] = rule.params.get("preferred_mm", 0.2)
        classes.append(cls)

    # Net→class mapping for KiCad: list of {pattern, netclass}
    netclass_patterns = []
    for nc_name, nc in project.net_classes.items():
        for member in nc.members:
            netclass_patterns.append({"pattern": member, "netclass": nc_name})

    pro = {
        "board": {
            "design_settings": {
                "defaults": {
                    "track_width": 0.2,
                    "via_diameter": 0.6,
                    "via_drill": 0.3,
                },
                "rules": {
                    "min_clearance": 0.15,
                    "min_track_width": 0.127,
                    "min_via_diameter": 0.4,
                    "min_via_drill": 0.2,
                    "min_silk_clearance": 0.15,
                    "min_text_height": 0.8,
                    "min_text_thickness": 0.08,
                    "use_height_for_length_calcs": True,
                },
                "track_widths": track_widths,
                "via_dimensions": [
                    {"diameter": d, "drill": dr}
                    for d, dr in zip(via_diameters, via_drills)
                ],
                "diff_pair_dimensions": [
                    {"width": w, "gap": g, "via_gap": 0.25}
                    for w, g in zip(diff_pair_widths, diff_pair_gaps)
                ],
            }
        },
        "net_settings": {
            "classes": classes,
            "netclass_assignments": netclass_patterns,
            "netclass_patterns": [],
        },
        "schematic": {
            "annotate_start_num": 0,
            "drawing": {"default_line_thickness": 6},
            "page_layout_descr_file": "",
        },
        "meta": {
            "filename": f"{project.name}.kicad_pro",
            "version": 1,
            "generator": "hdl_project",
            "generator_version": "0.1",
        },
    }
    return json.dumps(pro, indent=2)


# ---------------------------------------------------------------------------
# 6) Production BOM CSV
# ---------------------------------------------------------------------------

def emit_bom_csv(project) -> str:
    """
    Emits a production-ready BOM CSV. Components are grouped by
    (mpn, value, footprint), refdes are concatenated, quantity counted.
    Format compatible with JLCPCB, PCBWay, MacroFab.
    """
    # Group components
    groups = {}
    for refdes, c in project.components.items():
        key = (c.mpn, c.value, c.footprint)
        groups.setdefault(key, []).append(refdes)

    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow([
        "Item", "Quantity", "Reference", "Value", "Footprint",
        "ManufacturerPartNumber", "Manufacturer", "LCSC",
    ])
    for i, ((mpn, value, footprint), refs) in enumerate(sorted(groups.items()), start=1):
        # Heuristic: extract manufacturer from MPN prefix
        manuf = ""
        if mpn:
            if mpn.startswith("nRF"): manuf = "Nordic Semiconductor"
            elif mpn.startswith("MAX"): manuf = "Analog Devices"
            elif mpn.startswith("BMP") or mpn.startswith("BMI"): manuf = "Bosch"
            elif mpn.startswith("OPT"): manuf = "Texas Instruments"
            elif mpn.startswith("DRV"): manuf = "Texas Instruments"
            elif mpn.startswith("RC"): manuf = "Yageo"
            elif mpn.startswith("CL"): manuf = "Samsung"

        # LCSC if available
        lcsc = ""
        first_comp = project.components[refs[0]]
        if hasattr(first_comp, "lcsc_id"):
            lcsc = getattr(first_comp, "lcsc_id", "") or ""

        writer.writerow([
            i,
            len(refs),
            ",".join(sorted(refs)),
            value,
            footprint,
            mpn,
            manuf,
            lcsc,
        ])
    return out.getvalue()


# ---------------------------------------------------------------------------
# 7) Master driver function
# ---------------------------------------------------------------------------

def emit_all_altium_artifacts(project, output_dir: Path):
    """Emit all Altium-compatible files for a project."""
    output_dir.mkdir(parents=True, exist_ok=True)
    artifacts = {}

    sch_filename = f"{project.name}.SchDoc"
    pcb_filename = f"{project.name}.PcbDoc"

    artifacts[f"{project.name}.PrjPcb"] = emit_prjpcb(project, sch_filename, pcb_filename)
    artifacts[f"{project.name}.OutJob"] = emit_outjob(project, pcb_filename, sch_filename)
    artifacts[f"build_rules_{project.name}.pas"] = emit_delphi_rules(project)
    artifacts[f"build_stackup_{project.name}.pas"] = emit_delphi_stackup(project)
    artifacts[f"{project.name}.kicad_pro"] = emit_kicad_pro(project)
    artifacts[f"{project.name}_BOM.csv"] = emit_bom_csv(project)

    written = []
    for filename, content in artifacts.items():
        path = output_dir / filename
        path.write_text(content)
        written.append(path)
    return written
