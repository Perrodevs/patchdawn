# Continuum Code 1.0.0

Agente de programación interactivo para macOS. Escribe `continuum` en Terminal. Enter abre el proyecto favorito si está configurado. F abre el selector de Finder y 2 usa la carpeta actual cuando es válida. La interfaz rechaza tareas por argumentos y tuberías.

## Primer recorrido

1. En una carpeta de confianza, usa `/status`, `/files` y `/test`. La ejecución pide permiso.
2. Escribe «Encuentra el error, corrígelo y verifica el resultado». Continuum muestra los archivos leídos, la explicación, las diferencias y el resultado de las pruebas. Puede proponer hasta ocho reemplazos en archivos existentes por intento. Tras un fallo puede reintentar hasta completar tres intentos por tarea.
3. El modo inicial es **aislado**. Responde N a la integración si quieres revisar después. Usa `/diff`, `/apply` o `/discard`, opcionalmente seguidos de un nombre de archivo relativo. `/test` verifica la propuesta pendiente o, si no hay ninguna, el estado actual del proyecto.
4. `/exit` termina. Al volver, `/resume` recupera la última conversación guardada en esa carpeta. Con `/sessions` puedes elegir otra mediante `/resume 3`. `/history` muestra el índice y `/history 2` recupera la entrada completa.
5. `/backups` lista cambios aplicados. `/undo` deshace el último archivo y `/undo ruta` el más reciente en ese archivo, incluso después de salir. Revisa el diff antes de confirmar. Los cambios manuales en otras líneas suelen conservarse. Si una línea se solapa o es ambigua, resuelve el conflicto manualmente.

`/plan` deshabilita la edición. `/workspace` permite optar por modo directo, que escribe **antes de verificar**, o volver a aislado. Al usar `/new` o `/resume` se restablecen el modo aislado y LM Studio. `/project` cambia de carpeta. `/git` consulta el estado sin modificar el índice. Tab completa, las flechas recorren el historial de entrada y Ctrl+C cancela la operación en curso. Si hubo escrituras, consulta `/backups`. `/help` lista las opciones.

## Modelos y datos

- **LM Studio** en 127.0.0.1, puerto 1234, con `qwen/qwen3.5-9b`. En esta Mac se probó con contexto de 8192. Si está detenido se puede iniciar con `lms server start --bind 127.0.0.1 --port 1234`. Usa `/model` para ver los modelos. No hay cambio automático a la nube.
- **Ollama** en 127.0.0.1, puerto 11434. Adaptador experimental. El modelo instalado SmolLM2 de 135M no resolvió de forma fiable el caso de suma. Conviene usar Qwen en LM Studio.
- **Externos opcionales** mediante `/provider`. Los adaptadores se probaron con respuestas simuladas. Se leen `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY` u `OPENROUTER_API_KEY` del entorno. Para otro servicio configura `CONTINUUM_API_URL` con la URL HTTPS completa de chat y `CONTINUUM_API_KEY`. El modelo debe producir el JSON solicitado. Revisa destino y contenido antes de cada envío. Cancelar devuelve la sesión a LM Studio. No pegues credenciales en la conversación.
- La selección automática de fragmentos se limita a proveedores locales. Los mensajes anteriores pueden incluir código, pruebas y cambios. `/read archivo [línea]` agrega un fragmento al historial. El historial se compacta para el modelo con un presupuesto conservador de bytes, conservando restricciones detectadas, el último fallo y entradas recientes. Puede omitir detalles. Si no caben los datos prioritarios se cancela la solicitud.
- SQLite conserva conversaciones, propuestas y respaldos en `~/.local/share/continuum-code/`, con acceso restringido al usuario y **sin cifrado propio**. El archivo opcional `project.txt` de ese directorio contiene la ruta local favorita. Los filtros de secretos son heurísticos. No uses proyectos con secretos sensibles o código no confiable.

## Límites de esta versión

Solo edita archivos UTF-8 admitidos de hasta 100 KB. Omite carpetas ocultas, dependencias, enlaces y posibles secretos. Máximo de 1500 archivos y 8 millones de caracteres. No crea archivos, instala paquetes ni ejecuta órdenes de shell del modelo. Pruebas compatibles con `unittest discover` y `node --test` para nombres reconocidos, sin dependencias externas. La aplicación pide autorización por tarea. Cada suite usa una copia temporal con `sandbox-exec`, límite de 20 segundos, red y escritura restringidas. Conserva el final de la salida. El aislamiento es experimental y no protege contra todos los proyectos hostiles.

Las escrituras se validan y sustituyen archivo por archivo. Una interrupción puede dejar aplicado solo un subconjunto. Al reabrir se comprueba el contenido sin repetir una escritura incierta. No edites simultáneamente el mismo archivo con otra herramienta. Conserva un respaldo independiente y revisa los diffs. Los cambios de modelo, los permisos y las tareas en ejecución no se reactivan automáticamente.

## Instalación local y pruebas

En una Mac con Python 3.12 o posterior en PATH, ejecuta `python3 install.py` para construir o actualizar el ejecutable autocontenido en `~/.local/bin/continuum`. El directorio debe estar en PATH. Requiere Python en ejecución y no necesita paquetes de pip. `python3 install.py --remove` retira el comando y conserva los datos. Se verificó en Apple Silicon con Python 3.15.2 y Node 26.13.0 de Homebrew. Otras versiones no se han validado.

`python3 -m unittest -q` ejecuta la batería local con el comando instalado, Git y Node disponibles. Para pruebas interactivas con Qwen y pexpect usa `.venv/bin/python smoke.py` y `.venv/bin/python acceptance.py /ruta/de/pruebas`. Esta última instala una copia temporal, reproduce fallos en Python y JavaScript, comprueba ambos modos y retira la copia. El parámetro opcional `--carrito` del evaluador añade el ejercicio ubicado en el directorio padre del laboratorio.
