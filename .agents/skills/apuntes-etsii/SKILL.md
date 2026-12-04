---
name: apuntes-etsii
description: >-
  Pipeline Architecture 3 para generar apuntes en LaTeX enfocados a examen para
  asignaturas de GITI (ETSII-UPM) a partir de PDFs de teoría, apuntes de clase,
  exámenes oficiales y Wuolah. Usar cuando el usuario pida preparar, calibrar o
  actualizar apuntes de una asignatura en giti-apuntes.
---

# Pipeline de Apuntes GITI (ETSII-UPM) — Arquitectura 3

Este skill define el protocolo operativo para transformar material bruto universitario (diapositivas, apuntes oficiales, apuntes de clase, exámenes oficiales y Wuolah) en apuntes LaTeX rigurosos, limpios y orientados a examen.

## 1. Política estricta de modelos y herramientas

- **Todo PDF se lee visualmente con modelos Gemini** (`read_file`). Prohibido usar `pdftotext`, OCR externo o modelos no-Gemini para extraer contenido de teoría o exámenes.
- **Asignación de tiers (Arquitectura 3 — ahorro de cuota sin perder criterio):**
  - `model="inherit"` (**Gemini Neon**): análisis de exámenes, auditoría de Wuolah, diseño de arquitectura/triaje/biblia de notación, redacción de temas (`T0X_teoria.tex` y `P0X_problemas.tex`) leyendo los PDFs originales directamente, y ensamblado del formulario (`03_formulario.tex`).
  - `model="flash"` (tier rápido/ligero de Gemini): **solo** indexado estructural página-a-página / bounding boxes de figuras (sin resumir teoría) y reparación de errores de sintaxis LaTeX o `Overfull \hbox` tras la compilación.
  - **Python determinista** (`pipeline/scripts/`): ingesta/hashes/troceo (`ingest_pdfs.py`), recorte HD de figuras (`crop_figures.py`), verificación simbólica/matricial (`verify_math.py`) y compilación + detección de warnings (`compile_and_render.py`).

## 2. Jerarquía de autoridad entre fuentes

1. **Exámenes y soluciones oficiales del profesor** (`input/04_examenes_oficiales/`): mandan en énfasis, notación de evaluación, hipótesis exigidas y criterio de corrección.
2. **Apuntes de clase del usuario** (`input/03_apuntes_clase/`): máxima prioridad para intuiciones, énfasis del profesor y trucos prácticos (revisando posibles erratas de toma rápida).
3. **Diapositivas y apuntes oficiales de cátedra** (`input/01_diapos/`, `input/02_apuntes_oficiales/`): garantizan cobertura completa del temario y notación base.
4. **Wuolah** (`input/05_wuolah/`): útil para ampliar histórico de enunciados, pero **nunca se copia una solución sin auditarla matemáticamente** (marcar cualquier discrepancia).

## 3. Criterio editorial y Triaje en 4 niveles (ni todo el PDF ni solo examen)

Seguir siempre `pipeline/templates/criterio_personal.md` + los diales `editorial_policy` de `asignaturas/<asignatura>/subject_profile.yaml`:

- **`[NÚCLEO]`**: base directa de los arquetipos de examen → rigor máximo, `ethdef` con hipótesis explícitas, derivaciones completas, trampas con `\examnote`.
- **`[INFRAESTRUCTURA]`**: teoría necesaria para entender `[NÚCLEO]` sin memorización ciega → explicación concisa, clara y fluida.
- **`[COMPACTO]`**: contenido técnico enseñado que aún no ha caído en los exámenes disponibles (frontera examinable) → 5–10 líneas densas o tabla comparativa en `secondarynote`.
- **`[DESCARTAR]`**: historia de relleno, catálogos comerciales, diapos repetidas o demostraciones largas no pedidas (si el teorema es útil, conservar solo enunciado + 1–2 líneas de idea).

### Bucle de calibración del criterio
- Cada vez que el usuario revise una `triage_table.md` o un Tema 1 calibrado y corrija algo (*"esto sobra"*, *"esto falta"*, *"este nivel es perfecto"*), **actualizar** `asignaturas/<asignatura>/subject_profile.yaml` (`custom_rules`) si es específico de la asignatura, o `pipeline/templates/criterio_personal.md` (sección de ejemplos reales) si es una regla general de su estilo personal.

## 4. Estilo visual bloqueado (Variante B — ETH Minimalist)

- Usar `pipeline/templates/preamble.tex` y respetar `pipeline/templates/style_guide.md`:
  - `ethdef` (máx. 1–2 por página), `secondarynote`, `\examtag{...}`, `\examnote{...}{...}`, `\intuition{...}`.
  - Prohibido saturar con cajitas infantiles ni avisos tipo "¡IMPORTANTE!".
- Documentos separados en `output/`: `01_teoria.tex`, `02_problemas.tex` (por arquetipo + índice cronológico final), `03_formulario.tex`, y `04_test_trampas.tex` si hay cuestiones cortas/test.
- **Figuras en 3 niveles:** ecuaciones/tablas en LaTeX puro; esquemas simples en TikZ; gráficas/diagramas complejos recortados en HD del PDF original con `crop_figures.py`.

## 5. Flujo de ejecución en Antigravity

1. **`mode="blueprint"`** (Fases 0–2) sobre `pipeline/workflow.py`: genera `exam_blueprint.json`, `notation_bible.json`, `syllabus_map.json` y **`work/triage_table.md`**. Mostrar al usuario la tabla de triaje y convenios críticos para aprobación rápida antes de redactar.
2. **`mode="calibrate"`** (opcional en asignatura nueva): redacta y compila solo `T01` para validar criterio, estilo y consumo de cuota.
3. **`mode="topics"` o `"all"`**: genera el resto de temas o actualiza incrementalmente tras añadir PDFs nuevos.
