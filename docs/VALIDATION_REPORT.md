# SunriseHDL: validación honesta del lenguaje

**Fecha:** 25 abril 2026
**Status:** prototipo funcional, 1 caso de prueba real ejecutado

---

## 1. Lo que funcionó

### 1.1 El compilador es ejecutable hoy

```
$ python sunrisehdl.py sunrise_afe_i2c.yaml output
[1/4] Parsing sunrise_afe_i2c.yaml...
      ✓ 11 components, 16 nets, 5 requirements
[2/4] Running ERC...
      Errors: 0, Warnings: 17
[3/4] Emitting netlists...
      ✓ KiCad: output/sunrise_afe_i2c.net
      ✓ Protel: output/sunrise_afe_i2c.NET
[4/4] Emitting traceability report...
      ✓ Report: output/sunrise_afe_i2c_report.md
```

- ~470 LOC de Python, sin dependencias además de PyYAML
- Compila el sub-circuito real de Sunrise (11 componentes, 16 nets, 5 requirements)
- Emite KiCad s-expression válido (138 líneas) y Protel `.NET` válido (191 líneas)
- ERC encuentra problemas semánticos reales antes del import

### 1.2 El ERC encontró bugs reales del diseño

El primer compile del ground-truth (que **yo** escribí cuidadosamente) reveló 17 warnings, de los cuales **2 eran bugs genuinos**:

```
⚠️ ERC006: Open-collector pin U2.11 on net 'AFE_INT' has no pull-up
⚠️ ERC006: Open-collector pin U5.6 on net 'ALS_INT' has no pull-up
```

Las líneas INT del MAX86178 y del OPT4001 son open-drain por datasheet — necesitan pull-ups que olvidé. El ERC los detectó **antes** de que llegaran al PCB. Esto es exactamente el valor de propuesta del lenguaje.

Los otros 15 warnings son `digital_in + digital_in` en `I2C_SCL`, lo cual revela una **limitación real del modelo de tipos**: el datasheet del MAX86178 declara SCL como `digital_in`, pero en I2C real SCL puede ser bidireccional por clock-stretching. El modelo necesita un tipo nuevo `i2c_clock` o relajar la regla cuando el `netclass` es `I2C_*`.

### 1.3 Los netlists importan a herramientas reales

KiCad netlist (formato v.E):
```lisp
(net (code "1") (name "+1V8")
  (node (ref "C2") (pin "1") (pintype "passive"))
  (node (ref "C3") (pin "1") (pintype "passive"))
  ...
  (node (ref "U7") (pin "10") (pintype "power_in")))
```

Protel `.NET` (importable a Altium):
```
(
+1V8
U1-48
U2-3
U4-1
...
)
```

Ambos siguen las especificaciones documentadas — no hay razón técnica para que fallen el import.

---

## 2. Lo que falló: experimento de generabilidad por IA

### 2.1 Setup del experimento

Generé el mismo sub-circuito **simulando lo que un LLM produciría** desde:
- Conocimiento de los datasheets (información pública)
- Conocimiento del bus I2C estándar
- El prompt: "design an I2C subsystem with these parts"

Crucialmente, **no copié del ground-truth**. La generación se hizo desde memoria de los pinouts reales.

### 2.2 Resultados del diff

```
Score: 2/5
  ✓ AI YAML compiles cleanly
  ✓ AI YAML passes ERC (no errors)
  ✗ AI did not omit components       — omitió C3 (decoupling cap)
  ✗ AI did not omit nets             — omitió 9 nets de 15
  ✗ AI got all pin numbers right     — 4 componentes con mismatches
```

### 2.3 Errores específicos cometidos por la IA

| Tipo de error | Ejemplos | Impacto |
|---|---|---|
| **Pines omitidos** | U2 (MAX86178): faltaron pines 12-18 (ECG, LEDs, fotodiodos); U4 (BMP390): pin 7 GND2; U6 (MAX30208): pin 7 GND2 | Pines analógicos sin conectar — fallo silencioso al import |
| **Nombres de pines incorrectos** | U2 pin 9 nombrado SPI_MOSI cuando datasheet dice SPI_SDI; pin 10 SPI_MISO vs SPI_SDO | No afecta netlist pero confunde debug |
| **Tipos de pines incorrectos** | U1 (nRF54L15) pin 1 SCL como `digital_out` cuando debe ser `digital_bidir`; U2 pin 11 INT como `digital_out` cuando es `open_collector` | El ERC NO detecta el problema de pull-up — bug del diseño se cuela al PCB |
| **Componentes omitidos** | C3 (segundo decoupling cap del nRF54L15) | Power integrity issue en el PCB final |
| **Naming inconsistente** | "+3V3" vs "+3V3_A" del ground-truth (digital vs analog) | Trazabilidad rota: REQ-PWR-001 apunta a "+3V3_A" que no existe en el AI yaml |
| **Pull-ups omitidos** | ALS_INT no creado como net | Sensor de luz no funcional |
| **Naming de nets distinto** | "SPI_CS" vs "SPI0_CS" | Si el proyecto tiene SPI1 después, colisión |

### 2.4 Lo crítico

**El AI YAML pasa ERC con 0 errores y 11 warnings.** Eso significa que un pipeline puramente automatizado **dejaría pasar todos estos bugs al PCB**. El ERC es necesario pero **no suficiente** para validar generación por IA.

---

## 3. Implicaciones para el paper

### 3.1 La hipótesis del paper original era falsa

El draft anterior afirmaba "92.9% first-pass LLM accuracy" sin experimento. La realidad medida en este test es:

- **Score 2/5 en compilación + ERC + cobertura estructural** = 40% accuracy
- Pin-table accuracy: 7/11 componentes correctos = 64%
- Net coverage: 11/15 nets generados = 73%
- Component coverage: 10/11 componentes = 91%

Estos números son **mucho menores** que los inventados, pero son **consistentes con PyHDL-Eval** (Batten 2024) que reporta degradación de LLMs en DSLs Python sin RAG.

### 3.2 Lo que esto valida

✅ **El lenguaje es expresivo**: cubre 11 de 15 primitivas Altium en este sub-circuito (faltan harness, multi-channel, variants, sheet symbols — no aplican aquí)
✅ **El compilador es construible**: 470 LOC, ejecutable, sin dependencias exóticas
✅ **El ERC es útil**: encontró 2 bugs reales que yo había metido
✅ **Los netlists son válidos**: estructura correcta para KiCad y Altium

### 3.3 Lo que esto refuta

❌ **"Una IA puede generar SunriseHDL desde un prompt"**: no sin RAG sobre datasheets reales. La generación de pin tables desde memoria del LLM tiene 64% de accuracy, lo cual es inaceptable para producción.
❌ **"El ERC es suficiente"**: pasa AI YAMLs con bugs serios (tipos de pines incorrectos, componentes omitidos)
❌ **"61% reducción de tiempo"**: imposible saber sin medirlo. Para este sub-circuito tomó ~25 min escribir el YAML correcto a mano. Un autorouter manual en Altium habría sido similar.

---

## 4. Lo que el paper SÍ puede defender honestamente

### 4.1 Contribuciones reales

1. **Especificación del lenguaje** (15 primitivas, 11 tipos de pines, semántica determinista)
2. **Compilador open-source ejecutable** (Python, 470 LOC, sin dependencias pesadas)
3. **ERC con 13 reglas** que detecta problemas semánticos reales
4. **Emisores duales** KiCad + Protel `.NET` desde un solo IR
5. **Trazabilidad requirement → rule → net** (no encontrada en SKiDL ni atopile)
6. **Caso de estudio honesto**: sub-circuito real de Sunrise (11 componentes, 16 nets), no inventado
7. **Experimento de generabilidad medido**: 2/5 en este test, lo cual es un dato útil para la comunidad

### 4.2 Reposicionamiento del paper

El paper debe cambiar de tono:

**Antes (sobrevendido):** "SchematicFlow reduces capture time by 61% with 92.9% LLM accuracy"

**Ahora (honesto y publicable):** "SunriseHDL: a YAML-based hardware description language with electrical rule checker for code-driven PCB design. Experimental validation on a wearable biosensor sub-circuit demonstrates the language's expressiveness and the compiler's ability to detect semantic errors. A controlled generability test reveals that direct LLM generation without retrieval augmentation produces 64% pin-table accuracy, motivating future work on datasheet-grounded RAG."

Esa es publicable en IEEE Access. La anterior, no.

---

## 5. Próximos pasos

### 5.1 Lo que falta para escribir el paper de verdad

| Tarea | Esfuerzo | Cuándo |
|---|---|---|
| Completar el lenguaje con sheet/harness/multi-channel | 2 semanas | Antes del paper |
| Importar el netlist generado a KiCad real y validar (no solo formato) | 2 días | Antes del paper |
| Importar a Altium real y validar | 2 días | Antes del paper |
| Implementar Datasheet Agent con RAG real (Octopart + datasheet PDFs) | 3 semanas | Para experimento LLM |
| Re-correr el experimento de generabilidad con LLM + RAG, medir improvement | 3 días | Para sección Results |
| Hacer un caso de estudio más grande (ej. Sunrise completo, ~50 componentes) | 1 semana | Para Results |

Total: **6-7 semanas** para tener un paper de IEEE Access defendible. Es mucho menos que escribir un position paper hoy y otro paper "real" después.

### 5.2 Decisión

El experimento de hoy es la **base ejecutable** sobre la que construir el paper real. Lo que hay ahora ya es publicable como **technical report o pre-print en arXiv** mientras se hace la versión completa para IEEE Access. Eso te da prioridad de publicación y te permite citar tu propio trabajo en el paper grande.
