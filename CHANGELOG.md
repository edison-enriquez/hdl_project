# Changelog

All notable changes to SunriseHDL will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-04-26

### Added
- Initial release of the SunriseHDL language and compiler
- YAML-based schematic-as-code language with 15 primitives
- 11 strict pin types with ERC enforcement (digital_in/out/bidir, analog_in/out, power_in/out, ground, passive, nc, open_collector)
- 13-rule electrical rule checker (ERC) covering pin compatibility, NC connections, open-collector pull-ups, power tree consistency, requirements coverage, orphan components, and differential pair existence
- Saturn PCB Toolkit equivalent — 19 IPC-standard calculations:
  - IPC-2221A trace width (external + internal)
  - IPC-2221B clearance lookup (7 PCB classes)
  - IPC-2152 conservative trace width with plane derating
  - IPC-2141A microstrip and stripline impedance
  - Wadell-style differential pair impedance
  - Trace resistance, voltage drop, power dissipation with temperature compensation
  - Onderdonk fusing current
  - Via current capacity (IPC-2152 derived)
  - Bandwidth from rise time, critical length, propagation delay
  - Crosstalk voltage estimation
  - Padstack outer pad (IPC-7351A), BGA max trace between pads
  - PDN target impedance
  - I²C pull-up sizing
  - Junction temperature
- Auto-rule derivation engine that walks the IR and produces fully quantified
  design rules with provenance trace back to either a project requirement or
  IPC standard
- Dual emission to KiCad (s-expression netlist + .kicad_pro JSON) and Altium
  Designer (.PrjPcb, .OutJob, Protel .NET, DelphiScripts for .RUL and stackup)
- Production BOM CSV with grouping by MPN and manufacturer detection
- Requirements traceability report (markdown + JSON) for IEC 62304 / FDA audit
- CLI entry point: `python -m sunrisehdl <input.yaml> <output_dir>`
- 36/37 IPC formula validation tests passing (97%)
- 47/47 generated artifact format validation tests passing
- Example design: Sunrise wearable AFE + I²C subsystem (11 components, 16 nets)
- Documentation: language spec, validation report, automation map, Altium
  workflow guide, Saturn integration report

### Known limitations
- No live validation in Altium Designer 24 yet (artifacts pass syntactic/semantic
  checks but live import is the next milestone)
- Single-sheet schematics only (sheet symbols / multi-sheet pending)
- Signal harnesses not yet implemented (Altium-specific)
- Multi-channel Repeat() not yet implemented
- BOM variants not yet implemented
- LLM agent layer described in design but not yet integrated (proposed
  three-agent architecture per AmpAgent pattern)
