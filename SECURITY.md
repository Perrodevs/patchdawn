# Seguridad y privacidad

Usa proyectos de confianza y comienza en **Aislado**. Este modo separa propuestas de escrituras. No equivale a una máquina virtual ni a una barrera contra código malicioso. En **Local**, los archivos pueden cambiar antes de que pasen las pruebas. Usa Git o un respaldo independiente. Un lote se aplica por archivo y puede quedar incompleto si hay una interrupción.

Las pruebas ejecutan código del proyecto en una copia temporal con límites de macOS. El perfil permite lecturas del entorno de ejecución, bibliotecas y algunos directorios del sistema. Se limita la red y la escritura. Si falta `sandbox-exec`, se cancela la ejecución. No uses este mecanismo para analizar proyectos hostiles.

Las conversaciones, fragmentos, propuestas y copias para deshacer se guardan en SQLite bajo `~/.local/share/continuum-code`, sin cifrado propio. La desinstalación los conserva. El historial puede contener texto anterior a una regla de exclusión. Después de excluir contenido sensible inicia `/new` y evita reanudar sesiones que lo incluyan. Las reglas no borran el historial.

El cliente contacta los servidores locales por la interfaz de bucle local. Verifica qué servicio escucha en ese puerto y cómo procesa el modelo tus datos. Los servicios externos son opcionales. Examina cada vista previa antes de aceptar. El filtro de credenciales es heurístico. Nunca pegues secretos, uses una URL de terceros sin verificar ni adjuntes una base de sesiones a un informe.

## Informar de un problema

Evita incluir vulnerabilidades o datos privados en una incidencia pública. Usa la opción de reporte privado de seguridad de GitHub si aparece en el repositorio. Si no está disponible, pide al responsable del proyecto un canal privado antes de compartir detalles. Incluye la versión, el entorno y un ejemplo mínimo con datos inventados. Si expusiste un secreto, revócalo antes de continuar.
