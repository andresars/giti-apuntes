# Guía de Estilo Tipográfico y Editorial (GITI ETSII-UPM)

> **Estándar visual bloqueado:** **Variante B — ETH Zürich Technical Minimalist**, implementado en `pipeline/templates/preamble.tex`.

## 1. Macros y entornos disponibles (obligatorio usarlos con criterio)

- **`\begin{ethdef}{Título \hfill {\normalfont\footnotesize\color{InkMuted}Hipótesis: ...}} ... \end{ethdef}`**
  - Usar **únicamente** para definiciones estructurales, teoremas centrales, ecuaciones maestras o recetas de resolución de arquetipos.
  - Siempre incluir las **hipótesis de validez** en el subtítulo derecho si aplican condiciones (ej. régimen estacionario, eslabón rígido, linealidad).
- **`\begin{secondarynote} ... \end{secondarynote}`**
  - Usar para contenido clasificado como `[COMPACTO]` en el triaje (frontera examinable o detalle técnico secundario que no debe borrar ni saturar el bloque principal).
- **`\examtag{Frecuencia · Tipo}`**
  - Etiqueta discreta en `\subsection*{... \examtag{...}}` (ej. `\examtag{Frecuencia alta $\cdot$ Desarrollo}`).
- **`\examnote{Criterio examen (ETSII)}{...}`** o **`\examnote{Trampa habitual}{...}`**
  - Texto en cursiva sobria con etiqueta granate (`AccentWarn`), **sin caja**, para errores reales detectados en exámenes, cambios de signo o convenios de cátedra.
- **`\intuition{...}`**
  - Párrafo breve (1–3 líneas) explicando qué significa física o geométricamente el concepto antes o después de la fórmula.

## 2. Reglas editoriales estrictas (anti-ruido)

1. **Cero saturación visual:** máximo 1–2 bloques `ethdef` por página de media. Nunca encadenar cajas ni crear avisos infantiles (*"¡IMPORTANTE!"*, *"¡OJO!"*, emojis).
2. **Rigor adulto y densidad útil:** párrafos directos y bien hilados, pasos intermedios no triviales explicados en las derivaciones, y tablas limpias con `booktabs` (`\toprule`, `\midrule`, `\bottomrule`).
3. **Color funcional:** solo `ETHBlue` (`#1F407A`), `SurfaceBg` (`#F6F8FA`), `InkMuted` (`#525D6A`) y `AccentWarn` (`#8C2D19`). Legible tanto en pantalla como impreso en blanco y negro.
4. **Control de desbordes:** en tablas anchas usar columnas `p{...}` para evitar `Overfull \hbox`; usar `\bm{...}` para vectores/matrices en negrita matemática y `\siunitx` para unidades.
