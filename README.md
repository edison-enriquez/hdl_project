# SunriseHDL

> Schematic-as-code language for PCB design — declare your circuit in YAML, get production-ready KiCad and Altium Designer artifacts with **automatically derived design rules** from IPC standards.

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-36%2F37%20passing-brightgreen.svg)](#testing)

---

## Why

Hardware engineers describe circuits twice: once in informal block diagrams, once in graphical schematic editors. Existing schematic-as-code tools (SKiDL, atopile, JITX) handle the netlist but **leave design rules, layer stackup, and Altium project files as manual steps**. SunriseHDL closes that gap.

You write a single YAML file with your components, nets, requirements, and target stackup. SunriseHDL produces:

- **KiCad** — s-expression netlist + `.kicad_pro` with computed design rules
- **Altium Designer** — `.PrjPcb` project, `.OutJob` output job, Protel `.NET` netlist, and DelphiScript files that build `.RUL` design rules and layer stackup via the official Altium API
- **Production BOM** in CSV format with grouped quantities and manufacturer detection
- **Auto-derived design rules** from IPC-2221A/B (trace width, clearance), IPC-2141A (impedance), Onderdonk (fusing current), and 13 other Saturn PCB Toolkit calculations
- **Requirements traceability** — every rule traces back to a declared requirement and IPC standard, suitable for IEC 62304 / FDA audit

## Quick start

```bash
git clone https://github.com/efe-edgeai/sunrisehdl
cd sunrisehdl
pip install -e .

# Compile the included example
python -m sunrisehdl sunrisehdl/examples/sunrise_afe_i2c.yaml ./build

# 11 artifacts generated:
# build/sunrise_afe_i2c.PrjPcb            ← open in Altium Designer
# build/sunrise_afe_i2c.OutJob            ← Gerber/BOM/STEP/DRC outputs
# build/build_rules_sunrise_afe_i2c.pas   ← run inside Altium → creates .RUL
# build/build_stackup_sunrise_afe_i2c.pas ← run inside Altium → sets layer stackup
# build/sunrise_afe_i2c.NET               ← Altium-importable netlist
# build/sunrise_afe_i2c.kicad_pro         ← KiCad project with rules
# build/sunrise_afe_i2c.net               ← KiCad s-expression netlist
# build/sunrise_afe_i2c_BOM.csv           ← production BOM
# build/sunrise_afe_i2c_rules.json        ← machine-readable rule provenance
# build/sunrise_afe_i2c_rules.md          ← human-readable rule report
# build/sunrise_afe_i2c_traceability.md   ← requirements traceability
```

## Example

A minimal SunriseHDL design:

```yaml
project:
  name: my_board
  description: I2C sensor breakout

requirements:
  - id: REQ-PWR-001
    description: 1.8V supply for I2C bus
    derives: ["+1V8"]
  - id: REQ-I2C-001
    description: I2C pull-ups required for shared bus
    derives: [I2C_SDA, I2C_SCL]

components:
  - refdes: U1
    mpn: BMP390
    value: BMP390
    footprint: Bosch:LGA-10_2x2mm_P0.5mm
    pins:
      "1": {name: VDDIO, type: power_in}
      "2": {name: SCK,   type: digital_in}
      "3": {name: SDI,   type: digital_bidir}
      # ... (full pin table)

power_nets:
  - name: "+1V8"
    nominal_v: 1.8
    max_current_a: 0.1
    parent: VBAT

nets:
  - name: I2C_SDA
    netclass: I2C
    connections:
      - {refdes: U1, pin: "3"}
      - {refdes: R1, pin: "1"}
```

Compile it:

```bash
sunrisehdl my_board.yaml ./build
```

The compiler runs ERC, derives clearance/width/impedance rules from IPC standards using the declared current and voltage levels, and writes all output formats.

## How it works

SunriseHDL is a **5-layer pipeline**:

```
┌─────────────────────────────────────────────────────────────────┐
│  YAML source ─→ Parser ─→ HardwareProject IR                   │
│                                    │                            │
│                                    ├─→ ERC (13 rules)           │
│                                    │                            │
│                                    ├─→ Saturn auto-rule         │
│                                    │   derivation (IPC-2221,    │
│                                    │   IPC-2141, Onderdonk)     │
│                                    │                            │
│                                    ├─→ KiCad emitter            │
│                                    │     ├─ .net (s-expr)       │
│                                    │     └─ .kicad_pro (JSON)   │
│                                    │                            │
│                                    └─→ Altium emitter           │
│                                          ├─ .PrjPcb (INI)       │
│                                          ├─ .OutJob (INI)       │
│                                          ├─ .NET (Protel)       │
│                                          ├─ .pas (DelphiScript) │
│                                          └─ .csv (BOM)          │
└─────────────────────────────────────────────────────────────────┘
```

### Auto-derived design rules

The Saturn-style calculation engine implements **19 IPC-standard formulas** in pure Python (no external dependencies beyond PyYAML). When you declare power nets and net classes, rules are computed automatically:

| Declaration | Auto-derived rule | Standard |
|---|---|---|
| `power_nets: +3V3 (50mA)` | `width_3V3 = 0.127 mm` | IPC-2221A §6.2 |
| `power_nets: VBAT (3.7V)` | `clearance_global = 0.169 mm` | IPC-2221B Table 6-1 |
| `net_classes: HighSpeedDigital, Z=50Ω` | `width = 0.349 mm` (microstrip) | IPC-2141A |
| `diff_pairs: USB (90Ω)` | `width = 0.250 mm`, `spacing = 0.15 mm` | Wadell 1991 |
| 4-device I²C bus, 1.8V | `R_pullup = 2.2 kΩ` | I²C-bus UM10204 |

Every derived rule carries provenance:

```json
{
  "rule_id": "width_3V3_A",
  "value_mm": 0.127,
  "formula": "max(W_IPC2221, fab_min); W = (I/(0.048·ΔT^0.44))^(1/0.725)/(oz·1.378)·(1+margin)",
  "standard": "IPC-2221A §6.2 + fab constraint",
  "derived_from": ["REQ-PWR-001"],
  "inputs": {
    "current_a": 0.05,
    "temp_rise_c": 10,
    "computed_min_width_mm": 0.005,
    "with_margin_mm": 0.006,
    "fab_minimum_mm": 0.127,
    "floored_to_fab_min": true
  }
}
```

This is the IEC 62304 / FDA audit trail — each numeric value traces back to either a project requirement or a documented IPC standard.

### Altium integration via DelphiScript

Altium's `.RUL` and `.PcbStackup` files are OLE binaries — not directly writable. SunriseHDL solves this by emitting **DelphiScript** that uses the official Altium PCB API:

```pascal
// Auto-generated from sunrise_afe_i2c.yaml
Procedure GenerateAllRules;
Begin
    PCBServer.PreProcess;

    // -- Rule: width_3V3_A (type=width) --
    //    Auto-derived: 0.127mm (formula in sunrise_afe_i2c_rules.json)
    Rule := PCBServer.PCBRuleFactory(eRule_Width);
    Rule.Name := 'width_3V3_A';
    Rule.Scope1Expression := 'InNet(''+3V3_A'')';
    Rule.MinWidth := MMsToCoord(0.127);
    Rule.PreferredWidth := MMsToCoord(0.127);
    Rule.MaxWidth := MMsToCoord(0.381);
    Board.AddPCBObject(Rule);

    // ... more rules ...
End;
```

The user runs `File > Run Script...` once in Altium and all rules + stackup are configured.

## Workflow

### Altium Designer 24

1. Open `<name>.PrjPcb` in Altium → loads project parameters and ERC settings
2. Add a new `.PcbDoc` to the project
3. `File > Run Script... > build_stackup_<name>.pas` → configures layer stack
4. `File > Run Script... > build_rules_<name>.pas` → creates all design rules and net classes
5. `Design > Netlist > Import .NET` → imports components and nets
6. Open `<name>.OutJob` → `Generate Content` → produces Gerber, BOM, STEP, DRC report

### KiCad 9

1. Create new KiCad project, copy `<name>.kicad_pro` into the project folder
2. `File > Import > Non-KiCad Netlist > <name>.net`
3. Design rules and net classes are pre-loaded from `.kicad_pro`

## Pin types

SunriseHDL enforces 11 strict pin types for ERC:

| Type | Use case |
|---|---|
| `power_in` | Chip power input |
| `power_out` | Regulator output |
| `ground` | Ground return |
| `digital_in` / `digital_out` / `digital_bidir` | Logic signals |
| `analog_in` / `analog_out` | ADC/DAC, analog signals |
| `passive` | Resistors, capacitors |
| `nc` | Not connected (must remain unconnected) |
| `open_collector` | OC/OD output requiring pull-up |

The ERC catches `digital_out + digital_out` shorts, missing pull-ups on open-collector pins, undefined pin references, power tree cycles, and orphan components.

## Testing

```bash
python tests/test_saturn_calc.py
# 36/37 IPC formula validations passing (97%)

python tests/test_artifacts.py ./build
# 47/47 Altium/KiCad artifact format checks passing
```

The Saturn formula tests validate against primary sources (Brooks/Adam fusing papers, Polar Instruments IPC-2141 reference tables, hand-calculated IPC-2221 examples). The artifact tests parse each generated file with its native format library (configparser for `.PrjPcb`, json for `.kicad_pro`, csv for BOM, regex/structural checks for Protel and DelphiScript).

## Project structure

```
sunrisehdl/
├── sunrisehdl/                # Main package
│   ├── __init__.py            # Public API + build() driver
│   ├── __main__.py            # CLI entry point
│   ├── core/
│   │   └── ir.py              # Dataclasses, parser, ERC
│   ├── calc/
│   │   ├── saturn.py          # 19 IPC-standard formulas
│   │   └── auto_rules.py      # Rule derivation from IR + stackup
│   ├── emitters/
│   │   └── altium.py          # PrjPcb, OutJob, DelphiScript, KiCad
│   └── examples/
│       ├── sunrise_afe_i2c.yaml      # Real wearable subsystem
│       └── sunrise_afe_i2c_AI.yaml   # AI-generated comparison
├── tests/
│   ├── test_saturn_calc.py    # IPC formula validation (36/37)
│   ├── test_artifacts.py      # Generated file format validation (47/47)
│   ├── test_ai_generation.py  # LLM generability benchmark
│   └── conftest.py
├── docs/
│   ├── LANGUAGE.md            # Language specification
│   ├── AUTO_RULES.md          # Saturn calculations reference
│   └── ALTIUM_WORKFLOW.md     # Detailed Altium import guide
├── pyproject.toml             # Modern Python packaging
├── LICENSE                    # MIT
└── README.md                  # This file
```

## Contributing

This is research code from the EFE Edge AI Lab at Universidad del Valle (Cali, Colombia), supporting the Project Sunrise wearable biosensor R&D. Contributions, bug reports, and case studies are welcome — open an issue or pull request.

Areas with active development gaps:
- Sheet symbols / multi-sheet hierarchical designs (currently single-sheet only)
- Signal harnesses / bus harnesses (Altium-specific, not yet implemented)
- Multi-channel `Repeat()` for repeated subcircuits
- BOM variants for assembly options
- Industrial validation in Altium 24 (the artifacts pass syntactic/semantic checks; live import in Altium is the next milestone)

## Citation

If you use SunriseHDL in academic work, please cite:

```bibtex
@misc{enriquez2026sunrisehdl,
  author = {Enr{\'\i}quez-Calpa, Edison E.},
  title  = {{SunriseHDL}: A Code-Driven Framework for {PCB} Schematic Generation
            with {IPC}-Derived Design Rules and {Altium}/{KiCad} Output},
  year   = {2026},
  note   = {EFE Edge AI Lab, Universidad del Valle, Cali, Colombia},
  url    = {https://github.com/efe-edgeai/sunrisehdl}
}
```

## License

MIT — see [LICENSE](LICENSE).

## Acknowledgments

Builds on the work of:
- **Saturn PCB Design** — Saturn PCB Toolkit (the formulas reimplemented here are well-documented industry standards; this project reimplements them as a Python library)
- **Douglas Brooks & Johannes Adam** — fusing current papers, Onderdonk equation analysis
- **Polar Instruments** — IPC-2141 reference tables for impedance calculation
- **atopile, SKiDL, JITX** — pioneering schematic-as-code in the PCB space
- **AmpAgent (Liu et al., 2024)** — multi-agent LLM pattern that informs the future RAG-grounded extension
