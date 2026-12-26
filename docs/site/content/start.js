/* Areas of the guide, and the lessons for a first day with PatchDawn. */
(function () {
  "use strict";
  PD.groupsNav = [
    [["Aprender", "Learn"], ["start", "academy", "terminal"]],
    [["Usar", "Use"], ["goals", "commands", "customize", "models"]],
    [["Cuidar", "Look after"], ["security", "fix"]],
    [["Saber más", "Know more"], ["versions", "advanced", "glossary"]]
  ];
  PD.areas = [
    { id: "start", scene: "dawn", title: ["Primeros pasos", "First steps"], short: ["Instala, conecta un modelo y ten tu primera conversación.", "Install, connect a model and have your first conversation."] },
    { id: "academy", scene: "galaxy", title: ["Academia", "Academy"], short: ["18 misiones cortas en una terminal simulada, de cero a planes completos.", "18 short missions in a simulated terminal, from zero to complete plans."] },
    { id: "terminal", scene: "pulsar", title: ["Terminal simulada", "Simulated terminal"], short: ["Prueba comandos sin instalar nada ni tocar tus archivos.", "Try commands without installing anything or touching your files."] },
    { id: "goals", scene: "galaxy", title: ["Guías por objetivo", "Guides by goal"], short: ["Diez cosas que quizá quieres hacer hoy, de principio a fin.", "Ten things you may want to do today, from start to finish."] },
    { id: "commands", scene: "nebula", title: ["Comandos", "Commands"], short: ["Los " + PD.commands.length + " comandos. Búscalos por lo que quieres lograr.", "All " + PD.commands.length + " commands. Search by what you want to achieve."] },
    { id: "customize", scene: "nebula", title: ["Personalización", "Customization"], short: ["Mira los 33 mundos, diseña el letrero y crea un perfil de IA.", "Preview the 33 worlds, design the banner and create an AI profile."] },
    { id: "models", scene: "pulsar", title: ["Modelos locales", "Local models"], short: ["Qué son, cuál cabe en tu computadora y por qué se equivocan.", "What they are, which one fits your computer and why they make mistakes."] },
    { id: "security", scene: "horizon", title: ["Seguridad y privacidad", "Security and privacy"], short: ["Qué se queda contigo, qué puede salir y cómo decidirlo.", "What stays with you, what can leave and how to decide."] },
    { id: "fix", scene: "comet", title: ["Solución de problemas", "Troubleshooting"], short: ["Busca por síntoma o pega el mensaje que ves en pantalla.", "Search by symptom or paste the message you see on screen."] },
    { id: "versions", scene: "dawn", title: ["Versiones", "Versions"], short: ["Qué está publicado, qué trajo cada una y qué sigue.", "What is published, what each one brought and what comes next."] },
    { id: "advanced", scene: "nebula", title: ["Documentación avanzada", "Advanced documentation"], short: ["Varios proyectos, servidores, extensiones, datos y arquitectura.", "Several projects, servers, extensions, data and architecture."] },
    { id: "glossary", scene: "nebula", title: ["Glosario", "Glossary"], short: ["Las palabras técnicas, en palabras normales.", "Technical words, in plain words."] }
  ];
  PD.areaById = {}; PD.areas.forEach(function (a) { a.articles = []; PD.areaById[a.id] = a; });
  PD.article = function (area, id, title, summary, body) { PD.areaById[area].articles.push({ id: id, area: area, title: title, summary: summary, body: body }); };

  var A = PD.article;
  A("start", "what", ["Qué es PatchDawn", "What PatchDawn is"],
    ["Una app de Terminal para conversar y programar con una inteligencia artificial que corre en tu propia computadora.", "A Terminal app for chatting and coding with an artificial intelligence that runs on your own computer."],
    [`
Imagina que escribes «¿qué planeta tiene los anillos más visibles?» y la respuesta aparece sin abrir una página web, sin cuenta y sin que tu pregunta salga de la computadora. Eso ya es usar PatchDawn.

Hay tres piezas y conviene distinguirlas, porque casi todos los problemas del principio vienen de confundirlas.

{{diagram pieces}}

## Las tres piezas {#pieces}

- **La Terminal** es una ventana donde escribes en lugar de hacer clic. Tu Mac ya la trae.
- **PatchDawn** vive dentro de la Terminal. Guarda tus chats, lee los archivos que le permitas y te muestra cada cambio antes de hacerlo.
- **El modelo** es quien redacta las respuestas. Lo ejecuta otra app, como LM Studio. PatchDawn no trae ninguno incluido.

## Qué puedes hacer {#uses}

- Conversar, estudiar o pedir explicaciones, sin abrir ninguna carpeta.
- Preguntar cómo funciona un proyecto que no escribiste tú.
- Pedir un cambio en tu código, revisarlo, probarlo en una copia y decidir si lo aceptas.

## Qué no hace {#not}

- **No navega por internet por su cuenta.** En un chat, el modelo responde con lo que aprendió al entrenarse. Puede estar desactualizado o equivocarse. Solo [\`/research\`](commands/research) busca en la web, y pide permiso cada vez.
- **No cambia tus archivos a escondidas.** En el modo recomendado, nada se escribe sin tu confirmación.
- **No descarga modelos.** Eso lo haces tú, una vez, desde LM Studio u Ollama.

:::tip ¿Nunca has usado una terminal?
Empieza por la [primera misión de la Academia](academy/open). Practicas aquí, en una terminal simulada, y no puedes romper nada.
:::
`, `
Imagine typing “which planet has the most visible rings?” and getting an answer without a web page, without an account and without your question leaving the computer. That is already using PatchDawn.

There are three pieces. Telling them apart helps, because most early problems come from mixing them up.

{{diagram pieces}}

## The three pieces {#pieces}

- **Terminal** is a window where you type instead of clicking. Your Mac already has it.
- **PatchDawn** lives inside Terminal. It keeps your chats, reads the files you allow and shows every change before making it.
- **The model** writes the replies. Another app runs it, such as LM Studio. PatchDawn does not include one.

## What you can do {#uses}

- Chat, study or ask for explanations without opening any folder.
- Ask how a project you did not write works.
- Request a change in your code, review it, test it in a copy and decide whether to accept it.

## What it does not do {#not}

- **It does not browse the internet on its own.** In a chat, the model answers with what it learned in training. It can be out of date or wrong. Only [\`/research\`](commands/research) searches the web, and it asks permission each time.
- **It does not change your files behind your back.** In the recommended mode nothing is written without your confirmation.
- **It does not download models.** You do that once, from LM Studio or Ollama.

:::tip Never used a terminal?
Start with the [first Academy mission](academy/open). You practise here, in a simulated terminal, and you cannot break anything.
:::
`]);

  A("start", "needs", ["Qué necesitas", "What you need"],
    ["Dos cosas obligatorias y lo que añade cada función opcional.", "Two required things, and what each optional feature adds."],
    [`
Para conversar, estudiar y programar bastan **dos cosas** en una Mac o una computadora con Linux. Windows no es compatible.

## Obligatorio {#required}

| Instala | Para qué | Dónde |
| --- | --- | --- |
| **Python 3.12 a 3.15** | Hace funcionar PatchDawn. No hay que instalar paquetes de Python. | [python.org](https://www.python.org/downloads/) |
| **LM Studio u Ollama**, con un modelo de chat descargado | El modelo escribe las respuestas. PatchDawn no trae ninguno. | [LM Studio](https://lmstudio.ai/) u [Ollama](https://ollama.com/) |

El modelo es lo que más ocupa, normalmente varios GB de disco y de memoria. Mira [cuál cabe en tu computadora](models/choose) antes de descargarlo. LM Studio y Ollama son gratuitos.

En Linux hace falta el núcleo 5.12 o posterior. Las pruebas de código también necesitan *user namespaces* sin privilegios. Si faltan, PatchDawn lo dice y no las ejecuta.

## Opcional {#optional}

Instala solo lo de la función que quieras usar. Sin eso, el resto sigue funcionando.

| Si quieres | Necesitas |
| --- | --- |
| Guardar cambios con \`/git\`, \`/commit\` y \`/branch\` | Git |
| Probar JavaScript o TypeScript | Node.js |
| Probar Go | Go |
| Probar Rust | Rust y, en Mac, las herramientas de línea de comandos de Apple |
| Usar pytest, Jest u otro sistema de pruebas | Ese programa, instalado en tu proyecto |
| Revisar páginas con \`/web\` | Una Mac con Google Chrome y Playwright. [Cómo se instala](doc:reference.md#optional-browser-verification), en inglés |
| Probar en una máquina Linux aislada con \`/container\` | Una Mac con la herramienta [container](https://github.com/apple/container) de Apple y una imagen |
| Leer PDF con \`/library\` en Linux | El paquete \`poppler-utils\`. En Mac no hace falta nada |
| Buscar recuerdos por significado con \`/memory semantic\` | El modelo \`text-embedding-nomic-embed-text-v1.5\` en LM Studio |
| Contar tokens con el módulo nativo | Rust, y añadir \`--native\` al instalar |

## Para investigar en la web {#research}

[\`/research\`](commands/research) necesita internet y tu permiso en cada búsqueda. Sin instalar nada más consulta Wikipedia, documentación, artículos científicos, Stack Overflow, GitHub y foros.

| Si quieres | Necesitas |
| --- | --- |
| Buscar en toda la web | Tu propio servidor [SearXNG](https://docs.searxng.org/) o una clave de Brave Search |
| Leer Reddit | Una app aprobada por Reddit |
| Hacer más consultas a GitHub | Un token de GitHub |

También incluye Marginalia, un buscador gratuito que no pide nada. En nuestras pruebas casi siempre tardó demasiado, así que no cuentes con él. Las claves se explican en la [referencia](doc:reference.md#research), en inglés.

Cuando tengas lo obligatorio, sigue con [Instalar PatchDawn](start/install).
`, `
To chat, study and write code you need just **two things** on a Mac or a Linux computer. Windows is not supported.

## Required {#required}

| Install | What it is for | Where |
| --- | --- | --- |
| **Python 3.12 to 3.15** | Runs PatchDawn. No Python packages to install. | [python.org](https://www.python.org/downloads/) |
| **LM Studio or Ollama**, with a chat model downloaded | The model writes the replies. PatchDawn does not include one. | [LM Studio](https://lmstudio.ai/) or [Ollama](https://ollama.com/) |

The model takes the most room, usually several GB of disk and memory. See [which one fits your computer](models/choose) before you download it. LM Studio and Ollama are free.

Linux needs kernel 5.12 or later. Code tests also need unprivileged user namespaces. Without them, PatchDawn says so and does not run the tests.

## Optional {#optional}

Install only what your chosen feature needs. Everything else works without it.

| If you want to | You need |
| --- | --- |
| Save changes with \`/git\`, \`/commit\` and \`/branch\` | Git |
| Test JavaScript or TypeScript | Node.js |
| Test Go | Go |
| Test Rust | Rust and, on a Mac, Apple’s Command Line Tools |
| Use pytest, Jest or another test runner | That program, installed in your project |
| Check pages with \`/web\` | A Mac with Google Chrome and Playwright. [How to install it](doc:reference.md#optional-browser-verification) |
| Test in an isolated Linux machine with \`/container\` | A Mac with Apple’s [container](https://github.com/apple/container) tool and an image |
| Read PDF files with \`/library\` on Linux | The \`poppler-utils\` package. A Mac needs nothing |
| Search memories by meaning with \`/memory semantic\` | The \`text-embedding-nomic-embed-text-v1.5\` model in LM Studio |
| Count tokens with the native module | Rust, and \`--native\` when you install |

## To research on the web {#research}

[\`/research\`](commands/research) needs the internet and your permission for every search. With nothing else installed it reads Wikipedia, documentation, scientific papers, Stack Overflow, GitHub and forums.

| If you want to | You need |
| --- | --- |
| Search the whole web | Your own [SearXNG](https://docs.searxng.org/) server or a Brave Search key |
| Read Reddit | An app approved by Reddit |
| Make more requests to GitHub | A GitHub token |

It also includes Marginalia, a free search that asks for nothing. In our tests it almost always took too long, so do not count on it. The keys are explained in the [reference](doc:reference.md#research).

Once you have the required part, continue with [Install PatchDawn](start/install).
`]);

  A("start", "install", ["Instalar PatchDawn", "Install PatchDawn"],
    ["Comprueba el archivo, ejecuta el instalador y abre el programa.", "Check the file, run the installer and open the program."],
    [`
Necesitas una Mac o una computadora con Linux, **Python entre 3.12 y 3.15** y un modelo en **LM Studio u Ollama**, que conectarás en el siguiente paso. Windows no es compatible. No hace falta saber programar.

Git, Node, Chrome o SearXNG son opcionales. Mira [qué necesita cada función](start/needs).

:::note Qué versión vas a instalar
La **${PD.current}**, que es la publicada y la que describe esta guía. Sirve para Mac y Linux con el mismo ZIP. Si ya tienes una anterior, mira [qué le falta](versions/published).
:::

## 1. Abre la Terminal {#terminal}

Pulsa [[⌘+Espacio]], escribe \`Terminal\` y pulsa [[Enter]]. Verás una ventana con texto y un cursor. Cada comando se escribe y se envía con [[Enter]].

Comprueba que tienes Python.

\`\`\`term
python3 --version
\`\`\`
\`\`\`out
Python 3.14.0
\`\`\`

Si el número es menor que 3.12 o aparece un error, instala Python desde [python.org](https://www.python.org/downloads/).

## 2. Descarga y comprueba el archivo {#check}

En la [página de versiones](https://github.com/Perrodevs/patchdawn/releases/tag/v${PD.current}) descarga \`PatchDawn-${PD.current}-macOS.zip\` y \`SHA256SUMS.txt\`. Déjalos en la misma carpeta.

En la Terminal escribe \`cd\` y un espacio, arrastra esa carpeta a la ventana y pulsa [[Enter]]. Así le dices a la Terminal dónde trabajar.

\`\`\`term
shasum -a 256 -c SHA256SUMS.txt
\`\`\`

Continúa solo si junto al nombre del ZIP dice \`OK\`. Eso confirma que la descarga no llegó dañada.

## 3. Instala {#install}

Abre el ZIP con doble clic. Repite el truco de \`cd\` con la carpeta que apareció, la que contiene \`install.py\`.

\`\`\`term
python3 -I install.py
python3 -I install.py --check
\`\`\`

La segunda línea compara lo instalado con el paquete. El instalador funciona sin internet y no pide tu contraseña.

## 4. Ábrelo {#open}

\`\`\`term
export PATH="$HOME/.local/bin:$PATH"
pd
\`\`\`

La primera línea le dice a la Terminal dónde buscar el programa. Vale solo para esa ventana. Para que sea permanente, agrégala una vez al final del archivo \`~/.zshrc\`.

Si \`pd\` abre otra cosa, usa el nombre completo, \`patchdawn\`.

\`\`\`out
∞  PatchDawn ───────────────────────────────── ${PD.current}
  [C]      Chat, study or research · no folder needed
  [Enter]  Work on code · choose a folder
  [P]      Change how the AI behaves
  [q]      Quit

  Project ›
\`\`\`

Cuando veas \`Project ›\`, está instalado. Sigue con [conectar un modelo](start/connect).

## Actualizar y volver atrás {#update}

Descarga la versión nueva y repite los pasos 2 y 3. Tus chats y ajustes se conservan.

En Mac, PatchDawn también pregunta a GitHub al abrirse. [[Y]] instala la versión nueva y [[Enter]] la deja para después.

Desde la 10.0.0 puedes volver a la versión anterior con un comando de la Terminal.

\`\`\`term
patchdawn --version
patchdawn rollback
\`\`\`

## Desinstalar {#remove}

\`\`\`term
python3 -I install.py --remove
\`\`\`

Esto quita el comando. Tus conversaciones siguen en \`~/.local/share/continuum-code\`. El nombre viene de cuando el programa se llamaba Continuum Code.
`, `
You need a Mac or a Linux computer, **Python between 3.12 and 3.15** and a model in **LM Studio or Ollama**, which you will connect in the next step. Windows is not supported. No programming knowledge required.

Git, Node, Chrome and SearXNG are optional. See [what each feature needs](start/needs).

:::note Which version you will install
**${PD.current}**, the published version and the one this guide describes. The same ZIP works on Mac and Linux. If you already have an older one, see [what it lacks](versions/published).
:::

## 1. Open Terminal {#terminal}

Press [[⌘+Space]], type \`Terminal\` and press [[Enter]]. You will see a window with text and a cursor. You type each command and send it with [[Enter]].

Check that you have Python.

\`\`\`term
python3 --version
\`\`\`
\`\`\`out
Python 3.14.0
\`\`\`

If the number is lower than 3.12 or you see an error, install Python from [python.org](https://www.python.org/downloads/).

## 2. Download and check the file {#check}

On the [releases page](https://github.com/Perrodevs/patchdawn/releases/tag/v${PD.current}) download \`PatchDawn-${PD.current}-macOS.zip\` and \`SHA256SUMS.txt\`. Keep both in the same folder.

In Terminal type \`cd\` and a space, drag that folder into the window and press [[Enter]]. That tells Terminal where to work.

\`\`\`term
shasum -a 256 -c SHA256SUMS.txt
\`\`\`

Continue only if it says \`OK\` next to the ZIP name. That confirms the download is not damaged.

## 3. Install {#install}

Double-click the ZIP to open it. Repeat the \`cd\` trick with the folder that appeared, the one containing \`install.py\`.

\`\`\`term
python3 -I install.py
python3 -I install.py --check
\`\`\`

The second line compares what was installed with the package. The installer works offline and does not ask for your password.

## 4. Open it {#open}

\`\`\`term
export PATH="$HOME/.local/bin:$PATH"
pd
\`\`\`

The first line tells Terminal where to look for the program. It only lasts for that window. To make it permanent, add it once at the end of the file \`~/.zshrc\`.

If \`pd\` opens something else, use the full name, \`patchdawn\`.

\`\`\`out
∞  PatchDawn ───────────────────────────────── ${PD.current}
  [C]      Chat, study or research · no folder needed
  [Enter]  Work on code · choose a folder
  [P]      Change how the AI behaves
  [q]      Quit

  Project ›
\`\`\`

When you see \`Project ›\`, it is installed. Continue with [connecting a model](start/connect).

## Update and go back {#update}

Download the new version and repeat steps 2 and 3. Your chats and settings stay.

On a Mac, PatchDawn also asks GitHub when it opens. [[Y]] installs the new version and [[Enter]] leaves it for later.

From 10.0.0 you can return to the previous version with a Terminal command.

\`\`\`term
patchdawn --version
patchdawn rollback
\`\`\`

## Uninstall {#remove}

\`\`\`term
python3 -I install.py --remove
\`\`\`

This removes the command. Your conversations stay in \`~/.local/share/continuum-code\`. The name comes from when the program was called Continuum Code.
`]);

  A("start", "connect", ["Conectar un modelo", "Connect a model"],
    ["PatchDawn necesita que otra app ejecute el modelo. Se prepara una sola vez.", "PatchDawn needs another app to run the model. You set it up once."],
    [`
Un modelo es un archivo grande, de varios gigabytes, que sabe continuar texto. LM Studio y Ollama son apps gratuitas que lo cargan en la memoria y lo dejan disponible para PatchDawn.

## 1. Prepara LM Studio {#lmstudio}

1. Instala [LM Studio](https://lmstudio.ai/) y ábrelo.
2. Descarga un modelo de chat que quepa en tu memoria. Si no sabes cuál, usa la [calculadora](models/choose).
3. Carga el modelo. Si aparece la opción *Context Length*, 8192 es un buen comienzo. Con más memoria, 16384.
4. Abre la pestaña *Developer* y enciende el servidor. Debe quedar en \`127.0.0.1:1234\`.

Esa dirección, \`127.0.0.1\`, significa «esta misma computadora». Nadie más en tu red puede usarla.

:::note ¿Prefieres Ollama?
También funciona, en \`127.0.0.1:11434\`, y PatchDawn lo marca como experimental. Descarga un modelo desde Ollama antes de seguir.
:::

## 2. Elígelo en PatchDawn {#setup}

Abre \`pd\` en la Terminal, escribe \`c\` y pulsa [[Enter]] para entrar a conversar sin carpeta. Después:

\`\`\`pd
/setup
\`\`\`
\`\`\`real
  [1] LM Studio     [2] Ollama (experimental)
Local server [Enter to cancel] › 1
  1  qwen/qwen3.5-9b
     about 7.2 GB at 4-bit, fits
  2  qwen2.5-coder-7b-instruct
     about 5.9 GB at 4-bit, fits
Model [Enter to cancel] › 1
  ✓ Local model saved · LM Studio qwen/qwen3.5-9b
\`\`\`

Tu lista mostrará tus propios modelos. La elección se recuerda para la próxima vez.

## 3. Comprueba {#check}

Escribe un saludo. Si contesta, terminaste. Si no, \`/status\` muestra qué modelo está activo y la guía de [«no encuentra el modelo»](fix/no-model) te lleva paso a paso.

\`/setup\` guarda el modelo de siempre. \`/model\` lo cambia solo mientras tengas abierta la sesión.
`, `
A model is a large file, several gigabytes in size, that knows how to continue text. LM Studio and Ollama are free apps that load it into memory and make it available to PatchDawn.

## 1. Prepare LM Studio {#lmstudio}

1. Install [LM Studio](https://lmstudio.ai/) and open it.
2. Download a chat model that fits in your memory. If you are not sure which, use the [calculator](models/choose).
3. Load the model. If you see a *Context Length* option, 8192 is a good start. With more memory, 16384.
4. Open the *Developer* tab and turn the server on. It should say \`127.0.0.1:1234\`.

That address, \`127.0.0.1\`, means “this same computer”. Nobody else on your network can use it.

:::note Prefer Ollama?
It works too, at \`127.0.0.1:11434\`, and PatchDawn marks it as experimental. Download a model in Ollama before you continue.
:::

## 2. Choose it in PatchDawn {#setup}

Open \`pd\` in Terminal, type \`c\` and press [[Enter]] to chat without a folder. Then:

\`\`\`pd
/setup
\`\`\`
\`\`\`real
  [1] LM Studio     [2] Ollama (experimental)
Local server [Enter to cancel] › 1
  1  qwen/qwen3.5-9b
     about 7.2 GB at 4-bit, fits
  2  qwen2.5-coder-7b-instruct
     about 5.9 GB at 4-bit, fits
Model [Enter to cancel] › 1
  ✓ Local model saved · LM Studio qwen/qwen3.5-9b
\`\`\`

Your list will show your own models. The choice is remembered for next time.

## 3. Check {#check}

Type a greeting. If it replies, you are done. If not, \`/status\` shows which model is active and the [“it cannot find the model”](fix/no-model) guide takes you step by step.

\`/setup\` saves your usual model. \`/model\` changes it only while the session is open.
`]);

  A("start", "chat", ["Tu primera conversación", "Your first conversation"],
    ["Habla con el modelo, ponle nombre al chat y encuéntralo al día siguiente.", "Talk to the model, name the chat and find it the next day."],
    [`
Dentro de PatchDawn solo hay dos cosas que puedes escribir.

- **Una frase normal** va al modelo.
- **Algo que empieza con \`/\`** es una orden para PatchDawn.

## 1. Pregunta {#ask}

En la Terminal abre \`pd\`, escribe \`c\` y pulsa [[Enter]]. Estás en Companion, el perfil para conversar sin abrir carpetas. Escribe con tus palabras, en español o en el idioma que quieras.

\`\`\`pd
Which planet has the most visible rings? Answer in one sentence.
\`\`\`
\`\`\`real
  Saturn has the most visible rings because its icy composition reflects sunlight more effectively than the darker, dustier rings of Jupiter, Uranus, or Neptune.
\`\`\`

Esa respuesta es real, de un modelo local de 9 mil millones de parámetros. La tuya será distinta. Sigue la conversación con «¿de qué están hechos?». El modelo recuerda lo anterior.

## 2. Ponle nombre {#name}

\`\`\`pd
/rename Saturn
\`\`\`

## 3. Sal y vuelve {#return}

\`\`\`pd
/exit
\`\`\`

Mañana, abre \`pd\`, entra con \`c\` y escribe cualquier palabra que recuerdes.

\`\`\`pd
/chats planet
\`\`\`

Elige con las flechas y pulsa [[Enter]]. Si nunca le pusiste nombre, igual lo encuentra por lo que escribiste.

:::tip Practícalo primero
La misión [«Encuentra un chat perdido»](academy/find) te deja hacer este recorrido completo en el simulador.
:::

## Teclas que ayudan {#keys}

| Tecla | Qué hace |
|---|---|
| [[Enter]] | Envía |
| [[Ctrl+J]] | Baja de línea sin enviar |
| [[Esc]] | Detiene la respuesta en curso |
| [[Tab]] | Completa un comando |
| [[Ctrl+U]] | Borra lo que llevas escrito |
| [[Ctrl+G]] | Abre los ajustes |
| [[Fn+↑]] y [[Fn+↓]] | Sube y baja por la conversación |
| [[Ctrl+D]] | Sale, con el mensaje vacío |
`, `
Inside PatchDawn there are only two things you can type.

- **A normal sentence** goes to the model.
- **Something starting with \`/\`** is an instruction for PatchDawn.

## 1. Ask {#ask}

In Terminal open \`pd\`, type \`c\` and press [[Enter]]. You are in Companion, the profile for chatting without opening folders. Write in your own words, in whatever language you like.

\`\`\`pd
Which planet has the most visible rings? Answer in one sentence.
\`\`\`
\`\`\`real
  Saturn has the most visible rings because its icy composition reflects sunlight more effectively than the darker, dustier rings of Jupiter, Uranus, or Neptune.
\`\`\`

That answer is real, from a local model with 9 billion parameters. Yours will differ. Continue with “what are they made of?”. The model remembers what came before.

## 2. Name it {#name}

\`\`\`pd
/rename Saturn
\`\`\`

## 3. Leave and come back {#return}

\`\`\`pd
/exit
\`\`\`

Tomorrow, open \`pd\`, enter with \`c\` and type any word you remember.

\`\`\`pd
/chats planet
\`\`\`

Choose with the arrows and press [[Enter]]. Even if you never named it, it finds the chat by what you wrote.

:::tip Practise first
The mission [“Find a lost chat”](academy/find) lets you do this whole trip in the simulator.
:::

## Helpful keys {#keys}

| Key | What it does |
|---|---|
| [[Enter]] | Sends |
| [[Ctrl+J]] | New line without sending |
| [[Esc]] | Stops the reply in progress |
| [[Tab]] | Completes a command |
| [[Ctrl+U]] | Clears what you typed |
| [[Ctrl+G]] | Opens settings |
| [[Fn+↑]] and [[Fn+↓]] | Scrolls the conversation |
| [[Ctrl+D]] | Exits, with an empty message |
`]);

  A("start", "project", ["Tu primer proyecto", "Your first project"],
    ["Corrige un error real en una tienda de práctica, sin riesgo para tus archivos.", "Fix a real bug in a practice store, with no risk to your files."],
    [`
El paquete de PatchDawn incluye una tienda diminuta en \`examples/store\` con un error a propósito. Tres artículos de 15 deberían costar 45, pero el programa contesta 18 porque suma en vez de multiplicar.

Haz una copia de esa carpeta para practicar.

{{diagram change}}

## 1. Abre la carpeta {#open}

En la Terminal abre \`pd\`, escribe \`f\` y elige la copia de \`store\`. Cuando pregunte el modo, pulsa [[Enter]] para **Isolated**. En ese modo los cambios se preparan aparte y esperan tu decisión.

## 2. Mira el error {#see}

\`\`\`pd
/test
\`\`\`

Pregunta antes de ejecutar. Escribe \`y\`. Las pruebas corren en una copia temporal sin internet.

\`\`\`real
AssertionError: 18 != 45
…
Ran 3 tests in 0.000s

FAILED (failures=2)
\`\`\`

Un fallo aquí es buena noticia. Demuestra que el problema existe y te dirá cuándo quedó resuelto.

## 3. Pide la corrección {#ask}

Di qué quieres, en qué archivo y qué no debe cambiar.

\`\`\`pd
Fix total in store.py. It must multiply price by quantity and keep the checks for negative numbers.
\`\`\`

La primera vez te pregunta si quieres usar las reglas del archivo \`AGENTS.md\`. Son indicaciones escritas por quien hizo el proyecto. Léelas y decide.

## 4. Revisa {#review}

\`\`\`pd
/diff
\`\`\`
\`\`\`real
@@ -2,4 +2,4 @@
     """Calculate the purchase total in whole units of currency."""
     if price < 0 or quantity < 0:
         raise ValueError("Price and quantity must be nonnegative")
-    return price + quantity
+    return price * quantity
  Not tested yet · /test runs this exact proposal
\`\`\`

La línea con \`-\` se va y la línea con \`+\` llega. Todo lo demás se queda. Si ves algo que no pediste, no lo aceptes.

## 5. Prueba y aplica {#apply}

\`\`\`pd
/test
/apply
\`\`\`
\`\`\`real
  Passed for this exact proposal · unittest · 0 new lines never ran
Apply to original? [y/N] y
  ✓ Applied store.py
\`\`\`

## 6. ¿Te arrepentiste? {#undo}

\`\`\`pd
/undo store.py
\`\`\`

Ese ciclo, pedir, revisar, probar y aplicar, es el mismo para cualquier proyecto. En \`[y/N]\` la mayúscula indica qué pasa si solo pulsas [[Enter]]. Aquí, no.
`, `
The PatchDawn package includes a tiny store in \`examples/store\` with a deliberate bug. Three items at 15 should cost 45, but the program answers 18 because it adds instead of multiplying.

Make a copy of that folder to practise.

{{diagram change}}

## 1. Open the folder {#open}

In Terminal open \`pd\`, type \`f\` and choose the copy of \`store\`. When it asks for the mode, press [[Enter]] for **Isolated**. In that mode changes are prepared aside and wait for your decision.

## 2. See the bug {#see}

\`\`\`pd
/test
\`\`\`

It asks before running. Type \`y\`. The tests run in a temporary copy with no internet.

\`\`\`real
AssertionError: 18 != 45
…
Ran 3 tests in 0.000s

FAILED (failures=2)
\`\`\`

A failure here is good news. It proves the problem exists and will tell you when it is solved.

## 3. Ask for the fix {#ask}

Say what you want, in which file and what must not change.

\`\`\`pd
Fix total in store.py. It must multiply price by quantity and keep the checks for negative numbers.
\`\`\`

The first time it asks whether to use the rules in the file \`AGENTS.md\`. They are instructions written by whoever made the project. Read them and decide.

## 4. Review {#review}

\`\`\`pd
/diff
\`\`\`
\`\`\`real
@@ -2,4 +2,4 @@
     """Calculate the purchase total in whole units of currency."""
     if price < 0 or quantity < 0:
         raise ValueError("Price and quantity must be nonnegative")
-    return price + quantity
+    return price * quantity
  Not tested yet · /test runs this exact proposal
\`\`\`

The line with \`-\` goes and the line with \`+\` arrives. Everything else stays. If you see something you did not ask for, do not accept it.

## 5. Test and apply {#apply}

\`\`\`pd
/test
/apply
\`\`\`
\`\`\`real
  Passed for this exact proposal · unittest · 0 new lines never ran
Apply to original? [y/N] y
  ✓ Applied store.py
\`\`\`

## 6. Changed your mind? {#undo}

\`\`\`pd
/undo store.py
\`\`\`

That cycle of asking, reviewing, testing and applying is the same for any project. In \`[y/N]\` the capital letter shows what happens if you just press [[Enter]]. Here, no.
`]);

  A("start", "modes", ["Modos y permisos", "Modes and permissions"],
    ["Quién decide cuando se escribe un archivo, y cómo cambiarlo.", "Who decides when a file is written, and how to change it."],
    [`
Al abrir una carpeta eliges un modo. Responde a una pregunta: ¿dónde quedan los cambios?

| Modo | Qué hace | Cuándo usarlo |
|---|---|---|
| **1 · Isolated** | Prepara los cambios aparte. Tú los aplicas con \`/apply\`. | Casi siempre. |
| **2 · Local** | Puede escribir directamente en tu carpeta después de pasar las pruebas. | Proyectos de práctica o con copia de seguridad. |
| **3 · Plan** | Solo lee y explica. | Entender código ajeno. |

Cambias de modo con \`/workspace\`. \`/plan\` pasa a solo lectura al instante.

## Tres niveles de permiso {#levels}

El permiso responde a otra pregunta: ¿cuánto quieres que te pregunte?

- \`/permissions ask\` pregunta antes de probar y antes de escribir.
- \`/permissions auto\` prueba sin preguntar y aplica lo que pase las pruebas.
- \`/permissions full\` también escribe cambios sin probar.

El permiso termina con el chat. Al abrir uno nuevo vuelve a \`ask\`.

## Lo que siempre pregunta {#always}

Ningún nivel quita estas confirmaciones.

- Enviar algo a un servicio externo.
- Agregar archivos nuevos cuando intenta reparar una prueba fallida.
- Usar una herramienta o habilidad hecha por otra persona.

En cada comando de esta guía verás una onda que indica hasta dónde llega. Más larga y más roja significa más lejos de ti.

{{reach}}
`, `
When you open a folder you choose a mode. It answers one question: where do changes go?

| Mode | What it does | When to use it |
|---|---|---|
| **1 · Isolated** | Prepares changes aside. You apply them with \`/apply\`. | Almost always. |
| **2 · Local** | Can write directly to your folder after tests pass. | Practice projects, or with a backup. |
| **3 · Plan** | Only reads and explains. | Understanding someone else’s code. |

Change modes with \`/workspace\`. \`/plan\` switches to read-only at once.

## Three permission levels {#levels}

Permission answers another question: how often should it ask you?

- \`/permissions ask\` asks before testing and before writing.
- \`/permissions auto\` tests without asking and applies what passes.
- \`/permissions full\` also writes untested changes.

The permission ends with the chat. A new one goes back to \`ask\`.

## What it always asks {#always}

No level removes these confirmations.

- Sending something to an external service.
- Adding new files while trying to repair a failed test.
- Using a tool or skill made by someone else.

Every command in this guide shows a wave for how far it reaches. Longer and redder means farther from you.

{{reach}}
`]);
})();
