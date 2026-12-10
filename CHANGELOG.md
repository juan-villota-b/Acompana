# Changelog

## 1.0.0 — 2026-12-10

### Backend

- Router TF-IDF de 32 clases, el mismo modelo que Eco Android.
- Ollama local para conversación; las acciones críticas siguen determinísticas.
- Multi-orden con protección de números y horas.
- Billetera con efectivo inicial, compras, saldo, historial y reinicio.
- Memoria de la última pregunta, respuesta, gasto o resumen.
- Clima y noticias opcionales con fallback sin conexión.
- Se retiró OCR/Tesseract y la ruta “leer texto”.
- Se retiró llama.cpp/`llama-server`; Ollama se gestiona aparte.

### Web

- Panel de billetera con saldo, gasto e historial.
- Se retiró el botón y el estado de OCR.
- Copia y navegación actualizadas al asistente local.

### Calidad

- 124 tests en verde.
- API de billetera y multi-orden cubierta por pruebas.
- Documentación de arquitectura, setup, modelos y despliegue actualizada.
