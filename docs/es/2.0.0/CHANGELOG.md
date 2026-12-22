# Cambios de Continuum Code

## 2.0.0 · 22 de diciembre de 2026

Versión estable para macOS con LM Studio y Ollama. Incluye coordinación de agentes, sesiones recuperables, revisión de cambios, comprobaciones web, plugins y el selector de conversaciones. Conserva el comportamiento de la candidata 11. MCP sigue experimental, con pruebas simuladas. Los proveedores externos son opcionales.

## 2.0.0-rc.11 · 22 de diciembre de 2026

- /chats abre las conversaciones del proyecto en orden de actividad. Permite buscar mientras escribes, filtrar pendientes con Tab y elegir con las flechas y Enter. Esc conserva la conversación abierta.
- /chats texto inicia con un filtro. En modo simple muestra una lista de sesiones recuperables. Las solicitudes visibles usan las mismas exclusiones que /sessions.
- Se incluye el plan de versiones y una prueba de teclado con sesiones sintéticas.

## 2.0.0-rc.10 · 22 de diciembre de 2026

- `/pause [nombre]` conserva propuestas e historial entre turnos y abre otra conversación en modo aislado. `/rename` permite cambiar el título y `/resume` acepta un nombre o número del proyecto.
- `/sessions` permite consultar páginas anteriores, filtrar pendientes y buscar por nombre o solicitud. Los títulos quedan fuera del historial que se pasa al modelo.
- La sesión y su título se guardan juntos. Si hay un nombre repetido o una revisión más reciente en otra terminal se conserva el trabajo actual. Se mantienen las comprobaciones de conflicto al reanudar.

## 2.0.0-rc.9 · 22 de diciembre de 2026

- En una terminal, Ctrl+C y Esc vuelven a interrumpir aunque el proceso de inicio haya ignorado la señal de cancelación.
- La verificación web prueba hasta tres botones visibles y habilitados, vuelve a cargar la página entre clics e indica los controles restantes. Se detecta un contador inmóvil aunque la etiqueta del botón incluya «+1».
- Cuando Chrome identifica el archivo y la línea del error, se aporta el fragmento cercano de la copia al reintento autorizado.
- Un canvas sin prueba de jugabilidad compatible queda pendiente de revisión manual. El cliente distingue la evidencia de interacción del texto de la página y de la opinión visual del modelo.
- Diagnóstico de errores locales HTTP 400, 429 y 503 sin imprimir el contenido de la respuesta. Se conserva el proveedor elegido.

## 2.0.0-rc.8 · 21 de diciembre de 2026

- Una verificación web fallida pasa a corregir los archivos de la copia. El reintento de creación se reserva para la solicitud inicial. Se puede retomar una propuesta con `/resume` y autorizar su reparación con `/web ruta/index.html`.
- Ante un error de sintaxis, se reconoce un cierre de respuesta sobrante al final de un único script nuevo. En juegos de cuadrícula compatibles se comprueban reposo, flecha y reinicio. Las correcciones se vuelven a probar dentro de las tres rondas autorizadas.
- Si la propuesta completa es un sitio estático en una carpeta nueva y solo hay pruebas de Python en el resto del proyecto, se ofrece verificar el sitio por separado. `/test` conserva el recorrido completo.

## 2.0.0-rc.7 · 21 de diciembre de 2026

- Consola interactiva con infinito morado, entrada inferior, menú filtrable, indicador de actividad y cancelación con Esc. Al cerrar se muestra cómo recuperar la sesión y el uso de tokens disponible.
- El chat prepara las ediciones y comprueba la copia antes de integrarlas. Si cambia una dependencia se invalida el resultado. Los fallos conservan la propuesta para revisión o excepción explícita. En Local se pide permiso para modificar archivos existentes sin pruebas.
- `/batch` identifica las escrituras y pendientes tras una interrupción. `/batch undo` revierte el último lote si no hay conflictos. `/finder` permite mostrar un archivo local con confirmación.
- `/web` prueba páginas estáticas con Chrome y Playwright opcionales, interacción, diagnóstico y reintentos limitados. Se admite una revisión adicional por visión local y una prueba específica de obstáculos en canvas.
- Validación de modelos locales antes del envío, controles sobre las ediciones de una línea con Ollama y recorridos reproducibles para ambos proveedores. El estado sigue siendo de candidata interna.

## 2.0.0-rc.6 · 21 de diciembre de 2026

- `/context resumen` muestra el último resumen local y qué entradas abarca. `/history buscar texto` encuentra los mensajes originales de la sesión y permite abrirlos por número.
- Al compactar se da prioridad al objetivo reciente y al estado de la última ejecución registrada. Las lecturas manuales nuevas se resumen por ruta y línea. El inicio y `/resume` consultan el identificador más reciente sin cargar las últimas veinte conversaciones.
- La búsqueda de pruebas de Python evita importar automáticamente paquetes ajenos a las rutas con archivos `test*.py`. Se corrigió un fallo de descubrimiento reproducido en una copia de pip.
- Para funciones sencillas de Python, `/team` comprueba localmente la cantidad de argumentos de los ejemplos y omite los incompatibles. Esta comprobación no ejecuta el código ni valida el resultado esperado.

## 2.0.0-rc.5 · 21 de diciembre de 2026

- Se corrigió un falso positivo en Python. Una prueba que pasaba en la raíz podía ocultar fallos en subcarpetas sin `__init__.py`. El permiso muestra cuántos archivos `test*.py` incluye la copia. El cliente avisa si el descubrimiento queda incompleto o se omiten todos los casos.
- Las propuestas de equipo comprobadas con versiones anteriores vuelven a mostrar el aviso de verificación pendiente. Repite `/test` al reanudar.
- `/team` separa los argumentos y el resultado esperado de los ejemplos sugeridos. Se comprueba el formato y se descartan grupos inválidos o repetidos. Los ejemplos no se ejecutan.
- Se añadieron dos ejercicios locales reproducibles, uno de 1200 archivos y otro de límites numéricos con cuatro reglas de envío.

## 2.0.0-rc.4 · 21 de diciembre de 2026

- `/team pair` prepara y revisa dos cambios en archivos distintos con el mismo modelo local. Las ocho consultas comparten 90 segundos. Las propuestas se guardan juntas y las pruebas comparan el proyecto original con el conjunto.
- `/apply` avisa si eliges una parte del conjunto o si el proyecto ya no coincide con los textos que pasaron las pruebas. `/test` actualiza la copia de trabajo antes de comprobar una propuesta de equipo.
- Se conserva la lectura de informes anteriores. Las propuestas antiguas sin huella de verificación requieren repetir las pruebas para quitar el aviso.
- Se ajustaron las instrucciones de planificación para revisar los límites numéricos. Las sugerencias pueden ser incorrectas.

## 2.0.0-rc.3 · 21 de diciembre de 2026

- El rol de diseño de pruebas de `/team` recibe solo la ruta y el objetivo para proponer ejemplos sin confundir el código anterior con la especificación.
- `/apply` avisa si la comprobación de equipo falló o quedó pendiente. El aviso se recupera con `/resume` y se actualiza cuando termina una nueva ejecución de `/test`.
- Se añadió un caso de regresión con una propuesta que supera las pruebas iniciales y redondea mal el importe final. Las sugerencias del modelo pueden ser incorrectas incluso cuando las pruebas existentes pasan.

## 2.0.0-rc.2 · 21 de diciembre de 2026

- `/team` coordina cuatro roles con el modelo local. Muestra el plan, un cambio aislado, casos de prueba sugeridos y una revisión con una línea del código propuesto.
- Con permiso separado se ejecutan las pruebas existentes sobre la versión inicial y la propuesta. `/apply` sigue requiriendo confirmación incluso en Local.
- `/team last` recupera el informe guardado, también después de reiniciar y usar `/resume`. Los pasos interrumpidos no se repiten solos.
- Se ajustaron las instrucciones de revisión tras observar que el modelo devolvía código en lugar de un valor. La revisión marca como inválidas las entradas y resultados multilínea o que copien una línea completa de código de más de ocho caracteres.
- Se añadió una comparación interactiva con tres ejercicios en Python y JavaScript. Sigue pendiente la validación en otros equipos y proyectos grandes.

## 2.0.0-rc.1 · 21 de diciembre de 2026

- Se corrigió un caso en el que un cambio aplicado justo antes de una interrupción volvía a aparecer como pendiente tras deshacerlo desde otra sesión. Cada archivo queda asociado a su respaldo y a la revisión que autorizó la escritura.
- `/resume` revisa las escrituras interrumpidas incluso desde una terminal que ya estaba abierta. `/status` muestra el identificador de sesión, los pendientes y las rutas en conflicto. El inicio incluye accesos a `/parallel` y `/status`.
- Al deshacer se comprueba que la sesión y el último respaldo del archivo sigan vigentes. Se bloquean guardados concurrentes durante la integración.
- Se añadió un recorrido interactivo con plugin, habilidad, revisión local, reinicio, pruebas y reversión. Se cubren por separado los cierres forzados y las simulaciones de herramientas bloqueadas y caída del proveedor. La integración con servidores MCP reales queda pendiente en esta candidata.

## 1.6.0 · 21 de diciembre de 2026

- `/parallel` guía dos ediciones independientes con el mismo modelo local. Cada agente recibe un archivo existente y un objetivo, sin historial ni herramientas. Hay un límite compartido de 90 segundos para consultar el modelo.
- Las propuestas se comparan con el texto original. Se combinan reemplazos en líneas distintas, se deduplican resultados idénticos y se muestran las alternativas si el lote entra en conflicto.
- Incluso en Local, la propuesta conjunta queda pendiente hasta confirmar `/apply`. Puedes probarla, pedir una segunda opinión, recuperarla con `/resume` y deshacer por archivo.
- Se comprueban permisos, exclusiones, versión de la sesión y contenido de los archivos antes del envío y al recibir las respuestas. Si falla una tarea se cancela el lote.

## 1.5.1 · 21 de diciembre de 2026

- Una revisión podía citar la fórmula sin dar el resultado. Ahora `/review` solicita la entrada y el resultado previsto por separado. Si falta alguno, el informe queda interrumpido y el cambio sigue pendiente.
- El recorrido de dos modelos comprueba el resultado en su campo específico, además de la línea citada y la reversión del cambio.

## 1.5.0 · 21 de diciembre de 2026

- `/review` permite pedir una segunda opinión sobre un archivo pendiente sin cambiar el modelo del chat. La propuesta identifica el modelo que preparó el cambio incluso después de `/resume`.
- Se muestran los fragmentos propuestos, el objetivo y el destino antes de cada envío. La revisión externa es opcional. Rechazarla conserva la propuesta y el historial.
- El cliente comprueba la línea citada por el revisor, exige un ejemplo y descarta respuestas sobre una propuesta que cambió. Consulta el informe con `/agents last`.
- Si el modelo local solicita una lectura y una edición a la vez, se descarta la edición preliminar. Solo se considera la respuesta posterior a la lectura permitida.

## 1.4.0 · 21 de diciembre de 2026

- `/agents run` coordina dos consultas independientes al mismo modelo local para revisar un archivo y diseñar pruebas. `/agents review` y `/agents tests` permiten elegir solo un rol.
- `/agents pending` revisa una propuesta sin integrarla. Se muestra el alcance antes de confirmar y se comprueba la versión del archivo y la disponibilidad del modelo antes de cada consulta.
- Los roles son de solo lectura en los tres modos. Comparten 90 segundos y se pueden interrumpir con Ctrl+C. `/agents last` muestra el informe completo o parcial en memoria y `/agents clear` lo retira.

## 1.3.0 · 21 de diciembre de 2026

- Plugins JSON locales con API versionada. Cada proyecto conserva su catálogo y el estado de cada extensión. Prueba `/plugin demo` o instala el ejemplo de notas mediante `/plugin install`.
- El cliente verifica los permisos declarados y pide autorización por operación. Admite búsqueda literal, propuestas de reemplazo y revisión de un archivo con el modelo local.
- Los reemplazos requieren revisar e integrar la propuesta incluso en Local. Se pueden recuperar tras reiniciar y deshacer después de aplicar.
- La revisión recibe únicamente la instrucción y el archivo seleccionado, sin historial ni permisos de edición. Se corrigió una solicitud de lectura repetida al separar esta respuesta del flujo de edición.
- `python3 verify.py --skip-mcp` verifica las demás suites y el instalador sin ejecutar pruebas de MCP.

## 1.2.0 · 21 de diciembre de 2026

- Conecta un servidor MCP local de Python con `/mcp connect` o usa el analizador de funciones y clases incluido con `/mcp demo`.
- Revisa el origen, los permisos y los parámetros. Cada lectura requiere confirmación. El cliente bloquea herramientas de escritura en los tres modos.
- Consulta un resultado con el modelo local mediante `/mcp ask` sin agregarlo al historial de edición. Usa `/mcp disconnect` para cerrar el servidor.
- El diagnóstico incluye el estado de MCP. Los fallos del servidor y las cancelaciones durante una llamada conservan la conversación y las propuestas pendientes.

## 1.1.2 · 21 de diciembre de 2026

- Usa `/skills` y `/skill` para revisar, explicar, proponer casos de prueba y corregir. Admite instrucciones personales reutilizables con solo lectura por defecto.
- Puedes revisar una propuesta pendiente sin aprobarla ni descartarla. Se conserva el modo del proyecto al terminar.
- Después de una solicitud de lectura local, el modelo recibe el fragmento y debe responder sin volver a pedirlo.

## 1.1.1 · 21 de diciembre de 2026

- Configura y recuerda un modelo local con `/setup`. Usa `/doctor` para revisar la instalación y el servidor.
- El instalador conserva el intérprete de Python elegido. El ejecutor de pruebas localiza Node fuera del proyecto y cancela las pruebas si falta el entorno restringido.
- Se aplican exclusiones de `.continuumignore` y patrones comunes de `.gitignore`. Se comprueban otra vez antes de escribir. Se rechazan rutas en conflicto por mayúsculas o acentos equivalentes.
- Se añadió una tienda de práctica, guía de contribución, licencia MIT y verificación de instalación desde el ZIP.

## 1.1.0 · 20 de diciembre de 2026

- Creación de archivos y subcarpetas, revisión individual y reversión de archivos nuevos sin cambios posteriores.
- Selector de Aislado, Local o Plan al abrir un proyecto.
- Indicador de uso aproximado, resumen automático de la entrada y consulta con `/context`, `/compact` y `/history`.
- Comprobación de referencias a hojas de estilo y scripts de páginas nuevas.

## 1.0.0 · 20 de diciembre de 2026

- Primera instalación local con selección de proyectos, edición de archivos existentes, historial de SQLite y pruebas de Python y JavaScript en copias temporales.
