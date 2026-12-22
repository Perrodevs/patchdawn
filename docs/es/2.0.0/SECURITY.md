# Seguridad y privacidad

Usa proyectos de confianza y comienza en **Aislado**. Este modo separa propuestas de escrituras. No equivale a una máquina virtual ni a una barrera contra código malicioso. En **Local** el chat puede integrar automáticamente al superar las pruebas autorizadas. Si no se detectan pruebas puede crear archivos nuevos. Las modificaciones de archivos existentes sin pruebas requieren autorización. Usa Git o un respaldo independiente. Un lote se aplica por archivo y puede quedar incompleto si hay una interrupción.

Las pruebas ejecutan código del proyecto en una copia temporal con límites de macOS. El perfil permite lecturas del entorno de ejecución, bibliotecas y algunos directorios del sistema. Se limita la red y la escritura. Si falta `sandbox-exec`, se cancela la ejecución. No uses este mecanismo para analizar proyectos hostiles.

La verificación web es opcional. El cliente entrega archivos de texto compatibles de la copia a Chrome en un perfil temporal, con el sandbox del navegador, sin el perfil personal y con solicitudes interceptadas. El contenido de la página puede leer otros recursos permitidos de esa misma copia. Abre la carpeta mínima necesaria y revisa sus exclusiones antes de autorizar. Una captura puede contener información sensible. El cliente solo intenta enviarla a un modelo local compatible. No instales un entorno de Playwright ni un navegador de procedencia desconocida.

El permiso de repetición queda ligado a la tarea, página, modelo y pruebas detectadas. Los módulos importados pueden cambiar entre intentos. Al cambiar una dependencia, se vuelve a comprobar el contenido de la copia. La edición concurrente de un destino bloquea la integración. Tratar resultados, opiniones de revisión y resúmenes como datos evita que por sí solos autoricen acciones.

Las conversaciones, fragmentos, propuestas y copias para deshacer se guardan en SQLite bajo `~/.local/share/continuum-code`, sin cifrado propio. La desinstalación los conserva. El historial puede contener texto anterior a una regla de exclusión. Después de excluir contenido sensible inicia `/new` y evita reanudar sesiones que lo incluyan. Las reglas no borran el historial.

Las consultas `/context resumen` y `/history buscar texto` aplican el filtro de posibles secretos a su salida. La búsqueda solo examina el contenido de las entradas originales de la sesión en memoria. Abrir una entrada con `/history número` muestra el original, que puede contener datos sensibles. Evita compartir la pantalla en ese caso.

El cliente contacta los servidores locales por la interfaz de bucle local. Verifica qué servicio escucha en ese puerto y cómo procesa el modelo tus datos. Los servicios externos son opcionales. Examina cada vista previa antes de aceptar. El filtro de credenciales es heurístico. Nunca pegues secretos, uses una URL de terceros sin verificar ni adjuntes una base de sesiones a un informe.

## Recuperación por archivo

Antes de escribir una propuesta, el cliente vincula el intento a la revisión de la sesión. Después registra en una sola transacción de SQLite el respaldo aplicado, la entrada del historial y los pendientes restantes. Otra terminal no puede guardar sobre esa sesión mientras la escritura esté en curso. El archivo en disco y la base de datos son recursos distintos.

Al iniciar o reanudar, el cliente compara el contenido de una escritura interrumpida con el anterior y el propuesto. Si coincide con el nuevo, registra el cambio. Si sigue igual, conserva la propuesta. Si no coincide con ninguno o no se puede comprobar, revisa el conflicto en `/status`. No se repite una escritura al recuperar. Un archivo modificado por otro programa con contenido idéntico al propuesto es indistinguible por esta comparación. Evita editar la misma ruta a la vez desde otros programas. Antes de actualizar, cierra sesiones antiguas y conserva una copia independiente de tu proyecto.

## Equipo local

La autorización de pruebas incluye los archivos `test*.py` de las subcarpetas de la copia, incluso sin `__init__.py`. Importarlos puede ejecutar código. Revisa también esos archivos antes de aceptar. Las sugerencias del modelo se interpretan como datos JSON y nunca se ejecutan. La verificación de equipo de versiones anteriores a rc.5 requiere repetir `/test` para retirar el aviso al integrar.

`/team` presenta las rutas, los objetivos y el modelo antes de pedir permiso. Solo admite modelos locales. Son cuatro consultas consecutivas para un archivo u ocho para dos con `/team pair`. El límite de espera compartido sigue siendo de 90 segundos. El límite de salida solicitado es de 1200 tokens para la edición y 700 por cada otro rol, sujeto a la ventana detectada. El servidor puede seguir procesando una petición tras cancelar. No hay transferencia automática a otro proveedor.

Planificación e implementación reciben el archivo original. Diseño de pruebas recibe la ruta y el objetivo. Revisión recibe fragmentos propuestos. Las respuestas de planificación, diseño de pruebas y revisión se tratan como texto. Cada edición debe reemplazar un fragmento único en su archivo. Las consultas de un archivo no reciben el otro archivo ni su objetivo. Una vez validadas todas las ediciones se guarda una sola propuesta antes del diseño de pruebas y la revisión. La escritura al integrar sigue siendo por archivo. Usa `/diff` si una falla. El último informe persiste en los metadatos de la conversación en SQLite, incluida la cita de código. Las consultas normales del chat pueden incluir el objetivo y el estado resumido. No incluyen los campos privados del informe.

El cuadro de confirmación de las pruebas autoriza la ejecución del código del proyecto y del cambio propuesto en dos copias restringidas. Cada suite tiene hasta 20 segundos por copia. El cliente compara los archivos de texto incluidos antes y después de cada ejecución. Una revisión incompleta y unas pruebas superadas son compatibles. Las pruebas existentes pueden tener cobertura limitada y la salida de cada proceso es texto no confiable. Ni la opinión ni el resultado autorizan la integración. Al terminar con éxito se guarda una huella del contenido y las rutas de los textos probados. Antes de aplicar, el cliente compara esta huella con los textos incluidos en disco más los cambios seleccionados. Avisa de integraciones parciales, diferencias y resultados antiguos sin huella. Si el aviso cambia durante la confirmación, se detiene la integración. Los cambios fuera de la copia, en herramientas o en dependencias externas quedan fuera de esta comparación. Una modificación concurrente posterior a la comprobación todavía puede afectar el resultado.

## Edición en paralelo

`/parallel` inicia dos procesos del cliente tras confirmar las rutas, objetivos y modelo local. Cada consulta incluye el archivo completo asignado, su ruta relativa, su objetivo y las instrucciones fijas del cliente. No se adjuntan otros archivos, el chat ni herramientas. Las copias son de texto en memoria. Los procesos usan los permisos del usuario y no constituyen un entorno aislado del sistema operativo. Comprueba que el servidor local sea de confianza.

Cada tarea admite un reemplazo único como máximo. El cliente solicita hasta 1200 tokens de salida por tarea y limita la espera de ambas a 90 segundos. Si interrumpes el cliente, el servidor podría seguir procesando datos recibidos. No hay reintentos ni cambio de proveedor automáticos. El historial local conserva un resumen de los objetivos, las rutas y el modelo para las propuestas aceptadas en la vista previa.

La detección de conflictos es textual. Dos cambios en líneas distintas pueden ser incompatibles en su comportamiento. Comprueba el resultado con `/diff` y `/test` antes de aceptar. La propuesta se guarda en conjunto. Al aplicar, cada archivo tiene su propio registro de recuperación y su propio `/undo`. Una interrupción durante la escritura puede dejar solo una parte integrada. Revisa `/backups`, `/resume` y `/diff` antes de continuar.

## Segunda opinión

`/review` ofrece una consulta independiente sobre una propuesta pendiente. El revisor recibe las líneas propuestas con hasta dos líneas vecinas a cada lado de cada cambio. Un archivo nuevo puede enviarse completo. No recibe el historial de la sesión, las líneas retiradas ni otros archivos. No tiene herramientas ni autorización para editar. El número de línea de la respuesta se valida contra los fragmentos enviados y la cita se obtiene del código local. La opinión puede ser incompleta, en especial si el cambio elimina código.

El cliente guarda el proveedor y el identificador del modelo de implementación como metadatos de la propuesta en el historial local. Se excluye esa combinación al elegir revisor. Dos identificadores podrían apuntar al mismo modelo. En sesiones antiguas y propuestas de plugins puede faltar el autor. La selección del revisor y la autorización se hacen de nuevo en cada consulta.

Solo la opción **E** del selector de revisión permite elegir un proveedor externo. Se requiere una clave configurada y confirmación de la vista previa para ese destino. La consulta podría generar cargos y quedar en los registros del servicio. Cancelar antes de confirmar evita el envío. Después del envío, Ctrl+C detiene la espera y no puede retirar datos ya enviados. Un rechazo, un error o un tiempo agotado conserva la propuesta local. No se cambia de proveedor automáticamente. El informe se conserva en memoria y puede quedar visible en la terminal.

## Subagentes

`/agents` requiere autorización para cada análisis, incluso en Local. Se muestra qué roles usarán qué archivo y modelo. Enter cancela. Antes de cada envío se comprueban la ruta, las exclusiones, el contenido y el catálogo del servidor local. Se bloquean proveedores externos, identificadores de nube conocidos y entradas que el servidor declare remotas. Verifica que el servicio local sea de confianza y no reenvíe tus datos.

Las respuestas son sugerencias independientes que pueden contener errores. No se interpretan como órdenes ni tienen acceso a herramientas, edición, pruebas o historial del chat. El informe se mantiene en memoria fuera de SQLite. El texto puede quedar visible en Terminal y en registros del servidor. Ctrl+C o el límite de tiempo cierran la espera del cliente e impiden el paso siguiente. El servidor podría seguir procesando una consulta ya enviada.

## Plugins locales

Un manifiesto JSON describe operaciones que implementa el cliente. El cliente no importa módulos de un plugin, no ejecuta scripts ni busca extensiones automáticamente. Solo admite API 1. Rechaza permisos desconocidos, discrepancias entre operaciones y permisos, claves repetidas y propiedades adicionales. La ruta de origen y el contenido del manifiesto se guardan en la base local. No incluyas credenciales ni datos privados.

Revisa cada término, reemplazo e instrucción. Activar una extensión no autoriza lecturas futuras. La revisión envía la instrucción, la ruta relativa y el contenido de un solo archivo al servidor del modelo local. Su respuesta se muestra sin incorporarla al chat ni procesarla como comandos. Las salidas pueden ser incorrectas y el proveedor local puede conservar registros. No se recurre automáticamente a la nube.

Las acciones leen la versión en disco y respetan los filtros de archivos. Los cambios propuestos quedan guardados en SQLite. Desactivar o retirar el plugin impide nuevas llamadas y deja intactas las propuestas anteriores. Usa `/discard` para descartarlas. Ningún plugin dispone de permisos de escritura directa, red arbitraria, shell, instalación de paquetes o acceso a herramientas MCP.

## Servidores MCP

Elige únicamente servidores de confianza y revisa el archivo antes de autorizarlo. El script puede ejecutar código desde el inicio. Continuum copia solo el script seleccionado a una carpeta temporal, ejecuta Python aislado sin paquetes de terceros y limita el tiempo de CPU del proceso a 15 segundos acumulados. No hereda claves del entorno. El perfil experimental de macOS restringe la lectura de contenido al entorno de Python, la carpeta temporal y rutas del sistema. Permite consultar metadatos. Deniega la escritura y la red. Si falta el mecanismo de aislamiento, el cliente cancela la conexión.

`readOnlyHint` es una declaración del servidor y podría ser falsa. Se exige que sea verdadera y que `destructiveHint` esté ausente o sea falso. Cada consulta requiere confirmación. Las descripciones y los resultados son datos externos, incluso cuando parecen instrucciones. Nunca envíes secretos. El servidor puede conservar en memoria los datos autorizados hasta que se desconecte. No se asignan herramientas al modelo ni se permite que el servidor solicite acceso al chat, archivos o proveedores.

`/mcp file` aplica los filtros de rutas, exclusiones y posibles credenciales. `/mcp call` envía los argumentos escritos por ti. Los filtros pueden fallar. El resultado y la respuesta de `/mcp ask` no se agregan al historial SQLite. Pueden seguir visibles en la terminal y el modelo local puede conservar registros. Desconecta antes de consultar datos de otro proyecto.

## Informar de un problema

Evita incluir vulnerabilidades o datos privados en una incidencia pública. Usa la opción de reporte privado de seguridad de GitHub si aparece en el repositorio. Si no está disponible, pide al responsable del proyecto un canal privado antes de compartir detalles. Incluye la versión, el entorno y un ejemplo mínimo con datos inventados. Si expusiste un secreto, revócalo antes de continuar.
