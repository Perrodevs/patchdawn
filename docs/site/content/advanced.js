(function () {
  "use strict";
  var A = PD.article;
  A("advanced", "plans", ["Planes y trabajo sin supervisión", "Plans and unattended work"],
    ["Divide un objetivo, avanza paso a paso y deja la computadora trabajando.", "Split a goal, move step by step and leave the computer working."],
    [`
## Escribe un plan {#write}

\`/goal new\` te pide los pasos. \`/goal draft\` le pide un borrador al modelo. Cada paso puede nombrar archivos y depender de otro.

\`\`\`real
Goal 1 · draft · Add a discount to the store
No standing permissions · calls 0/12
  1. [ready] Add discounted(total, percent) to store.py. It returns the total minus the percentage.
     Files · store.py
  2. [blocked] Reject a percent below 0 or above 100 in discounted
     Files · store.py
     Depends on · 1
\`\`\`

\`\`\`pd
/goal accept 1
/goal next 1
\`\`\`

Aceptar no ejecuta nada. \`/goal next\` hace un solo paso y te muestra el resultado.

## Déjalo solo {#away}

\`\`\`pd
/away add 1
/away start 8 calls=200 battery=30
\`\`\`

Avanza hasta que pasen 8 horas, 200 llamadas al modelo o la batería baje al 30 %. Cada paso se prueba en una copia.

Al volver, \`/away\` resume y \`/away review\` enseña cada cambio. **Nada se escribe antes de esa revisión.** Cerrar la tapa de una laptop lo pausa.

En nuestra grabación, el modelo terminó un paso y en el segundo contestó que no había cambios que hacer. PatchDawn se detuvo y pidió ayuda.

\`\`\`real
  Plan 1 · Add a discount to the store · needs you · 1/2 steps · 3 calls · 0 min
    Step 2 · The model proposed no changes.
\`\`\`
`, `
## Write a plan {#write}

\`/goal new\` asks you for the steps. \`/goal draft\` asks the model for a draft. Each step can name files and depend on another.

\`\`\`real
Goal 1 · draft · Add a discount to the store
No standing permissions · calls 0/12
  1. [ready] Add discounted(total, percent) to store.py. It returns the total minus the percentage.
     Files · store.py
  2. [blocked] Reject a percent below 0 or above 100 in discounted
     Files · store.py
     Depends on · 1
\`\`\`

\`\`\`pd
/goal accept 1
/goal next 1
\`\`\`

Accepting runs nothing. \`/goal next\` does a single step and shows you the result.

## Leave it alone {#away}

\`\`\`pd
/away add 1
/away start 8 calls=200 battery=30
\`\`\`

It continues until 8 hours pass, 200 model calls are used or the battery drops to 30%. Each step is tested in a copy.

When you return, \`/away\` summarizes and \`/away review\` shows each change. **Nothing is written before that review.** Closing a laptop lid pauses it.

In our recording, the model finished one step and on the second replied that there was nothing to change. PatchDawn stopped and asked for help.

\`\`\`real
  Plan 1 · Add a discount to the store · needs you · 1/2 steps · 3 calls · 0 min
    Step 2 · The model proposed no changes.
\`\`\`
`]);

  A("advanced", "agents", ["Varios ayudantes", "Several helpers"],
    ["Reparte planear, editar, probar y revisar entre consultas distintas.", "Split planning, editing, testing and reviewing between separate requests."],
    [`
Un «agente» aquí es una consulta al modelo con un papel concreto. No tiene acceso libre a la computadora.

| Comando | Qué hace |
|---|---|
| \`/agents run store.py\` | Un revisor y un diseñador de pruebas leen el archivo |
| \`/team store.py \\| objetivo\` | Planea, edita, sugiere pruebas y revisa |
| \`/parallel\` | Dos cambios en archivos o partes distintas |
| \`/fleet add\` | Una cola con siete papeles y dependencias |

\`\`\`pd
/team store.py | Multiply price by quantity. For 8 and 3 return 24.
\`\`\`

Todos terminan en una propuesta que revisas con \`/diff\`.

:::note Más ayudantes no garantiza mejor resultado
Usan el mismo modelo, salvo que cambies uno con \`/route\`. Pueden repetir el mismo error. Da siempre un ejemplo numérico y ejecuta \`/test\`.
:::

La cola completa se explica en [fleet.md](doc:fleet.md), en inglés.
`, `
An “agent” here is a request to the model with a specific role. It has no free access to the computer.

| Command | What it does |
|---|---|
| \`/agents run store.py\` | A reviewer and a test designer read the file |
| \`/team store.py \\| goal\` | Plans, edits, suggests tests and reviews |
| \`/parallel\` | Two changes in different files or parts |
| \`/fleet add\` | A queue with seven roles and dependencies |

\`\`\`pd
/team store.py | Multiply price by quantity. For 8 and 3 return 24.
\`\`\`

They all end in a proposal you review with \`/diff\`.

:::note More helpers do not guarantee a better result
They use the same model unless you change one with \`/route\`. They can repeat the same mistake. Always give a numeric example and run \`/test\`.
:::

The full queue is explained in [fleet.md](doc:fleet.md).
`]);

  A("advanced", "projects", ["Varios proyectos a la vez", "Several projects at once"],
    ["Conecta una web con su API sin mezclar permisos ni recuerdos.", "Connect a site with its API without mixing permissions or memories."],
    [`
\`\`\`pd
/workspace add api
/workspace depends home api
/workspace graph
\`\`\`

\`home\` es la carpeta que abriste. Cada proyecto conserva sus permisos, su memoria y sus chats. Declarar que uno depende del otro solo decide el orden de los cambios. No comparte datos.

## Cambiar dos proyectos con una revisión {#plan}

1. \`/workspace access api edit\` permite proponer cambios ahí.
2. \`/workspace switch api\` y \`/workspace stage …\` prepara una propuesta.
3. \`/workspace check 1\` compara lo pendiente con lo que hay en disco.
4. \`/workspace apply-verified 1\` exige pruebas aprobadas en todos y confirma carpeta por carpeta.

La secuencia completa y cómo recuperarse de una interrupción están en [workspaces.md](doc:workspaces.md), en inglés.
`, `
\`\`\`pd
/workspace add api
/workspace depends home api
/workspace graph
\`\`\`

\`home\` is the folder you opened. Each project keeps its own permissions, memory and chats. Declaring that one depends on another only decides the order of changes. It shares no data.

## Change two projects with one review {#plan}

1. \`/workspace access api edit\` allows proposals there.
2. \`/workspace switch api\` and \`/workspace stage …\` prepare a proposal.
3. \`/workspace check 1\` compares what is pending with what is on disk.
4. \`/workspace apply-verified 1\` requires passing tests in all of them and confirms folder by folder.

The full sequence and how to recover from an interruption are in [workspaces.md](doc:workspaces.md).
`]);

  A("advanced", "nodes", ["Usar el modelo de otra computadora", "Use a model on another computer"],
    ["Un equipo potente ejecuta el modelo y tú escribes desde tu laptop.", "A powerful machine runs the model and you type from your laptop."],
    [`
Un **nodo** es un servidor de modelos que tú registras. Debe hablar el protocolo compatible con OpenAI, como LM Studio, Ollama o llama.cpp.

\`\`\`pd
/nodes add studio http://127.0.0.1:1234/v1
/nodes status studio
/nodes connect studio
\`\`\`

- Tus mensajes viajan a ese equipo. PatchDawn te enseña cuáles antes de enviar.
- Usa HTTPS o un túnel SSH. Nunca pegues una clave en el comando. Guárdala en una variable que empiece con \`CONTINUUM_NODE_\`.
- El modelo remoto no recibe archivos ni decisiones del proyecto de forma automática.

Hay una guía para preparar un [servidor Linux](doc:linux-node.md) y otra con todas las opciones de [nodos](doc:nodes.md), en inglés.

## Repartir trabajos {#share}

\`/fleet allow src\` da permiso a un equipo para una carpeta. \`/fleet allow\`, sin nada más, renueva los que caducaron. \`/fleet share\` reparte la cola. \`/fleet data\` muestra qué recibió cada uno. Se comprobó con varios servidores en una sola Mac, todavía no entre computadoras separadas.
`, `
A **node** is a model server you register. It must speak the OpenAI-compatible protocol, as LM Studio, Ollama or llama.cpp do.

\`\`\`pd
/nodes add studio http://127.0.0.1:1234/v1
/nodes status studio
/nodes connect studio
\`\`\`

- Your messages travel to that machine. PatchDawn shows you which before sending.
- Use HTTPS or an SSH tunnel. Never paste a key into the command. Keep it in a variable starting with \`CONTINUUM_NODE_\`.
- The remote model does not receive project files or decisions automatically.

There is a guide to prepare a [Linux server](doc:linux-node.md) and another with every [node](doc:nodes.md) option.

## Share out jobs {#share}

\`/fleet allow src\` gives a machine permission for a folder. \`/fleet allow\` alone renews the ones that expired. \`/fleet share\` hands out the queue. \`/fleet data\` shows what each one received. This was checked with several servers on one Mac, not yet between separate computers.
`]);

  A("advanced", "extend", ["Extensiones", "Extensions"],
    ["Habilidades, complementos, servidores MCP y ganchos.", "Skills, plugins, MCP servers and hooks."],
    [`
Son cuatro formas de ampliar PatchDawn. Se diferencian por lo que pueden hacer.

| | Qué es | Puede ejecutar código |
|---|---|---|
| **Habilidad** | Instrucciones en un archivo \`SKILL.md\` | Solo sus scripts, con \`/skill run\` y tu permiso cada vez |
| **Complemento** | Un JSON con buscar, reemplazar o preguntar | No |
| **Servidor MCP** | Un programa externo con herramientas | Sí, con los accesos que le des |
| **Gancho** | Un comando tuyo que corre después de aplicar | Sí, en una copia sin internet |

## Habilidades {#skills}

PatchDawn busca carpetas en \`.agents/skills\`, \`.claude/skills\` y \`.github/skills\` del proyecto, y en las dos primeras de tu carpeta personal. La primera vez te muestra todo el contenido. Si cambia un archivo, vuelve a preguntar.

## Servidores MCP {#mcp}

\`\`\`pd
/mcp add notes --read ./docs -- notes-server
\`\`\`

En el ejemplo, \`notes-server\` es un programa que ya instalaste. Empieza sin acceso a nada más que \`./docs\`. No se aceptan lanzadores que descargan código, como \`npx\`. Es una función experimental.

## Ganchos {#hooks}

\`\`\`pd
/hook add ruff format {files}
\`\`\`

Después de cada \`/apply\` da formato a los archivos en una copia y te muestra el resultado.
`, `
There are four ways to extend PatchDawn. They differ in what they can do.

| | What it is | Can it run code |
|---|---|---|
| **Skill** | Instructions in a \`SKILL.md\` file | Only its scripts, with \`/skill run\` and your permission each time |
| **Plugin** | A JSON file to find, replace or ask | No |
| **MCP server** | An external program with tools | Yes, with the access you give it |
| **Hook** | Your own command that runs after applying | Yes, in a copy with no internet |

## Skills {#skills}

PatchDawn looks for folders in the project’s \`.agents/skills\`, \`.claude/skills\` and \`.github/skills\`, and in the first two of your home folder. The first time it shows you everything inside. If a file changes, it asks again.

## MCP servers {#mcp}

\`\`\`pd
/mcp add notes --read ./docs -- notes-server
\`\`\`

In the example, \`notes-server\` is a program you already installed. It starts with access to nothing but \`./docs\`. Launchers that download code, such as \`npx\`, are refused. This feature is experimental.

## Hooks {#hooks}

\`\`\`pd
/hook add ruff format {files}
\`\`\`

After each \`/apply\` it formats the files in a copy and shows you the result.
`]);

  A("advanced", "rules", ["Reglas y memoria del proyecto", "Project rules and memory"],
    ["Explica una vez cómo se trabaja en tu proyecto.", "Explain once how work is done in your project."],
    [`
## AGENTS.md {#agents}

Un archivo de texto en la raíz del proyecto con indicaciones permanentes. Este es el de la tienda de práctica.

\`\`\`file AGENTS.md
# Practice store

Multiply the unit price by the quantity to compute the purchase total. Both inputs must be nonnegative integers. Preserve validation. Edit only store.py and use the supplied tests to verify the change.
\`\`\`

PatchDawn lo enseña y pregunta antes de usarlo. Puede haber uno por carpeta. Las reglas orientan, no conceden permisos. Revísalas con \`/rules\`.

## Decisiones {#memory}

\`\`\`pd
/memory remember database = SQLite
\`\`\`

Las decisiones aparecen en los chats nuevos del mismo proyecto cuando vienen al caso. Si dos se contradicen, \`/memory conflicts\` las muestra y tú eliges.

## Archivos que no debe leer {#ignore}

Escribe carpetas o patrones en \`.agentignore\`. También respeta \`.gitignore\`.
`, `
## AGENTS.md {#agents}

A text file at the root of the project with permanent instructions. This is the one in the practice store.

\`\`\`file AGENTS.md
# Practice store

Multiply the unit price by the quantity to compute the purchase total. Both inputs must be nonnegative integers. Preserve validation. Edit only store.py and use the supplied tests to verify the change.
\`\`\`

PatchDawn shows it and asks before using it. There can be one per folder. Rules guide, they do not grant permissions. Review them with \`/rules\`.

## Decisions {#memory}

\`\`\`pd
/memory remember database = SQLite
\`\`\`

Decisions appear in new chats of the same project when they are relevant. If two contradict each other, \`/memory conflicts\` shows them and you choose.

## Files it must not read {#ignore}

Write folders or patterns in \`.agentignore\`. It also respects \`.gitignore\`.
`]);

  A("advanced", "platforms", ["Linux, editores y contenedores", "Linux, editors and containers"],
    ["Otras formas de ejecutar PatchDawn y sus límites.", "Other ways to run PatchDawn and their limits."],
    [`
## Linux {#linux}

Necesita Linux 5.12 o posterior, Python 3.12 a 3.15 y espacios de nombres sin privilegios. Sin ellos las pruebas no se ejecutan. El buscador de actualizaciones y \`/finder\` son solo para macOS. Actualiza con \`install.py\`.

Se comprobó en Debian 13 y Alpine 3.25 sobre ARM, en máquinas virtuales.

## Editores {#editors}

\`patchdawn acp\` habla el [Agent Client Protocol](https://agentclientprotocol.com). En un editor que acepte agentes ACP propios, pon como comando la ruta completa y \`acp\` como argumento.

\`\`\`term
which patchdawn
\`\`\`

Cada edición y prueba se aprueba en el editor. Los mensajes siguen el esquema oficial, pero todavía no se ha probado con un editor real.

## Contenedor {#container}

Con la herramienta [container](https://github.com/apple/container) de Apple instalada:

\`\`\`term
container system start
container image pull python:3.14-slim
\`\`\`
\`\`\`pd
/container use python:3.14-slim
\`\`\`

Las pruebas corren en una máquina Linux pequeña, sin internet. Tú descargas la imagen. \`/container off\` vuelve al método normal.
`, `
## Linux {#linux}

It needs Linux 5.12 or later, Python 3.12 to 3.15 and unprivileged namespaces. Without them tests do not run. The update check and \`/finder\` are for macOS only. Update with \`install.py\`.

It was checked on Debian 13 and Alpine 3.25 on ARM, in virtual machines.

## Editors {#editors}

\`patchdawn acp\` speaks the [Agent Client Protocol](https://agentclientprotocol.com). In an editor that accepts custom ACP agents, use the full path as the command and \`acp\` as its argument.

\`\`\`term
which patchdawn
\`\`\`

Every edit and test is approved in the editor. The messages follow the official schema, but it has not been tried with a real editor yet.

## Container {#container}

With Apple’s [container](https://github.com/apple/container) tool installed:

\`\`\`term
container system start
container image pull python:3.14-slim
\`\`\`
\`\`\`pd
/container use python:3.14-slim
\`\`\`

Tests run in a small Linux machine with no internet. You download the image. \`/container off\` returns to the normal method.
`]);

  A("advanced", "data", ["Datos, variables y respaldo", "Data, variables and backup"],
    ["Dónde está todo y cómo moverlo.", "Where everything is and how to move it."],
    [`
| Ruta | Contenido |
|---|---|
| \`~/.local/bin/patchdawn\` | El programa |
| \`~/.local/share/continuum-code/\` | Chats, copias, memoria y ajustes |

## Respaldar {#backup}

Cierra PatchDawn y copia la carpeta de datos completa. Contiene tus conversaciones, así que guárdala en un lugar privado.

## Variables {#variables}

Se escriben antes de \`pd\` y duran esa sesión.

| Variable | Efecto |
|---|---|
| \`CONTINUUM_SIMPLE=1\` | Interfaz de líneas |
| \`CONTINUUM_REDUCE_MOTION=1\` | Arte sin movimiento |
| \`NO_COLOR=1\` | Sin colores |
| \`CONTINUUM_OFFLINE=1\` | Modo sin conexión |
| \`PATCHDAWN_NO_UPDATE=1\` | No busca actualizaciones |
| \`CONTINUUM_HOME=/ruta\` | Otra carpeta de datos |

## Claves de servicios externos {#keys}

PatchDawn las lee de \`OPENAI_API_KEY\`, \`ANTHROPIC_API_KEY\`, \`GEMINI_API_KEY\` u \`OPENROUTER_API_KEY\`. No las escribas en un chat. Los detalles están en [SECURITY.md](doc:../SECURITY.md), en inglés.
`, `
| Path | Contents |
|---|---|
| \`~/.local/bin/patchdawn\` | The program |
| \`~/.local/share/continuum-code/\` | Chats, copies, memory and settings |

## Back up {#backup}

Close PatchDawn and copy the whole data folder. It contains your conversations, so keep it somewhere private.

## Variables {#variables}

Type them before \`pd\`. They last for that session.

| Variable | Effect |
|---|---|
| \`CONTINUUM_SIMPLE=1\` | Line interface |
| \`CONTINUUM_REDUCE_MOTION=1\` | Still art |
| \`NO_COLOR=1\` | No colors |
| \`CONTINUUM_OFFLINE=1\` | Offline mode |
| \`PATCHDAWN_NO_UPDATE=1\` | Skips the update check |
| \`CONTINUUM_HOME=/path\` | Another data folder |

## Keys for external services {#keys}

PatchDawn reads them from \`OPENAI_API_KEY\`, \`ANTHROPIC_API_KEY\`, \`GEMINI_API_KEY\` or \`OPENROUTER_API_KEY\`. Do not type them in a chat. Details are in [SECURITY.md](doc:../SECURITY.md).
`]);

  A("advanced", "inside", ["Cómo funciona por dentro", "How it works inside"],
    ["El recorrido de un mensaje y dónde está cada pieza del código.", "The path of a message and where each piece of code lives."],
    [`
{{diagram turn}}

1. **Reunir.** Elige fragmentos de archivos, reglas y decisiones que caben en la ventana.
2. **Preguntar.** Envía todo al modelo local y pide una respuesta con un formato exacto.
3. **Comprobar.** Verifica que las rutas estén permitidas, que el texto a reemplazar exista una sola vez y que el código tenga sintaxis válida.
4. **Preparar.** Guarda la propuesta. Tu archivo sigue igual.
5. **Decidir.** Tú revisas, pruebas y aplicas.
6. **Recordar.** Anota quién pidió, quién escribió y qué pruebas pasaron, para \`/undo\` y \`/why\`.

El modelo nunca escribe archivos ni ejecuta comandos. Solo devuelve texto.

## El código {#code}

Está escrito en Python, sin paquetes externos. Un módulo opcional en Rust acelera el índice.

| Carpeta | Qué contiene |
|---|---|
| \`core\` | La sesión y los comandos |
| \`models\` | Conexión con servidores, evaluación y memoria necesaria |
| \`memory\` | Base de datos, búsqueda, decisiones y procedencia |
| \`execution\` | Pruebas, espacios aislados y navegador |
| \`terminal\` y \`worlds\` | Pantalla, ajustes y fondos animados |
| \`agents\`, \`workspace\`, \`integrations\` | Equipos, varios proyectos y MCP |

Más en [architecture.md](doc:architecture.md) y [CONTRIBUTING.md](doc:../CONTRIBUTING.md), en inglés.
`, `
{{diagram turn}}

1. **Gather.** It picks file excerpts, rules and decisions that fit in the window.
2. **Ask.** It sends everything to the local model and requests a reply in an exact format.
3. **Check.** It verifies that paths are allowed, that the text to replace exists exactly once and that the code has valid syntax.
4. **Stage.** It saves the proposal. Your file stays the same.
5. **Decide.** You review, test and apply.
6. **Remember.** It records who asked, who wrote and which tests passed, for \`/undo\` and \`/why\`.

The model never writes files or runs commands. It only returns text.

## The code {#code}

It is written in Python with no external packages. An optional Rust module speeds up the index.

| Folder | What it contains |
|---|---|
| \`core\` | The session and the commands |
| \`models\` | Server connections, evaluation and memory estimates |
| \`memory\` | Database, search, decisions and provenance |
| \`execution\` | Tests, isolated spaces and browser |
| \`terminal\` and \`worlds\` | Screen, settings and animated backgrounds |
| \`agents\`, \`workspace\`, \`integrations\` | Teams, several projects and MCP |

More in [architecture.md](doc:architecture.md) and [CONTRIBUTING.md](doc:../CONTRIBUTING.md).
`]);

  /* term, meaning, where to read more */
  PD.glossary = [
    ["agent", ["Agente", "Agent"], ["Una consulta al modelo con un papel concreto, como revisar o probar. En PatchDawn no puede escribir archivos por su cuenta.", "A request to the model with a specific role, such as reviewing or testing. In PatchDawn it cannot write files on its own."], "advanced/agents"],
    ["hallucination", ["Alucinación", "Hallucination"], ["Un dato inventado que el modelo presenta como verdadero.", "An invented fact that the model presents as true."], "models/mistakes"],
    ["apply", ["Aplicar", "Apply"], ["Escribir una propuesta en tus archivos reales.", "To write a proposal into your real files."], "commands/apply"],
    ["quantization", ["Cuantización", "Quantization"], ["Redondear los números de un modelo para que ocupe menos memoria.", "Rounding a model’s numbers so it takes less memory."], "models/quantization"],
    ["diff", ["Diff", "Diff"], ["La lista de líneas que se quitan (−) y se agregan (+) en un archivo.", "The list of lines removed (−) and added (+) in a file."], "commands/diff"],
    ["git", ["Git", "Git"], ["Un programa que guarda versiones de tu proyecto para poder regresar.", "A program that keeps versions of your project so you can go back."], "commands/commit"],
    ["skill", ["Habilidad", "Skill"], ["Instrucciones reutilizables para un tipo de tarea.", "Reusable instructions for one kind of task."], "advanced/extend/skills"],
    ["isolated", ["Isolated", "Isolated"], ["El modo donde los cambios esperan tu confirmación.", "The mode where changes wait for your confirmation."], "start/modes"],
    ["mcp", ["MCP", "MCP"], ["Un protocolo para conectar herramientas externas a un asistente.", "A protocol for connecting external tools to an assistant."], "advanced/extend/mcp"],
    ["model", ["Modelo", "Model"], ["El archivo que genera las respuestas. PatchDawn no incluye ninguno.", "The file that generates the replies. PatchDawn does not include one."], "models/what"],
    ["node", ["Nodo", "Node"], ["Un servidor de modelos que tú registras, en esta computadora o en otra.", "A model server you register, on this computer or another."], "advanced/nodes"],
    ["parameter", ["Parámetro (de un modelo)", "Parameter (of a model)"], ["Uno de los números que forman un modelo. 9B son 9 mil millones.", "One of the numbers that make up a model. 9B is 9 billion."], "models/what/words"],
    ["argument", ["Parámetro (de un comando)", "Parameter (of a command)"], ["Lo que escribes después del nombre. En `/chats pizza`, el parámetro es `pizza`.", "What you type after the name. In `/chats pizza`, the parameter is `pizza`."], "commands"],
    ["profile", ["Perfil", "Profile"], ["Una personalidad con instrucciones, permisos y chats propios.", "A personality with its own instructions, permissions and chats."], "customize/profiles"],
    ["prompt", ["Prompt", "Prompt"], ["El mensaje que recibe el modelo. También se llama así al símbolo donde escribes en la Terminal.", "The message the model receives. It is also the symbol where you type in Terminal."], "goals/talk"],
    ["proposal", ["Propuesta", "Proposal"], ["Un cambio preparado que todavía no toca tus archivos.", "A prepared change that has not touched your files yet."], "start/project"],
    ["ram", ["RAM", "RAM"], ["La memoria de trabajo de tu computadora. El modelo tiene que caber ahí.", "Your computer’s working memory. The model has to fit there."], "models/choose"],
    ["server", ["Servidor local", "Local server"], ["Una app de tu computadora que atiende peticiones, como LM Studio en el puerto 1234.", "An app on your computer that answers requests, such as LM Studio on port 1234."], "start/connect"],
    ["session", ["Sesión", "Session"], ["Un chat guardado, con sus mensajes y cambios.", "A saved chat, with its messages and changes."], "goals/recover"],
    ["terminal", ["Terminal", "Terminal"], ["La app donde escribes órdenes en vez de hacer clic.", "The app where you type instructions instead of clicking."], "start/install"],
    ["token", ["Token", "Token"], ["Un pedazo de palabra. Es la unidad con la que cuentan los modelos.", "A piece of a word. It is the unit models count with."], "models/context"],
    ["context", ["Ventana de contexto", "Context window"], ["Todo el texto que el modelo puede leer a la vez.", "All the text the model can read at once."], "models/context"],
    ["folder", ["Workspace", "Workspace"], ["La carpeta abierta y el modo con el que se trabaja en ella.", "The open folder and the mode used to work in it."], "start/modes"],
    ["path", ["Ruta", "Path"], ["La dirección de un archivo, como `~/notes-app/notes.py`. El símbolo `~` es tu carpeta personal.", "The address of a file, such as `~/notes-app/notes.py`. The symbol `~` is your home folder."], "start/install"],
    ["tests", ["Pruebas", "Tests"], ["Código que comprueba que otro código hace lo correcto.", "Code that checks that other code does the right thing."], "commands/test"],
    ["offline", ["Sin conexión", "Offline"], ["Un modo que rechaza toda conexión hacia fuera de tu computadora.", "A mode that refuses every connection leaving your computer."], "security/leaves/close"]
  ];
})();
