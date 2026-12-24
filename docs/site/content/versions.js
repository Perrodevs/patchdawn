/* What is published, what is local and what is only planned. */
(function () {
  "use strict";
  var A = PD.article;
  PD.releases = [
    /* version, state, title, changes, commands */
    ["10.0.0", "local", ["Compatibilidad y regreso", "Compatibility and rollback"], [["Vuelve a la versión anterior con `patchdawn rollback`, aunque la nueva no abra.", "Return to the previous version with `patchdawn rollback`, even if the new one cannot start."], ["Los comandos, ajustes y datos guardados se mantienen compatibles en toda la serie 10.", "Commands, settings and saved data stay compatible throughout series 10."]]],
    ["9.3", "local", ["Caja negra", "Black box"], [["`/why` muestra el mensaje, el modelo, las pruebas y la aprobación detrás de cada línea.", "`/why` shows the message, model, tests and approval behind every line."], ["`/replay` repasa un chat paso a paso.", "`/replay` steps through a saved chat."]]],
    ["9.2", "local", ["Varias computadoras", "Several computers"], [["`/fleet share` reparte trabajos con permiso para archivos concretos.", "`/fleet share` hands out jobs with permission for named files."]]],
    ["9.1", "local", ["Planes sin supervisión", "Unattended plans"], [["`/away` avanza planes con límite de horas, llamadas y batería. Nada se aplica hasta que revisas.", "`/away` works on plans with limits on hours, calls and battery. Nothing is applied until you review."]]],
    ["9.0", "local", ["Aprender", "Learn"], [["`/explain` explica un cambio línea por línea.", "`/explain` explains a change line by line."], ["`/hints` da pistas en lugar de código.", "`/hints` gives hints instead of code."]]],
    ["8.3", "local", ["Linux", "Linux"], [["Funciona en Linux con los mismos permisos.", "Runs on Linux with the same permissions."]]],
    ["8.2", "local", ["Servidores MCP y ganchos", "MCP servers and hooks"], [["Agrega servidores MCP instalados con acceso limitado.", "Add installed MCP servers with limited access."], ["`/hook` ejecuta un comando tuyo después de aplicar.", "`/hook` runs your own command after applying."]]],
    ["8.1", "local", ["Editores", "Editors"], [["`patchdawn acp` permite usarlo desde un editor compatible.", "`patchdawn acp` lets a compatible editor use it."]]],
    ["8.0", "local", ["Habilidades abiertas", "Open skills"], [["Acepta carpetas `SKILL.md` hechas para otras herramientas, después de revisarlas.", "Accepts `SKILL.md` folders made for other tools, after you review them."]]],
    ["7.3", "local", ["Accesibilidad", "Accessibility"], [["Colores claros, colores seguros, texto para lector de pantalla, teclas Vim y avisos.", "Light colors, safe colors, screen reader text, Vim keys and alerts."]]],
    ["7.2", "local", ["Git con permiso", "Git with permission"], [["`/commit` y `/branch` guardan y separan tu trabajo.", "`/commit` and `/branch` save and separate your work."]]],
    ["7.1", "local", ["Revisión por partes", "Review in parts"], [["`/pick` acepta o rechaza cada parte de una propuesta.", "`/pick` accepts or rejects each part of a proposal."]]],
    ["7.0", "local", ["Contenedor opcional", "Optional container"], [["`/container` ejecuta las pruebas en una máquina Linux aislada.", "`/container` runs tests in an isolated Linux machine."]]],
    ["6.5.1", "local", ["Encontrar chats y comandos", "Find chats and commands"], [["`/chats` busca por palabras que escribiste.", "`/chats` searches by words you wrote."], ["El menú entiende palabras en español.", "The menu understands Spanish keywords."]]],
    ["6.5.0", "public", ["Perfiles de IA", "AI Profiles"], [["Conversa sin abrir un proyecto y crea perfiles propios.", "Chat without opening a project and create your own profiles."], ["Diseña el letrero, menciona archivos con `@` y pregunta con `/btw`.", "Design the banner, mention files with `@` and ask with `/btw`."], ["Incluye todo lo anterior, desde los 21 mundos hasta `/rewind`, `/check` y `/offline`.", "Includes everything before it, from the 21 worlds to `/rewind`, `/check` and `/offline`."]]]
  ];

  A("versions", "published", ["Publicado y local", "Published and local"],
    ["Qué recibe quien lo descarga hoy y qué existe solo en esta computadora.", "What someone downloading today gets, and what exists only on this computer."],
    [`
Hay dos versiones que importan.

| | Versión | Quién la tiene |
|---|---|---|
| **Publicada** | 6.5.0 | Quien descarga desde GitHub |
| **Local** | 10.0.0 | El equipo de PatchDawn |

Esta guía describe la **10.0.0**. Lo que llegó después de la 6.5.0 lleva la marca «sin publicar».

## Comandos que la 6.5.0 no tiene {#missing}

{{newer}}

El resto de los comandos existe en ambas, aunque algunas opciones pueden variar. La búsqueda de \`/chats\` por palabras y el soporte para Linux también llegaron después.

## Cómo saber cuál tienes {#mine}

La pantalla de inicio muestra el número a la derecha del nombre. Desde la 10.0.0 también puedes preguntarlo en la Terminal.

\`\`\`term
patchdawn --version
\`\`\`
`, `
Two versions matter.

| | Version | Who has it |
|---|---|---|
| **Published** | 6.5.0 | Anyone who downloads from GitHub |
| **Local** | 10.0.0 | The PatchDawn team |

This guide describes **10.0.0**. Anything that arrived after 6.5.0 carries a “not published” mark.

## Commands missing from 6.5.0 {#missing}

{{newer}}

The other commands exist in both, though some options may differ. Searching \`/chats\` by words and Linux support also arrived later.

## How to tell which one you have {#mine}

The start screen shows the number to the right of the name. From 10.0.0 you can also ask in Terminal.

\`\`\`term
patchdawn --version
\`\`\`
`]);

  A("versions", "history", ["Qué cambió en cada una", "What changed in each"],
    ["De la última publicada a la versión local de hoy.", "From the last published version to today’s local one."],
    [`
{{releases}}

El registro completo, con todas las versiones anteriores, está en [CHANGELOG.md](doc:../CHANGELOG.md), en inglés.
`, `
{{releases}}

The full record, with every earlier version, is in [CHANGELOG.md](doc:../CHANGELOG.md).
`]);

  A("versions", "next", ["Qué sigue", "What comes next"],
    ["Tres objetivos aprobados. Nada de esta página existe todavía.", "Three approved goals. Nothing on this page exists yet."],
    [`
:::warn Planes, no promesas
Lo de abajo no está programado. No hay fechas y puede cambiar.
:::

## 1. Que sea facilísimo {#easy}

**Hoy** hay ayuda sin internet, menú con sugerencias y esta guía. **Falta** encontrar una acción escribiendo una frase completa dentro del programa. En la 10.0.0, \`/help buscar chat\` no encuentra nada.

- Buscar acciones con frases en español e inglés.
- Ver un ejemplo concreto antes de ejecutar.
- Marcar chats favoritos y archivar los que ya no uses.

## 2. Que los modelos locales fallen menos {#quality}

**Hoy** se reparan errores de formato, se prueba cada propuesta y se mide con 30 tareas. **Falta** resolver las que más fallan y distinguir unas pruebas que pasan de unas que de verdad demuestran el arreglo.

## 3. Que sirva todos los días {#daily}

**Hoy** se puede conversar, crear un tutor y programar. **Falta** poder elegir un documento y preguntar con referencias a la página, y un tutor con pistas dentro de Companion.

## Además, antes de recomendarlo a cualquiera {#proof}

- Una revisión de seguridad hecha por alguien externo.
- Pruebas con personas que empiezan de cero.
- Probarlo en otras Mac, equipos Linux físicos y editores reales.

El detalle técnico está en [ROADMAP.md](doc:../ROADMAP.md), en inglés.
`, `
:::warn Plans, not promises
Nothing below has been built. There are no dates and it may change.
:::

## 1. Make it extremely easy {#easy}

**Today** there is offline help, a menu with suggestions and this guide. **Missing** is finding an action by typing a whole phrase inside the program. In 10.0.0, \`/help find a chat\` finds nothing.

- Search for actions with phrases in Spanish and English.
- See a concrete example before running.
- Mark favorite chats and archive the ones you no longer use.

## 2. Make local models fail less {#quality}

**Today** format errors are repaired, every proposal is tested and quality is measured with 30 tasks. **Missing** is solving the ones that fail most, and telling tests that pass from tests that really prove the fix.

## 3. Make it useful every day {#daily}

**Today** you can chat, create a tutor and write code. **Missing** is choosing a document and asking with page references, and a tutor with hints inside Companion.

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
