#!/usr/bin/env python3
"""
Architecture 3 `run_workflow` orchestrator for the GITI ETSII-UPM LaTeX notes pipeline.

Model allocation (strictly all-Gemini + deterministic Python):
- Phase 0 (Ingest): deterministic Python (`ingest_pdfs.py`)
- Phase 1 (Exam Intelligence): `model="inherit"` (Gemini Neon) — reads exam PDFs directly,
  audits Wuolah solutions mathematically, produces `work/exam_blueprint.json` + `work/exam_report.md`.
- Phase 2 (Indexing & Architecture):
    * Structural page & figure indexing: `model="flash"` (fast Gemini tier) — never summarizes theory.
    * Syllabus + Notation Bible architect: `model="inherit"` (Gemini Neon).
    * Stops here in `mode="blueprint"` for user checkpoint.
- Phase 3 (Topic Authoring): `model="inherit"` (Gemini Neon) in parallel per topic — reads
  original source PDF chunks directly + `exam_blueprint.json` + `notation_bible.json` + `style_guide.md`.
- Phase 4 (Figures + Assembly + Formula Sheet):
    * HD figure cropping: deterministic Python (`crop_figures.py --batch`).
    * Master assembly + Formula Sheet (+ optional Test/Traps bank): `model="inherit"` (Gemini Neon).
- Phase 5 (Compile & QA):
    * LaTeX compilation & warning detection: deterministic Python (`compile_and_render.py`).
    * Syntax/Overfull fixing ONLY if flagged: `model="flash"` (fast Gemini tier), max 2 retries.

Args (passed via run_workflow Args dict):
- subject (str, required): folder name under `asignaturas/`, e.g. "robotica"
- mode (str, optional): "blueprint" (default) | "calibrate" | "topics" | "all"
- topics (list[str], optional): topic IDs e.g. ["T01"] for calibrate/topics modes
- chunk_pages (int, optional): default 20
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


ROOT_DIR = Path(WORKSPACES[0]) if WORKSPACES else Path(r"C:\Users\andre\Documents\Antigravity\giti-apuntes")
SCRIPTS_DIR = ROOT_DIR / "pipeline" / "scripts"
TEMPLATES_DIR = ROOT_DIR / "pipeline" / "templates"
_PYTHON_EXE: str | None = None


def resolve_python_exe() -> str:
    global _PYTHON_EXE
    if _PYTHON_EXE is not None:
        return _PYTHON_EXE

    candidates: list[str] = []
    seen: set[str] = set()

    def add_candidate(raw_path: str | Path | None) -> None:
        if not raw_path:
            return
        p_str = str(raw_path)
        norm = os.path.normcase(os.path.abspath(p_str))
        if norm not in seen and Path(p_str).is_file():
            seen.add(norm)
            candidates.append(p_str)

    add_candidate(os.environ.get("PIPELINE_PYTHON"))
    add_candidate(sys.executable)

    local_py_dir = Path.home() / "AppData" / "Local" / "Python"
    if local_py_dir.is_dir():
        for exe in sorted(local_py_dir.glob("pythoncore-*/python.exe"), reverse=True):
            add_candidate(exe)

    prog_py_dir = Path.home() / "AppData" / "Local" / "Programs" / "Python"
    if prog_py_dir.is_dir():
        for exe in sorted(prog_py_dir.glob("Python*/python.exe"), reverse=True):
            add_candidate(exe)

    add_candidate(shutil.which("python"))
    add_candidate(shutil.which("python3"))

    for cand in candidates:
        try:
            probe = subprocess.run([cand, "-c", "import pymupdf"], capture_output=True)
            if probe.returncode == 0:
                _PYTHON_EXE = cand
                return cand
        except OSError:
            continue

    _PYTHON_EXE = sys.executable
    return _PYTHON_EXE


def resolve_subject() -> tuple[str, Path]:
    subject = str(args.get("subject", "")).strip()
    if not subject:
        raise ValueError("Missing required arg: 'subject' (e.g. {'subject': 'robotica', 'mode': 'blueprint'})")
    subj_dir = ROOT_DIR / "asignaturas" / subject
    if not subj_dir.exists():
        raise FileNotFoundError(f"Subject folder not found: {subj_dir}")
    return subject, subj_dir


async def run_py_script(script_path: Path, *cli_args: str) -> str:
    cmd = [resolve_python_exe(), str(script_path), *[str(a) for a in cli_args]]
    res = await asyncio.to_thread(
        subprocess.run,
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if res.returncode != 0:
        raise RuntimeError(
            f"Script {script_path.name} failed (exit {res.returncode}):\n"
            f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )
    return res.stdout.strip()


async def main() -> dict[str, Any]:
    subject, subj_dir = resolve_subject()
    mode = str(args.get("mode", "blueprint")).strip().lower()
    requested_topics: list[str] = list(args.get("topics", []) or [])
    chunk_pages = int(args.get("chunk_pages", 20))

    work_dir = subj_dir / "work"
    out_dir = subj_dir / "output"
    work_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # PHASE 0: Deterministic Ingestion
    # ------------------------------------------------------------------
    phase("Phase 0: Deterministic PDF Ingestion")
    ingest_out = await run_py_script(
        SCRIPTS_DIR / "ingest_pdfs.py",
        str(subj_dir),
        "--chunk-pages",
        str(chunk_pages),
    )
    log(ingest_out)

    manifest_path = work_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    docs = manifest.get("documents", [])
    if not docs:
        raise RuntimeError(f"No PDFs found in {subj_dir / 'input'}. Drop PDFs into input/ subfolders first.")

    exam_chunks: list[dict[str, Any]] = []
    theory_chunks: list[dict[str, Any]] = []
    for d in docs:
        is_exam = d["kind_default"] == "exam" or (
            d["category"] == "wuolah"
            and any(k in d["filename"].lower() for k in ("exam", "parcial", "final", "convocatoria", "ejerc", "prob", "prueba", "prueb", "test", "cuestion", "moodle"))
        )
        for ch in d["chunks"]:
            entry = {
                "doc_id": d["doc_id"],
                "filename": d["filename"],
                "category": d["category"],
                "authority_tier": d["authority_tier"],
                "requires_math_audit": d["requires_math_audit"],
                "chunk_id": ch["chunk_id"],
                "path": ch["path"],
                "page_start_1based": ch["page_start_1based"],
                "page_end_1based": ch["page_end_1based"],
                "num_pages": ch["num_pages"],
            }
            if is_exam:
                exam_chunks.append(entry)
            else:
                theory_chunks.append(entry)

    # ------------------------------------------------------------------
    # PHASE 1: Exam Intelligence (Gemini Neon, batched <= 35 pages/agent)
    # ------------------------------------------------------------------
    phase("Phase 1: Exam Intelligence (Gemini Neon)")
    exam_batches: list[list[dict[str, Any]]] = []
    curr_batch: list[dict[str, Any]] = []
    curr_pages = 0
    for ch in exam_chunks:
        if curr_batch and curr_pages + ch["num_pages"] > 35:
            exam_batches.append(curr_batch)
            curr_batch = [ch]
            curr_pages = ch["num_pages"]
        else:
            curr_batch.append(ch)
            curr_pages += ch["num_pages"]
    if curr_batch:
        exam_batches.append(curr_batch)

    exam_blueprint_path = work_dir / "exam_blueprint.json"
    exam_report_path = work_dir / "exam_report.md"

    if exam_batches:
        batch_findings = await parallel(
            exam_batches,
            lambda batch: agent(
                f"""Analiza visualmente los siguientes PDFs de examen de la asignatura '{subject}' (GITI ETSII-UPM) usando read_file directamente sobre cada ruta:
{json.dumps(batch, indent=2, ensure_ascii=False)}

REGLAS ESTRICTAS:
1. Lee todos los PDFs de tu lote directamente con read_file (nunca asumas ni uses OCR externo).
2. Si un archivo tiene `requires_math_audit: true` (Wuolah), verifica matemáticamente la resolución con `"{resolve_python_exe()}" "{SCRIPTS_DIR / 'verify_math.py'}"` si es algebraica/matricial y marca explícitamente cualquier errata o paso sospechoso.
3. Identifica: formato de examen (test/cuestiones cortas/problemas largos/demostraciones), frecuencia de temas, arquetipos de problemas repetidos, demostraciones pedidas, trampas típicas (signos, unidades, convenciones), y notación exacta usada por el profesor.
4. Devuelve un JSON estructurado siguiendo el schema.""",
                schema={
                    "type": "object",
                    "properties": {
                        "exams_analyzed": {"type": "array", "items": {"type": "string"}},
                        "exam_format": {"type": "string"},
                        "has_short_theory_or_test": {"type": "boolean"},
                        "topic_weights": {"type": "array", "items": {"type": "object"}},
                        "problem_archetypes": {"type": "array", "items": {"type": "object"}},
                        "asked_proofs": {"type": "array", "items": {"type": "string"}},
                        "common_traps": {"type": "array", "items": {"type": "string"}},
                        "notation_observations": {"type": "array", "items": {"type": "string"}},
                        "wuolah_errata": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["exams_analyzed", "exam_format", "has_short_theory_or_test", "problem_archetypes", "common_traps"],
                },
                role="Exam Analyst (Neon)",
                model="inherit",
            ),
        )
    else:
        batch_findings = []

    blueprint_summary = await agent(
        f"""Consolida los análisis de exámenes de '{subject}' en dos archivos exactos:
1) `{exam_blueprint_path}` (JSON limpio y completo con: exam_format, has_short_theory_or_test, topic_heatmap, problem_archetypes, asked_proofs, common_traps, notation_observations, wuolah_errata).
2) `{exam_report_path}` (resumen legible en Markdown en español para el checkpoint con el estudiante).

Datos de entrada:
{json.dumps(batch_findings, indent=2, ensure_ascii=False)}

Si no había exámenes en input/, indica en ambos que no se aportaron exámenes todavía. Escribe los dos archivos con write_file (usando Overwrite=True).""",
        schema={"type": "object", "properties": {"exam_blueprint_path": {"type": "string"}, "exam_report_path": {"type": "string"}}, "required": ["exam_blueprint_path", "exam_report_path"]},
        role="Exam Blueprint Consolidator (Neon)",
        model="inherit",
    )
    log(f"Exam blueprint ready: {blueprint_summary}")

    # ------------------------------------------------------------------
    # PHASE 2: Fast Structural Indexing (Flash) + Architecture (Neon)
    # ------------------------------------------------------------------
    phase("Phase 2: Structural Indexing (Flash) & Syllabus Architecture (Neon)")
    index_results = await parallel(
        theory_chunks,
        lambda ch: agent(
            f"""Eres un indexador estructural. NO resumas ni expliques teoría.
Lee visualmente este chunk PDF con read_file: `{ch['path']}` (doc_id={ch['doc_id']}, páginas {ch['page_start_1based']}..{ch['page_end_1based']}).
Devuelve únicamente:
1) Índice página a página de secciones/temas tratados.
2) Lista de figuras/gráficas/diagramas complejos que NO convenga redibujar en TikZ y merezca la pena recortar en HD, con su página 1-based dentro del archivo y bounding box normalizada `[x0, y0, x1, y1]` en [0.0, 1.0] (origen arriba-izquierda).
3) Símbolos o convenciones de notación clave observados.""",
            schema={
                "type": "object",
                "properties": {
                    "chunk_id": {"type": "string"},
                    "doc_id": {"type": "string"},
                    "path": {"type": "string"},
                    "pages_toc": {"type": "array", "items": {"type": "object"}},
                    "candidate_figures": {"type": "array", "items": {"type": "object"}},
                    "observed_symbols": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["chunk_id", "doc_id", "path", "pages_toc"],
            },
            role=f"Page Indexer {ch['chunk_id']} (Flash)",
            model="flash",
        ),
    )

    theory_index_path = work_dir / "theory_index.json"
    theory_index_path.write_text(json.dumps(index_results, indent=2, ensure_ascii=False), encoding="utf-8")

    syllabus_map_path = work_dir / "syllabus_map.json"
    notation_bible_path = work_dir / "notation_bible.json"
    triage_table_path = work_dir / "triage_table.md"
    profile_path = subj_dir / "subject_profile.yaml"
    criterio_path = TEMPLATES_DIR / "criterio_personal.md"

    arch_result = await agent(
        f"""Diseña la arquitectura completa de los apuntes para '{subject}' (GITI ETSII-UPM).
Lee con read_file:
- `{criterio_path}` (criterio personal de triaje en 4 niveles + ejemplos reales del usuario)
- `{profile_path}` (diales `editorial_policy` y checks críticos de esta asignatura)
- `{exam_blueprint_path}`
- `{theory_index_path}`

Genera y guarda con write_file (usando Overwrite=True) TRES archivos (ciñéndote estrictamente a los temas, fuentes y convenios realmente presentes en `theory_index.json` y `exam_blueprint.json`; si los PDFs cargados corresponden solo a un bloque como Robótica Móvil, NO inventes temas ausentes del resto de la asignatura):
1) `{syllabus_map_path}` (JSON):
   Objeto con `"topics"`: lista ordenada de temas (`id`: "T01", "T02"...; `title`; `exam_priority`: "alta"|"media"|"baja"; `source_chunks`: lista de rutas de chunks PDF originales que cubren ese tema; `linked_archetypes`: IDs/nombres de arquetipos del examen; `candidate_figures`: figuras relevantes; `subtopics_triage`: lista de objetos `{{"subtopic": ..., "tier": "NÚCLEO"|"INFRAESTRUCTURA"|"COMPACTO"|"DESCARTAR", "rationale": ...}}`).
2) `{notation_bible_path}` (JSON):
   Contrato único de notación para todos los redactores: símbolos de vectores/matrices, convenios de signos y ejes (ej. en Robótica: DH estándar vs modificado según las diapos/exámenes reales), unidades SI, y reglas de nomenclatura. Recuerda la jerarquía de autoridad: Exámenes oficiales > Apuntes de clase > Apuntes/Diapos oficiales > Wuolah.
3) `{triage_table_path}` (Markdown legible para checkpoint con el estudiante):
   Tabla ordenada por tema con columnas `Tema | Subtema / Sección | Tier ([NÚCLEO] / [INFRAESTRUCTURA] / [COMPACTO] / [DESCARTAR]) | Justificación breve` para que el usuario pueda validar o cambiar veredictos en 2 minutos antes de redactar.""",
        schema={
            "type": "object",
            "properties": {
                "topic_ids": {"type": "array", "items": {"type": "string"}},
                "syllabus_map_path": {"type": "string"},
                "notation_bible_path": {"type": "string"},
                "triage_table_path": {"type": "string"},
                "checkpoint_summary": {"type": "string"},
            },
            "required": ["topic_ids", "syllabus_map_path", "notation_bible_path", "triage_table_path", "checkpoint_summary"],
        },
        role="Syllabus, Triage & Notation Architect (Neon)",
        model="inherit",
    )
    log(arch_result["checkpoint_summary"])

    if mode == "blueprint":
        return {"status": "checkpoint_ready", "subject": subject, "blueprint": arch_result}

    # ------------------------------------------------------------------
    # PHASE 3: Parallel Topic Authoring (Gemini Neon, direct PDF reading)
    # ------------------------------------------------------------------
    phase("Phase 3: Topic Authoring (Gemini Neon)")
    syllabus_data = json.loads(syllabus_map_path.read_text(encoding="utf-8"))
    all_topics = syllabus_data.get("topics", [])
    if mode == "calibrate" and not requested_topics and all_topics:
        selected_topics = [all_topics[0]]
    elif requested_topics:
        wanted = set(requested_topics)
        selected_topics = [t for t in all_topics if t["id"] in wanted]
    else:
        selected_topics = all_topics

    if not selected_topics:
        raise RuntimeError("No matching topics found to author.")

    style_guide_path = TEMPLATES_DIR / "style_guide.md"
    preamble_path = TEMPLATES_DIR / "preamble.tex"

    authored = await parallel(
        selected_topics,
        lambda topic: agent(
            f"""Redacta en LaTeX de alta calidad académica el tema {topic['id']} — {topic['title']} de '{subject}' (GITI ETSII-UPM).

PASOS OBLIGATORIOS:
1. Lee con read_file:
   - `{criterio_path}` (aplica el criterio personal de 4 niveles y ejemplos del usuario)
   - `{profile_path}` (respeta los diales `editorial_policy` de esta asignatura)
   - `{style_guide_path}` (estilo Variante B — ETH Minimalist, macros `ethdef`, `secondarynote`, `\\examtag`, `\\examnote`, `\\intuition`, cero cajas infantiles)
   - `{notation_bible_path}` (obedece la notación al 100%)
   - `{exam_blueprint_path}`
   - `{triage_table_path}` (si el usuario lo editó, prevalece su última clasificación)
   - Todos los chunks PDF originales asignados a este tema: {json.dumps(topic.get('source_chunks', []), ensure_ascii=False)}
2. Respeta estrictamente el triaje de subtemas para este tema ({json.dumps(topic.get('subtopics_triage', []), ensure_ascii=False)}):
   - `[NÚCLEO]`: máximo rigor, intuición breve, `ethdef` con hipótesis explícitas, derivaciones completas, `\\examnote` con trampas reales.
   - `[INFRAESTRUCTURA]`: explicación concisa y clara necesaria para comprender el núcleo sin memorización ciega.
   - `[COMPACTO]`: 5–10 líneas densas o tabla limpia en `secondarynote`.
   - `[DESCARTAR]`: omitir del cuerpo (si hay un teorema útil con prueba no pedida, dejar solo enunciado + 1–2 líneas de idea).
3. Escribe DOS archivos fragmento (sin `\\documentclass` ni `\\begin{{document}}`, listos para `\\input{{}}` dentro de `01_teoria.tex` y `02_problemas.tex`):
   - `{out_dir / 'temas' / (topic['id'] + '_teoria.tex')}`
   - `{out_dir / 'problemas' / (topic['id'] + '_problemas.tex')}`:
     Problemas agrupados por ARQUETIPO de examen: receta/árbol de decisión en `ethdef`, trampas reales en `\\examnote` y ejercicios resueltos paso a paso (verificando cuentas algebraicas con `{SCRIPTS_DIR / 'verify_math.py'}` si hace falta).
4. NO compiles LaTeX ni entres en bucles de depuración sintáctica: eso lo hace la Fase 5.
5. Si hay figuras complejas que merezca recortar del PDF fuente en HD, devuélvelas en `figures_to_crop` con `pdf_path`, `page_1based`, `bbox` `[x0, y0, x1, y1]`, `output_png` (bajo `{out_dir / 'assets'}`) y referencia en el `.tex` la ruta relativa `assets/<nombre>.png`.""",
            schema={
                "type": "object",
                "properties": {
                    "topic_id": {"type": "string"},
                    "theory_tex": {"type": "string"},
                    "problems_tex": {"type": "string"},
                    "figures_to_crop": {"type": "array", "items": {"type": "object"}},
                },
                "required": ["topic_id", "theory_tex", "problems_tex"],
            },
            role=f"Author {topic['id']} (Neon)",
            model="inherit",
        ),
    )

    # ------------------------------------------------------------------
    # PHASE 4: HD Figure Cropping (Python) + Master Assembly & Formulario (Neon)
    # ------------------------------------------------------------------
    phase("Phase 4: Figures & Master Assembly")
    crop_specs: list[dict[str, Any]] = []
    for item in authored:
        for fig in item.get("figures_to_crop", []) or []:
            if all(k in fig for k in ("pdf_path", "page_1based", "bbox", "output_png")):
                crop_specs.append(fig)

    if crop_specs:
        crop_json = work_dir / "crop_specs.json"
        crop_json.write_text(json.dumps(crop_specs, indent=2, ensure_ascii=False), encoding="utf-8")
        crop_out = await run_py_script(SCRIPTS_DIR / "crop_figures.py", "--batch", str(crop_json))
        log(crop_out)

    exam_bp = json.loads(exam_blueprint_path.read_text(encoding="utf-8"))
    needs_test_doc = bool(exam_bp.get("has_short_theory_or_test", False))

    master_res = await agent(
        f"""Ensambla los documentos maestros compilables de '{subject}' en `{out_dir}`:
Lee `{preamble_path}`, `{notation_bible_path}`, `{style_guide_path}`, y los archivos generados en `{out_dir / 'temas'}` y `{out_dir / 'problemas'}` (según los resultados: {json.dumps(authored, ensure_ascii=False)}).

Crea con write_file (todos usando `\\documentclass[10pt,a4paper]{{article}}` seguido de `\\input{{../../../pipeline/templates/preamble.tex}}` y `\\renewcommand{{\\SubjectTitle}}{{GITI $\\cdot$ ETSII--UPM $\\cdot$ {subject}}}`):
1. `{out_dir / '01_teoria.tex'}`: título limpio + Tabla inicial de Notación y Convenios de Signos + `\\input` de los temas redactados.
2. `{out_dir / '02_problemas.tex'}`: título limpio + `\\input` de los problemas por arquetipo + índice cronológico de exámenes al final.
3. `{out_dir / '03_formulario.tex'}`: formulario/chuleta de alta densidad (2–4 páginas con ecuaciones clave, hipótesis y casos límite extraídos de los `.tex` redactados).
{f"4. `{out_dir / '04_test_trampas.tex'}`: banco de cuestiones cortas / Verdadero-Falso y trampas teóricas frecuentes." if needs_test_doc else ""}

No compiles tú; Fase 5 compila y valida.""",
        schema={"type": "object", "properties": {"master_tex_files": {"type": "array", "items": {"type": "string"}}}, "required": ["master_tex_files"]},
        role="Master Docs & Formulario (Neon)",
        model="inherit",
    )

    # ------------------------------------------------------------------
    # PHASE 5: Deterministic Compile + Flash-Only Syntax/Layout QA
    # ------------------------------------------------------------------
    phase("Phase 5: Compile & Light-Tier LaTeX QA")
    compile_reports: list[dict[str, Any]] = []
    for tex_file in master_res["master_tex_files"]:
        tex_path = Path(tex_file)
        for attempt in range(3):
            qa_dir = work_dir / "qa_pages" / tex_path.stem
            raw = await run_py_script(
                SCRIPTS_DIR / "compile_and_render.py",
                str(tex_path),
                "--render-pages",
                "--only-flagged",
                "--dpi",
                "150",
                "--out-png-dir",
                str(qa_dir),
            )
            report = json.loads(raw)
            severe_overfull = [o for o in report.get("overfull_hboxes", []) if o.get("pt", 0) >= 5.0]
            needs_fix = (not report.get("success")) or bool(severe_overfull)
            if not needs_fix or attempt == 2:
                compile_reports.append(report)
                break

            await agent(
                f"""Corrige ÚNICAMENTE errores de sintaxis LaTeX, paquetes o Overfull \\hbox >= 5pt en `{tex_path}` (o en los archivos que incluye con `\\input`).
NO alteres el contenido matemático ni el estilo editorial.
Reporte de compilación:
{json.dumps(report, indent=2, ensure_ascii=False)}
Si hay PNGs renderizados en `rendered_pngs`, puedes leer solo las páginas con desborde visual usando read_file.""",
                schema={"type": "object", "properties": {"fixed_files": {"type": "array", "items": {"type": "string"}}}, "required": ["fixed_files"]},
                role=f"LaTeX QA Fixer {tex_path.name} (Flash)",
                model="flash",
            )

    return {"status": "completed", "subject": subject, "mode": mode, "compile_reports": compile_reports}


await main()
