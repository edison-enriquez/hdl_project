# hdl_project: lenguaje de abstracción schematic-as-code

## Principio de diseño

**El lenguaje debe ser legible por humanos, escribible por LLMs, y compilable a netlists Altium/KiCad sin ambigüedad.**

Tres requisitos que tensionan entre sí:

| Requisito | Implicación |
|---|---|
| Legible | sintaxis declarativa, no procedimental |
| Generable por IA | gramática pequeña, pocos keywords, baja entropía sintáctica |
| Compilable | semántica determinista, tipos estrictos en pines y nets |

## Decisiones de diseño

### 1. Sintaxis: YAML-superset, no Python ni DSL nuevo

**Por qué no Python (SKiDL):** PyHDL-Eval (Batten 2024) demuestra que LLMs son **peores** generando Python-embedded HDLs que Verilog. Python tiene demasiados grados de libertad — el LLM puede usar `for`, `if`, list comprehensions, decoradores, lo que sea, y eso aumenta la probabilidad de errores semánticos. Para una IA, menos opciones = más confiabilidad.

**Por qué no atopile DSL:** atopile requiere parser custom, ecosistema Python complejo (faebryk), y su sintaxis (`new ElectricPower`, `~>`, `~`) no está en ningún corpus de pre-training masivo. Un LLM tiene que aprenderla en contexto.

**Por qué YAML:** está masivamente representado en pre-training (Kubernetes, GitHub Actions, OpenAPI, Docker Compose). Un LLM lo escribe sin esfuerzo. Es estructurado, parseable, sin lógica embebida. Un linter detecta errores triviales antes de invocar el compilador.

### 2. Modelo de objetos: el IR extendido (15 primitivas)

```yaml
project:
  name: string
  description: string

requirements:
  - id: REQ-XXX-NNN
    description: string
    derives: [rule_ids | net_names]

components:
  - refdes: string         # U1, R1, C1
    mpn: string            # manufacturer part number
    value: string          # human-readable
    footprint: string      # KiCad footprint reference
    pins:                  # pin table (mandatory)
      "1": {name: VDD, type: power_in}
      "2": {name: GND, type: ground}
      ...

power_nets:                # power tree as graph
  - name: "+3V3"
    nominal_v: 3.3
    max_current_a: 0.5
    parent: VBAT           # parent in power tree (None = root)
    regulator: U10         # refdes that produces this net

nets:
  - name: SPI0_MOSI
    netclass: HighSpeedDigital
    connections:
      - {refdes: U1, pin: "12"}
      - {refdes: U2, pin: "4"}

diff_pairs:
  - name: USB_DP_DM
    pos: USB_DP
    neg: USB_DM
    impedance_ohm: 90
    length_match_mm: 0.5

buses:
  - name: SPI0
    members: [SPI0_MOSI, SPI0_MISO, SPI0_SCK, SPI0_CS]

harnesses:                 # Altium signal harness
  - name: JTAG_CONFIG
    members:
      - {name: TCK, type: wire}
      - {name: TMS, type: wire}
      - {name: SWD_DATA, type: bus}

sheets:                    # hierarchical schematic
  - filename: PowerSupply.SchDoc
    title: "3.3V/1.8V Power Supply"
    parent: top
    ports:
      - {name: VBAT_IN, direction: input}
      - {name: V3V3_OUT, direction: output}
      - {name: V1V8_OUT, direction: output}
    components: [U10, U11, C20, C21, ...]

sheet_symbols:             # in parent sheet
  - designator: U_PWR
    target: PowerSupply.SchDoc
    parent_sheet: top.SchDoc

net_classes:
  - name: HighSpeedDigital
    members: [SPI0_MOSI, SPI0_MISO, SPI0_SCK]

design_rules:
  - type: clearance
    scope: "InNetClass('HighSpeedDigital')"
    params: {min_clearance_mm: 0.15}
  - type: width
    scope: "InNetClass('Power')"
    params: {min_width_mm: 0.5, preferred_mm: 1.0}
  - type: impedance
    scope: "InDifferentialPair('USB_DP_DM')"
    params: {target_ohm: 90, tolerance_pct: 10}
  - type: length_match
    scope: "InNet('SPI0_*')"
    params: {tolerance_mm: 5.0}

variants:
  - name: Production
    assignments: {}        # default MPNs
  - name: Prototype
    assignments:
      U2: {mpn: MAX86178EVKIT, status: assembled}
      R15: {status: NoAssembly}
```

### 3. Tipos de pines estrictos (semántica eléctrica)

| Type | Significado | Conexión válida |
|---|---|---|
| `power_in` | entra potencia al chip | conectar a power_net |
| `power_out` | sale potencia (regulador) | crear power_net |
| `ground` | retorno de potencia | conectar a GND |
| `digital_in` | entrada digital | conectar a digital_out o passive |
| `digital_out` | salida digital | conectar a digital_in o passive |
| `digital_bidir` | bidireccional digital | I2C, GPIO |
| `analog_in` | entrada analógica | conectar a analog_out o passive |
| `analog_out` | salida analógica | DAC, regulator output |
| `passive` | resistor, capacitor, etc. | conecta a cualquiera |
| `nc` | no conectado | debe quedar sin conexión |
| `open_collector` | OC/OD output | requiere pull-up |

El compilador valida estos tipos como ERC. Ejemplo: `digital_out → digital_out` es error, `power_in → digital_out` es error grave, `nc` con conexión es warning.

### 4. Trazabilidad requerimiento → regla

Cada `Requirement.derives` apunta a un `rule_id` o `net_name`. El compilador genera un reporte:

```
REQ-PWR-001 "3.3V supply ±3% under 500mA load"
  → power_nets["+3V3"]: nominal_v=3.3, max_current=0.5
  → design_rules[supply_net]: tolerance=0.03
  ✓ derived
```

Si hay un requirement sin derive, el compilador hace warning. Si hay una regla sin requirement, también. Esto fuerza que cada decisión de diseño tenga justificación trazable — exactamente lo que un revisor médico-clínico (o un auditor IEC 62304) buscará.

## Por qué este lenguaje es generable por IA

1. **Gramática finita y pequeña**: 15 keywords (project, requirements, components, etc.), tipos de pines enumerados, tipos de reglas enumerados. Un LLM no puede inventar primitivas.

2. **Estructura plana**: YAML obliga indentación pero no anidamiento profundo. El LLM no puede crear ciclos accidentales.

3. **Identificadores explícitos**: cada componente tiene refdes único, cada net tiene nombre único, cada pin se referencia por (refdes, pin_number). No hay punteros implícitos como en SKiDL `r1[1] += vcc`.

4. **Validable antes de compilar**: el linter YAML detecta errores de sintaxis. Un schema JSON valida estructura. Solo después se invoca el compilador a netlist.

5. **Reversible**: un schematic Altium existente puede exportarse a hdl_project, editarse, re-importarse. Esto permite que un LLM modifique diseños existentes en lugar de generar desde cero — caso de uso mucho más realista.

## Lo que el lenguaje NO resuelve

- Placement automático de símbolos en el schematic (queda manual en KiCad/Altium después del import)
- Routing de PCB (queda en manos del autorouter o el ingeniero)
- Simulación SPICE (requiere export adicional a `.cir`)
- Power integrity simulation (requiere herramienta dedicada como Power Analyzer)
- Field-solver de impedancia (requiere stackup real)

Todo eso está fuera del scope intencionalmente. El lenguaje es para **expresar conectividad e intención de diseño**, no para reemplazar herramientas de simulación.
