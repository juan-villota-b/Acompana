# Modelos candidatos para la Orange Pi 4A (histórico)

> **Documento histórico.** Esta comparativa se hizo antes de elegir el agente
> actual. La app usa hoy LFM2.5-1.2B-Instruct Q4_0; el catálogo vigente está en
> [`../models.md`](../models.md).

Objetivo original: encontrar un modelo que quepa en **4 GB de RAM**, corra en
**CPU ARM64** y sirva como **agente** (tool calling, JSON, instrucciones,
español).

> Investigación web del 2026-12-06. Tamaños de archivo, no de RAM en uso.
> Ningún modelo se descargó durante esa investigación.

---

## Restricciones que manda el hardware

| Restricción | Valor | Efecto |
|---|---|---|
| RAM total | 3.76 GiB | Techo absoluto |
| RAM libre ahora | 2.2 GiB | Cabe un 1B Q4 con contexto 4K |
| CPU | 8 × A55, sin NPU/GPU usable | Decodificación lenta |
| Disco | 17 GB libres en microSD | Caben pocos GGUF |
| Red | 100 Mbps | Descargas de 1 GB = minutos |
| Contexto útil | 4K–8K | El KV cache crece linealmente |

**Regla práctica:** pesos ≤ 1 GB, contexto ≤ 8K, cuantización Q4_K_M.

---

## Comparativa

| Modelo | Params | Q4_K_M | Q8_0 | Contexto | Tools nativos | Español | Licencia |
|---|---|---|---|---|---|---|---|
| **Qwen3.5 0.8B** | 0.75B + 0.1B vision | ~0.5 GB | 1.0–1.3 GB* | 256K | Sí (+ vision, thinking) | Sí, multilingüe | Apache 2.0 |
| **LFM2.5-1.2B-Instruct** | 1.17B | **731 MB** | 1.25 GB | 32K | Sí | Sí (8 idiomas) | LFM Open v1.0 |
| **Qwen3 0.6B** | 0.6B (0.44B non-emb) | 397–484 MB | 639 MB | 32K | Sí (+ thinking) | Sí, 100+ idiomas | Apache 2.0 |
| **Granite 4.0 1B** | 1B (transformer ~2B real) | ~0.9 GB | 1.56 GB | 128K | Sí, fuerte | Sí | Apache 2.0 |
| **FunctionGemma 270M** | 268M | ~0.2 GB | 301 MB | 32K | Sí, especializado | Limitado | Gemma Terms |

\* El tag `qwen3.5:0.8b` de Ollama es Q8_0 e incluye proyector visual (207 MB) y
drafter MTP (303 MB): por eso pesa 1.2–1.3 GB. El GGUF Q4_K_M de solo texto ronda
0.5 GB.

---

## Ficha por modelo

### 1. Qwen3.5 0.8B — el que pediste

- **Qué es:** el modelo pequeño de la familia Qwen3.5, multimodal (texto + imagen),
  con modo thinking y tool calling.
- **Arquitectura:** híbrida Gated DeltaNet + Gated Attention, 24 capas, hidden 1024,
  vocabulario 248K, contexto nativo 262,144.
- **Tamaño:** 752M en el LM + 101M proyector visual + 275M drafter MTP.
- **Veredicto:** es el más moderno y el de mayor contexto, pero **el tag de Ollama
  no es el adecuado para 4 GB**: Q8_0 + visión + drafter. Para esta placa conviene
  un **GGUF Q4_K_M de solo texto** (~0.5 GB) y contexto 4K–8K.
- **Ojo:** Qwen3.5 requiere Ollama ≥ 0.17.5; en llama.cpp hay que verificar que la
  arquitectura `qwen35` esté soportada por la versión compilada.
- **Uso agente:** tools + JSON; el modo thinking duplica tokens, así que para
  latencia baja conviene `think=false`.
- **Fuentes:** `ollama.com/library/qwen3.5:0.8b`, `huggingface.co/Qwen/Qwen3.5-0.8B`.

### 2. LFM2.5-1.2B-Instruct — el mejor candidato a agente

- **Qué es:** modelo híbrido de Liquid AI diseñado explícitamente para edge.
  16 capas (10 bloques convolucionales dobles + 6 GQA), 32K de contexto.
- **Tamaño:** 731 MB en Q4_K_M; 696 MB en Q4_0 QAD.
- **Benchmarks del fabricante:** IFEval 86.23, IFBench 47.33, BFCLv3 49.12.
  En un benchmark independiente de tool calling (feb-2026), `lfm2.5:1.2b` quedó
  primero con score de agente 0.88 y ~1.47 s de latencia media.
- **Idiomas:** inglés, árabe, chino, francés, alemán, japonés, coreano, **español**.
- **Veredicto:** el que mejor equilibra tamaño, tool calling y velocidad. Es el
  candidato natural para el arnés completo, después de Qwen3.5.
- **Contra:** conocimiento con corte a mediados de 2024; no es bueno para tareas
  intensivas de conocimiento ni programación (según su propia ficha).
- **Fuentes:** `huggingface.co/LiquidAI/LFM2.5-1.2B-Instruct-GGUF`,
  `docs.liquid.ai/lfm/models/lfm25-1.2b-instruct`.

### 3. Qwen3 0.6B — el más liviano con tools nativos

- **Qué es:** el pequeño de la generación Qwen3, con modo thinking/no-thinking.
- **Tamaño:** Q4_K_M 397–484 MB; Q8_0 639 MB.
- **Tool calling:** nativo; en el benchmark independiente de feb-2026 empató en
  primer lugar con score 0.88 y ~3.6 s de latencia media.
- **Veredicto:** la opción de menor huella. Si Qwen3.5 0.8B no cabe o va lento,
  este es el primer reemplazo. Contexto 32K, más que suficiente.
- **Fuentes:** `huggingface.co/Qwen/Qwen3-0.6B-GGUF`, `ollama.com/library/qwen3`.

### 4. Granite 4.0 1B — el de mejor instruction-following de la clase

- **Qué es:** IBM Granite 4.0 Nano, variante transformer (la híbrida Mamba es la
  H-1B). Apache 2.0, 12 idiomas incluido español.
- **Tamaño:** ~0.9 GB en Q4_K_M; 1.56 GB en Q8.
- **Benchmarks del fabricante:** BFCLv3 54.82, IFEval 78.5 (H-1B), MMLU 59.4.
  Es de los mejores de su clase en tool calling e instrucciones.
- **Veredicto:** buena alternativa si el objetivo es obediencia estricta de
  formato. Pesa más que LFM2.5 y Qwen3, y el modelo transformer real ronda 2B,
  así que la decodificación será más lenta.
- **Fuentes:** `huggingface.co/ibm-granite/granite-4.0-1b`,
  `huggingface.co/blog/ibm-granite/granite-4-nano`.

### 5. FunctionGemma 270M — router de herramientas, no chatbot

- **Qué es:** Gemma 3 270M afinado específicamente para function calling.
- **Tamaño:** 301 MB en Q8_0.
- **Veredicto:** cabe de sobra y sería rapidísimo, pero **no es un modelo de
  diálogo**: está pensado para fine-tuning sobre una API concreta. Sirve como
  "controlador de tráfico" que decide qué herramienta llamar y deriva el resto a
  un modelo mayor. Para un agente general, no.
- **Fuentes:** `deepmind.google/models/gemma/functiongemma/`,
  `ollama.com/library/functiongemma:270m`.

---

## Descartados y por qué

| Modelo | Tamaño | Motivo |
|---|---|---|
| Qwen3.5 2B | 2.7–3.1 GB | No cabe con el OS y los contenedores |
| LFM2-2.6B | ~1.6 GB Q4 | Al borde del swap; latencia impredecible |
| Gemma 3 4B | ~2.5 GB Q4 | No cabe |
| SmolLM3-3B | ~1.9 GB Q4 | No cabe con holgura |
| Phi-4-mini 3.8B | ~2.4 GB Q4 | No cabe |

---

## Orden de evaluación recomendado

1. **Qwen3.5 0.8B** (Q4_K_M) — el que pediste; referencia inicial.
2. **LFM2.5-1.2B-Instruct** (Q4_K_M) — probable ganador como agente.
3. **Qwen3 0.6B** (Q4_K_M) — baseline de velocidad y huella mínima.
4. **Granite 4.0 1B** (Q4_K_M) — prueba de instruction following.
5. **FunctionGemma 270M** — solo si se quiere medir el rol de router.

### Presupuesto de RAM por modelo

| Modelo | Pesos | KV 4K | Runtime | Total aprox. | ¿Cabe con 2.2 GiB? |
|---|---|---|---|---|---|
| Qwen3.5 0.8B Q4 | 0.5 GB | 0.1 GB | 0.4 GB | ~1.0 GB | Sí |
| LFM2.5 1.2B Q4 | 0.73 GB | 0.15 GB | 0.4 GB | ~1.3 GB | Sí |
| Qwen3 0.6B Q4 | 0.4 GB | 0.1 GB | 0.4 GB | ~0.9 GB | Sí |
| Granite 4.0 1B Q4 | 0.9 GB | 0.2 GB | 0.5 GB | ~1.6 GB | Al borde |
| FunctionGemma Q8 | 0.3 GB | 0.1 GB | 0.3 GB | ~0.7 GB | Sí |

Los valores de runtime y KV son estimaciones de ingeniería; el arnés los mide.

---

## Runtime: llama.cpp vs Ollama

| Criterio | llama.cpp | Ollama |
|---|---|---|
| Huella | Menor (proceso único) | Mayor (servidor + runner) |
| Control de cuantización | Total (Q4_K_M, Q5, etc.) | Limitado a los tags publicados |
| Modelos Qwen3.5 | GGUF directo | Requiere ≥0.17.5 |
| Instalación | Compilar (falta `cmake`) | Script oficial |
| Estado en la placa | No instalado | **No instalado, no descargado** |

**Recomendación:** llama.cpp para las mediciones finas; Ollama solo como
comparación de facilidad de uso. Ninguno se instaló.

---

## Fuentes consultadas

- Ollama — `https://ollama.com/library/qwen3.5:0.8b`
- Hugging Face — `https://huggingface.co/Qwen/Qwen3.5-0.8B`
- Liquid AI — `https://huggingface.co/LiquidAI/LFM2.5-1.2B-Instruct-GGUF`
- Liquid AI docs — `https://docs.liquid.ai/lfm/models/lfm25-1.2b-instruct`
- Qwen3 0.6B — `https://huggingface.co/Qwen/Qwen3-0.6B-GGUF`
- IBM Granite 4.0 Nano — `https://huggingface.co/blog/ibm-granite/granite-4-nano`
- FunctionGemma — `https://deepmind.google/models/gemma/functiongemma/`
- Benchmark independiente de tool calling (feb-2026) —
  `https://mikeveerman.be/blog/github-2026-02-06-tool-calling-benchmark`
