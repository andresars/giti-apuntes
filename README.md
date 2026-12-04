# GITI Apuntes — Pipeline ETSII-UPM (Arquitectura 3)

Sistema automatizado para convertir diapositivas, apuntes oficiales, apuntes de clase, exámenes oficiales y material de Wuolah en apuntes LaTeX rigurosos (estilo **Variante B — ETH Minimalist**) y orientados a examen.

## 1. Cómo abrir este proyecto en Antigravity 2.0

En la aplicación de escritorio Antigravity 2.0:

1. En la barra lateral izquierda, ve a **Projects**.
2. Pulsa **Nuevo proyecto** (*New Project*) y selecciona la carpeta:
   `C:\Users\andre\Documents\Antigravity\giti-apuntes`
3. Abre una nueva conversación dentro de ese proyecto con **Gemini Neon** seleccionado.
4. *(Opcional para comprobar)*: en la barra izquierda, entra en **Skills & Customizations** y verás cargado automáticamente el skill **`apuntes-etsii`**.

## 2. Dónde meter los PDFs de una asignatura

Por ejemplo, para **Robótica** (ya creada en `asignaturas/robotica/`):

- `input/01_diapos/` → Diapositivas/transparencias de clase (en PDF).
- `input/02_apuntes_oficiales/` → Cuadernillos, libros o apuntes de cátedra.
- `input/03_apuntes_clase/` → Tus apuntes propios o anotaciones.
- `input/04_examenes_oficiales/` → Exámenes oficiales y soluciones del profesor.
- `input/05_wuolah/` → Exámenes o apuntes de Wuolah (se filtran páginas de publicidad y se auditan matemáticamente).

Para crear otra asignatura, copia `asignaturas/robotica/` con otro nombre y ajusta los diales `editorial_policy` en `subject_profile.yaml`.

## 3. Cómo ejecutar el workflow (sin tocar comandos)

Una vez dentro del proyecto `giti-apuntes`, **no tienes que ejecutar scripts manualmente**: me lo pides directamente en español en el chat y yo lanzo `pipeline/workflow.py`:

1. **Paso 1 — Blueprint + Tabla de Triaje (checkpoint antes de redactar):**
   > *"Ejecuta el blueprint de Robótica"*
   - Analiza los exámenes, indexa los PDFs y te enseña `work/triage_table.md` (`[NÚCLEO]`, `[INFRAESTRUCTURA]`, `[COMPACTO]`, `[DESCARTAR]`) y `work/notation_bible.json` para que valides qué entra y con qué profundidad.
2. **Paso 2 — Calibración con el Tema 1 (afinamos tu criterio y medimos cuota):**
   > *"Calibra Robótica con el Tema 1"*
   - Redacta y compila `T01`. Me dices qué sobra, qué falta o qué te gusta, y guardo ese feedback en `pipeline/templates/criterio_personal.md` y en `subject_profile.yaml`.
3. **Paso 3 — Resto del temario / modo incremental:**
   > *"Genera los temas T02 a T05 de Robótica"*
   > *"He metido apuntes nuevos en Tema 3 y el parcial de 2025, actualiza Robótica"*

## 4. Cómo funciona tu criterio editorial

- `pipeline/templates/criterio_personal.md` → Tu criterio base en 4 niveles (`[NÚCLEO]`, `[INFRAESTRUCTURA]`, `[COMPACTO]`, `[DESCARTAR]`) + ejemplos reales aprendidos de tu feedback.
- `asignaturas/<nombre>/subject_profile.yaml` → Diales `editorial_policy` por asignatura (profundidad de demostraciones, frontera examinable, reglas específicas).
- `asignaturas/<nombre>/work/triage_table.md` → Tabla editable tema por tema antes de gastar cuota en redactar.

## 5. Archivos finales generados

En `asignaturas/<nombre>/output/`:
- `01_teoria.pdf` (`temas/T0X_teoria.tex`)
- `02_problemas.pdf` (`problemas/P0X_problemas.tex`, por arquetipo + índice cronológico)
- `03_formulario.pdf` (síntesis de ecuaciones, hipótesis y casos límite)
- `04_test_trampas.pdf` (si la asignatura tiene test o cuestiones cortas)
