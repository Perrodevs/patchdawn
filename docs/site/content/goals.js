/* Ten things people want to do. Each guide starts from the goal, not from the tool. */
(function () {
  "use strict";
  var A = PD.article;
  A("goals", "talk", ["Conversar con mi modelo local", "Chat with my local model"],
    ["Una charla privada, sin carpetas ni cuentas.", "A private chat, without folders or accounts."],
    [`
Entra con \`c\` en la pantalla de inicio. Es **Companion**, un perfil que solo conversa. No puede leer tus archivos aunque se lo pidas.

## Mejores respuestas con mejores preguntas {#ask}

Un modelo local rinde más cuando le das contexto y un formato.

| En vez de | Prueba |
|---|---|
| Háblame de Roma | Explícame en cinco puntos por qué cayó Roma, para alguien de 15 años |
| Ayúdame a escribir | Reescribe este párrafo más corto y sin tecnicismos: … |
| ¿Está bien? | Señala dos errores de este texto y dime cómo los corregirías |

## Cuando la charla se alarga {#long}

El modelo solo puede leer cierta cantidad de texto a la vez. Si empieza a olvidar cosas, mira cuánto llevas.

\`\`\`pd
/context
\`\`\`

- \`/compact\` resume lo anterior y libera espacio.
- \`/new\` abre un chat limpio, ideal al cambiar de tema.
- \`/btw\` responde una duda suelta sin mezclarla con la conversación.

## Guarda lo que te sirvió {#keep}

\`/copy\` deja la última respuesta en el portapapeles y \`/rename\` le pone nombre al chat para volver después.
`, `
Enter with \`c\` on the start screen. That is **Companion**, a profile that only chats. It cannot read your files even if you ask it to.

## Better answers from better questions {#ask}

A local model does better when you give it context and a format.

| Instead of | Try |
|---|---|
| Tell me about Rome | Explain in five points why Rome fell, for a 15-year-old |
| Help me write | Rewrite this paragraph shorter and without jargon: … |
| Is this right? | Point out two mistakes in this text and say how you would fix them |

## When the chat gets long {#long}

The model can only read so much text at once. If it starts forgetting things, check how much is in use.

\`\`\`pd
/context
\`\`\`

- \`/compact\` summarizes what came before and frees space.
- \`/new\` opens a clean chat, ideal when you change topic.
- \`/btw\` answers a side question without mixing it into the conversation.

## Keep what helped {#keep}

\`/copy\` puts the latest reply on the clipboard and \`/rename\` names the chat so you can return.
`]);

  A("goals", "study", ["Estudiar para un examen", "Study for an exam"],
    ["Crea un tutor que pregunta de a una cosa y no te regala la respuesta.", "Create a tutor that asks one thing at a time and does not give the answer away."],
    [`
## 1. Crea tu tutor {#tutor}

\`\`\`pd
/profile new
\`\`\`

Te pide tres cosas. Un nombre, por ejemplo \`Physics tutor\`. Una base, elige \`3\` para solo conversar. Y las instrucciones:

\`\`\`text Instrucciones de ejemplo
Teach me physics in Spanish. Ask one question at a time. If I am wrong, give a hint before the answer. Use everyday examples.
\`\`\`

Las instrucciones pueden ir en español. Muchos modelos pequeños siguen mejor las que están en inglés, así que prueba ambas.

También puedes armarlo en [el creador de perfiles](customize/profiles), que te prepara el texto.

## 2. Dale tu temario {#topics}

Si tus apuntes están en un archivo, [\`/study\`](commands/study) crea tarjetas y exámenes con citas reales de ese documento.

\`\`\`pd
/library add
/study new
\`\`\`

También puedes pegarlos en el mensaje. Usa [[Ctrl+J]] si quieres bajar de línea sin enviar.

\`\`\`text Mensaje de ejemplo
Estos son mis apuntes de cinemática: …
Hazme diez preguntas, de fácil a difícil. Espera mi respuesta antes de seguir.
\`\`\`

Con tus apuntes delante, el modelo inventa menos que si pregunta de memoria.

## 3. Repite lo que fallaste {#review}

\`\`\`text Mensaje de ejemplo
Haz una tabla con los temas que fallé y una pregunta nueva de cada uno.
\`\`\`

Ponle nombre al chat con \`/rename Kinematics\` y mañana sigue con \`/resume Kinematics\`.

:::warn Comprueba los datos
Un modelo puede dar una fórmula o fecha falsa con total seguridad. Confirma con tu libro antes del examen, sobre todo números, nombres y citas. [Por qué pasa](models/mistakes).
:::

## Si estudias programación {#code}

Abre tu carpeta de práctica con el perfil Balanced y activa las pistas.

\`\`\`pd
/hints on
\`\`\`

PatchDawn te orienta y el código lo escribes tú.
`, `
## 1. Create your tutor {#tutor}

\`\`\`pd
/profile new
\`\`\`

It asks for three things. A name, such as \`Physics tutor\`. A base, choose \`3\` for chat only. And the instructions:

\`\`\`text Example instructions
Teach me physics. Ask one question at a time. If I am wrong, give a hint before the answer. Use everyday examples.
\`\`\`

You can also build it in [the profile creator](customize/profiles), which prepares the text for you.

## 2. Give it your syllabus {#topics}

If your notes are in a file, [\`/study\`](commands/study) makes cards and exams with real quotes from that document.

\`\`\`pd
/library add
/study new
\`\`\`

You can also paste them into the message. Use [[Ctrl+J]] for a new line without sending.

\`\`\`text Example message
These are my kinematics notes: …
Ask me ten questions, from easy to hard. Wait for my answer before moving on.
\`\`\`

With your notes in front of it, the model invents less than when it asks from memory.

## 3. Repeat what you got wrong {#review}

\`\`\`text Example message
Make a table of the topics I got wrong and one new question for each.
\`\`\`

Name the chat with \`/rename Kinematics\` and continue tomorrow with \`/resume Kinematics\`.

:::warn Check the facts
A model can state a false formula or date with full confidence. Confirm with your book before the exam, especially numbers, names and quotes. [Why it happens](models/mistakes).
:::

## If you study programming {#code}

Open your practice folder with the Balanced profile and turn hints on.

\`\`\`pd
/hints on
\`\`\`

PatchDawn guides you and you write the code.
`]);

  A("goals", "research", ["Investigar un tema", "Research a topic"],
    ["Compara fuentes con citas y usa el modelo para ordenar ideas, no como fuente.", "Compare sources with quotes, and use the model to organize ideas, not as a source."],
    [`
## Deja que busque y compare {#engine}

\`\`\`pd
/research deep ¿Por qué desaparecen las abejas?
\`\`\`

[\`/research\`](commands/research) busca en varios lugares y separa lo que confirman fuentes independientes de lo que dice una sola, las opiniones y los desacuerdos. Antes de cada búsqueda ves las palabras y los sitios exactos. Para comprobar una frase, usa \`/research verify\`.

No necesitas instalar nada más. Para buscar en toda la web hace falta [un servidor SearXNG o una clave](start/needs#research).

Un chat normal no busca en internet. Si prefieres traer tú las fuentes, sigue estos pasos.

## 1. Empieza por las preguntas {#questions}

\`\`\`text Mensaje de ejemplo
Voy a investigar por qué desaparecen las abejas. Dame ocho preguntas que debería poder contestar, separadas en causas, pruebas y desacuerdos entre expertos.
\`\`\`

## 2. Lleva las fuentes al chat {#sources}

Copia un párrafo de un artículo confiable y pide algo concreto sobre ese texto.

\`\`\`text Mensaje de ejemplo
Usa solo el texto de abajo. Resume qué afirma, qué prueba presenta y qué no demuestra. Si algo no está, dilo.
…
\`\`\`

«Usa solo el texto» y «si no está, dilo» reducen las invenciones. No las eliminan.

## 3. Contrasta {#compare}

- Pide el mejor argumento contrario a tu conclusión.
- Nunca copies una cita, enlace o cifra que venga del modelo sin encontrarla tú en la fuente.
- Si el tema es reciente, da por hecho que el modelo no lo conoce.

## 4. Ordena el resultado {#order}

Trabaja un tema por chat y nómbralos con \`/rename\`. \`/history search\` encuentra una palabra dentro del chat y \`/copy\` lleva la última respuesta a tu documento.
`, `
## Let it search and compare {#engine}

\`\`\`pd
/research deep Why are bees disappearing?
\`\`\`

[\`/research\`](commands/research) looks in several places and keeps what independent sources confirm apart from what only one says, opinions and disagreements. Before each search you see the exact words and sites. To check a statement, use \`/research verify\`.

You need nothing else installed. Searching the whole web takes [a SearXNG server or a key](start/needs#research).

An ordinary chat does not search the internet. If you prefer to bring the sources yourself, follow these steps.

## 1. Start with questions {#questions}

\`\`\`text Example message
I am researching why bees are disappearing. Give me eight questions I should be able to answer, split into causes, evidence and disagreements among experts.
\`\`\`

## 2. Bring the sources to the chat {#sources}

Copy a paragraph from a trustworthy article and ask for something specific about that text.

\`\`\`text Example message
Use only the text below. Summarize what it claims, what evidence it gives and what it does not show. If something is missing, say so.
…
\`\`\`

“Use only the text” and “if it is missing, say so” reduce invention. They do not remove it.

## 3. Compare {#compare}

- Ask for the best argument against your conclusion.
- Never copy a quote, link or figure from the model without finding it in the source yourself.
- If the topic is recent, assume the model does not know about it.

## 4. Organize the result {#order}

Keep one topic per chat and name them with \`/rename\`. \`/history search\` finds a word inside the chat and \`/copy\` takes the latest reply to your document.
`]);

  A("goals", "build", ["Programar una aplicación", "Build an application"],
    ["Empieza pequeño, prueba cada paso y crece desde algo que funciona.", "Start small, test each step and grow from something that works."],
    [`
Un modelo local de tamaño medio resuelve bien tareas pequeñas y se pierde con encargos enormes. «Hazme una app de notas» suele fallar. «Crea una función que guarde una nota en un archivo» suele salir.

## 1. Crea la carpeta {#folder}

En la Terminal:

\`\`\`term
mkdir ~/notes-app
cd ~/notes-app
pd
\`\`\`

Elige la opción \`2\`, que usa la carpeta actual, y el modo **Isolated**.

## 2. Pide la primera pieza {#first}

\`\`\`pd
Create notes.py with a function add_note(path, text) that appends one line to a text file. Reject empty text. Add test_notes.py with three tests.
\`\`\`

Un buen pedido dice **qué** crear, **dónde** y **cómo se sabe que funciona**.

## 3. Revisa y prueba {#loop}

\`\`\`pd
/diff
/test
/apply
\`\`\`

Repite el ciclo con la siguiente pieza. Listar notas, buscarlas, borrarlas.

## 4. Divide lo grande {#split}

Cuando el objetivo tenga varios pasos, conviértelo en plan.

\`\`\`pd
/goal draft Add search and delete to the notes app
\`\`\`

El modelo propone los pasos y tú los corriges antes de aceptar. Con \`/goal next 1\` avanza de uno en uno.

:::note Los archivos de prueba están protegidos
Pide pruebas y el modelo puede escribir un archivo nuevo. Cuando un archivo de pruebas ya existe, el modelo no puede editarlo. Así no «arregla» un error cambiando el examen.
:::

## 5. Guarda versiones {#save}

Con Git, \`/commit\` guarda cada avance. Si algo sale mal vuelves al último punto bueno. Para empezar, ejecuta \`git init\` una vez en la Terminal.
`, `
A mid-size local model handles small tasks well and gets lost with huge ones. “Make me a notes app” usually fails. “Create a function that saves a note to a file” usually works.

## 1. Create the folder {#folder}

In Terminal:

\`\`\`term
mkdir ~/notes-app
cd ~/notes-app
pd
\`\`\`

Choose option \`2\`, which uses the current folder, and **Isolated** mode.

## 2. Ask for the first piece {#first}

\`\`\`pd
Create notes.py with a function add_note(path, text) that appends one line to a text file. Reject empty text. Add test_notes.py with three tests.
\`\`\`

A good request says **what** to create, **where** and **how you know it works**.

## 3. Review and test {#loop}

\`\`\`pd
/diff
/test
/apply
\`\`\`

Repeat the cycle with the next piece. List notes, search them, delete them.

## 4. Split what is large {#split}

When the goal has several steps, turn it into a plan.

\`\`\`pd
/goal draft Add search and delete to the notes app
\`\`\`

The model suggests the steps and you correct them before accepting. \`/goal next 1\` moves forward one at a time.

:::note Test files are protected
Ask for tests and the model can write a new file. Once a test file exists, the model cannot edit it. That way it cannot “fix” a bug by changing the exam.
:::

## 5. Save versions {#save}

With Git, \`/commit\` saves each step forward. If something goes wrong you return to the last good point. To begin, run \`git init\` once in Terminal.
`]);

  A("goals", "bug", ["Corregir un error", "Fix a bug"],
    ["Reproduce, describe, corrige y comprueba. En ese orden.", "Reproduce, describe, fix and check. In that order."],
    [`
## 1. Consigue que falle {#reproduce}

Si hay pruebas, \`/test\` las ejecuta en una copia. Si no las hay, escribe un ejemplo exacto de lo que pasa y lo que esperabas.

## 2. Describe el fallo {#describe}

\`\`\`pd
In store.py, total(15, 3) returns 18 and it must return 45. Fix only that function.
\`\`\`

Un ejemplo con números vale más que «no funciona». Si tienes un mensaje de error, pégalo completo.

Para nombrar un archivo exacto escribe \`@\` y elige de la lista.

## 3. Lee el cambio {#read}

\`\`\`pd
/diff
\`\`\`

Pregúntate tres cosas. ¿Toca solo lo necesario? ¿Entiendo cada línea? ¿Quitó alguna comprobación? Si no entiendes algo, \`/explain\` lo recorre línea por línea.

## 4. Comprueba y aplica {#check}

\`\`\`pd
/test
/apply
\`\`\`

## Si no sale a la primera {#retry}

- **Repite el mismo error.** Abre un chat con \`/new\` y explica el problema desde cero.
- **Arregla una cosa y rompe otra.** \`/refs\` muestra quién más usa esa función.
- **El cambio es muy grande.** Con \`/pick\` conservas la parte buena.
- **Quieres otra opinión.** \`/review store.py\` se la pide a otro modelo.
- **Ya lo aplicaste.** \`/undo\` lo regresa.
`, `
## 1. Make it fail {#reproduce}

If there are tests, \`/test\` runs them in a copy. If not, write an exact example of what happens and what you expected.

## 2. Describe the failure {#describe}

\`\`\`pd
In store.py, total(15, 3) returns 18 and it must return 45. Fix only that function.
\`\`\`

An example with numbers is worth more than “it does not work”. If you have an error message, paste all of it.

To name an exact file, type \`@\` and choose from the list.

## 3. Read the change {#read}

\`\`\`pd
/diff
\`\`\`

Ask yourself three things. Does it touch only what is needed? Do I understand every line? Did it remove a check? If something is unclear, \`/explain\` goes through it line by line.

## 4. Check and apply {#check}

\`\`\`pd
/test
/apply
\`\`\`

## If it does not work the first time {#retry}

- **It repeats the same mistake.** Open a chat with \`/new\` and explain the problem from scratch.
- **It fixes one thing and breaks another.** \`/refs\` shows who else uses that function.
- **The change is too large.** With \`/pick\` you keep the good part.
- **You want another opinion.** \`/review store.py\` asks another model.
- **You already applied it.** \`/undo\` brings it back.
`]);

  A("goals", "understand", ["Entender un proyecto", "Understand a project"],
    ["Explora código ajeno en modo de solo lectura.", "Explore someone else’s code in read-only mode."],
    [`
Abre la carpeta y elige **3 · Plan**. En ese modo ninguna respuesta puede cambiar un archivo.

## 1. Mira el mapa {#map}

\`\`\`pd
/files
/deps
\`\`\`

\`/files\` lista lo que PatchDawn puede leer. \`/deps\` muestra qué archivo necesita a cuál.

## 2. Pregunta por el recorrido {#path}

\`\`\`pd
Where is the total calculated? Name the file and the function.
\`\`\`

Pide siempre archivo y función. Es fácil de comprobar y el modelo se compromete con algo concreto.

## 3. Sigue un nombre {#follow}

\`\`\`pd
/index total
\`\`\`
\`\`\`real
  store.py:1 · disk · definition · total
  test_store.py:3 · disk · reference · total
  test_store.py:8 · disk · reference · total
\`\`\`

La primera línea dice dónde nace. Las demás, quién lo usa. Este comando no usa el modelo, así que no inventa.

## 4. Pide una explicación completa {#explain}

\`\`\`pd
/skill explain store.py
\`\`\`

## 5. Averigua de dónde salió {#origin}

Si el archivo lo escribió PatchDawn, \`/why store.py\` muestra el mensaje, el modelo y las pruebas detrás de cada línea. Para el resto, \`/git\` muestra los cambios sin guardar.
`, `
Open the folder and choose **3 · Plan**. In that mode no answer can change a file.

## 1. Look at the map {#map}

\`\`\`pd
/files
/deps
\`\`\`

\`/files\` lists what PatchDawn can read. \`/deps\` shows which file needs which.

## 2. Ask about the path {#path}

\`\`\`pd
Where is the total calculated? Name the file and the function.
\`\`\`

Always ask for a file and a function. It is easy to check and the model commits to something concrete.

## 3. Follow a name {#follow}

\`\`\`pd
/index total
\`\`\`
\`\`\`real
  store.py:1 · disk · definition · total
  test_store.py:3 · disk · reference · total
  test_store.py:8 · disk · reference · total
\`\`\`

The first line says where it is born. The others, who uses it. This command does not use the model, so it does not invent.

## 4. Ask for a full explanation {#explain}

\`\`\`pd
/skill explain store.py
\`\`\`

## 5. Find out where it came from {#origin}

If PatchDawn wrote the file, \`/why store.py\` shows the message, model and tests behind each line. For the rest, \`/git\` shows unsaved changes.
`]);

  A("goals", "recover", ["Recuperar un chat anterior", "Recover a previous chat"],
    ["Encuéntralo aunque no recuerdes el nombre ni el día.", "Find it even if you do not remember the name or the day."],
    [`
## El camino corto {#short}

- **Era el último.** Escribe \`/resume\`.
- **Recuerdas una palabra.** Escribe \`/chats\` y esa palabra.
- **Recuerdas el título.** Escribe \`/resume\` y el título exacto.

\`\`\`pd
/chats planet
\`\`\`
\`\`\`real
  /resume 1 · 24/12 01:41 · Saturn · Which planet has the most visible rings? Answer in one sentence.
\`\`\`

¿Olvidaste el comando? Escribe \`/help buscar chat de pizza\`. En pantalla completa, selecciona \`/chats pizza\` con las flechas. Presiona [[Enter]] para revisar el comando y otra vez para buscar. Elige un resultado con las flechas y ábrelo con [[Enter]]. Si el chat no tiene título, dale uno con \`/rename Recetas\`.

## No aparece {#missing}

Revisa el perfil y la carpeta encima de los resultados. Si ves \`No matches\`, elige **Clear the search** o pulsa [[Ctrl+U]] para quitar el filtro. Con **Choose another profile to look in** puedes seleccionar otro perfil y buscar allí las mismas palabras. Cada perfil conserva sus propios chats.

Busca palabras del título o de tus mensajes. Una palabra que solo usó el modelo no aparece en la búsqueda. Si aún falta el chat, revisa estos puntos.

1. **Estás en otro perfil.** Una charla de Companion no aparece en Balanced. Compruébalo con \`/status\` y cambia con \`/profile\`.
2. **Abriste otra carpeta.** Usa \`/project\` y elige la de entonces. Si moviste o renombraste la carpeta, PatchDawn la ve como nueva.
3. **Usaste \`/btw\`.** Esas preguntas no se guardan.
4. **Está archivado.** Pulsa [[Tab]] en \`/chats\` hasta ver los archivados. Con [[Ctrl+A]] lo recuperas.

## Quieres un mensaje, no un chat {#message}

Con el chat abierto:

\`\`\`pd
/history search rings
\`\`\`

## Se cerró a la mitad {#crash}

Si había una tarea en curso, \`/tasks\` la muestra y \`/continue\` la retoma desde el último paso seguro. Los cambios propuestos siguen en \`/diff\`.
`, `
## The short way {#short}

- **It was the last one.** Type \`/resume\`.
- **You remember a word.** Type \`/chats\` and that word.
- **You remember the title.** Type \`/resume\` and the exact title.

\`\`\`pd
/chats planet
\`\`\`
\`\`\`real
  /resume 1 · 24/12 01:41 · Saturn · Which planet has the most visible rings? Answer in one sentence.
\`\`\`

Forgot the command? Type \`/help find a chat about pizza\`. In full screen, select \`/chats pizza\` with the arrows. Press [[Enter]] to review the command and again to search. Use the arrows and [[Enter]] to open a result. If the chat has no title, give it one with \`/rename Recipes\`.

## It is not there {#missing}

Check the profile and folder above the results. If you see \`No matches\`, select **Clear the search** or press [[Ctrl+U]] to remove the filter. Select **Choose another profile to look in** to pick another profile and search there for the same words. Each profile keeps its own chats.

Search looks through titles and your own messages. A word that appears only in a model reply won’t match. If the chat is still missing, check the following.

1. **You are in another profile.** A Companion chat does not appear in Balanced. Check with \`/status\` and switch with \`/profile\`.
2. **You opened another folder.** Use \`/project\` and choose the original one. If you moved or renamed the folder, PatchDawn sees it as new.
3. **You used \`/btw\`.** Those questions are not saved.
4. **It is archived.** Press [[Tab]] in \`/chats\` until you see archived chats. [[Ctrl+A]] brings it back.

## You want a message, not a chat {#message}

With the chat open:

\`\`\`pd
/history search rings
\`\`\`

## It closed halfway {#crash}

If a task was running, \`/tasks\` shows it and \`/continue\` resumes from the last safe step. Proposed changes are still in \`/diff\`.
`]);

  A("goals", "switch", ["Cambiar de modelo", "Switch models"],
    ["Uno para siempre, uno para hoy o uno distinto por tarea.", "One for good, one for today or a different one per task."],
    [`
| Quiero | Uso |
|---|---|
| Cambiar solo por ahora | \`/model\` |
| Cambiar y que se recuerde | \`/setup\` |
| Un modelo por perfil | \`/profile model\` |
| Uno distinto para el equipo de agentes | \`/route team\` |
| Un servicio en la nube | \`/provider\` |

## ¿No está en la lista? {#list}

PatchDawn muestra lo que ofrece el servidor. Descarga el modelo en LM Studio u Ollama y repite el comando.

## ¿Cuál es mejor? {#better}

Depende de tu computadora y de lo que hagas. Hay dos comandos para salir de dudas.

- \`/fit\` calcula cuáles caben en tu memoria.
- \`/eval run\` les pone a todos el mismo examen de 30 tareas de Python.

En las mediciones de la versión 10.0.0, en una Mac con M5 Pro y 24 GB, \`qwen3.5-9b\` resolvió 83 de 90 intentos y \`qwen2.5-coder-7b-instruct\` 76 de 90. Son tareas cortas, dos modelos y una sola computadora. No predicen tu caso.

## Servicios externos {#cloud}

Al elegir uno, tu mensaje sale de la computadora. PatchDawn te muestra qué va a enviar y espera tu confirmación. Puede tener costo. Si activas \`/offline on\`, no podrá conectarse.
`, `
| I want | I use |
|---|---|
| To switch just for now | \`/model\` |
| To switch and have it remembered | \`/setup\` |
| One model per profile | \`/profile model\` |
| A different one for the agent team | \`/route team\` |
| A cloud service | \`/provider\` |

## Not in the list? {#list}

PatchDawn shows what the server offers. Download the model in LM Studio or Ollama and repeat the command.

## Which one is better? {#better}

It depends on your computer and on what you do. Two commands settle it.

- \`/fit\` works out which ones fit in your memory.
- \`/eval run\` gives them all the same exam of 30 Python tasks.

In the measurements for version 10.0.0, on a Mac with M5 Pro and 24 GB, \`qwen3.5-9b\` solved 83 of 90 attempts and \`qwen2.5-coder-7b-instruct\` 76 of 90. Those are short tasks, two models and a single computer. They do not predict your case.

## External services {#cloud}

When you choose one, your message leaves the computer. PatchDawn shows what it will send and waits for your confirmation. It may cost money. With \`/offline on\` it cannot connect.
`]);

  A("goals", "personal", ["Personalizar PatchDawn", "Customize PatchDawn"],
    ["Fondo, letrero, colores y una forma de responder a tu gusto.", "Background, banner, colors and a way of answering that suits you."],
    [`
## El fondo {#world}

\`\`\`pd
/theme
\`\`\`

Hay 20 mundos animados y el logotipo original. Puedes [verlos aquí](customize/worlds) antes de elegir. Reaccionan al trabajo. En *Living Network*, por ejemplo, el color indica si el modelo lee, escribe o prueba.

## El letrero {#banner}

\`\`\`pd
/settings Banner
\`\`\`

Tamaño, estilo de letra y degradado. [Diséñalo aquí](customize/banner) y copia las opciones.

## Más tranquilo {#calm}

- \`/ambient off\` quita la escena.
- \`/effects off\` quita las reacciones de luz.
- En \`/settings Appearance\`, *Focus Mode* oculta el cielo mientras conversas.
- \`/settings Performance\` tiene un modo de bajo consumo.

## Más legible {#access}

\`/settings Accessibility\` ofrece colores claros, colores que no dependen de distinguir rojo y verde, texto simple para lector de pantalla, teclas Vim y avisos de macOS cuando termina un trabajo largo.

## Su forma de contestar {#voice}

\`\`\`pd
/profile learn
\`\`\`

Escribe una preferencia, como «da primero un ejemplo», y confírmala. Para algo más completo crea un [perfil propio](customize/profiles).
`, `
## The background {#world}

\`\`\`pd
/theme
\`\`\`

There are 20 animated worlds and the original logo. You can [see them here](customize/worlds) before choosing. They react to work. In *Living Network*, for example, the color shows whether the model reads, writes or tests.

## The banner {#banner}

\`\`\`pd
/settings Banner
\`\`\`

Size, lettering and gradient. [Design it here](customize/banner) and copy the options.

## Calmer {#calm}

- \`/ambient off\` removes the scene.
- \`/effects off\` removes the light reactions.
- In \`/settings Appearance\`, *Focus Mode* hides the sky while you chat.
- \`/settings Performance\` has a low power mode.

## Easier to read {#access}

\`/settings Accessibility\` offers light colors, colors that do not depend on telling red from green, plain text for screen readers, Vim keys and macOS alerts when long work finishes.

## The way it answers {#voice}

\`\`\`pd
/profile learn
\`\`\`

Write a preference, such as “give an example first”, and confirm it. For something more complete create [your own profile](customize/profiles).
`]);

  A("goals", "safe", ["Usarlo de manera segura", "Use it safely"],
    ["Cinco hábitos que evitan casi todos los sustos.", "Five habits that prevent almost every scare."],
    [`
1. **Trabaja en Isolated.** Es la opción que se elige con [[Enter]]. Los cambios esperan tu \`/apply\`.
2. **Ten una copia.** Usa Git, Time Machine o duplica la carpeta. \`/undo\` ayuda, pero no reemplaza un respaldo.
3. **Lee antes de aceptar.** \`/diff\` siempre, sobre todo si el cambio toca contraseñas, pagos o borrado de datos.
4. **Abre solo proyectos de confianza.** Las pruebas ejecutan código del proyecto. La copia aislada limita el daño, pero no es una caja fuerte.
5. **No pegues secretos.** Ni contraseñas ni claves. PatchDawn intenta ocultarlas, y ese filtro puede fallar.

## Una lista antes de usar un proyecto importante {#checklist}

{{checklist safe}}

## Si quieres garantía de que nada sale {#offline}

\`\`\`pd
/offline on
\`\`\`

Lee después [qué puede salir de tu computadora](security/leaves), que explica también lo que este modo no controla.
`, `
1. **Work in Isolated.** It is the option you get with [[Enter]]. Changes wait for your \`/apply\`.
2. **Keep a copy.** Use Git, Time Machine or duplicate the folder. \`/undo\` helps but does not replace a backup.
3. **Read before accepting.** Always \`/diff\`, especially if the change touches passwords, payments or deleting data.
4. **Only open projects you trust.** Tests run the project’s code. The isolated copy limits the damage, but it is not a vault.
5. **Do not paste secrets.** No passwords or keys. PatchDawn tries to hide them, and that filter can miss.

## A checklist before using an important project {#checklist}

{{checklist safe}}

## If you want to be sure nothing leaves {#offline}

\`\`\`pd
/offline on
\`\`\`

Then read [what can leave your computer](security/leaves), which also explains what this mode does not control.
`]);
})();
