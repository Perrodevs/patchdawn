(function () {
  "use strict";
  var A = PD.article;
  A("security", "stays", ["Qué se queda contigo", "What stays with you"],
    ["Dónde viven tus chats, qué recuerda y cómo borrarlo.", "Where your chats live, what it remembers and how to erase it."],
    [`
Con un modelo local, tu mensaje viaja de PatchDawn a LM Studio u Ollama dentro de la misma computadora. PatchDawn no tiene cuentas, analíticas ni servidores propios.

{{diagram horizon}}

## Qué guarda {#saved}

| Qué | Dónde |
|---|---|
| Chats, propuestas y copias para deshacer | Una base de datos en \`~/.local/share/continuum-code\` |
| Decisiones del proyecto | La misma base, separadas por carpeta |
| Ajustes | Un archivo en esa carpeta |

La base **no está cifrada**. Quien pueda abrir tu cuenta de usuario puede leerla. Activa FileVault en macOS si compartes o transportas la computadora.

## Cómo borrar {#erase}

- \`/memory forget 2\` borra una decisión guardada.
- \`/memory off\` deja de recordar nuevas.
- PatchDawn ${PD.current} no tiene un comando para borrar un chat suelto. Para eliminar todo el historial, cierra PatchDawn y borra la carpeta de datos. Es definitivo.

## Lo que intenta ocultar {#hide}

Busca contraseñas y claves conocidas antes de guardar o enviar, y las tapa. Es una red de seguridad con agujeros. No pegues secretos confiando en ella.

Para que una carpeta nunca se lea, escribe su nombre en un archivo \`.agentignore\` en la raíz del proyecto.

\`\`\`file .agentignore
private/
*.key
\`\`\`
`, `
With a local model, your message travels from PatchDawn to LM Studio or Ollama inside the same computer. PatchDawn has no accounts, analytics or servers of its own.

{{diagram horizon}}

## What it saves {#saved}

| What | Where |
|---|---|
| Chats, proposals and undo copies | A database in \`~/.local/share/continuum-code\` |
| Project decisions | The same database, separated by folder |
| Settings | A file in that folder |

The database is **not encrypted**. Anyone who can open your user account can read it. Turn on FileVault on macOS if you share or carry the computer.

## How to erase {#erase}

- \`/memory forget 2\` erases a saved decision.
- \`/memory off\` stops remembering new ones.
- PatchDawn ${PD.current} has no command to delete a single chat. To remove the whole history, close PatchDawn and delete the data folder. It is permanent.

## What it tries to hide {#hide}

It looks for passwords and known keys before saving or sending, and covers them. It is a safety net with holes. Do not paste secrets relying on it.

To make sure a folder is never read, write its name in a file called \`.agentignore\` at the root of the project.

\`\`\`file .agentignore
private/
*.key
\`\`\`
`]);

  A("security", "leaves", ["Qué puede salir", "What can leave"],
    ["Las pocas puertas hacia fuera, quién las abre y cómo cerrarlas todas.", "The few doors to the outside, who opens them and how to close them all."],
    [`
| Puerta | Qué sale | Cuándo |
|---|---|---|
| Buscar actualizaciones | Tu dirección de red y un nombre genérico de programa. Ni chats ni versión. | Al abrir \`pd\` |
| Proveedor externo | Tu mensaje y el contexto que te muestra | Solo si eliges uno con \`/provider\` y confirmas cada envío |
| Otra computadora | El encargo y los archivos permitidos | Solo si la registras con \`/nodes\` y confirmas |
| Investigar en la web (12.0) | Las palabras exactas que te muestra, a los sitios que te muestra. Después abre páginas públicas de los resultados. Ni chats ni documentos. | Solo si usas \`/research\` y aceptas |
| Herramienta MCP con red | Lo que le permitiste leer | Solo si la agregas con \`--network\` y confirmas |

En uso normal con un modelo local, la única conexión hacia fuera es la primera.

## Cerrar todas {#close}

\`\`\`pd
/offline on
\`\`\`

Se mantiene en todas las ventanas y después de reiniciar. \`/offline\` intenta conectarse a propósito y te muestra que fue rechazado.

Para omitir solo la búsqueda de actualizaciones, abre el programa así.

\`\`\`term
PATCHDAWN_NO_UPDATE=1 pd
\`\`\`

## Lo que \`/offline\` no controla {#limits}

LM Studio y Ollama son programas aparte. PatchDawn no puede impedir que se conecten. Revisa sus propios ajustes, o desconecta el equipo de la red si necesitas certeza.

\`/privacy\` te dice en cualquier momento a dónde van tus mensajes.
`, `
| Door | What leaves | When |
|---|---|---|
| Checking for updates | Your network address and a generic program name. No chats, no version. | When you open \`pd\` |
| External provider | Your message and the context it shows you | Only if you choose one with \`/provider\` and confirm each request |
| Another computer | The job and the allowed files | Only if you register it with \`/nodes\` and confirm |
| Web research (12.0) | The exact words it shows you, to the sites it shows you. Then it opens public pages from the results. No chats, no documents. | Only if you use \`/research\` and accept |
| MCP tool with network | Whatever you allowed it to read | Only if you add it with \`--network\` and confirm |

In normal use with a local model, the only outside connection is the first one.

## Close them all {#close}

\`\`\`pd
/offline on
\`\`\`

It stays on in every window and after restarting. \`/offline\` tries to connect on purpose and shows you it was refused.

To skip only the update check, open the program like this.

\`\`\`term
PATCHDAWN_NO_UPDATE=1 pd
\`\`\`

## What \`/offline\` does not control {#limits}

LM Studio and Ollama are separate programs. PatchDawn cannot stop them from connecting. Check their own settings, or disconnect the machine from the network if you need certainty.

\`/privacy\` tells you at any time where your messages go.
`]);

  A("security", "tests", ["Cómo se aíslan las pruebas", "How tests are isolated"],
    ["Qué puede y qué no puede hacer el código cuando escribes /test.", "What code can and cannot do when you type /test."],
    [`
Probar significa ejecutar código. Por eso \`/test\` no lo hace en tu carpeta.

1. Copia los archivos de texto del proyecto a una carpeta temporal.
2. Pide al sistema operativo un espacio restringido, sin internet y sin permiso de escribir fuera de la copia.
3. Ejecuta, te muestra el resultado y borra la copia.

En macOS usa \`sandbox-exec\`. En Linux, espacios de nombres del núcleo y un filtro de llamadas. Si el sistema no puede crear ese espacio, la prueba **no se ejecuta**.

## Los límites {#limits}

- No es una máquina virtual. Un fallo del sistema operativo podría romper el aislamiento.
- El código de prueba puede imprimir un resultado falso.
- No hay límite de memoria ni de disco, solo de tiempo.
- \`sandbox-exec\` está marcado como obsoleto por Apple, aunque sigue funcionando.

En pocas palabras, úsalo con proyectos en los que confías.

## Más separación {#container}

Si tienes la herramienta \`container\` de Apple, \`/container use\` ejecuta las pruebas en una máquina Linux sin red y de solo lectura. Es opcional y tú descargas la imagen.
`, `
Testing means running code. That is why \`/test\` does not do it in your folder.

1. It copies the project’s text files to a temporary folder.
2. It asks the operating system for a restricted space, with no internet and no permission to write outside the copy.
3. It runs, shows the result and deletes the copy.

On macOS it uses \`sandbox-exec\`. On Linux, kernel namespaces and a system call filter. If the system cannot create that space, the test **does not run**.

## The limits {#limits}

- It is not a virtual machine. A flaw in the operating system could break the isolation.
- Test code can print a false result.
- There is no limit on memory or disk, only on time.
- Apple marks \`sandbox-exec\` as deprecated, although it still works.

In short, use it with projects you trust.

## More separation {#container}

If you have Apple’s \`container\` tool, \`/container use\` runs tests in a Linux machine with no network and a read-only system. It is optional and you download the image.
`]);

  A("security", "honest", ["Lo que aún no se ha comprobado", "What has not been verified yet"],
    ["Límites conocidos, dichos claramente.", "Known limits, stated plainly."],
    [`
Una guía honesta también dice qué falta.

- **Sin revisión externa.** La auditoría de seguridad fue interna. Ninguna persona ajena la ha revisado.
- **Sin firma del autor.** La actualización comprueba que la descarga llegó completa. Esa suma la entrega el mismo sitio que el archivo, así que no prueba quién la hizo.
- **Editores.** \`patchdawn acp\` sigue el esquema oficial, pero no se ha probado con un editor real.
- **Varias computadoras.** \`/fleet share\` se probó con varios servidores en una sola Mac.
- **Una noche completa.** \`/away\` se probó con colas cortas y cierres forzados.
- **Linux.** Debian 13 y Alpine 3.25 en ARM, dentro de máquinas virtuales. No en equipos con x86-64 ni en otras distribuciones.
- **Investigación.** Brave y Reddit solo se probaron con respuestas inventadas. Los modelos pequeños a veces leen mal una cita.
- **Personas principiantes.** Nadie ajeno al proyecto ha seguido estas lecciones todavía.

El detalle técnico está en [SECURITY.md](doc:../SECURITY.md) y en la [auditoría interna](doc:security-review.md), ambos en inglés.
`, `
An honest guide also says what is missing.

- **No outside review.** The security audit was internal. Nobody outside the project has reviewed it.
- **No publisher signature.** The updater checks that the download arrived complete. The checksum comes from the same site as the file, so it does not prove who made it.
- **Editors.** \`patchdawn acp\` follows the official schema, but has not been tried with a real editor.
- **Several computers.** \`/fleet share\` was tested with several servers on one Mac.
- **A whole night.** \`/away\` was tested with short queues and forced shutdowns.
- **Linux.** Debian 13 and Alpine 3.25 on ARM, inside virtual machines. Not on x86-64 machines or other distributions.
- **Research.** Brave and Reddit were tested only with invented replies. Small models sometimes misread a quote.
- **Beginners.** Nobody outside the project has followed these lessons yet.

The technical detail is in [SECURITY.md](doc:../SECURITY.md) and the [internal audit](doc:security-review.md).
`]);
})();
