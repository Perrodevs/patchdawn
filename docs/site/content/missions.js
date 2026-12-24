/* The Academy: 18 missions, each checked against the state of the simulator. */
(function () {
  "use strict";
  function did(test) { return function (s) { return s.did.some(function (d) { return test(d, s); }); }; }
  function cmd(name, arg) { return did(function (d) { return d.cmd === name && (!arg || arg.test(d.arg)); }); }
  var FIX = "Fix total in store.py. It must multiply price by quantity.", OPEN = ["pd", "f", "1"], ASKED = OPEN.concat(FIX, "y", "n"), DONE = OPEN.concat(FIX, "y", "y", "y");
  var CHAT = ["pd", "c"];
  function old(id, when, name, asks) { return { id: id, scope: "Companion|", when: when, name: name, log: asks.reduce(function (l, q) { return l.concat([["user", q], ["assistant", PD.t(["(respuesta de ejemplo)", "(sample reply)"])]]); }, []) }; }

  PD.levels = [
    { title: ["Primeros pasos", "First steps"], text: ["Abrir, conversar, guardar y volver. Sin tocar ningún archivo.", "Open, chat, save and come back. Without touching a file."] },
    { title: ["Trabajar en un proyecto", "Working on a project"], text: ["Encuentras un error real en una tienda de práctica y lo arreglas con control en cada paso.", "You find a real bug in a practice store and fix it with control at each step."] },
    { title: ["Dominarlo", "Mastering it"], text: ["Cambios por partes, decisiones guardadas, planes y perfiles propios.", "Partial changes, saved decisions, plans and your own profiles."] }
  ];
  PD.missions = [
    { id: "open", level: 0, min: 2, title: ["Abre PatchDawn", "Open PatchDawn"],
      summary: ["Conoce la Terminal y entra a Companion, donde solo se conversa.", "Meet the Terminal and enter Companion, where you only chat."],
      intro: ["La Terminal es una ventana donde escribes una instrucción y pulsas [[Enter]]. La de la derecha es simulada. Equivócate todo lo que quieras.", "The Terminal is a window where you type an instruction and press [[Enter]]. The one on the right is simulated. Make as many mistakes as you like."],
      goals: [
        { text: ["Averigua en qué carpeta estás", "Find out which folder you are in"], how: ["Toda Terminal está siempre dentro de una carpeta. `pwd` dice cuál.", "A Terminal is always inside a folder. `pwd` tells you which."], clue: "pwd", ok: did(function (d) { return d.shell === "pwd"; }) },
        { text: ["Abre PatchDawn", "Open PatchDawn"], how: ["El programa completo se abre con dos letras.", "Two letters open the whole program."], clue: "pd", ok: function (s) { return s.place !== "shell" || did(function (d) { return d.shell === "pd"; })(s); } },
        { text: ["Entra a conversar sin carpeta", "Enter to chat without a folder"], how: ["El menú muestra una letra para cada opción. Busca *Companion*.", "The menu shows a letter for each option. Look for *Companion*."], clue: "c", ok: function (s) { return s.place === "app" && s.profile === "Companion"; } }
      ],
      quiz: { q: ["¿Qué puede leer Companion de tu computadora?", "What can Companion read on your computer?"], a: [["Todos mis documentos", "All my documents"], ["Ningún archivo", "No files"], ["La carpeta donde abrí la Terminal", "The folder where I opened the Terminal"]], right: 1, why: ["Companion solo conversa. No recibe carpetas ni herramientas, aunque se lo pidas. Solo leería un documento que tú añadas con `/library`.", "Companion only chats. It receives no folders or tools, even if you ask. It would only read a document you add with `/library`."] },
      real: ["Abre la app Terminal con [[Cmd]] + [[Espacio]], escribe «Terminal» y prueba `pwd`. Si ya instalaste PatchDawn, sigue con `pd`.", "Open the Terminal app with [[Cmd]] + [[Space]], type “Terminal” and try `pwd`. If PatchDawn is installed, continue with `pd`."] },

    { id: "connect", level: 0, min: 3, title: ["Conecta un modelo", "Connect a model"],
      summary: ["Diagnostica una conexión caída y elige el modelo que responderá.", "Diagnose a lost connection and choose the model that will reply."],
      intro: ["PatchDawn no trae una inteligencia artificial dentro. Le pregunta a LM Studio u Ollama, que corren aparte. Aquí esa conexión está caída.", "PatchDawn has no artificial intelligence inside. It asks LM Studio or Ollama, which run separately. Here that connection is down."],
      start: function (s) { PD.prepare(s, CHAT); s.server = false; s.welcome(); },
      goals: [
        { text: ["Pregunta algo y mira cómo falla", "Ask something and watch it fail"], how: ["Escribe una pregunta normal, sin `/`.", "Type a normal question, without `/`."], clue: "Which planet has the most visible rings?", ok: did(function (d) { return d.say; }) },
        { text: ["Revisa qué pasa", "Check what is wrong"], how: ["El error ya nombra un comando de diagnóstico.", "The error already names a diagnostic command."], clue: "/doctor", ok: cmd("doctor") },
        { text: ["Elige servidor y modelo", "Choose a server and a model"], how: ["Contesta con el número de LM Studio y después con el de un modelo.", "Answer with the LM Studio number and then with a model number."], clue: "/setup", ok: did(function (d) { return d.setup; }) },
        { text: ["Pregunta otra vez", "Ask again"], how: ["Usa la flecha [[↑]] para recuperar lo que escribiste antes.", "Use the [[↑]] arrow to bring back what you typed before."], clue: "Which planet has the most visible rings?", ok: did(function (d, s) { var i = s.did.findIndex(function (x) { return x.setup; }); return d.say && i >= 0 && s.did.indexOf(d) > i; }) }
      ],
      quiz: { q: ["El error dice «Local model unavailable». ¿Dónde está casi siempre el problema?", "The error says “Local model unavailable”. Where is the problem almost always?"], a: [["En LM Studio, que está cerrado o sin modelo cargado", "In LM Studio, which is closed or has no model loaded"], ["En tu conexión a internet", "In your internet connection"], ["En tu chat, que se borró", "In your chat, which was erased"]], right: 0, why: ["El modelo corre en tu propia computadora. No necesita internet, pero su programa tiene que estar abierto.", "The model runs on your own computer. It does not need internet, but its program must be open."] },
      real: ["Abre LM Studio, enciende el servidor en *Developer* y ejecuta `/setup`. La guía [Conecta un modelo](start/connect) tiene cada paso.", "Open LM Studio, turn on the server in *Developer* and run `/setup`. The guide [Connect a model](start/connect) has every step."] },

    { id: "name", level: 0, min: 2, title: ["Pregunta y ponle nombre", "Ask and give it a name"],
      summary: ["Haz una pregunta, lee la respuesta y deja el chat fácil de encontrar.", "Ask a question, read the reply and leave the chat easy to find."],
      intro: ["Los chats se guardan solos. Un nombre te ahorra buscarlos después.", "Chats save themselves. A name saves you from searching later."],
      start: function (s) { PD.prepare(s, CHAT); s.welcome(); },
      goals: [
        { text: ["Pregunta por los anillos de los planetas", "Ask about planetary rings"], how: ["Está en inglés porque la respuesta es una grabación real. En tu Mac puedes escribir en español.", "The reply is a real recording. On your Mac you can ask anything."], clue: "Which planet has the most visible rings?", ok: did(function (d) { return d.say; }) },
        { text: ["Ponle nombre al chat", "Name the chat"], how: ["Escribe el comando, un espacio y el nombre.", "Type the command, a space and the name."], clue: "/rename Saturn", ok: did(function (d) { return d.renamed; }) },
        { text: ["Pregunta algo sin guardarlo", "Ask something without saving it"], how: ["`/btw` sirve para una duda al margen. No entra en el chat.", "`/btw` is for a side question. It stays out of the chat."], clue: "/btw What does a unit test do? One sentence.", ok: cmd("btw", /\S/) },
        { text: ["Lee el chat y confirma que la duda no está", "Read the chat and confirm the side question is absent"], how: ["`/history` muestra los mensajes guardados.", "`/history` shows the saved messages."], clue: "/history", ok: cmd("history") }
      ],
      quiz: { q: ["¿Qué hay que hacer para guardar un chat?", "What do you need to do to save a chat?"], a: [["Escribir `/save`", "Type `/save`"], ["Ponerle nombre", "Give it a name"], ["Nada, se guarda solo", "Nothing, it saves itself"]], right: 2, why: ["Se guarda desde el primer mensaje. El nombre solo ayuda a encontrarlo.", "It is saved from the first message. The name only helps you find it."] },
      real: ["Abre un chat en Companion, pide que te explique algo que estudias y termina con `/rename`.", "Open a Companion chat, ask it to explain something you are studying and finish with `/rename`."] },

    { id: "find", level: 0, min: 3, title: ["Encuentra un chat perdido", "Find a lost chat"],
      summary: ["Hay cuatro chats guardados y uno trata sobre volcanes. No recuerdas el nombre.", "There are four saved chats and one is about volcanoes. You do not remember its name."],
      intro: ["Para encontrar un chat basta una palabra que escribiste en él. Estos cuatro son inventados.", "One word you wrote in a chat is enough to find it. These four are made up."],
      start: function (s) {
        PD.prepare(s, CHAT);
        s.chats = [old(1, "02/12 18:20", "", [PD.t(["¿Cómo se despeja una ecuación?", "How do I solve an equation?"])]), old(2, "09/12 21:05", PD.t(["Tarea del lunes", "Monday homework"]), [PD.t(["Explica por qué los volcanes hacen erupción", "Explain why volcanoes erupt"]), PD.t(["¿Y qué es el magma?", "And what is magma?"])]), old(3, "15/12 16:42", PD.t(["Ideas de regalo", "Gift ideas"]), [PD.t(["Un regalo para alguien que cocina", "A gift for someone who cooks"])]), old(4, "20/12 11:10", "", [PD.t(["Practiquemos una entrevista", "Let’s practise an interview"])])];
        s.welcome();
      },
      goals: [
        { text: ["Mira todos los chats", "See every chat"], how: ["Fíjate que ningún nombre dice «volcán».", "Notice that no name says “volcano”."], clue: "/chats", ok: cmd("chats") },
        { text: ["Busca por una palabra que escribiste", "Search for a word you wrote"], how: ["Añade la palabra después del comando. Los acentos no importan.", "Add the word after the command. Accents do not matter."], clue: ["/chats volcan", "/chats volcano"], ok: did(function (d) { return d.word && d.found === 1; }) },
        { text: ["Ábrelo", "Open it"], how: ["La lista muestra `/resume` con el número del chat.", "The list shows `/resume` with the chat’s number."], clue: "/resume 2", ok: did(function (d) { return d.opened === 2; }) },
        { text: ["Ponle un nombre que sí ayude", "Give it a name that helps"], how: ["Usa una palabra del tema.", "Use a word from the topic."], clue: ["/rename Volcanes", "/rename Volcanoes"], ok: did(function (d) { return d.renamed; }) }
      ],
      quiz: { q: ["No aparece un chat que sí existe. ¿Qué revisas primero?", "A chat that exists does not show up. What do you check first?"], a: [["Si estoy en el mismo perfil y la misma carpeta", "Whether I am in the same profile and folder"], ["Si hay internet", "Whether there is internet"], ["Si tiene nombre", "Whether it has a name"]], right: 0, why: ["Cada perfil y cada proyecto guardan sus chats por separado.", "Each profile and each project keeps its own chats."] },
      real: ["Ejecuta `/chats` y busca un chat viejo con una palabra que recuerdes. Después ponle nombre.", "Run `/chats` and find an old chat with a word you remember. Then name it."] },

    { id: "discover", level: 0, min: 2, title: ["Descubre sin memorizar", "Discover without memorising"],
      summary: ["Encuentra funciones con la ayuda, el menú de `/` y hasta escribiendo mal.", "Find features with help, the `/` menu and even by mistyping."],
      intro: ["Hay " + PD.commands.length + " comandos y nadie necesita aprenderlos. Basta saber cómo encontrarlos.", "There are " + PD.commands.length + " commands and nobody needs to learn them. You only need to know how to find them."],
      start: function (s) { PD.prepare(s, CHAT); s.welcome(); },
      goals: [
        { text: ["Pide los primeros pasos", "Ask for the first steps"], how: ["La ayuda corta muestra lo que más se usa.", "The short help shows what is used most."], clue: "/help", ok: cmd("help") },
        { text: ["Escribe un comando en español", "Type a command that does not exist"], how: ["`/tema` no existe. Mira qué contesta.", "`/tema` does not exist. Look at the reply."], clue: "/tema", ok: did(function (d) { return d.cmd && !PD.byName[d.cmd]; }) },
        { text: ["Cambia el fondo a Neon City", "Change the background to Neon City"], how: ["Basta el comienzo del nombre. El fondo aparece detrás de esta terminal.", "The start of the name is enough. The background appears behind this terminal."], clue: "/theme neon", ok: did(function (d) { return d.theme === "Neon City"; }) },
        { text: ["Muestra todos los comandos", "Show every command"], how: ["Usa `all` después de `/help` para ver los comandos por tema.", "Add `all` after `/help` to list commands by topic."], clue: "/help all", ok: cmd("help", /^all$/) }
      ],
      quiz: { q: ["Escribes solo `/` en tu Terminal. ¿Qué ocurre?", "You type just `/` in your Terminal. What happens?"], a: [["Se abre un menú con los comandos", "A menu with the commands opens"], ["Sale del programa", "The program closes"], ["Le pregunta al modelo", "It asks the model"]], right: 0, why: ["El menú se filtra mientras escribes. Las flechas eligen y [[Tab]] completa. Aquí también funciona.", "The menu filters as you type. Arrows choose and [[Tab]] completes. It works here too."] },
      real: ["Escribe `/help cambiar el fondo` en PatchDawn. Pulsa Enter para revisar `/theme` y otra vez para abrir la galería.", "Type `/help change the background` in PatchDawn. Press Enter to review `/theme` and again to open the gallery."] },

    { id: "return", level: 0, min: 2, title: ["Sal y vuelve", "Leave and come back"],
      summary: ["Cierra el programa y continúa en el mismo punto.", "Close the program and continue where you were."],
      intro: ["Salir no borra nada. Compruébalo con tus propios ojos.", "Leaving erases nothing. See it for yourself."],
      start: function (s) { PD.prepare(s, CHAT.concat("Which planet has the most visible rings?", "/rename Saturn")); s.out("  /rename Saturn\n  Session 1 · Saturn"); },
      goals: [
        { text: ["Sal del programa", "Leave the program"], how: ["Vuelves a la Terminal. Mira el resumen de tokens que imprime.", "You return to the Terminal. Notice the token summary it prints."], clue: "/exit", ok: did(function (d) { return d.exited; }) },
        { text: ["Ábrelo otra vez en Companion", "Open it again in Companion"], how: ["Igual que en la primera misión.", "Same as in the first mission."], clue: ["pd, y después c", "pd, then c"], ok: function (s) { return s.place === "app" && s.did.some(function (d) { return d.pick === "c"; }); } },
        { text: ["Recupera el último chat", "Recover the last chat"], how: ["`/resume` sin número abre el más reciente.", "`/resume` without a number opens the most recent."], clue: "/resume", ok: did(function (d) { return d.opened; }) }
      ],
      quiz: { q: ["¿Qué diferencia hay entre `/new` y `/exit`?", "What is the difference between `/new` and `/exit`?"], a: [["`/new` borra el chat", "`/new` erases the chat"], ["`/new` empieza otro chat y `/exit` cierra el programa", "`/new` starts another chat and `/exit` closes the program"], ["Ninguna", "None"]], right: 1, why: ["Ninguno de los dos borra nada.", "Neither of them erases anything."] },
      real: ["Cierra PatchDawn a mitad de una conversación y recupérala con `/resume`.", "Close PatchDawn in the middle of a conversation and recover it with `/resume`."] },

    { id: "project", level: 1, min: 2, title: ["Abre un proyecto", "Open a project"],
      summary: ["Entra a la carpeta de una tienda y elige un modo donde nada cambia sin ti.", "Enter a store’s folder and choose a mode where nothing changes without you."],
      intro: ["Un proyecto es una carpeta con archivos. Esta tienda tiene un error que arreglarás en las próximas misiones.", "A project is a folder with files. This store has a bug you will fix in the next missions."],
      goals: [
        { text: ["Entra a la carpeta store", "Enter the store folder"], how: ["`ls` muestra qué hay y `cd` entra.", "`ls` shows what is there and `cd` goes in."], clue: "cd store", ok: function (s) { return s.dir === "~/store"; } },
        { text: ["Abre PatchDawn con esta carpeta", "Open PatchDawn with this folder"], how: ["Aparece una opción nueva con el nombre de la carpeta.", "A new option appears with the folder’s name."], clue: ["pd, y después 2", "pd, then 2"], ok: function (s) { return !!s.project; } },
        { text: ["Elige Isolated", "Choose Isolated"], how: ["En este modo los cambios esperan como propuesta hasta que los apliques.", "In this mode changes wait as a proposal until you apply them."], clue: "1", ok: function (s) { return s.place === "app" && !s.q && s.mode === "isolated"; } },
        { text: ["Comprueba el modo y los permisos", "Check the mode and permissions"], how: ["Busca `isolated` y `ask` en la respuesta.", "Look for `isolated` and `ask` in the reply."], clue: "/status", ok: cmd("status") }
      ],
      quiz: { q: ["En Isolated, ¿cuándo cambia tu archivo?", "In Isolated, when does your file change?"], a: [["Cuando el modelo contesta", "When the model replies"], ["Cuando confirmas `/apply`", "When you confirm `/apply`"], ["Cuando pasan las pruebas", "When the tests pass"]], right: 1, why: ["Pasar las pruebas ayuda a decidir, pero la decisión es tuya.", "Passing tests helps you decide, but the decision is yours."] },
      real: ["Copia una carpeta pequeña que no te importe perder, entra con `cd` y abre `pd`.", "Copy a small folder you would not mind losing, enter it with `cd` and open `pd`."] },

    { id: "look", level: 1, min: 3, title: ["Encuentra el error", "Find the bug"],
      summary: ["Lee el archivo, ejecuta las pruebas y entiende qué falla.", "Read the file, run the tests and understand what fails."],
      intro: ["Tres artículos de 15 deberían costar 45. Antes de pedir un arreglo conviene ver el problema.", "Three items at 15 should cost 45. Before asking for a fix, look at the problem."],
      start: function (s) { PD.prepare(s, OPEN); s.welcome(); },
      goals: [
        { text: ["Mira qué archivos hay", "See which files exist"], how: ["Solo aparecen los que PatchDawn puede leer.", "Only the ones PatchDawn can read appear."], clue: "/files", ok: cmd("files") },
        { text: ["Lee store.py", "Read store.py"], how: ["Fíjate en la última línea. ¿Hace lo que promete?", "Look at the last line. Does it do what it promises?"], clue: "/read store.py", ok: cmd("read", /^store\.py/) },
        { text: ["Ejecuta las pruebas", "Run the tests"], how: ["Contesta `y`. Corren en una copia temporal y sin red.", "Answer `y`. They run in a temporary copy without network."], clue: "/test", ok: did(function (d) { return d.tested === false; }) },
        { text: ["Averigua dónde se usa total", "Find where total is used"], how: ["`/refs` busca un nombre en todo el proyecto.", "`/refs` searches the project for a name."], clue: "/refs total", ok: cmd("refs", /total/) }
      ],
      quiz: { q: ["La prueba dice `AssertionError: 18 != 45`. ¿Qué significa?", "The test says `AssertionError: 18 != 45`. What does it mean?"], a: [["Dio 18 y se esperaba 45", "It returned 18 and 45 was expected"], ["Hay 18 errores en 45 líneas", "There are 18 errors in 45 lines"], ["La prueba está rota", "The test is broken"]], right: 0, why: ["15 + 3 da 18. La tienda suma cuando debería multiplicar.", "15 + 3 is 18. The store adds when it should multiply."] },
      real: ["Abre la tienda de práctica incluida en `examples/store` y ejecuta `/test`. El error es el mismo.", "Open the practice store included in `examples/store` and run `/test`. The bug is the same."] },

    { id: "ask", level: 1, min: 3, title: ["Pide el arreglo", "Ask for the fix"],
      summary: ["Escribe un buen encargo y revisa la propuesta línea por línea.", "Write a good request and review the proposal line by line."],
      intro: ["Un buen encargo dice qué archivo, qué debe pasar y qué no se puede romper.", "A good request says which file, what should happen and what must not break."],
      start: function (s) { PD.prepare(s, OPEN); s.welcome(); },
      goals: [
        { text: ["Pide que total multiplique", "Ask for total to multiply"], how: ["Nombra el archivo y el resultado que esperas.", "Name the file and the result you expect."], clue: FIX, ok: function (s) { return !!s.pending || (s.q && /rules/.test(s.q.text)); } },
        { text: ["Acepta las reglas del proyecto", "Accept the project’s rules"], how: ["`AGENTS.md` trae instrucciones de la tienda. Léelas y contesta `y`.", "`AGENTS.md` has the store’s instructions. Read them and answer `y`."], clue: "y", ok: function (s) { return s.rules !== null; } },
        { text: ["Responde que no a las pruebas, por ahora", "Say no to the tests, for now"], how: ["Las harás en la próxima misión. Decir que no nunca pierde la propuesta.", "You will run them in the next mission. Saying no never loses the proposal."], clue: "n", ok: function (s) { return s.pending && !s.q; } },
        { text: ["Mira el cambio exacto", "See the exact change"], how: ["`−` es la línea que sale y `+` la que entra.", "`−` is the line that leaves and `+` the one that enters."], clue: "/diff", ok: did(function (d) { return d.saw; }) }
      ],
      quiz: { q: ["¿Qué tiene ahora tu archivo original?", "What does your original file contain now?"], a: [["La línea nueva", "The new line"], ["La línea vieja", "The old line"], ["Las dos", "Both"]], right: 1, why: ["La propuesta vive aparte. Compruébalo con `/read store.py`.", "The proposal lives separately. Check it with `/read store.py`."] },
      real: ["Pide un cambio pequeño en la tienda de práctica y léelo con `/diff` antes de seguir.", "Ask for a small change in the practice store and read it with `/diff` before going on."] },

    { id: "apply", level: 1, min: 2, title: ["Prueba y aplica", "Test and apply"],
      summary: ["Comprueba la propuesta en una copia y decide si llega a tu archivo.", "Check the proposal in a copy and decide whether it reaches your file."],
      intro: ["La propuesta de la misión anterior sigue esperando.", "The proposal from the previous mission is still waiting."],
      start: function (s) { PD.prepare(s, ASKED); s.out("  Proposal · store.py · /diff\n  Verification pending. Use /test or /web."); },
      goals: [
        { text: ["Prueba la propuesta", "Test the proposal"], how: ["Se prueba exactamente lo que viste en `/diff`, en una copia.", "It tests exactly what you saw in `/diff`, in a copy."], clue: "/test", ok: did(function (d) { return d.tested === true && d.proposal; }) },
        { text: ["Aplícala", "Apply it"], how: ["Muestra el cambio otra vez y pregunta. Contesta `y`.", "It shows the change again and asks. Answer `y`."], clue: "/apply", ok: did(function (d) { return d.applied; }) },
        { text: ["Comprueba tu archivo", "Check your file"], how: ["Ahora sí debe decir `price * quantity`.", "Now it should say `price * quantity`."], clue: "/read store.py", ok: did(function (d, s) { return d.cmd === "read" && s.writes.length && s.did.indexOf(d) > s.did.findIndex(function (x) { return x.applied; }); }) }
      ],
      quiz: { q: ["Pasaron todas las pruebas. ¿Qué te garantiza?", "Every test passed. What does that guarantee?"], a: [["Que no hay errores", "That there are no bugs"], ["Que funciona lo que esas pruebas revisan", "That what those tests check works"], ["Nada", "Nothing"]], right: 1, why: ["Por eso PatchDawn también señala las líneas nuevas que ninguna prueba ejecutó.", "That is why PatchDawn also points out new lines that no test ran."] },
      real: ["Aplica el arreglo en la tienda de práctica y ejecuta `/test` otra vez.", "Apply the fix in the practice store and run `/test` again."] },

    { id: "undo", level: 1, min: 2, title: ["Deshaz un cambio", "Undo a change"],
      summary: ["Regresa un archivo a como estaba, y revisa antes de aceptar.", "Return a file to how it was, reviewing before you accept."],
      intro: ["Aplicaste el cambio y te arrepentiste. Tiene solución.", "You applied the change and regret it. It can be fixed."],
      start: function (s) { PD.prepare(s, DONE); s.out("  ✓ Applied store.py"); },
      goals: [
        { text: ["Mira qué se puede deshacer", "See what can be undone"], how: ["PatchDawn guarda una copia antes de escribir.", "PatchDawn keeps a copy before writing."], clue: "/backups", ok: cmd("backups") },
        { text: ["Deshaz el cambio en store.py", "Undo the change in store.py"], how: ["Lee las líneas `−` y `+`. Ahora van al revés. Contesta `y`.", "Read the `−` and `+` lines. They are now reversed. Answer `y`."], clue: "/undo store.py", ok: did(function (d) { return d.undone; }) },
        { text: ["Confirma con las pruebas que el error volvió", "Confirm with the tests that the bug is back"], how: ["Deben fallar otra vez.", "They should fail again."], clue: "/test", ok: did(function (d) { return d.tested === false; }) }
      ],
      quiz: { q: ["Editaste el archivo a mano después de aplicar. ¿Qué hace `/undo`?", "You edited the file by hand after applying. What does `/undo` do?"], a: [["Borra mi edición sin avisar", "Erases my edit without warning"], ["Se detiene para no pisar lo que escribiste", "Stops so it does not overwrite your edit"], ["Deshace las dos cosas", "Undoes both"]], right: 1, why: ["Solo deshace si el archivo sigue como PatchDawn lo dejó.", "It only undoes if the file is still as PatchDawn left it."] },
      real: ["En la tienda de práctica aplica un cambio, deshazlo y comprueba el archivo en tu editor.", "In the practice store apply a change, undo it and check the file in your editor."] },

    { id: "rewind", level: 1, min: 3, title: ["Regresa en el tiempo", "Go back in time"],
      summary: ["Vuelve justo antes de una petición, con el chat, los archivos o ambos.", "Return to just before a request, with the chat, the files or both."],
      intro: ["`/undo` regresa un archivo. `/rewind` regresa a un momento.", "`/undo` returns a file. `/rewind` returns to a moment."],
      start: function (s) { PD.prepare(s, DONE); s.out("  ✓ Applied store.py"); },
      goals: [
        { text: ["Mira los momentos disponibles", "See the available moments"], how: ["Cada petición tuya es un punto al que puedes volver.", "Each of your requests is a point you can return to."], clue: "/rewind", ok: cmd("rewind", /^$/) },
        { text: ["Regresa chat y archivos antes de la petición 1", "Return chat and files to before request 1"], how: ["Lee lo que cambiará y contesta `y`.", "Read what will change and answer `y`."], clue: "/rewind 1 both", ok: did(function (d) { return d.rewound === "both"; }) },
        { text: ["Comprueba que el chat original sigue guardado", "Check that the original chat is still saved"], how: ["Regresar abre un chat nuevo. El viejo no se borra.", "Rewinding opens a new chat. The old one is not erased."], clue: "/chats", ok: cmd("chats") }
      ],
      quiz: { q: ["Quieres conservar los archivos, pero que el modelo olvide las últimas respuestas. ¿Qué usas?", "You want to keep the files but have the model forget the last replies. What do you use?"], a: [["`/undo`", "`/undo`"], ["`/rewind N chat`", "`/rewind N chat`"], ["`/discard`", "`/discard`"]], right: 1, why: ["`chat` regresa la conversación y deja tus archivos como están.", "`chat` rewinds the conversation and leaves your files as they are."] },
      real: ["Cuando un chat se enrede, prueba `/rewind` antes de empezar de cero.", "When a chat gets tangled, try `/rewind` before starting over."] },

    { id: "pick", level: 2, min: 3, title: ["Acepta solo una parte", "Accept only one part"],
      summary: ["Una propuesta toca dos archivos y solo te convence uno.", "A proposal touches two files and you only like one."],
      intro: ["El arreglo del cálculo está bien. El cambio de texto en el recibo no lo quieres todavía.", "The calculation fix is good. You do not want the receipt text changed yet."],
      start: function (s) { s.files["cart.py"] = PD.practice.cart; PD.prepare(s, OPEN); s.request = FIX; s.log("user", FIX); s.propose({ "store.py": PD.practice.fixed, "cart.py": PD.practice.cart.replace("Total: ", "Amount due: ") }, "I will edit store.py to multiply price by quantity and edit cart.py to change 'Total' to 'Amount due'."); },
      goals: [
        { text: ["Mira la propuesta completa", "See the whole proposal"], how: ["Hay dos archivos.", "There are two files."], clue: "/diff", ok: did(function (d) { return d.saw; }) },
        { text: ["Quédate solo con store.py", "Keep only store.py"], how: ["`/pick` pregunta parte por parte. Contesta `n` a cart.py, `y` a store.py y confirma.", "`/pick` asks part by part. Answer `n` to cart.py, `y` to store.py and confirm."], clue: ["/pick, y después n, y, y", "/pick, then n, y, y"], ok: did(function (d) { return d.picked && d.picked.length === 1 && d.picked[0] === "store.py"; }) },
        { text: ["Prueba lo que quedó", "Test what is left"], how: ["Al quitar una parte, la prueba anterior ya no vale.", "After removing a part, an earlier test no longer counts."], clue: "/test", ok: did(function (d) { return d.tested && d.proposal; }) },
        { text: ["Aplícalo", "Apply it"], how: ["Solo cambia store.py.", "Only store.py changes."], clue: "/apply", ok: did(function (d) { return d.applied === "store.py"; }) }
      ],
      quiz: { q: ["¿Por qué hay que probar otra vez después de `/pick`?", "Why test again after `/pick`?"], a: [["Porque la propuesta ya es otra", "Because the proposal is now different"], ["Para gastar menos memoria", "To use less memory"], ["No hace falta", "There is no need"]], right: 0, why: ["Una parte puede necesitar a la otra. El resultado de las pruebas pertenece a una propuesta exacta.", "One part may need the other. A test result belongs to one exact proposal."] },
      real: ["La próxima vez que una propuesta haga de más, usa `/pick` en lugar de rechazarla completa.", "Next time a proposal does too much, use `/pick` instead of rejecting it all."] },

    { id: "remember", level: 2, min: 3, title: ["Guarda una decisión", "Save a decision"],
      summary: ["Anota algo que el modelo debe recordar y resuelve una contradicción.", "Write down something the model should remember and resolve a contradiction."],
      intro: ["Un modelo olvida al empezar otro chat. Una decisión guardada sigue en el proyecto.", "A model forgets when a new chat starts. A saved decision stays in the project."],
      start: function (s) { PD.prepare(s, OPEN); s.welcome(); },
      goals: [
        { text: ["Guarda que la base de datos es Postgres", "Save that the database is Postgres"], how: ["El tema va antes del `=` y el valor después.", "The topic goes before `=` and the value after."], clue: "/memory remember database = Postgres", ok: did(function (d) { return d.remembered; }) },
        { text: ["Guarda lo contrario sobre el mismo tema", "Save the opposite about the same topic"], how: ["Así aparece un conflicto. Usa el mismo tema.", "This creates a conflict. Use the same topic."], clue: "/memory remember database = SQLite", ok: function (s) { return s.memory.some(function (x) { return s.memory.some(function (y) { return x !== y && x[1] === y[1]; }); }) || s.did.some(function (d) { return d.resolved; }); } },
        { text: ["Quédate con una", "Keep one"], how: ["Usa el número de la que quieres conservar.", "Use the number of the one you want to keep."], clue: "/memory resolve 1", ok: did(function (d) { return d.resolved === "resolve"; }) },
        { text: ["Revisa qué quedó", "Review what is left"], how: ["`/memory project` muestra las decisiones vigentes.", "`/memory project` shows the current decisions."], clue: "/memory project", ok: cmd("memory", /^project/) }
      ],
      quiz: { q: ["¿Qué conviene guardar aquí?", "What is worth saving here?"], a: [["Mi contraseña del servidor", "My server password"], ["«Los precios van en centavos»", "“Prices are in cents”"], ["Toda la conversación", "The whole conversation"]], right: 1, why: ["Sirven las decisiones cortas que valen para todo el proyecto. Nunca guardes contraseñas.", "Short decisions that apply to the whole project work best. Never save passwords."] },
      real: ["Guarda una regla de tu proyecto que siempre tengas que repetir.", "Save a rule of your project that you always have to repeat."] },

    { id: "plan", level: 2, min: 4, title: ["Divide un trabajo grande", "Split a large job"],
      summary: ["Convierte un objetivo en pasos y ejecuta uno con pruebas.", "Turn a goal into steps and run one with tests."],
      intro: ["Los modelos locales fallan menos con encargos pequeños. Un plan guarda los pasos y su orden.", "Local models fail less with small requests. A plan keeps the steps and their order."],
      start: function (s) { PD.prepare(s, OPEN); s.welcome(); },
      goals: [
        { text: ["Crea un plan para añadir descuentos", "Create a plan to add discounts"], how: ["El objetivo va en la misma línea.", "The objective goes on the same line."], clue: "/goal new Add a discount to the store", ok: function (s) { return s.goals.length > 0 || (s.q && /^Step/.test(s.q.text)); } },
        { text: ["Escribe un paso, su archivo y termina", "Write one step, its file and finish"], how: ["Paso: `Add discounted(total, percent) to store.py`. Archivo: `store.py`. Después [[Enter]] dos veces.", "Step: `Add discounted(total, percent) to store.py`. File: `store.py`. Then [[Enter]] twice."], clue: "Add discounted(total, percent) to store.py", ok: function (s) { return s.goals.length > 0; } },
        { text: ["Acepta el plan", "Accept the plan"], how: ["Aceptar no ejecuta nada.", "Accepting runs nothing."], clue: ["y, o /goal accept 1", "y, or /goal accept 1"], ok: did(function (d) { return d.accepted; }) },
        { text: ["Ejecuta el paso y aplícalo", "Run the step and apply it"], how: ["Mira cómo la primera prueba falla y el modelo corrige su propuesta. Contesta `y` a cada pregunta.", "Watch the first test fail and the model correct its proposal. Answer `y` to each question."], clue: "/goal next 1", ok: did(function (d) { return d.step; }) },
        { text: ["Comprueba que quedó terminado", "Check that it is finished"], how: ["El paso debe decir `[done]`.", "The step should say `[done]`."], clue: "/goal show 1", ok: cmd("goal", /^show/) }
      ],
      quiz: { q: ["¿Cuál es un buen paso para un modelo local?", "Which is a good step for a local model?"], a: [["Haz la tienda completa", "Build the whole store"], ["Añade una función a store.py y di qué devuelve", "Add one function to store.py and say what it returns"], ["Mejora el código", "Improve the code"]], right: 1, why: ["Un archivo, un resultado y una forma de comprobarlo.", "One file, one result and one way to check it."] },
      real: ["Haz un plan de dos pasos en la tienda de práctica. `/goal draft` puede proponerte los pasos.", "Make a two-step plan in the practice store. `/goal draft` can suggest the steps."] },

    { id: "tutor", level: 2, min: 3, title: ["Crea tu tutor", "Create your tutor"],
      summary: ["Un perfil propio que enseña a tu manera y no toca archivos.", "Your own profile that teaches your way and touches no files."],
      intro: ["Un perfil guarda instrucciones, así no las repites en cada chat.", "A profile keeps instructions so you do not repeat them in every chat."],
      start: function (s) { PD.prepare(s, CHAT); s.welcome(); },
      goals: [
        { text: ["Empieza un perfil nuevo", "Start a new profile"], how: ["Te hará tres preguntas.", "It will ask three questions."], clue: "/profile new", ok: function (s) { return s.custom.length > 0 || (s.q && /^Profile name/.test(s.q.text)); } },
        { text: ["Ponle nombre, base 3 e instrucciones", "Give it a name, base 3 and instructions"], how: ["La base 3 es Companion, sin acceso a archivos. En las instrucciones di cómo quieres que enseñe.", "Base 3 is Companion, with no file access. In the instructions, say how it should teach."], clue: ["Haz una pregunta a la vez y da pistas antes de la respuesta.", "Ask one question at a time and give hints before the answer."], ok: did(function (d) { return d.created && d.base === "Companion"; }) },
        { text: ["Enséñale una preferencia", "Teach it a preference"], how: ["Escribe una costumbre, por ejemplo que use ejemplos cotidianos. Confirma con `y`.", "Write a habit, such as using everyday examples. Confirm with `y`."], clue: "/profile learn", ok: did(function (d) { return d.learned; }) },
        { text: ["Revisa cómo quedó", "Review the result"], how: ["Muestra las instrucciones y la preferencia.", "It shows the instructions and the preference."], clue: "/profile show", ok: cmd("profile", /^show/) }
      ],
      quiz: { q: ["¿Un perfil con mejores instrucciones hace más inteligente al modelo?", "Does a profile with better instructions make the model more capable?"], a: [["Sí", "Yes"], ["No, solo cambia cómo responde", "No, it only changes how it replies"], ["Solo con mucha memoria", "Only with a lot of memory"]], right: 1, why: ["Si necesita saber más, hace falta otro modelo. Mira [cuál cabe en tu Mac](models/choose).", "If it needs to know more, you need another model. See [which one fits your Mac](models/choose)."] },
      real: ["Crea un tutor para tu próxima materia y pídele cinco preguntas de repaso.", "Create a tutor for your next subject and ask it for five review questions."] },

    { id: "why", level: 2, min: 2, title: ["Averigua de dónde salió una línea", "Find where a line came from"],
      summary: ["Reconstruye quién escribió un cambio, por qué y si se probó.", "Reconstruct who wrote a change, why and whether it was tested."],
      intro: ["Pasaron semanas y no recuerdas por qué store.py quedó así.", "Weeks have passed and you do not remember why store.py looks like this."],
      start: function (s) { PD.prepare(s, DONE); s.welcome(); s.chat = s.chats[0]; },
      goals: [
        { text: ["Pregunta por el origen de store.py", "Ask where store.py came from"], how: ["Lee qué se pidió, qué modelo lo escribió y qué pasó con las pruebas.", "Read what was asked, which model wrote it and what the tests said."], clue: "/why store.py", ok: did(function (d) { return d.why; }) },
        { text: ["Pide que te lo explique", "Ask for an explanation"], how: ["La explica el modelo, así que puede equivocarse.", "The model writes it, so it can be wrong."], clue: "/explain", ok: did(function (d) { return d.explained; }) },
        { text: ["Repite la sesión paso a paso", "Replay the session step by step"], how: ["[[Enter]] avanza y `q` termina. Nada se ejecuta otra vez.", "[[Enter]] moves on and `q` stops. Nothing runs again."], clue: "/replay", ok: did(function (d) { return d.replay; }) }
      ],
      quiz: { q: ["¿De cuál te puedes fiar más?", "Which one can you trust more?"], a: [["De `/why`, que lee el registro guardado", "`/why`, which reads the saved record"], ["De `/explain`, que redacta el modelo", "`/explain`, which the model writes"], ["Son iguales", "They are the same"]], right: 0, why: ["`/why` muestra datos guardados cuando ocurrió el cambio. `/explain` es una interpretación.", "`/why` shows data saved when the change happened. `/explain` is an interpretation."] },
      real: ["Usa `/why` en un archivo que PatchDawn haya cambiado hace tiempo.", "Use `/why` on a file that PatchDawn changed a while ago."] },

    { id: "control", level: 2, min: 3, title: ["Decide cuánto confías", "Decide how much you trust"],
      summary: ["Corta la red, da permiso para un chat y mira cómo termina con él.", "Cut the network, allow one chat and see the permission end with it."],
      intro: ["Menos preguntas es más rápido. También significa revisar menos. Aquí ves las dos caras.", "Fewer questions is faster. It also means reviewing less. Here you see both sides."],
      start: function (s) { PD.prepare(s, OPEN); s.welcome(); },
      goals: [
        { text: ["Rechaza toda conexión externa", "Refuse every outside connection"], how: ["Vale para todas las ventanas, también después de reiniciar.", "It applies to every window, also after a restart."], clue: "/offline on", ok: function (s) { return s.offline; } },
        { text: ["Comprueba que de verdad está cortada", "Check that it is really cut"], how: ["Sin nada más, `/offline` intenta conectarse y muestra el rechazo.", "On its own, `/offline` tries to connect and shows the refusal."], clue: "/offline", ok: did(function (d) { return d.offlineCheck; }) },
        { text: ["Permite aplicar lo que pase las pruebas", "Allow it to apply what passes the tests"], how: ["Lee qué autorizas y contesta `y`.", "Read what you are allowing and answer `y`."], clue: "/permissions auto", ok: did(function (d) { return d.perm === "auto"; }) },
        { text: ["Pide el arreglo y mira cuántas veces pregunta", "Ask for the fix and count the questions"], how: ["Solo pedirá aceptar las reglas del proyecto.", "It will only ask you to accept the project’s rules."], clue: FIX, ok: did(function (d) { return d.applied; }) },
        { text: ["Abre otro chat y revisa el permiso", "Open another chat and check the permission"], how: ["`/new`, elige `1` y mira `/status`. Regresó a `ask`.", "`/new`, choose `1` and look at `/status`. It went back to `ask`."], clue: ["/new, 1, /status", "/new, 1, /status"], ok: did(function (d, s) { return d.cmd === "status" && s.perm === "ask" && s.did.some(function (x) { return x.cmd === "new"; }); }) }
      ],
      quiz: { q: ["¿Cuándo tiene sentido `/permissions auto`?", "When does `/permissions auto` make sense?"], a: [["En un proyecto con buenas pruebas y una copia en Git", "In a project with good tests and a copy in Git"], ["Siempre, para ir más rápido", "Always, to go faster"], ["En la carpeta de tus documentos", "In your documents folder"]], right: 0, why: ["Con pocas pruebas, «pasó las pruebas» dice poco.", "With few tests, “it passed the tests” says little."] },
      real: ["Haz la [revisión antes de un proyecto importante](goals/safe). Ya conoces todas sus piezas.", "Do the [review before an important project](goals/safe). You already know every piece of it."] }
  ];
  PD.missions.forEach(function (m) {
    function flat(n) { return [m.intro[n]].concat(m.goals.map(function (g) { return g.text[n] + ". " + g.how[n]; }), m.quiz.q[n], m.quiz.why[n], m.real[n]).join("\n\n"); }
    PD.article("academy", m.id, m.title, m.summary, [flat(0), flat(1)]);
  });
})();
