# Seguridad y privacidad

Usa proyectos de confianza y comienza en **Aislado**. Este modo separa propuestas de escrituras. No equivale a una máquina virtual ni a una barrera contra código malicioso. En **Local**, los archivos pueden cambiar antes de que pasen las pruebas. Usa Git o un respaldo independiente. Un lote se aplica por archivo y puede quedar incompleto si hay una interrupción.

Las pruebas ejecutan código del proyecto en una copia temporal con límites de macOS. El perfil permite lecturas del entorno de ejecución, bibliotecas y algunos directorios del sistema. Se limita la red y la escritura. Si falta `sandbox-exec`, se cancela la ejecución. No uses este mecanismo para analizar proyectos hostiles.

Las conversaciones, fragmentos, propuestas y copias para deshacer se guardan en SQLite bajo `~/.local/share/continuum-code`, sin cifrado propio. La desinstalación los conserva. El historial puede contener texto anterior a una regla de exclusión. Después de excluir contenido sensible inicia `/new` y evita reanudar sesiones que lo incluyan. Las reglas no borran el historial.

El cliente contacta los servidores locales por la interfaz de bucle local. Verifica qué servicio escucha en ese puerto y cómo procesa el modelo tus datos. Los servicios externos son opcionales. Examina cada vista previa antes de aceptar. El filtro de credenciales es heurístico. Nunca pegues secretos, uses una URL de terceros sin verificar ni adjuntes una base de sesiones a un informe.

## Servidores MCP

Elige únicamente servidores de confianza y revisa el archivo antes de autorizarlo. El script puede ejecutar código desde el inicio. Continuum copia solo el script seleccionado a una carpeta temporal, ejecuta Python aislado sin paquetes de terceros y limita el tiempo de CPU del proceso a 15 segundos acumulados. No hereda claves del entorno. El perfil experimental de macOS restringe la lectura de contenido al entorno de Python, la carpeta temporal y rutas del sistema. Permite consultar metadatos. Deniega la escritura y la red. Si falta el mecanismo de aislamiento, el cliente cancela la conexión.

`readOnlyHint` es una declaración del servidor y podría ser falsa. Se exige que sea verdadera y que `destructiveHint` esté ausente o sea falso. Cada consulta requiere confirmación. Las descripciones y los resultados son datos externos, incluso cuando parecen instrucciones. Nunca envíes secretos. El servidor puede conservar en memoria los datos autorizados hasta que se desconecte. No se asignan herramientas al modelo ni se permite que el servidor solicite acceso al chat, archivos o proveedores.

`/mcp file` aplica los filtros de rutas, exclusiones y posibles credenciales. `/mcp call` envía los argumentos escritos por ti. Los filtros pueden fallar. El resultado y la respuesta de `/mcp ask` no se agregan al historial SQLite. Pueden seguir visibles en la terminal y el modelo local puede conservar registros. Desconecta antes de consultar datos de otro proyecto.

## Informar de un problema

Evita incluir vulnerabilidades o datos privados en una incidencia pública. Usa la opción de reporte privado de seguridad de GitHub si aparece en el repositorio. Si no está disponible, pide al responsable del proyecto un canal privado antes de compartir detalles. Incluye la versión, el entorno y un ejemplo mínimo con datos inventados. Si expusiste un secreto, revócalo antes de continuar.
