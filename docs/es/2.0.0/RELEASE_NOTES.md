# Continuum Code 2.0.0 para macOS

Un asistente de programación para Terminal con modelos locales de LM Studio y Ollama. Elige un proyecto, trabaja en una copia aislada o autoriza el modo Local. También puedes planear sin editar.

## Primeros pasos

1. Verifica el ZIP con la suma SHA-256 adjunta y descomprímelo. Necesitas Python 3.12 o posterior.
2. Desde la carpeta descomprimida ejecuta los siguientes comandos.

   ~~~sh
   python3 -I install.py
   export PATH="$HOME/.local/bin:$PATH"
   continuum
   ~~~
3. Elige el proyecto con **F**, pulsa **Enter** para empezar en Aislado y usa `/setup` y `/doctor` para comprobar la conexión local.

Para actualizar, cierra las sesiones antes de repetir la instalación. Guarda una copia de tu proyecto y de los datos de Continuum. La guía de instalación del README explica cómo desinstalar sin retirar tus sesiones.

## Qué puedes hacer

- Recuperar conversaciones con `/chats`, buscar mientras escribes y usar Tab para ver propuestas pendientes. Para guardar una tarea entre turnos usa `/pause` seguido de un nombre.
- Coordinar una corrección con `/team`, revisar propuestas y ejecutar pruebas autorizadas en copias temporales. `/parallel` permite combinar dos propuestas compatibles.
- Revisar diferencias con `/diff` y aplicar o deshacer cambios. Una edición externa incompatible bloquea la integración.
- Verificar interacciones web con Chrome local cuando esté disponible. El análisis visual depende del modelo. Comprueba la jugabilidad por separado si la prueba queda incompleta.

## Compatibilidad y límites

La verificación de instalación cubrió macOS y Python 3.12 a 3.15. Se probaron modelos Qwen locales, Python y JavaScript. Para las pruebas de JavaScript hace falta un Node compatible con `--test-isolation=none`. Los proveedores externos son opcionales y se probaron con respuestas simuladas. Las pruebas del navegador y de los modelos se realizaron en la Mac de desarrollo.

MCP permanece experimental. Se simularon permisos y fallos de transporte, sin validación con servidores reales. Consulta `SECURITY.md` antes de ejecutar pruebas o extensiones. Trabaja con proyectos de confianza y conserva tus propias copias.
