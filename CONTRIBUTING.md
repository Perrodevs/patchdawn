# Colaborar con Continuum Code

Para desarrollar necesitas macOS, Python 3.12 o posterior, Git y Node con soporte para `--test-isolation=none`. La aplicación y las pruebas de unidad usan la biblioteca estándar de Python.

1. Crea una rama para un cambio concreto. Incluye una prueba que reproduzca el problema y actualiza el changelog si cambia la experiencia del usuario.
2. Ejecuta `python3 verify.py --skip-mcp` desde la raíz para omitir las pruebas de MCP. La verificación predeterminada incluye esa suite. Usa una cuenta temporal para validar el instalador y no necesita generar respuestas con un modelo. Algunos casos consultan metadatos del servicio local si está disponible.
   Usa `python3 acceptance_chats.py` con pexpect para probar una instalación temporal con 25 sesiones sintéticas, sin inferencia. Verifica búsqueda, teclado, cambio de tamaño, cancelación y recuperación de pendientes.

3. Con un laboratorio temporal y un modelo local disponible, ejecuta `python3 acceptance_terminal.py /ruta/al/laboratorio` y `python3 acceptance_web.py /ruta/al/laboratorio`. El primero necesita pexpect. El segundo requiere el navegador de la guía y autoriza automáticamente las verificaciones de sus propios ejemplos. Para usar Ollama, define `CONTINUUM_TEST_OLLAMA` con el identificador local exacto, incluida su etiqueta. Elimina la variable para volver a LM Studio. La prueba de segunda opinión necesita además un segundo modelo en LM Studio. Usa `CONTINUUM_TEST_DIRECT=1` para repetir las pruebas de terminal, historial, revisión, agentes y paralelo en modo Local. Al reanudar se vuelve a Aislado. Con `python3 acceptance_browser.py` puedes probar la cancelación y el bloqueo de recursos en Chrome sin pedir inferencia. Ejecuta esta prueba sin otros recorridos de navegador simultáneos. Los scripts de aceptación se ejecutan desde el repositorio.
4. Para los recorridos opcionales con Qwen en LM Studio, instala `pexpect` en un entorno de desarrollo. Ejecuta `python3 acceptance.py /ruta/a/un/laboratorio` con una carpeta de pruebas existente. Se usan subcarpetas temporales. El modo `--carrito` requiere un ejercicio adicional externo al repositorio.

   Para validar permisos y recuperación sin arrancar un servidor MCP, ejecuta `python3 -m unittest test_mcp_simulated` además de la verificación con `--skip-mcp`. El transporte es un doble en memoria. Las pruebas de `test_recovery.py` terminan procesos de prueba antes y después de escribir un archivo y durante el registro en SQLite.

   Para comparar el equipo y el chat ejecuta `python3 acceptance_team.py /ruta/a/un/laboratorio` y repite con `--mode solo`. Usa Qwen3.5-9B en LM Studio. Son los mismos tres ejercicios de lectura JSON, precio en JavaScript y tienda en Python. Se mide desde el primer comando hasta que vuelve el prompt con una propuesta probada. Incluye las confirmaciones automáticas, la prueba inicial y la prueba del cambio. La integración y el deshacer se comprueban después. Para reproducir la comparación histórica añade `--mode legacy --binary /ruta/al/ejecutable` únicamente si ya tienes una copia de confianza de la 1.0.0. Cada flujo elige sus propios fragmentos. Una corrida por caso no mide la tasa de aciertos general.

   Para validar dos archivos añade `--mode pair` o `--mode pair-local` a `acceptance_team.py`. El ejercicio corrige el subtotal y la tarifa de envío. Comprueba las dos revisiones, los límites de la tarifa, el pedido completo, la recuperación tras reiniciar, el rechazo de integración parcial y completa, la aplicación y el deshacer por archivo. Al reanudar, el cliente vuelve a Aislado.

   Prueba la continuidad con `python3 acceptance_history.py /ruta/a/un/laboratorio` desde un entorno virtual de confianza con pexpect y pip (probado con pip 26.2.2, Qwen3.5-9B en LM Studio y ventana de 8192 tokens). Usa textos de la instalación de pip en ese entorno y tres pruebas propias. En la copia temporal altera una comparación de fechas, pide una corrección, intercala 90 lecturas de tres archivos y cierra el proceso con la propuesta pendiente. Después comprueba SQLite, recuperación del diff, búsqueda, rechazo, integración, reversión y recuerdo de la primera tarea en Plan. No descarga paquetes ni ejecuta la suite de pip. Una versión distinta del paquete o una ventana mayor pueden requerir adaptar el ejercicio.

   Usa `--mode scale` para repetir el pedido en un proyecto sintético de 1200 archivos. Hay 48 archivos de pruebas, uno en la raíz y el resto en subcarpetas. Deben ejecutarse 50 casos, con tres fallos iniciales y ninguno tras la propuesta. Es una prueba de descubrimiento y recuperación en una estructura repetitiva.

   Ejecuta `python3 acceptance_cases.py` con Qwen3.5-9B en LM Studio para comparar cuatro reglas de envío. Son ocho consultas locales. Se muestran los planes para revisión manual y se comprueban las doce combinaciones de entrada y resultado esperado. Si falta alguna, el programa termina con error. Registra también las corridas incompletas. El script no ejecuta código sugerido.

   Con Qwen3.5-9B en LM Studio, ejecuta `python3 acceptance_integrated.py /ruta/a/un/laboratorio`. El recorrido combina el plugin de calidad, una habilidad de corrección y los subagentes de lectura. Comprueba el fallo inicial, las pruebas en copia, el reinicio, la revisión pendiente, la integración y el deshacer, sin servidores MCP.

   Para probar la edición en paralelo con Qwen3.5-9B cargado en LM Studio, ejecuta `python3 acceptance_parallel.py /ruta/a/un/laboratorio`. Usa una instalación y copias temporales. Comprueba cancelación, conflicto en la misma línea, combinación, pruebas, reinicio, integración y reversión sobre uno y dos archivos. El caso de concurrencia de `test_parallel.py` sincroniza dos procesos de prueba sin llamar al modelo.

   Para probar colaboración entre dos modelos, usa `python3 acceptance_review.py /ruta/a/un/laboratorio` con `qwen/qwen3.5-9b` y `qwen2.5-coder-7b-instruct` disponibles en LM Studio. Trabaja sobre una copia temporal de la tienda. Comprueba la línea citada, el ejemplo de 24 pesos, la integración, las pruebas y el deshacer. Revisa también el razonamiento en la salida. Los adaptadores externos se prueban con respuestas simuladas en `test_review.py`.

   Para comprobar los subagentes con Qwen3.5-9B y LM Studio ejecuta `python3 acceptance_agents.py /ruta/a/un/laboratorio`. Verifica el diagnóstico de la tienda, la propuesta de pruebas, la interrupción en Terminal y la revisión de una propuesta sin integrarla.

   Para probar plugins desde una instalación temporal ejecuta `python3 acceptance_plugins.py /ruta/a/un/laboratorio`. Añade `--qwen` para revisar un archivo con Qwen3.5-9B y LM Studio. El recorrido comprueba la desactivación, la confirmación, la recuperación tras reiniciar y la reversión.

   Para comprobar MCP ejecuta `python3 acceptance_mcp.py /ruta/a/un/laboratorio`. Comprueba el servidor incluido, el bloqueo de escritura y Ctrl+C con un servidor lento. Añade `--qwen` para consultar a Qwen3.5-9B en LM Studio. Los recorridos usan pexpect y carpetas temporales.
4. Genera un paquete local con `python3 package_macos.py`. Desde `dist`, comprueba la integridad con `shasum -a 256 -c SHA256SUMS.txt`.
5. Describe qué cambió, cómo lo probaste y cualquier límite conocido. No adjuntes modelos, credenciales, rutas personales, historiales o registros de uso.

El ejemplo de tienda tiene un fallo deliberado. La batería principal se ejecuta desde la raíz. No corrijas el ejercicio como parte de otro cambio. Para problemas sensibles consulta [SECURITY.md](SECURITY.md).

## Revisión previa a una distribución

- Ejecuta la verificación en las versiones de Python admitidas y en una Mac distinta de la de desarrollo. Prueba también un usuario sin configuración previa.
- Comprueba ambos modos de escritura y la recuperación de una propuesta después de reiniciar.
- Revisa el contenido del ZIP y los permisos de publicación. Generar el ZIP no crea una versión en GitHub.

## Formato de plugins

Usa un archivo JSON UTF-8 de hasta 16 KiB. Este es un ejemplo de revisión de solo lectura.

```json
{
  "api": 1,
  "name": "bordes",
  "version": "1.0.0",
  "permissions": ["read", "local-model"],
  "commands": {
    "revisar": {"type": "review", "prompt": "Propón tres casos límite con entradas y resultados esperados."}
  }
}
```

El nombre del plugin y los de sus comandos empiezan con una letra de la a a la z y admiten minúsculas ASCII, números, guiones y guiones bajos hasta 32 caracteres. La versión usa tres enteros separados por puntos. Declara entre 1 y 12 comandos. Cada comando contiene `type` y los campos de su fila. `permissions` debe coincidir exactamente con la unión de los permisos de todos sus comandos.

| Tipo | Campos | Permisos | Límites |
|---|---|---|---|
| `find` | `terms` | `read` | De 1 a 12 textos literales de hasta 80 caracteres. Distingue mayúsculas y muestra hasta 30 líneas. |
| `replace` | `before`, `after` | `read`, `propose` | Textos distintos y no vacíos de hasta 160 caracteres. Máximo de 500 reemplazos por propuesta y archivo final de hasta 100 000 bytes. |
| `review` | `prompt` | `read`, `local-model` | Instrucción de una línea de hasta 800 caracteres y archivo de hasta 8000 bytes, sujeto al contexto disponible. |

Los textos deben ser imprimibles. No se admiten expresiones regulares como mecanismo de búsqueda, rutas predefinidas, claves adicionales ni permisos implícitos. Consulta [notas.json](examples/plugins/notas.json) para un ejemplo de dos operaciones sin modelo. Puedes probar un manifiesto con `/plugin install`, verlo con `/plugin show nombre` y retirarlo con `/plugin remove nombre`.
