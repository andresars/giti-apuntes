# Criterio Editorial Personal (GITI — ETSII UPM)

Este documento define **cómo discernir qué entra, con qué profundidad entra y qué se descarta** al transformar apuntes/diapositivas universitarias y exámenes en apuntes propios de alta señal.

Ni volcar todo el PowerPoint sin filtro, ni limitarse únicamente a lo que ya cayó en 3 exámenes pasados.

---

## 1. Marco de Triaje en 4 Niveles (obligatorio antes de redactar)

En la **Fase 2**, cada subtema o sección detectada en las fuentes se clasifica en uno de estos 4 niveles en `work/triage_table.md`:

| Nivel | Qué incluye | Tratamiento en LaTeX |
| :--- | :--- | :--- |
| **`[NÚCLEO]`** | Conceptos, ecuaciones, métodos y demostraciones que sustentan los arquetipos de examen o han caído de forma recurrente. | Máximo rigor: intuición física breve (`\intuition`), ecuación/método en `ethdef` con **hipótesis de validez explícitas**, derivaciones completas sin saltos opacos, convenios de signos y `\examnote` con trampas reales. |
| **`[INFRAESTRUCTURA]`** | Base conceptual necesaria para **entender de verdad** el `[NÚCLEO]` (aunque no se pregunte literalmente como enunciado de examen). Si quitarlo convierte el núcleo en una receta ciega, va aquí. | Explicación concisa, clara y estructurada en texto fluido + las relaciones justas para que el tema tenga coherencia interna. |
| **`[COMPACTO]`** | Contenido técnico serio enseñado en clase/diapos que **aún no ha aparecido** en los exámenes disponibles pero es frontera examinable plausible (especialmente para cuestiones cortas o variantes nuevas). | Condensado en **5–10 líneas** de alta densidad o en una tabla comparativa limpia dentro de `secondarynote`. Cero relleno. |
| **`[DESCARTAR]`** | Paja de diapositivas: historia introductoria sin peso técnico, catálogos comerciales de productos/marcas, diapositivas repetidas, ejemplos triviales redundantes o demostraciones largas de libro que no caen ni aportan intuición. | Se omite del cuerpo principal. Si una demostración larga no examinable produce un teorema útil, se conserva solo el **enunciado + idea de la prueba en 1–2 líneas**. |

---

## 2. Reglas de oro del criterio propio

1. **Los exámenes calibran el peso y las trampas, NO amputan la comprensión:** si algo no ha caído en los últimos 4 exámenes pero es imprescindible para entender el siguiente tema o evitar errores de concepto en el examen, se clasifica como `[INFRAESTRUCTURA]` o `[COMPACTO]`, nunca se borra a ciegas.
2. **Los apuntes de clase mandan sobre la importancia oculta:** si en `03_apuntes_clase/` un concepto tiene desarrollo detallado o comentarios del profesor, sube automáticamente de prioridad respecto a unas diapositivas genéricas.
3. **Derivaciones con criterio:** no demostrar propiedades algebraicas elementales línea a línea, pero **sí** mostrar los pasos clave donde cambia una hipótesis, se aplica una simplificación física (linealización, régimen permanente, desacoplo) o nace una trampa de signo.
4. **Adaptabilidad por asignatura:** los diales de `asignaturas/<nombre>/subject_profile.yaml` (`editorial_policy`) ajustan este criterio base según la naturaleza de la asignatura (ej. más demostración en Matemáticas/Control vs. más hipótesis/balances en Termo/Fluidos vs. más tablas/criterios en Materiales).

---

## 3. Calibración por ejemplos reales (Feedback del usuario)

> **Cómo evoluciona este archivo:** cada vez que revises un Tema 1 calibrado o una tabla de triaje y digas *"esto sobra"*, *"aquí te has quedado corto"* o *"este nivel de detalle es perfecto"*, se añade aquí un ejemplo concreto para que Gemini Neon interiorice tu criterio exacto en futuros temas y asignaturas.

### Ejemplos semilla (por defecto hasta tu primer feedback en Robótica)
- **CORTAR (`[DESCARTAR]`):** Historia de la robótica industrial (Unimate, generaciones de robots), especificaciones comerciales de catálogos de ABB/KUKA, enumeraciones redundantes de ventajas/desventajas de marketing.
- **COMPACTAR (`[COMPACTO]`):** Clasificación morfológica de robots (cartesiano, cilíndrico, esférico, SCARA, antropomorfo) → 1 tabla comparativa compacta (gdl, espacio de trabajo, uso típico), no 8 páginas de texto.
- **MANTENER / PROFUNDIZAR (`[NÚCLEO]` / `[INFRAESTRUCTURA]`):** Asignación de ejes DH y ambigüedades (ejes paralelos/coincidentes), criterio de desacoplo cinemático, construcción por columnas del Jacobiano, interpretación física de singularidades ($\det \mathbf{J} = 0$) y convenio de signos.
