# Continuum Code 1.0.0 · Prueba local del 20 de diciembre de 2026

Mac arm64 con macOS 27.0, Python 3.15.2 y Node 26.13.0. Modelo qwen/qwen3.5-9b en LM Studio local. Sin publicación.

## Recorridos de aceptación

Se instaló el paquete en un directorio temporal. Cada recorrido comenzó con una prueba fallida, verificó el parche en una copia, volvió a ejecutar las pruebas después de integrarlo, cerró la aplicación y deshizo la edición conservando una línea manual posterior. El modo aislado incluyó rechazo inicial, reinstalación y recuperación de la propuesta. Las seis ejecuciones finales pasaron. La desinstalación conservó la base de datos.

| Caso | Modo | Tiempo total | Intentos | Pico acumulado de procesos hijos |
|---|---|---:|---:|---:|
| python | aislado | 4.65 s | 1 | 27.9 MiB |
| python | directo | 4.09 s | 1 | 27.9 MiB |
| javascript | aislado | 5.03 s | 1 | 46.4 MiB |
| javascript | directo | 3.88 s | 1 | 46.4 MiB |
| carrito | aislado | 6.08 s | 1 | 46.4 MiB |
| carrito | directo | 5.31 s | 1 | 46.4 MiB |

El pico es el máximo observado hasta cada fila, medido por getrusage. Excluye el servidor de inferencia. Son ejercicios pequeños. Los contextos incluyeron código, pruebas y, cuando existía, AGENTS.md. El carrito incluyó además README.md. La evaluación de JSON usa resultados sobre objetos y listas porque un primer criterio textual rechazaba una solución válida con StringIO.

## Comprobaciones adicionales

- 37 pruebas automatizadas pasaron. Incluyen migración de una base de prueba, terminación abrupta entre escritura y confirmación de SQLite, conflictos externos y restricciones de la copia. Los reintentos y la negativa a ejecutar pruebas se comprobaron con respuestas de modelo simuladas.
- El comando instalado pasó una prueba de suma con Qwen y otra con dos módulos de operaciones en los que se integró solo uno. Se comprobaron el arranque por Enter, Tab, Ctrl+C y la salida en una pseudoterminal.
- Se consultó Ollama local. SmolLM2 de 135M produjo una respuesta incompleta y después una lectura inválida. Se rechazaron. Los servicios comerciales se evaluaron con respuestas simuladas y secretos ficticios. No se usaron cuentas comerciales.
- Las pruebas cubren esta Mac. Quedan fuera una instalación en otra Mac, la validación con tráfico comercial real y las pruebas prolongadas con proyectos grandes. El ejercicio del escritorio se deja con un fallo intencional.
