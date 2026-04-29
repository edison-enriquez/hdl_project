# Mapa completo: archivos de configuración Altium automatizables

## Hallazgos clave (verificados)

### Formatos texto plano (automatización directa)
| Archivo | Formato | Automatización |
|---|---|---|
| `.PrjPcb` | INI/sección estilo `[Design]` ASCII | ✅ Texto editable, parámetros + ERC + clases |
| `.OutJob` | INI con secciones | ✅ Texto editable, contiene la config completa |
| `.SchDoc` (Save As ASCII) | ASCII v5.0 | ✅ Pipe-delimited records |
| `.PcbDoc` (Save As ASCII) | PCB ASCII v5.0 | ✅ Records de texto |
| Netlist `.NET` (Protel) | Texto bracketed | ✅ Ya lo hicimos |
| ERC report `.ERR` | Texto plano | ✅ Output, no input |
| BOM `.BomDoc` | XML/CSV | ✅ ActiveBOM config |

### Formatos OLE binarios (requieren herramientas o DelphiScript)
| Archivo | Formato | Workaround |
|---|---|---|
| `.RUL` (Design Rules) | OLE compound binary | Generar vía DelphiScript que importe XML/JSON |
| `.PcbStackup` | OLE compound | Igual: DelphiScript |
| `.PcbLib` / `.SchLib` | OLE compound | python-altium para read; DelphiScript para write |
| `.IntLib` (Integrated Library) | Compilado | Build desde `.PcbLib` + `.SchLib` |

### Decisión arquitectónica clave

**Para archivos OLE binarios → emitir un script DelphiScript (.PRJSCR / .PAS) que Altium ejecuta** y crea/modifica los archivos via API. Esto es lo que hace el repo `coffeenmusic/altium-mcp` y es la única vía limpia.

**Para archivos ASCII → emitir directamente el texto.**

## Inventario completo de lo que hdl_project puede generar

| # | Archivo de salida | Vía | Estado |
|---|---|---|---|
| 1 | KiCad netlist `.net` | Directo (s-expression) | ✅ Hecho |
| 2 | Protel netlist `.NET` | Directo (text) | ✅ Hecho |
| 3 | Reporte requirements traceability `.md` | Directo (markdown) | ✅ Hecho |
| 4 | `.PrjPcb` Altium project file | Directo (INI ASCII) | 🔨 Por hacer |
| 5 | `.OutJob` output job file | Directo (INI ASCII) | 🔨 Por hacer |
| 6 | DelphiScript `.pas` para crear `.RUL` | Generar script | 🔨 Por hacer |
| 7 | DelphiScript `.pas` para definir stackup | Generar script | 🔨 Por hacer |
| 8 | DelphiScript `.pas` para crear net classes | Generar script | 🔨 Por hacer |
| 9 | KiCad `.kicad_pro` design rules | JSON directo | 🔨 Por hacer |
| 10 | BOM CSV con MPN, footprint, refdes | Directo | 🔨 Por hacer |
| 11 | Pick & place CSV | Directo | Skip (depende de PCB layout) |

## Por qué DelphiScript para los binarios

Tres opciones evaluadas:

1. **Reverse-engineer el formato OLE** → riesgo de incompatibilidad entre versiones, fragilidad
2. **Editar `.RUL` con python-altium** → solo lectura está soportada, escritura no documentada
3. **Generar DelphiScript que Altium ejecuta** → API estable y documentada, flujo soportado oficialmente

La opción 3 es la única robusta. El usuario corre `Run > Script` en Altium una vez, y el DelphiScript hace todo programáticamente: crea reglas, define stackup, asigna net classes, configura clearances. Esto es exactamente como funciona el `coffeenmusic/altium-mcp`.
