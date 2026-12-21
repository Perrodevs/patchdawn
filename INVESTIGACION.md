# Continuum Code 1.1 · Qué aprender de Codex CLI y Claude Code

## Punto de partida

En la captura se eligió correctamente la edición directa. El obstáculo estaba en la versión 1.0. Su validador exigía una ruta presente en la copia y un fragmento anterior con texto. Una carpeta vacía nunca podía recibir el primer archivo. Además, en la prueba con Qwen hubo una segunda causa independiente. El modelo prometió crear una página y devolvió una lista vacía de cambios. El mensaje del chat por sí solo no prueba que exista un archivo.

En 1.1 el verificador distingue creación y reemplazo. La interfaz muestra qué se escribió y en qué ruta. Una petición explícita de creación con respuesta vacía puede tener un reintento local para pedir el contenido. Una propuesta vacía queda señalada. Si hay archivos pendientes, se pueden revisar y recuperar antes de integrarlos.

## Cómo se investigó

- **Codex CLI 0.179.0 instalado.** Probé el menú en una pseudoterminal independiente en modo de solo lectura. La ventana abierta de Terminal quedó fuera de alcance por la restricción de control de aplicaciones. Observé los accesos iniciales a `/init`, `/status`, `/permissions`, `/model` y `/review`. Probé `/`, `/con`, `/comp` y `/permi`. Los tres filtros mostraron `/config`, `/compact` y `/permissions`. Cerré esa instancia sin enviar una tarea al modelo ni cambiar su configuración. Ver un elemento del menú solo confirma que está disponible.
- **Claude Code.** Revisión de las guías oficiales, sin instalar ni ejecutar el programa. La lista varía según versión y entorno. [Catálogo de Anthropic](https://code.claude.com/docs/en/commands).
- **Continuum Agent de escritorio.** Revisé la copia local 32dc8c1, en particular `docs/AUTO_COMPACT.md`, `docs/WORKSPACE_ENGINE.md` y `src-tauri/src/context_budget.rs`. Separar el historial en disco de los mensajes activos permite resumir sin perder el original. El cliente de terminal implementa su propia versión en Python. La revisión corresponde a esa copia local.

## Comandos que vale la pena conocer

| Necesidad | Codex CLI | Claude Code | Continuum Code 1.1 |
|---|---|---|---|
| Descubrir acciones | `/` y prefijo | `/` y prefijo | `/` y Enter, `/co` y Enter, Tab para completar |
| Elegir modelo | `/model` | `/model`, `/effort` | `/model`, `/provider` |
| Controlar escritura | `/permissions`, `/plan` | `/permissions`, `/plan` | Selector inicial, `/workspace`, `/permissions`, `/plan` |
| Medir contexto | `/status`, `/statusline` | `/context`, `/statusline` | Indicador sobre el cursor, `/context`, `/status` |
| Reducir contexto | `/compact` | `/compact`, `/autocompact` | `/compact` y resumen automático al llenar la entrada |
| Empezar o continuar | `/new`, `/resume`, `/fork` | `/clear`, `/resume`, `/branch` | `/new`, `/sessions`, `/resume`, `/history` |
| Revisar o recuperar | `/diff`, `/review` | `/rewind` | `/git`, `/diff`, `/apply`, `/discard`, `/backups`, `/undo` |
| Instrucciones del proyecto | `/init` para AGENTS.md | `/init`, `/memory` | Prioriza el AGENTS.md raíz en la selección local y lo protege contra ediciones |

La tabla agrupa comandos por finalidad. Sus efectos difieren. Codex muestra el diff de Git, mientras Continuum muestra las propuestas pendientes frente a su copia inicial. Claude permite ramificar una charla y retroceder con puntos de control. El historial de Continuum permite volver a una sesión y deshacer una escritura por archivo. [Comandos de Codex](https://learn.chatgpt.com/docs/developer-commands?surface=cli) · [Comandos de Claude Code](https://code.claude.com/docs/en/commands).

## Decisiones que afectan el uso diario

**Permisos visibles.** Codex permite ajustar la aprobación en la sesión y Claude distingue permisos de herramientas y modo de planificación. En Continuum, Local se refiere al destino de la escritura. El proveedor se elige por separado. El modo aislado mantiene una propuesta en memoria y SQLite hasta que se integre. No crea un worktree de Git. En Plan, aunque el modelo devuelva cambios, el cliente los ignora. Las pruebas piden su propia autorización. [Controles de Codex](https://learn.chatgpt.com/docs/developer-commands?surface=cli) · [Permisos de Claude Code](https://code.claude.com/docs/en/permissions).

**Un porcentaje explicable.** Codex permite configurar el pie con datos de contexto. Claude Code expone el porcentaje de uso en su línea de estado. Continuum muestra una estimación de la siguiente entrada, con instrucciones, fragmentos y conversación activa. El porcentaje puede ser distinto de cero en un chat nuevo. El modelo puede reportar el consumo real de la última solicitud, que se muestra aparte. [Pie de Codex](https://learn.chatgpt.com/docs/developer-commands?surface=cli) · [Línea de estado de Claude Code](https://code.claude.com/docs/en/statusline).

**Cuánto cabe realmente.** LM Studio distingue el máximo admitido de la ventana configurada en la instancia cargada. En esta Mac detecté 8192 tokens. Continuum reserva 3000 para generar la respuesta y 384 de margen. Quedan 4808 para la entrada. Por ejemplo, 1476 de 4808 se muestran como ~30 %. Se consulta la configuración local hasta una vez por minuto y se estiman los tokens con las reglas de segmentación de Qwen cuando están disponibles. Para modelos desconocidos se usa un presupuesto conservador por bytes y una ventana de referencia de 8192 si no se detecta otra. [API de modelos de LM Studio](https://lmstudio.ai/docs/developer/rest/list).

**Qué se conserva al compactar.** Claude Code resume automáticamente al acercarse a su umbral y advierte que pueden perderse instrucciones antiguas. Codex ofrece una acción manual para liberar espacio. En Continuum el 100 % indica que se agotó la entrada útil. Se vuelve a comprobar antes de enviar la tarea. El resumen local selecciona fragmentos de objetivos, restricciones detectadas, avances, rutas y el último fallo. Se guarda junto a los mensajes originales. Las autorizaciones se deciden en el cliente y nunca se recuperan del resumen. Si un mensaje o las restricciones imprescindibles no caben, se detiene el envío y se conserva la conversación. [Contexto en Claude Code](https://code.claude.com/docs/en/how-claude-code-works) · [Compactación en Codex](https://learn.chatgpt.com/docs/developer-commands?surface=cli).

## Prueba rápida reproducible

1. Abre `continuum`, selecciona la carpeta y pulsa Enter en Aislado.
2. Pide «Crea demo/index.html, demo/style.css y demo/app.js con un botón que cambie el fondo».
3. Rechaza la integración inicial. Comprueba `/diff`, luego `/apply`. Revisa los archivos en Finder. En Local aparecen directamente tras la validación.
4. Usa `/context` para ver la reserva. Prueba `/compact` tras varios turnos y recupera el primer mensaje con `/history 1`. Si la conversación es breve, un resumen podría ser más largo y se omite.
5. Para retirar un archivo creado, usa `/undo demo/index.html` y revisa el cambio antes de confirmarlo. Si editaste el archivo después, Continuum conserva tu versión.
