/* Troubleshooting by symptom. says: real messages, used by the paste box. */
(function () {
  "use strict";
  var A = PD.article;
  function fix(id, title, summary, says, body) { A("fix", id, title, summary, body); PD.areaById.fix.articles.slice(-1)[0].says = says; }

  fix("no-model", ["No encuentra el modelo", "It cannot find the model"],
    ["La lista sale vacía o dice que el modelo no está disponible.", "The list is empty or it says the model is unavailable."],
    ["Local model unavailable. Check /setup or /doctor.", "Current model unavailable. Load a model and run /setup.", "Local server busy or unavailable. Try again in a few seconds.", "model not found"],
    [`
PatchDawn llega hasta la app que ejecuta el modelo por una dirección de tu computadora. Si esa app está cerrada, no contesta nadie.

1. Abre **LM Studio**. En la pestaña *Developer* el servidor debe estar encendido en \`127.0.0.1:1234\`. Con Ollama, basta con que la app esté abierta.
2. Comprueba que haya un modelo de **chat** cargado. Los de *embeddings* no conversan.
3. En PatchDawn, repite \`/setup\` y elige el modelo de la lista.
4. Ejecuta \`/doctor\` y busca esta línea.

\`\`\`real
  ✓ AI · qwen/qwen3.5-9b answered in 0.3 seconds.
\`\`\`

## Todavía no aparece {#still}

- **Cambiaste el puerto.** PatchDawn busca LM Studio en 1234 y Ollama en 11434. Regresa al puerto habitual, o registra el tuyo con \`/nodes add\`.
- **El modelo se está cargando.** Los grandes tardan. Espera a que LM Studio termine.
- **No cabe en memoria.** Mira [cuál te conviene](models/choose).
`, `
PatchDawn reaches the app that runs the model through an address on your computer. If that app is closed, nobody answers.

1. Open **LM Studio**. In the *Developer* tab the server should be on at \`127.0.0.1:1234\`. With Ollama, having the app open is enough.
2. Check that a **chat** model is loaded. *Embedding* models do not hold conversations.
3. In PatchDawn, repeat \`/setup\` and choose the model from the list.
4. Run \`/doctor\` and look for this line.

\`\`\`real
  ✓ AI · qwen/qwen3.5-9b answered in 0.3 seconds.
\`\`\`

## It is still missing {#still}

- **You changed the port.** PatchDawn looks for LM Studio on 1234 and Ollama on 11434. Go back to the usual port, or register yours with \`/nodes add\`.
- **The model is loading.** Large ones take a while. Wait for LM Studio to finish.
- **It does not fit in memory.** See [which one suits you](models/choose).
`]);

  fix("not-found", ["El comando no se reconoce", "The command is not recognized"],
    ["Escribes pd o un comando con / y no pasa lo que esperabas.", "You type pd or a / command and it does not do what you expected."],
    ["zsh: command not found: pd", "zsh: command not found: patchdawn", "zsh: no such file or directory: /chats", "No matching command. Try other words, /help chats or /help all.", "No matching command. Try /help chats or /help all.", "Did you mean one of these? Type the full command to run it.", "Requires macOS or Linux and Python 3.12 or later."],
    [`
## La Terminal dice «command not found» {#path}

El programa está instalado, pero esa ventana no sabe dónde buscarlo.

\`\`\`term
export PATH="$HOME/.local/bin:$PATH"
patchdawn
\`\`\`

Si funciona, guarda la primera línea en tu configuración para no repetirla.

\`\`\`term
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
\`\`\`

## Dice «no such file or directory: /chats» {#place}

Escribiste un comando de PatchDawn en la Terminal. Los que empiezan con \`/\` solo funcionan **dentro** de PatchDawn. Ábrelo antes con \`pd\`.

## PatchDawn dice «No matching command» {#typo}

Escribe una frase corta como \`/help cambiar el fondo\`. Si no ves la acción que buscas, prueba \`/help all\` o [consulta la lista](commands). Para preguntarle algo al modelo, escribe el mensaje sin la diagonal inicial.

## \`pd\` abre otro programa {#other}

Ya tenías un atajo con ese nombre. Usa \`patchdawn\`.

## Pide otra versión de Python {#python}

Necesita Python 3.12 o posterior. Instálalo desde [python.org](https://www.python.org/downloads/) y repite la instalación.
`, `
## Terminal says “command not found” {#path}

The program is installed, but that window does not know where to look.

\`\`\`term
export PATH="$HOME/.local/bin:$PATH"
patchdawn
\`\`\`

If that works, save the first line to your configuration so you do not repeat it.

\`\`\`term
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
\`\`\`

## It says “no such file or directory: /chats” {#place}

You typed a PatchDawn command in Terminal. Anything starting with \`/\` only works **inside** PatchDawn. Open it first with \`pd\`.

## PatchDawn says “No matching command” {#typo}

Try a short phrase like \`/help change the background\`. If the action is missing, type \`/help all\` or [browse the list](commands). To ask the model a question, send a message without a leading slash.

## \`pd\` opens another program {#other}

You already had a shortcut with that name. Use \`patchdawn\`.

## It asks for another Python version {#python}

It needs Python 3.12 or later. Install it from [python.org](https://www.python.org/downloads/) and repeat the installation.
`]);

  fix("lost-chat", ["No encuentro mi chat", "I cannot find my chat"],
    ["La lista está vacía o falta una conversación.", "The list is empty or a conversation is missing."],
    ["No matches in titles or your own messages here", "No matching sessions", "No saved chats here", "Session not found here. Use /chats to choose a saved chat.", "Chat not found. Use /chats to search by title or words you wrote.", "This chat has no messages yet. Use /chats to open a saved chat."],
    [`
En \`/chats\`, revisa el perfil y el proyecto que se muestran arriba. Si ves \`No matches\`, pulsa [[Ctrl+U]] para borrar el filtro o elige **Choose another profile to look in** para buscar las mismas palabras en otro perfil. Si la lista dice \`Pending chats\`, pulsa [[Tab]] para ver también los chats sin cambios pendientes.

1. \`/status\` te dice dónde estás. En la primera línea verás el perfil.
2. Si la charla fue sin proyecto, cambia con \`/profile Companion\`.
3. Si fue sobre un proyecto, ábrelo con \`/project\`.
4. Busca con \`/chats\` y una palabra que recuerdes haber escrito **tú**. También sirve el título.

## Otras razones {#other}

- Era una pregunta con \`/btw\`. Esas no se guardan.
- Moviste o renombraste la carpeta del proyecto. Regrésala a su sitio para volver a ver sus chats.
- Usaste otra cuenta de la computadora, o abriste el programa con otra carpeta de datos en \`CONTINUUM_HOME\`.

La guía [Recuperar un chat anterior](goals/recover) tiene más caminos.
`, `
In \`/chats\`, check the profile and project at the top. If you see \`No matches\`, press [[Ctrl+U]] to clear the filter or select **Choose another profile to look in** to repeat the search in another profile. If the heading says \`Pending chats\`, press [[Tab]] to include chats without pending changes.

1. \`/status\` tells you where you are. The first line shows the profile.
2. If you were chatting without a project, switch with \`/profile Companion\`.
3. If it was about a project, open it with \`/project\`.
4. Search with \`/chats\` and a word **you** remember typing. The title works too.

## Other reasons {#other}

- It was a question asked with \`/btw\`. Those are not saved.
- You moved or renamed the project folder. Put it back to see its chats again.
- You used another account on the computer, or opened the program with another data folder in \`CONTINUUM_HOME\`.

The guide [Recover a previous chat](goals/recover) has more routes.
`]);

  fix("no-change", ["Dice que lo hizo, pero mi archivo sigue igual", "It says it is done, but my file is the same"],
    ["El cambio existe y está esperando tu decisión.", "The change exists and is waiting for your decision."],
    ["Verification pending. Use /test or /web.", "Not tested yet · /test runs this exact proposal", "Chat only · Switch to Balanced or Developer with /profile to use project tools.", "Plan mode is read-only. Use /workspace to change", "Use /pause to save the proposal, /apply or /discard.", "No pending proposals."],
    [`
En modo **Isolated** el modelo prepara una propuesta y no toca el archivo.

\`\`\`pd
/diff
/test
/apply
\`\`\`

## Si \`/diff\` dice que no hay nada {#nothing}

| Qué ocurre | Cómo se ve | Qué hacer |
|---|---|---|
| Estás en Companion | \`Chat only\` | \`/profile Balanced\` y abre tu carpeta |
| Estás en solo lectura | \`Plan mode is read-only\` | \`/workspace\` y elige 1 |
| Las pistas están activas | Te orienta y no edita | \`/hints off\` |
| El modelo explicó en vez de editar | Solo hay texto | Pide «edita \`archivo.py\`» y nombra la función |

A veces el modelo afirma que editó algo sin haberlo hecho. Créele a \`/diff\`, no a la respuesta.
`, `
In **Isolated** mode the model prepares a proposal and does not touch the file.

\`\`\`pd
/diff
/test
/apply
\`\`\`

## If \`/diff\` says there is nothing {#nothing}

| What is happening | How it looks | What to do |
|---|---|---|
| You are in Companion | \`Chat only\` | \`/profile Balanced\` and open your folder |
| You are in read-only | \`Plan mode is read-only\` | \`/workspace\` and choose 1 |
| Hints are on | It guides you and does not edit | \`/hints off\` |
| The model explained instead of editing | There is only text | Ask it to “edit \`file.py\`” and name the function |

Sometimes a model claims it edited something when it did not. Trust \`/diff\`, not the reply.
`]);

  fix("edit-fails", ["El cambio falla o llega cortado", "The change fails or arrives cut off"],
    ["Mensajes sobre JSON, límites de tokens o texto que no coincide.", "Messages about JSON, token limits or text that does not match."],
    ["The reply reached its 3000-token limit. Nothing applied.", "Your previous reply was not valid JSON.", "before does not match the file. Copy the exact current lines.", "Response too large. Split the task.", "Nothing applied."],
    [`
PatchDawn pide al modelo el cambio en un formato estricto. Los modelos pequeños a veces fallan en ese formato. Cuando pasa, **no se aplica nada**, y PatchDawn le explica el error y vuelve a intentar.

## Si los intentos se acaban {#retry}

1. **Pide menos.** Una función por mensaje.
2. **Empieza limpio.** \`/new\` quita texto que ocupa espacio.
3. **Nombra el archivo** con \`@\` para que reciba el contenido correcto.
4. **Prueba otro modelo** con \`/model\`. Los de 7 mil millones de parámetros o más suelen respetar mejor el formato.

## Si dice que alcanzó el límite de tokens {#limit}

La respuesta era más larga que el espacio reservado. Divide el pedido, o carga el modelo con una [ventana mayor](models/context).
`, `
PatchDawn asks the model for the change in a strict format. Small models sometimes get that format wrong. When that happens **nothing is applied**, and PatchDawn explains the error and tries again.

## If it runs out of attempts {#retry}

1. **Ask for less.** One function per message.
2. **Start clean.** \`/new\` removes text that takes up space.
3. **Name the file** with \`@\` so it receives the right content.
4. **Try another model** with \`/model\`. Those with 7 billion parameters or more tend to follow the format better.

## If it says it reached the token limit {#limit}

The reply was longer than the space set aside. Split the request, or load the model with a [larger window](models/context).
`]);

  fix("tests", ["Las pruebas no arrancan", "Tests do not start"],
    ["No encuentra pruebas o le faltan paquetes.", "It finds no tests or packages are missing."],
    ["No supported tests. Check /languages or use /test setup.", "No test command detected. Type one, such as /test setup pytest -q", "The program or its packages changed since you approved it. Nothing ran.", "ModuleNotFoundError: No module named", "Compilation or test timed out.", "No tests ran."],
    [`
## No encuentra pruebas {#none}

\`/languages\` muestra qué reconoce. En Python busca archivos llamados \`test_algo.py\`. Si usas pytest, npm o Cargo, preséntaselo una vez.

\`\`\`pd
/test setup pytest -q tests
\`\`\`

Verás el comando exacto antes de aprobarlo.

## Falta un módulo {#module}

Las pruebas incluidas no usan paquetes instalados. Instala tus dependencias tú, en \`.venv\` o \`node_modules\`, y usa \`/test setup\`. PatchDawn nunca instala paquetes.

## Pide aprobar otra vez {#again}

Cambió el comando, un archivo de bloqueo o un paquete. Es a propósito. Revisa con \`/test show\` y aprueba de nuevo.

## Funcionan en mi Terminal y aquí no {#different}

La copia no tiene internet, imágenes, archivos ocultos ni servidores locales. Las pruebas que dependen de eso fallarán aunque tu código esté bien.
`, `
## It finds no tests {#none}

\`/languages\` shows what it recognizes. In Python it looks for files named \`test_something.py\`. If you use pytest, npm or Cargo, introduce it once.

\`\`\`pd
/test setup pytest -q tests
\`\`\`

You will see the exact command before approving it.

## A module is missing {#module}

The built-in tests do not use installed packages. Install your dependencies yourself, in \`.venv\` or \`node_modules\`, and use \`/test setup\`. PatchDawn never installs packages.

## It asks for approval again {#again}

The command, a lock file or a package changed. This is on purpose. Review with \`/test show\` and approve again.

## They work in my Terminal and not here {#different}

The copy has no internet, images, hidden files or local servers. Tests that depend on those will fail even if your code is right.
`]);

  fix("slow", ["Responde muy lento", "It answers very slowly"],
    ["Averigua si tarda en leer o en escribir.", "Find out whether it is slow to read or slow to write."],
    ["tight, close other apps", "memory pressure"],
    [`
Después de una respuesta, ejecuta:

\`\`\`pd
/resources
\`\`\`
\`\`\`real
  Time split · reading the prompt 0.2 s · writing 0.7 s
\`\`\`

- **Tarda en leer.** Hay demasiado texto. Usa \`/new\` o \`/compact\`.
- **Tarda en escribir.** El modelo es grande para tu equipo. Mira \`/fit\` y prueba uno menor, o uno de tipo [mezcla de expertos](models/choose/moe).
- **Todo va lento.** Cierra otras apps. Si la memoria se llena, el sistema empieza a usar el disco.

La primera pregunta siempre tarda más porque el modelo debe cargarse. Con batería o calor la computadora también baja el ritmo.

## Lo lento es la pantalla {#screen}

En \`/settings Performance\` activa *Low power* o baja los cuadros por segundo. \`/ambient off\` quita el fondo.
`, `
After a reply, run:

\`\`\`pd
/resources
\`\`\`
\`\`\`real
  Time split · reading the prompt 0.2 s · writing 0.7 s
\`\`\`

- **Slow to read.** There is too much text. Use \`/new\` or \`/compact\`.
- **Slow to write.** The model is large for your machine. Check \`/fit\` and try a smaller one, or a [mixture of experts](models/choose/moe).
- **Everything is slow.** Close other apps. When memory fills up the system starts using the disk.

The first question always takes longer because the model has to load. On battery or when hot, the computer also slows down.

## The screen is what is slow {#screen}

In \`/settings Performance\` turn on *Low power* or lower the frames per second. \`/ambient off\` removes the background.
`]);

  fix("stuck", ["Se quedó esperando", "It is stuck waiting"],
    ["Cómo detenerlo sin perder tu trabajo.", "How to stop it without losing your work."],
    ["Request cancelled. Session preserved.", "Querying"],
    [`
1. Pulsa [[Esc]]. Detiene la respuesta y conserva el chat. En la interfaz simple es [[Ctrl+C]].
2. Mira si hay una pregunta esperando, como \`[y/N]\`. Contesta \`y\`, o pulsa [[Enter]] para decir que no.
3. Si no reacciona, cierra la ventana. Lo guardado sigue ahí.

Al volver:

\`\`\`pd
/tasks
/continue
\`\`\`

\`/continue\` retoma desde el último paso seguro y no repite lo que ya terminó.
`, `
1. Press [[Esc]]. It stops the reply and keeps the chat. In the plain interface it is [[Ctrl+C]].
2. Look for a waiting question, such as \`[y/N]\`. Answer \`y\`, or press [[Enter]] to say no.
3. If it does not react, close the window. Saved work stays there.

When you return:

\`\`\`pd
/tasks
/continue
\`\`\`

\`/continue\` resumes from the last safe step and does not repeat what already finished.
`]);

  fix("wrong", ["La respuesta es incorrecta", "The answer is wrong"],
    ["Inventa datos, repite el mismo error o no entiende.", "It invents facts, repeats the same mistake or misunderstands."],
    ["AssertionError", "The model proposed no changes."],
    [`
- **Inventa datos.** Dale la fuente y pide que use solo ese texto. Lee [por qué pasa](models/mistakes).
- **Repite el error.** Abre \`/new\`. Un chat largo con intentos fallidos lo empuja a fallar igual.
- **No entiende.** Agrega un ejemplo de entrada y de resultado esperado.
- **Olvida lo que dijiste.** Se llenó la [ventana de contexto](models/context).
- **Insiste en algo que ya decidiste.** Guárdalo como decisión del proyecto.

\`\`\`pd
/memory remember database = SQLite
\`\`\`

Si nada funciona, el modelo se quedó corto para esa tarea. Divide el problema o prueba otro.
`, `
- **It invents facts.** Give it the source and ask it to use only that text. Read [why it happens](models/mistakes).
- **It repeats the mistake.** Open \`/new\`. A long chat full of failed attempts pushes it to fail the same way.
- **It misunderstands.** Add an example of the input and the expected result.
- **It forgets what you said.** The [context window](models/context) is full.
- **It insists on something you already decided.** Save it as a project decision.

\`\`\`pd
/memory remember database = SQLite
\`\`\`

If nothing works, the model is not strong enough for that task. Split the problem or try another one.
`]);

  fix("undo", ["Quiero deshacer algo", "I want to undo something"],
    ["Qué comando regresa qué cosa.", "Which command brings back what."],
    ["Nothing to undo.", "Undo is unavailable in plan mode.", "Project writes changed since rewind. Check /backups.", "Chat changed since rewind. Both chats were kept."],
    [`
| Quiero regresar | Comando |
|---|---|
| Una propuesta que aún no acepté | \`/discard\` |
| El último cambio de un archivo | \`/undo store.py\` |
| Todos los archivos de la última tanda | \`/batch undo\` |
| Todo lo que escribió una tarea | \`/rollback 1\` |
| El chat, los archivos o ambos a un momento anterior | \`/rewind\` |
| La versión del programa | \`patchdawn rollback\` en la Terminal |

Todos muestran qué va a pasar y preguntan antes.

## Dice que no puede {#blocked}

Quizá editaste el archivo después. PatchDawn prefiere detenerse antes que borrar tu trabajo. Copia lo que quieras conservar o usa tu historial de Git.

Solo puede deshacer lo que escribió PatchDawn. Lo que tú editaste a mano no está en su registro.
`, `
| I want to bring back | Command |
|---|---|
| A proposal I have not accepted yet | \`/discard\` |
| The last change to one file | \`/undo store.py\` |
| Every file from the latest batch | \`/batch undo\` |
| Everything one task wrote | \`/rollback 1\` |
| The chat, the files or both to an earlier moment | \`/rewind\` |
| The version of the program | \`patchdawn rollback\` in Terminal |

All of them show what will happen and ask first.

## It says it cannot {#blocked}

Perhaps you edited the file afterwards. PatchDawn would rather stop than erase your work. Copy what you want to keep or use your Git history.

It can only undo what PatchDawn wrote. What you edited by hand is not in its records.
`]);

  fix("screen", ["La pantalla se ve rara", "The screen looks wrong"],
    ["Símbolos rotos, colores ilegibles o texto encimado.", "Broken symbols, unreadable colors or overlapping text."],
    ["renderer inactive"],
    [`
1. **Agranda la ventana.** Con 80 columnas o más hay espacio para todo.
2. **Símbolos raros.** Cambia la letra de la Terminal a Menlo o SF Mono. En \`/settings Appearance\` activa *ASCII art only*.
3. **Colores difíciles de leer.** \`/settings Accessibility\` tiene colores claros y colores que no dependen de rojo y verde.
4. **Prueba la interfaz simple.** Imprime líneas, sin animación.

\`\`\`term
CONTINUUM_SIMPLE=1 pd
\`\`\`

Para quitar todos los colores usa \`NO_COLOR=1 pd\`. Para dejar quieto el arte, \`CONTINUUM_REDUCE_MOTION=1 pd\`.
`, `
1. **Make the window larger.** With 80 columns or more there is room for everything.
2. **Odd symbols.** Change the Terminal font to Menlo or SF Mono. In \`/settings Appearance\` turn on *ASCII art only*.
3. **Hard to read colors.** \`/settings Accessibility\` has light colors and colors that do not depend on red and green.
4. **Try the plain interface.** It prints lines, without animation.

\`\`\`term
CONTINUUM_SIMPLE=1 pd
\`\`\`

To remove all colors use \`NO_COLOR=1 pd\`. To keep the art still, \`CONTINUUM_REDUCE_MOTION=1 pd\`.
`]);

  fix("update", ["La actualización dio problemas", "The update caused problems"],
    ["Vuelve a la versión anterior sin perder tus chats.", "Return to the previous version without losing your chats."],
    ["Update unavailable or verification failed. Continuing this session.", "Release unavailable."],
    [`
Si la descarga o la comprobación falla, PatchDawn sigue con la versión que tenías. No quedas a medias.

Si la nueva abre pero algo va mal, regresa desde la Terminal. Existe a partir de la 10.0.0.

\`\`\`term
patchdawn rollback
\`\`\`

Ejecutarlo otra vez vuelve a la nueva. Tus chats y ajustes no se tocan.

## Comprueba la instalación {#check}

Desde la carpeta del paquete:

\`\`\`term
python3 -I install.py --check
\`\`\`
`, `
If the download or the check fails, PatchDawn continues with the version you had. You are never left halfway.

If the new one opens but something is wrong, go back from Terminal. Available from 10.0.0.

\`\`\`term
patchdawn rollback
\`\`\`

Running it again returns to the new one. Your chats and settings are not touched.

## Check the installation {#check}

From the package folder:

\`\`\`term
python3 -I install.py --check
\`\`\`
`]);
})();
