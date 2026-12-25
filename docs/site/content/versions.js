/* What is published and what is only planned. */
(function () {
  "use strict";
  var A = PD.article;
  PD.releases = [
    /* version, release that carries it or "public", title, changes */
    ["12.5.0", "public", ["Resultados que puedes comprobar", "Results you can trust"], [
      ["`/proof` muestra qué cambió, qué se probó y qué falta. Si la IA dice que hizo algo y no lo hizo, PatchDawn te avisa.", "`/proof` shows what changed, what was tested and what is left. If the AI says it did something and it did not, PatchDawn tells you."],
      ["`/timeline` y `/restore` devuelven tus archivos a otro momento. «Deshaz eso» y `/redo` funcionan sin la IA.", "`/timeline` and `/restore` take your files back to any moment. “Undo that” and `/redo` work without the AI."],
      ["Menús, mensajes y errores en español. Elígelo con `/language`.", "Menus, messages and errors speak Spanish. Choose it with `/language`."],
      ["Si repartes trabajos entre computadoras, escribe `/fleet allow` una vez para renovar sus permisos.", "If you share jobs between computers, type `/fleet allow` once to renew their permissions."]
    ]],
    ["12.4.0", "public", ["Modo doctor y palabras sencillas", "Doctor mode and plain words"], [
      ["El modo doctor, en `/settings` o con `/doctor`, revisa el programa, tu IA, las conexiones y los comandos. Si algo falla, dice qué hacer.", "Doctor mode, in `/settings` or with `/doctor`, checks the program, your AI, the connections and the commands. If something fails, it says what to do."],
      ["Los ajustes, los comandos y `/status` se explican sin términos técnicos.", "Settings, commands and `/status` are explained without technical terms."]
    ]],
    ["12.3", "12.4.0", ["Pide lo que quieras", "Say what you want"], [
      ["Escribe «cambia el tema» o «quiero estudiar mis apuntes». PatchDawn propone la función y pregunta antes de abrirla.", "Write “change the theme” or “I want to study my notes”. PatchDawn offers the function and asks before opening it."],
      ["Un comando sin su palabra ahora pregunta qué falta.", "A command without its word now asks for it."]
    ]],
    ["12.2", "12.4.0", ["Investigar es más fácil", "Easier research"], [
      ["`/research` responde primero y dice cuánto puedes confiar en la respuesta.", "`/research` answers first and says how far to trust it."]
    ]],
    ["12.1.1", "public", ["Investiga con varias fuentes", "Research with many sources"], [
      ["`/research quick`, `deep` y `verify` buscan en documentación, artículos científicos, foros y Wikipedia. Cada búsqueda muestra antes las palabras y sitios exactos.", "`/research quick`, `deep` and `verify` search documentation, papers, forums and Wikipedia. Each search first shows the exact words and sites."],
      ["Separa lo que confirman fuentes independientes de opiniones, hipótesis y desacuerdos. Si falta evidencia, lo dice.", "It keeps what independent sources confirm apart from opinions, hypotheses and disagreements. If evidence is lacking, it says so."],
      ["Añade tu servidor SearXNG o un foro con `/research sources`.", "Add your SearXNG server or a forum with `/research sources`."]
    ]],
    ["12.0", "12.1.1", ["Estudio", "Study"], [
      ["`/study` crea tarjetas y exámenes de tus documentos y te recuerda cuándo repasar.", "`/study` makes cards and exams from your documents and tells you when to review."]
    ]],
    ["11.5", "12.1.1", ["Biblioteca", "Library"], [
      ["`/library` responde sobre tus PDF, Word, diapositivas y notas con citas que sí están en el documento.", "`/library` answers about your PDF, Word, slides and notes with quotes that really are in the document."]
    ]],
    ["11.0", "12.1.1", ["Elige con datos", "Choose with data"], [
      ["`/tune` muestra la velocidad y calidad medidas de cada modelo en tu computadora.", "`/tune` shows the measured speed and quality of each model on your computer."],
      ["`/eval case add` convierte un arreglo comprobado en una prueba tuya.", "`/eval case add` turns a proven fix into your own test."]
    ]],
    ["10.3", "12.1.1", ["Lo que sabe y lo que lee", "What it knows and what it reads"], [
      ["`/remember` guarda algo sobre ti solo si lo escribes.", "`/remember` keeps something about you only if you type it."],
      ["`/context` muestra cada parte del siguiente mensaje y `/map` dibuja tu proyecto.", "`/context` shows each part of the next message and `/map` draws your project."]
    ]],
    ["10.2.0", "public", ["Tu biblioteca de chats y arreglos verificados", "Your chat library and verified fixes"], [
      ["Marca chats con `/favorite` y oculta los que ya no uses con `/archive`. Nada se borra y ambos se deshacen repitiendo el comando.", "Mark chats with `/favorite` and hide the ones you no longer use with `/archive`. Nothing is deleted, and repeating the command undoes it."],
      ["Prueba otra idea en una copia de la conversación con `/fork`. El chat original queda igual.", "Try another idea in a copy of the conversation with `/fork`. The original chat stays the same."],
      ["Encuentra chats por fecha, modelo o proyecto con `/sessions week`, `/sessions model qwen` o `/sessions projects`.", "Find chats by date, model or project with `/sessions week`, `/sessions model qwen` or `/sessions projects`."],
      ["`/test` puede decirte qué prueba de Python fallaba antes del cambio y pasa después. Solo funciona con unittest.", "`/test` can tell you which Python test failed before the change and passed after it. It only works with unittest."]
    ]],
    ["10.1.0", "public", ["Dilo con tus palabras", "Say what you want"], [
      ["Prueba `/help buscar chat de pizza`. Verás `/chats pizza` entre las sugerencias. La ayuda entiende frases en español e inglés sin llamar a un modelo.", "Try `/help find a chat about pizza`. Look for `/chats pizza` in the suggestions. Help understands English and Spanish phrases without calling a model."],
      ["`/chats` muestra el perfil y el proyecto cuando lo hay. Si no hay coincidencias, puedes limpiar el filtro o elegir otro perfil para buscar allí las mismas palabras.", "`/chats` shows the profile and project when applicable. If nothing matches, clear the filter or choose another profile to search there for the same words."],
      ["La búsqueda descarta antes los mensajes que no coinciden y conserva el orden de los resultados. Al abrir un chat sin nombre, verás una pista para usar `/rename`.", "Search skips unrelated messages earlier while keeping results in order. Open an unnamed chat to see a hint about `/rename`."]
    ]],
    ["10.0.0", "public", ["Compatibilidad y regreso", "Compatibility and rollback"], [["Vuelve a la versión anterior con `patchdawn rollback`, aunque la nueva no abra.", "Return to the previous version with `patchdawn rollback`, even if the new one cannot start."], ["Los comandos, ajustes y datos guardados se mantienen compatibles en toda la serie 10.", "Commands, settings and saved data stay compatible throughout series 10."]]],
    ["9.3", "10.0.0", ["Caja negra", "Black box"], [["`/why` muestra el mensaje, el modelo, las pruebas y la aprobación detrás de cada línea.", "`/why` shows the message, model, tests and approval behind every line."], ["`/replay` repasa un chat paso a paso.", "`/replay` steps through a saved chat."]]],
    ["9.2", "10.0.0", ["Varias computadoras", "Several computers"], [["`/fleet share` reparte trabajos con permiso para archivos concretos.", "`/fleet share` hands out jobs with permission for named files."]]],
    ["9.1", "10.0.0", ["Planes sin supervisión", "Unattended plans"], [["`/away` avanza planes con límite de horas, llamadas y batería. Nada se aplica hasta que revisas.", "`/away` works on plans with limits on hours, calls and battery. Nothing is applied until you review."]]],
    ["9.0", "10.0.0", ["Aprender", "Learn"], [["`/explain` explica un cambio línea por línea.", "`/explain` explains a change line by line."], ["`/hints` da pistas en lugar de código.", "`/hints` gives hints instead of code."]]],
    ["8.3", "10.0.0", ["Linux", "Linux"], [["Funciona en Linux con los mismos permisos.", "Runs on Linux with the same permissions."]]],
    ["8.2", "10.0.0", ["Servidores MCP y ganchos", "MCP servers and hooks"], [["Agrega servidores MCP instalados con acceso limitado.", "Add installed MCP servers with limited access."], ["`/hook` ejecuta un comando tuyo después de aplicar.", "`/hook` runs your own command after applying."]]],
    ["8.1", "10.0.0", ["Editores", "Editors"], [["`patchdawn acp` permite usarlo desde un editor compatible.", "`patchdawn acp` lets a compatible editor use it."]]],
    ["8.0.0", "public", ["Habilidades abiertas", "Open skills"], [["Acepta carpetas `SKILL.md` hechas para otras herramientas, después de revisarlas.", "Accepts `SKILL.md` folders made for other tools, after you review them."]]],
    ["7.3", "8.0.0", ["Accesibilidad", "Accessibility"], [["Colores claros, colores seguros, texto para lector de pantalla, teclas Vim y avisos.", "Light colors, safe colors, screen reader text, Vim keys and alerts."]]],
    ["7.2", "8.0.0", ["Git con permiso", "Git with permission"], [["`/commit` y `/branch` guardan y separan tu trabajo.", "`/commit` and `/branch` save and separate your work."]]],
    ["7.1", "8.0.0", ["Revisión por partes", "Review in parts"], [["`/pick` acepta o rechaza cada parte de una propuesta.", "`/pick` accepts or rejects each part of a proposal."]]],
    ["7.0", "8.0.0", ["Contenedor opcional", "Optional container"], [["`/container` ejecuta las pruebas en una máquina Linux aislada.", "`/container` runs tests in an isolated Linux machine."]]],
    ["6.5.1", "public", ["Encontrar chats y comandos", "Find chats and commands"], [["`/chats` busca por palabras que escribiste.", "`/chats` searches by words you wrote."], ["El menú entiende palabras en español.", "The menu understands Spanish keywords."]]],
    ["6.5.0", "public", ["Perfiles de IA", "AI Profiles"], [["Conversa sin abrir un proyecto y crea perfiles propios.", "Chat without opening a project and create your own profiles."], ["Diseña el letrero, menciona archivos con `@` y pregunta con `/btw`.", "Design the banner, mention files with `@` and ask with `/btw`."], ["Incluye todo lo anterior, desde los 21 mundos hasta `/rewind`, `/check` y `/offline`.", "Includes everything before it, from the 21 worlds to `/rewind`, `/check` and `/offline`."]]]
  ];

  A("versions", "published", ["Publicada y por venir", "Published and to come"],
    ["Qué versión se descarga hoy y qué le falta a una anterior.", "Which version you download today and what an older one lacks."],
    [`
Esta guía describe [PatchDawn ${PD.current}](https://github.com/Perrodevs/patchdawn/releases/tag/v${PD.current}). Prueba \`/help buscar chat de pizza\` para [recuperar una conversación](goals/recover).

Para instalarla, sigue la [guía de instalación](start/install). Puedes descargar el ZIP y comprobarlo sin iniciar sesión en GitHub.

Lo que aún no existe está aparte, en [Qué sigue](versions/next).

## Si tienes una versión anterior {#missing}

Estos comandos llegaron después de la 6.5. Cada uno lleva el número de la versión donde apareció.

{{newer}}

El soporte para Linux llegó en la 8.3 y la búsqueda de \`/chats\` por palabras en la 6.5.1.

## Cómo saber cuál tienes {#mine}

La pantalla de inicio muestra el número a la derecha del nombre. Desde la 10.0.0 también puedes preguntarlo en la Terminal.

\`\`\`term
patchdawn --version
\`\`\`
`, `
This guide covers [PatchDawn ${PD.current}](https://github.com/Perrodevs/patchdawn/releases/tag/v${PD.current}). Try \`/help find a chat about pizza\` to [recover a conversation](goals/recover).

Follow the [installation guide](start/install) to download and verify the ZIP. You can do both without signing in to GitHub.

What does not exist yet has its own page, [What comes next](versions/next).

## If you have an older version {#missing}

These commands arrived after 6.5. Each one shows the version where it appeared.

{{newer}}

Linux support arrived in 8.3, and searching \`/chats\` by words in 6.5.1.

## How to tell which one you have {#mine}

The start screen shows the number to the right of the name. From 10.0.0 you can also ask in Terminal.

\`\`\`term
patchdawn --version
\`\`\`
`]);

  A("versions", "history", ["Qué cambió en cada una", "What changed in each"],
    ["Desde la " + PD.current + " hacia atrás. Algunas mejoras se publicaron juntas.", "From " + PD.current + " back. Some changes shipped together."],
    [`
{{releases}}

El registro completo, con todas las versiones anteriores, está en [CHANGELOG.md](doc:../CHANGELOG.md), en inglés.
`, `
{{releases}}

The full record, with every earlier version, is in [CHANGELOG.md](doc:../CHANGELOG.md).
`]);

  A("versions", "next", ["Qué sigue", "What comes next"],
    ["Tres objetivos y lo que aún falta para cada uno.", "Three goals and the work remaining for each."],
    [`
:::warn En desarrollo
Las funciones pendientes aún no tienen fecha y pueden cambiar.
:::

## 1. Que sea facilísimo {#easy}

**Hoy** puedes [buscar una acción con tus palabras](commands/help) y revisar un ejemplo antes de ejecutarla. Prueba \`/help cambiar el fondo\`.

También puedes [marcar chats favoritos](commands/favorite) y [archivar los que ya no uses](commands/archive). **Falta** comprobarlo con personas que empiezan de cero.

## 2. Que los modelos locales fallen menos {#quality}

**Hoy** se reparan errores de formato, se prueba cada propuesta y se mide con 30 tareas. Con pruebas de Python unittest, [\`/test\`](commands/test) distingue las que solo pasan de las que demuestran el arreglo. **Falta** resolver las tareas que más fallan y llevar esa comparación a otros lenguajes.

## 3. Que sirva todos los días {#daily}

**Hoy** se puede conversar, programar, [preguntar a tus documentos](commands/library), [estudiar con tarjetas](commands/study) e [investigar con citas](commands/research). **Falta** comprobar durante semanas de uso real que las citas y los repasos ayudan.

## Además, antes de recomendarlo a cualquiera {#proof}

- Una revisión de seguridad hecha por alguien externo.
- Pruebas con personas que empiezan de cero.
- Probarlo en otras Mac, equipos Linux físicos y editores reales.

El detalle técnico está en [ROADMAP.md](doc:../ROADMAP.md), en inglés.
`, `
:::warn Looking ahead
Future features have no release date and may change.
:::

## 1. Make it extremely easy {#easy}

**Today** you can [describe an action in your own words](commands/help) and review an example before running it. Try \`/help change the background\`.

You can also [mark favorite chats](commands/favorite) and [archive older ones](commands/archive). **Still to come** is trying it with people who are starting from zero.

## 2. Make local models fail less {#quality}

**Today** format errors are repaired, every proposal is tested and quality is measured with 30 tasks. With Python unittest tests, [\`/test\`](commands/test) tells tests that merely pass from tests that demonstrate the fix. **Missing** is solving the tasks that fail most and bringing that comparison to other languages.

## 3. Make it useful every day {#daily}

**Today** you can chat, write code, [ask your documents](commands/library), [study with cards](commands/study) and [research with quotes](commands/research). **Missing** is confirming over weeks of real use that the quotes and reviews help.

## Also, before recommending it to anyone {#proof}

- A security review by someone from outside.
- Trials with people starting from zero.
- Testing on other Macs, physical Linux machines and real editors.

The technical detail is in [ROADMAP.md](doc:../ROADMAP.md).
`]);

  A("versions", "promise", ["Qué se mantiene en la serie 10", "What series 10 keeps"],
    ["Lo que no debería romperse al actualizar dentro de 10.x.", "What should not break when you update within 10.x."],
    [`
Cualquier versión 10.x debe poder abrir los datos de otra. Estas cosas se conservan:

- El nombre y propósito de cada comando de la 10.0.0. Pueden llegar nuevos.
- \`patchdawn\`, \`patchdawn acp\`, \`patchdawn rollback\` y las opciones de \`install.py\`.
- El formato de los chats y ajustes guardados.
- Los archivos \`AGENTS.md\`, \`.agentignore\`, complementos y habilidades.

Sí pueden cambiar los textos y colores de la pantalla, y las respuestas de los modelos.

Una prueba automática falla si algo de esta lista desaparece. El texto completo está en [compatibility.md](doc:compatibility.md), en inglés.
`, `
Any 10.x version must be able to open data from another. These things stay:

- The name and purpose of every command in 10.0.0. New ones may arrive.
- \`patchdawn\`, \`patchdawn acp\`, \`patchdawn rollback\` and the options of \`install.py\`.
- The format of saved chats and settings.
- \`AGENTS.md\` and \`.agentignore\` files, plugins and skills.

Screen wording and colors may change, and so may the models’ replies.

An automatic test fails if something on this list disappears. The full text is in [compatibility.md](doc:compatibility.md).
`]);
})();
