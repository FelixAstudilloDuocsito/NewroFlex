# NeuroFlex — Modelo ML Congelado de Estimación Cognitiva

Paquete independiente y congelado para estimar el rendimiento cognitivo de adultos mayores a partir de las métricas de las tres escenas VR de NeuroFlex (**Biblioteca/Puzzle**, **Memoria de tarjetas** y **Conteo de palomas**), e integrar el análisis resultante con el LLM de resúmenes.

> **Aviso importante**: Este modelo fue entrenado con datos sintéticos (`synthetic_data.py`) para pruebas de arquitectura e integración. Constituye una herramienta de apoyo y seguimiento; **no reemplaza una evaluación neuropsicológica ni un diagnóstico médico**.

## Contenido del paquete congelado (`frozen/`)

- `modelo_cognitivo.joblib`: Pipeline congelado de `scikit-learn` (`SimpleImputer` + `StandardScaler` + `LogisticRegression`).
- `modelo_cognitivo_web.json`: Exportación exacta de pesos, medias y medianas para inferencia web sin Python (incluido el dashboard de NeuroFlex VR).
- `evaluation_report.json`: Métricas de validación cruzada (5-fold) y conjunto de prueba reservado.
- `manifest.json`: Checksums SHA-256 verificados automáticamente antes de cada inferencia.

El vector incluye métricas globales y de las tres escenas: completitud, errores, aciertos, ayudas, tiempos activos y pausados, distractores, exposición, retención y movimiento. Los tiempos separados por acierto/error se estiman distribuyendo el tiempo activo proporcionalmente a los conteos; no son cronometrajes por acción. El artefacto se entrena sólo con datos sintéticos y no debe usarse para diagnóstico ni decisiones clínicas.

## Uso rápido (CLI)

```bash
cd /data/Projects/NewroFlex/modelo_ml_cognitivo
.venv/bin/python infer.py --input data/synthetic_sessions_sample.json --with-llm
```

Para consultar además un LLM local vía Ollama (`http://localhost:11434/api/chat`):

```bash
.venv/bin/python infer.py --input data/synthetic_sessions_sample.json --call-llm --llm-model qwen3:8b
```

## Pruebas

```bash
.venv/bin/python -m unittest test_ml.py -v
```
