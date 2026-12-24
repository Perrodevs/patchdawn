/* Every slash command in the guide. Pairs are [Spanish, English].
   use: forms and parameters · ex: examples · out: output recorded with the real
   program (test_guide.py checks names against the source) · then: what happens
   err: real messages and what to do · ask: how people ask for it. */
(function () {
  "use strict";
  PD.groups = {
    chats: ["Conversaciones", "Conversations"], prefs: ["Preferencias", "Preferences"], models: ["Modelos", "Models"],
    session: ["Sesión", "Session"], project: ["Proyecto", "Project"], changes: ["Cambios", "Changes"],
    tasks: ["Tareas y planes", "Tasks and plans"], agents: ["Agentes y servidores", "Agents and servers"], extend: ["Extensiones", "Extensions"]
  };
  function add(group, reach, name, more) { PD.commands.push(Object.assign({ name: name, group: group, reach: reach, rel: [] }, more)); }

  var LOCAL_ONLY = ["Local model unavailable. Check /setup or /doctor.", ["Abre LM Studio u Ollama, inicia su servidor y repite `/doctor`.", "Open LM Studio or Ollama, start its server and repeat `/doctor`."]];
  var CHAT_ONLY = ["Chat only · Switch to Balanced or Developer with /profile to use project tools.", ["Estás en Companion, que no abre carpetas. Cambia de perfil con `/profile`.", "You are in Companion, which does not open folders. Switch profiles with `/profile`."]];
  var PENDING = ["Use /pause to save the proposal, /apply or /discard.", ["Hay una propuesta sin decidir. Guárdala con `/pause`, aplícala o descártala.", "A proposal is waiting. Save it with `/pause`, apply it or discard it."]];

  /* ── Conversations ── */
  add("chats", "look", "chats", {
    title: ["Abre un chat guardado o búscalo por palabras", "Open a saved chat or find it by words"],
    about: ["Arriba ves el perfil y, si abriste una carpeta, el proyecto. Busca en títulos y mensajes que escribiste tú. Puedes omitir los acentos. Las respuestas del modelo quedan fuera de la búsqueda.", "The list shows your profile and, when applicable, your project. Search looks through titles and your own messages. It ignores accents and skips model replies."],
    use: [["/chats", ["Abre la lista. Flechas para elegir, Enter para abrir, Esc para volver, Ctrl+U para limpiar.", "Opens the list. Arrows to choose, Enter to open, Esc to go back, Ctrl+U to clear."]], ["/chats PALABRA", ["Abre la lista ya filtrada.", "Opens the list already filtered."], "/chats WORD"]],
    ex: [["/chats planet", ["Encuentra el chat donde escribiste «planet», aunque nunca le pusieras nombre.", "Finds the chat where you wrote “planet”, even if you never named it."]]],
    out: "  /resume 1 · 24/12 01:41 · Saturn · Which planet has the most visible rings? Answer in one sentence.",
    then: ["Al abrir un chat sin nombre, verás una pista para usar `/rename`. En modo de línea, escribe `/resume` con el número que aparece junto al resultado.", "Open an unnamed chat to see a hint about `/rename`. In line mode, type `/resume` with the number next to the result."],
    err: [
      ["No matches", ["Elige **Clear the search** o presiona [[Ctrl+U]] para borrar el filtro. Con **Choose another profile to look in**, elige otro perfil y repite la búsqueda allí con las mismas palabras.", "Select **Clear the search** or press [[Ctrl+U]] to clear the filter. Select **Choose another profile to look in** and pick a profile to repeat the same search there."]],
      ["No pending chats", ["Presiona [[Tab]] para incluir chats sin cambios pendientes.", "Press [[Tab]] to include chats without pending changes."]],
      ["No saved chats here", ["Presiona [[Esc]] y escribe un mensaje para empezar un chat, o elige otro perfil.", "Press [[Esc]] and send a message to start a chat, or select another profile."]]
    ],
    rel: ["resume", "history", "rename", "sessions", "profile", "help"], chat: 1,
    ask: ["recuperar una conversación; encontrar un chat anterior; buscar un chat viejo; volver a una charla; perdí mi chat; dónde están mis conversaciones; no hay resultados; buscar chat de pizza", "recover a conversation; find a previous chat; search old chats; go back to a conversation; lost my chat; where are my conversations; no matches; find a chat about pizza"]
  });
  add("chats", "look", "resume", {
    title: ["Vuelve al último chat o al que tú elijas", "Return to your latest chat or one you choose"],
    about: ["Sin nada más, abre la conversación más reciente. Con un número o un título, abre esa.", "On its own it opens the most recent conversation. With a number or title it opens that one."],
    use: [["/resume", ["El chat más reciente.", "The most recent chat."]], ["/resume NÚMERO", ["El número que aparece en `/chats` o `/sessions`.", "The number shown in `/chats` or `/sessions`."], "/resume NUMBER"], ["/resume TÍTULO", ["El título exacto que le diste con `/rename`.", "The exact title you gave it with `/rename`."], "/resume TITLE"]],
    ex: [["/resume Saturn", ["Reabre el chat llamado Saturn.", "Reopens the chat named Saturn."]]],
    out: "  Session 1 · 2 entries · /history\n  Name · Saturn\n  Last result · Saturn has the most visible rings because its icy composition reflects sunlight more effectively…",
    err: [["Session not found here. Use /chats to choose a saved chat.", ["Ese número no existe en este perfil o proyecto. Abre `/chats` y elige de la lista.", "That number does not exist in this profile or project. Open `/chats` and pick from the list."]], ["Use /pause to keep pending proposals before resuming.", ["Guarda primero el cambio pendiente con `/pause`.", "Save the pending change with `/pause` first."]]],
    rel: ["chats", "rename", "continue"], chat: 1,
    ask: ["retomar una conversación; recuperar el último chat; seguir donde me quedé; continuar mi chat", "resume a conversation; recover the last chat; continue where I left off; pick up my chat"]
  });
  add("chats", "look", "history", {
    title: ["Lee los mensajes del chat abierto", "Read the messages of the open chat"],
    about: ["Es el historial de esta conversación. Para ver otras conversaciones usa `/chats`.", "This is the history of the current conversation. For other conversations use `/chats`."],
    use: [["/history", ["Lista numerada de los mensajes.", "Numbered list of messages."]], ["/history NÚMERO", ["Muestra un mensaje completo.", "Shows one full message."], "/history NUMBER"], ["/history search PALABRA", ["Busca dentro de este chat.", "Searches inside this chat."], "/history search WORD"]],
    ex: [["/history search rings", ["Encuentra los mensajes que contienen «rings».", "Finds the messages that contain “rings”."]]],
    out: "  /history 2 · assistant · Saturn has the most visible rings because its icy composition reflects sunlight…\n  /history 1 · user · Which planet has the most visible rings? Answer in one sentence.\n  Matching entries · 2",
    err: [["This chat has no messages yet. Use /chats to open a saved chat.", ["Abriste un chat nuevo. El que buscas está en `/chats`.", "You opened a new chat. The one you want is in `/chats`."]], ["Choose a message from 1 to 7. Try /history 1 for the first message or /chats for saved chats.", ["Usa un número que exista en la lista.", "Use a number from the list."]]],
    rel: ["chats", "copy", "replay"], chat: 1,
    ask: ["ver mensajes anteriores; leer lo que ya hablamos; buscar una palabra en este chat; subir en la conversación", "see earlier messages; read what we said; search a word in this chat; scroll up the conversation"]
  });
  add("chats", "keep", "new", {
    title: ["Empieza un chat nuevo", "Start a new chat"],
    about: ["El chat actual queda guardado. Un chat nuevo olvida el tema anterior, lo que ayuda cuando el modelo se confunde. También devuelve los permisos a su estado inicial.", "The current chat stays saved. A new chat forgets the previous topic, which helps when the model gets confused. It also resets permissions."],
    use: [["/new", ["No lleva parámetros.", "Takes no parameters."]]],
    then: ["Aparece la bienvenida. En un proyecto vuelve a preguntar el modo de trabajo.", "The welcome screen appears. In a project it asks for the work mode again."],
    err: [PENDING], rel: ["chats", "pause", "resume"], chat: 1,
    ask: ["empezar de nuevo; otra conversación; cambiar de tema; limpiar el chat", "start over; another conversation; change topic; clear the chat"]
  });
  add("chats", "keep", "rename", {
    title: ["Ponle nombre al chat", "Give the chat a name"],
    about: ["Un nombre claro hace más fácil encontrarlo después. Necesitas haber enviado al menos un mensaje.", "A clear name makes it easier to find later. You need to have sent at least one message."],
    use: [["/rename NOMBRE", ["El nombre puede llevar espacios. Si lo dejas vacío, te lo pregunta.", "The name can contain spaces. Leave it empty and it asks you."], "/rename NAME"]],
    ex: [["/rename Saturn", ["Este chat se llamará Saturn.", "This chat is now named Saturn."]]], out: "  Session 1 · Saturn",
    err: [["Send a message first. Then try /rename Study notes.", ["El chat está vacío. Escribe un mensaje y repite.", "The chat is empty. Send a message and try again."]]],
    rel: ["chats", "resume"], chat: 1,
    ask: ["cambiar el título del chat; nombrar una conversación", "change the chat title; name a conversation"]
  });
  add("chats", "keep", "favorite", {
    title: ["Ten un chat a la mano", "Keep a chat at hand"],
    about: ["Marca el chat abierto como favorito. Repite el comando para quitar la marca. No cambia los mensajes ni la fecha.", "Marks the open chat as a favorite. Repeat the command to remove the mark. Messages and dates stay the same."],
    use: [["/favorite", ["El chat abierto.", "The open chat."]], ["/favorite NÚMERO", ["Otro chat, con el número de `/chats`.", "Another chat, by its number in `/chats`."], "/favorite NUMBER"]],
    out: "  Session 1 · Favorite · /sessions favorites", then: ["En `/chats`, pulsa [[Tab]] hasta ver los favoritos. Con [[Ctrl+F]] marcas el chat seleccionado.", "In `/chats`, press [[Tab]] until you see favorites. [[Ctrl+F]] marks the selected chat."],
    err: [["Send a message first, or try /favorite 3 with a chat number.", ["El chat está vacío. Escribe un mensaje o indica un número.", "The chat is empty. Send a message or give a number."]]],
    rel: ["chats", "archive", "rename"], chat: 1,
    ask: ["marcar como favorito; fijar un chat; mis chats favoritos", "mark as favorite; pin a chat; my favorite chats"]
  });
  add("chats", "keep", "archive", {
    title: ["Oculta un chat sin borrarlo", "Hide a chat without deleting it"],
    about: ["El chat sale de la lista y de la búsqueda, pero sigue guardado. Repite el comando para traerlo de vuelta.", "The chat leaves the list and the search but stays saved. Repeat the command to bring it back."],
    use: [["/archive", ["El chat abierto.", "The open chat."]], ["/archive NÚMERO", ["Otro chat.", "Another chat."], "/archive NUMBER"]],
    out: "  Session 1 · Archived, not deleted · /archive again brings it back", then: ["En `/chats`, pulsa [[Tab]] hasta ver los archivados. Con [[Ctrl+A]] archivas o recuperas el chat seleccionado. Los cambios pendientes siempre aparecen en su propia lista.", "In `/chats`, press [[Tab]] until you see archived chats. [[Ctrl+A]] archives or brings back the selected chat. Pending changes always appear in their own list."],
    err: [["Send a message first, or try /archive 3 with a chat number.", ["El chat está vacío. Escribe un mensaje o indica un número.", "The chat is empty. Send a message or give a number."]]],
    rel: ["chats", "favorite", "sessions"], chat: 1,
    ask: ["archivar un chat; ocultar una conversación; borrar un chat; limpiar mi lista", "archive a chat; hide a conversation; delete a chat; tidy my list"]
  });
  add("chats", "keep", "fork", {
    title: ["Prueba otra idea en una copia del chat", "Try another idea in a copy of the chat"],
    about: ["Crea un chat nuevo con los mismos mensajes y sigues ahí. El original queda igual. Copia la conversación, no los archivos del proyecto.", "Creates a new chat with the same messages and continues there. The original stays the same. It copies the conversation, not the project files."],
    use: [["/fork", ["Copia toda la conversación.", "Copies the whole conversation."]], ["/fork NÚMERO", ["Copia hasta ese mensaje y su respuesta. Los números están en `/history`.", "Copies up to that message and its reply. Find the numbers in `/history`."], "/fork NUMBER"]],
    out: "  Branch · Session 2 · 4 of 4 messages\n  The original stays the same · /resume 1",
    err: [["Use /pause, /apply or /discard before /fork.", ["Decide primero qué hacer con la propuesta pendiente.", "Decide what to do with the pending proposal first."]]],
    rel: ["history", "chats", "rewind"], chat: 1,
    ask: ["duplicar un chat; probar otra idea; rama de una conversación", "duplicate a chat; try another idea; branch a conversation"]
  });
  add("chats", "look", "sessions", {
    title: ["Lista los chats con su comando para abrirlos", "List chats with the command that opens each one"],
    about: ["Es la misma información que `/chats`, en líneas simples. Sirve en modo de líneas o con lector de pantalla.", "The same information as `/chats`, in plain lines. Useful in line mode or with a screen reader."],
    use: [["/sessions", ["Los más recientes.", "The most recent ones."]], ["/sessions favorites", ["También `archived`, `pending`, `today`, `week` o `month`. Desde la 10.2.0.", "Also `archived`, `pending`, `today`, `week` or `month`. Since 10.2.0."]], ["/sessions model NOMBRE", ["Chats donde usaste ese modelo. Solo los guardados desde la 10.2.0.", "Chats where you used that model. Only those saved since 10.2.0."], "/sessions model NAME"], ["/sessions projects", ["Carpetas con chats en este perfil. Desde la 10.2.0.", "Folders with chats in this profile. Since 10.2.0."]]], out: "› /resume 1 · 24/12 01:38 · Fix the total", rel: ["chats", "resume"], chat: 1,
    ask: ["lista de sesiones; ver números de chat", "list sessions; see chat numbers"]
  });
  add("chats", "look", "btw", {
    title: ["Pregunta algo sin guardarlo en el chat", "Ask something without saving it in the chat"],
    about: ["Para una duda rápida que no quieres mezclar con la conversación. El modelo no recibe el historial y la respuesta no se guarda.", "For a quick question you do not want mixed into the conversation. The model gets no history and the answer is not saved."],
    use: [["/btw PREGUNTA", ["Escribe la pregunta completa después del comando.", "Write the full question after the command."], "/btw QUESTION"]],
    ex: [["/btw What does a unit test do? One sentence.", ["Resuelve la duda y sigues donde estabas.", "Answers and you carry on where you were."]]],
    out: "  A unit test verifies that a specific, isolated piece of code behaves as expected under defined conditions.",
    err: [["Ask without saving. Try /btw How do rainbows form?", ["Falta la pregunta.", "The question is missing."]]], rel: ["new", "copy"], chat: 1,
    ask: ["pregunta rápida; duda aparte; preguntar sin guardar", "quick question; side question; ask without saving"]
  });
  add("chats", "look", "copy", {
    title: ["Copia la última respuesta guardada", "Copy the latest saved reply"],
    about: ["La deja en el portapapeles para pegarla en otra app con ⌘V.", "Puts it on the clipboard so you can paste it into another app with ⌘V."],
    use: [["/copy", ["No lleva parámetros.", "Takes no parameters."]]], then: ["La respuesta completa queda lista para pegar.", "The full reply is ready to paste."],
    err: [["No saved reply to copy.", ["Todavía no hay una respuesta en este chat. Las de `/btw` no se guardan.", "There is no reply in this chat yet. Replies to `/btw` are not saved."]]], rel: ["history", "export"], chat: 1,
    ask: ["copiar respuesta; pegar en otra aplicación; portapapeles", "copy reply; paste into another app; clipboard"]
  });

  /* ── Preferences ── */
  add("prefs", "look", "help", {
    title: ["Encuentra un comando con tus palabras", "Find a command in your own words"],
    about: ["Escribe lo que quieres hacer en español o inglés. PatchDawn sugiere hasta tres acciones con una descripción y un ejemplo. Funciona sin internet y sin consultar al modelo.", "Describe what you want in English or Spanish. PatchDawn suggests up to three actions with a description and an example. It works offline without calling a model."],
    use: [["/help FRASE", ["En pantalla completa, elige con las flechas. Pulsa [[Enter]] para rellenar el comando y revísalo. Pulsa [[Enter]] otra vez para ejecutarlo. En modo de línea escribe tú el comando sugerido.", "In full screen, use the arrows to choose. Press [[Enter]] to fill in the command and review it. Press [[Enter]] again to run it. In line mode, type the suggested command yourself."], "/help PHRASE"], ["/help", ["Primeros pasos.", "Getting started."]], ["/help all", ["Todos los comandos por tema.", "Every command by topic."]], ["/help TEMA", ["Una guía corta. Por ejemplo `chats`, `start`, `model`, `theme`, `goals`, `changes`, `recovery`, `permissions` o `privacy`.", "A short guide. For example `chats`, `start`, `model`, `theme`, `goals`, `changes`, `recovery`, `permissions` or `privacy`."], "/help TOPIC"], ["/help topics", ["Lista de guías.", "List of guides."]]],
    ex: [
      ["/help buscar chat de pizza", ["¿Recuerdas la palabra «pizza»? Busca la sugerencia `/chats pizza`.", "The Spanish phrase suggests `/chats pizza`, keeping the word you remember."]],
      ["/help find a chat about Saturn", ["Esta frase en inglés sugiere `/chats Saturn`.", "This suggests `/chats Saturn`. Change the search word before running it if needed."]],
      ["/help cambiar el fondo", ["Busca `/theme` para elegir un fondo.", "Look for `/theme` to choose a background."]]
    ],
    then: ["Para hacer una pregunta al modelo, escribe un mensaje sin la diagonal inicial.", "To ask the model a question, send a message without a leading slash."],
    err: [["No matching command. Try other words, /help chats or /help all.", ["Prueba una frase más corta o escribe `/help all` para ver los comandos por tema.", "Try a shorter phrase or use `/help all` to browse commands by topic."]]], rel: ["chats", "theme", "doctor", "settings"], chat: 1,
    ask: ["ayuda; no sé qué escribir; lista de comandos; qué puedo hacer; buscar una acción con mis palabras; ayuda por frases", "help; what can I type; list of commands; what can I do; describe an action; find a command in my own words"]
  });
  add("prefs", "keep", "profile", {
    title: ["Elige o crea un perfil de IA", "Choose or create an AI profile"],
    about: ["Un perfil define cómo se comporta el modelo y si puede ver una carpeta. Cada perfil guarda sus propios chats.", "A profile defines how the model behaves and whether it can see a folder. Each profile keeps its own chats."],
    use: [["/profile", ["Lista de perfiles.", "List of profiles."]], ["/profile NOMBRE", ["Cambia a ese perfil y abre un chat nuevo.", "Switches to that profile and opens a new chat."], "/profile NAME"], ["/profile new", ["Crea uno con nombre, base e instrucciones.", "Creates one with a name, a base and instructions."]], ["/profile learn", ["Guarda una preferencia que tú escribes. Pide confirmación.", "Saves a preference you write. Asks for confirmation."]], ["/profile model", ["Asocia un modelo local a este perfil.", "Links a local model to this profile."]], ["/profile show", ["Muestra las instrucciones del perfil activo.", "Shows the instructions of the active profile."]]],
    ex: [["/profile Companion", ["Conversar sin abrir ninguna carpeta.", "Chat without opening any folder."]], ["/profile new", ["Crear, por ejemplo, un tutor de física.", "Create a physics tutor, for example."]]], out: "  Companion · Chat without a project or tools\n  Give one example first",
    err: [["Use /pause, /apply or /discard before switching profiles.", ["Decide primero qué hacer con el cambio pendiente.", "Decide what to do with the pending change first."]], ["Unknown profile. Open /profile to list profiles.", ["Revisa el nombre en la lista.", "Check the name in the list."]]], rel: ["chats", "model", "settings"], chat: 1,
    ask: ["crear un tutor; cambiar personalidad de la ia; modo solo conversación; perfiles", "create a tutor; change how the ai behaves; chat only mode; profiles"]
  });
  add("prefs", "keep", "theme", {
    title: ["Cambia el mundo del fondo", "Change the background world"],
    about: ["Hay 20 escenas animadas y el logotipo original. En la pantalla completa ves una vista previa antes de elegir.", "There are 20 animated scenes and the original logo. In full screen you see a preview before choosing."],
    use: [["/theme", ["Abre la galería.", "Opens the gallery."]], ["/theme NOMBRE", ["Elige directamente. Basta el principio del nombre.", "Chooses directly. The start of the name is enough."], "/theme NAME"], ["/theme Original", ["Vuelve al símbolo infinito, sin escena.", "Returns to the infinity symbol, with no scene."]]],
    ex: [["/theme Saturn", ["Pone a Saturno de fondo.", "Puts Saturn in the background."]], ["/theme neon", ["Encuentra Neon City.", "Finds Neon City."]]], out: "  global / theme = Saturn",
    err: [["Use /theme with one of these. TON 618, Winter Wonderland, Milky Way…", ["El nombre no coincide con ningún mundo. Elige uno de la [galería](customize/worlds).", "The name matches no world. Pick one from the [gallery](customize/worlds)."]]], rel: ["ambient", "effects", "settings"], chat: 1,
    ask: ["cambiar el tema; cambiar el fondo; personalizar apariencia; animación de fondo; mundos ascii", "change theme; change background; customize look; background animation; ascii worlds"]
  });
  add("prefs", "keep", "settings", {
    title: ["Abre los ajustes", "Open settings"],
    about: ["Tiene páginas para apariencia, modelos, agente, permisos, memoria, rendimiento, letrero y accesibilidad. Los permisos importantes nunca se conceden desde aquí.", "Pages for appearance, models, agent, permissions, memory, performance, banner and accessibility. Important permissions are never granted from here."],
    use: [["/settings", ["Página General. También Ctrl+G con el mensaje vacío.", "General page. Also Ctrl+G with an empty message."]], ["/settings PÁGINA", ["Abre una página, como `Appearance`, `Banner`, `Performance` o `Accessibility`.", "Opens a page such as `Appearance`, `Banner`, `Performance` or `Accessibility`."], "/settings PAGE"]],
    ex: [["/settings Accessibility", ["Colores claros, colores seguros, texto para lector de pantalla, teclas Vim y avisos de macOS.", "Light colors, color-safe status, screen reader text, Vim keys and macOS alerts."]]],
    out: "  Settings / Accessibility / global\n   1  Interface colors  dark\n   2  Status colors  standard\n   3  Screen reader text  auto\n   4  Vim keys  off\n   5  macOS alerts  off", rel: ["theme", "profile", "ambient"], chat: 1,
    ask: ["configuración; preferencias; accesibilidad; modo claro; opciones", "configuration; preferences; accessibility; light mode; options"]
  });
  add("prefs", "keep", "ambient", {
    title: ["Muestra u oculta la escena de fondo", "Show or hide the background scene"],
    about: ["Apágala si quieres una pantalla más tranquila o gastar menos batería.", "Turn it off for a calmer screen or to use less battery."],
    use: [["/ambient on", ["Activa la escena.", "Turns the scene on."]], ["/ambient off", ["La oculta.", "Hides it."]]], out: "  global / ambient = False", rel: ["effects", "theme", "settings"], chat: 1,
    ask: ["quitar la animación; desactivar el fondo; ahorrar batería", "remove the animation; turn off the background; save battery"]
  });
  add("prefs", "keep", "effects", {
    title: ["Activa o apaga las luces que reaccionan al trabajo", "Turn the lights that react to work on or off"],
    about: ["Con los efectos activos, el mundo cambia cuando el modelo piensa, ejecuta pruebas o termina.", "With effects on, the world changes while the model thinks, runs tests or finishes."],
    use: [["/effects on", ["Activa las reacciones.", "Turns reactions on."]], ["/effects off", ["Deja la escena sin reacciones.", "Keeps the scene without reactions."]]], out: "  global / reactive = False", rel: ["ambient", "theme"], chat: 1,
    ask: ["colores que cambian; luces reactivas", "changing colors; reactive lights"]
  });
  add("prefs", "keep", "exit", {
    title: ["Guarda y cierra PatchDawn", "Save and close PatchDawn"],
    about: ["La conversación ya está guardada. Al salir ves el comando exacto para volver a ella.", "The conversation is already saved. On exit you see the exact command to return to it."],
    use: [["/exit", ["No lleva parámetros. También funciona Ctrl+D.", "Takes no parameters. Ctrl+D also works."]]], then: ["Vuelves a la Terminal.", "You are back in Terminal."], rel: ["resume", "chats"], chat: 1,
    ask: ["salir; cerrar el programa; cómo salgo de aquí; dejar el programa", "quit; close the program; how do I get out; leave the program"]
  });

  /* ── Models ── */
  add("models", "keep", "setup", {
    title: ["Conecta LM Studio u Ollama y recuerda el modelo", "Connect LM Studio or Ollama and remember the model"],
    about: ["Es el primer comando que necesitas. Muestra los modelos que ya descargaste y cuánta memoria usan. No descarga nada.", "This is the first command you need. It shows the models you already downloaded and how much memory they use. It downloads nothing."],
    use: [["/setup", ["Elige `1` para LM Studio o `2` para Ollama y después el número del modelo.", "Choose `1` for LM Studio or `2` for Ollama, then the model number."]]],
    out: "  [1] LM Studio     [2] Ollama (experimental)\nLocal server [Enter to cancel] › 1\n  1  qwen/qwen3.5-9b\n     about 7.2 GB at 4-bit, fits\n  2  qwen2.5-coder-7b-instruct\n     about 5.9 GB at 4-bit, fits\nModel [Enter to cancel] › 1\n  ✓ Local model saved · LM Studio qwen/qwen3.5-9b",
    err: [[["La lista sale vacía", "The list is empty"], ["La app está cerrada, su servidor está apagado o no hay modelos descargados. [Resuélvelo aquí](fix/no-model).", "The app is closed, its server is off or no model is downloaded. [Fix it here](fix/no-model)."]]], rel: ["model", "doctor", "fit"], chat: 1,
    ask: ["conectar un modelo; configurar lm studio; configurar ollama; primera vez", "connect a model; set up lm studio; set up ollama; first time"]
  });
  add("models", "keep", "model", {
    title: ["Cambia de modelo durante esta sesión", "Switch models for this session"],
    about: ["Elige otro modelo del mismo servidor. Si quieres que se recuerde al volver a abrir, usa `/setup`.", "Pick another model from the same server. To have it remembered next time, use `/setup`."],
    use: [["/model", ["Lista de modelos y número para elegir.", "List of models with a number to choose."]], ["/model NOMBRE", ["Cambia directamente a ese identificador.", "Switches directly to that identifier."], "/model NAME"]],
    out: "  1  qwen/qwen3.5-9b\n  2  qwen2.5-coder-7b-instruct\nModel [Enter to cancel] ›", err: [LOCAL_ONLY], rel: ["setup", "provider", "eval", "fit"], chat: 1,
    ask: ["cambiar de modelo; usar otro modelo; modelo más rápido", "switch model; use another model; faster model"]
  });
  add("models", "leave", "provider", {
    title: ["Cambia de proveedor, local o externo", "Switch provider, local or external"],
    about: ["LM Studio y Ollama son locales. Los demás son servicios externos que necesitan una clave tuya, pueden cobrarte y reciben tu mensaje solo después de que confirmes.", "LM Studio and Ollama are local. The others are external services that need a key of yours, may charge you and receive your message only after you confirm."],
    use: [["/provider", ["Lista de proveedores. El cambio dura esta sesión.", "List of providers. The change lasts for this session."]]],
    out: "  1  LM Studio · local\n  2  Ollama · local\n  3  OpenAI · external\n  4  Anthropic · external\n  5  Gemini · external\n  6  OpenRouter · external\n  7  Compatible · external\nProvider [Enter to cancel] ›",
    err: [["… was not contacted. Choose a local model with /setup, or use /offline off.", ["El modo sin conexión está activo y bloqueó el servicio externo.", "Offline mode is on and blocked the external service."]]], rel: ["setup", "privacy", "offline"], chat: 1,
    ask: ["usar chatgpt; usar claude; usar gemini; modelo en la nube; api; usar chat gpt; usar un modelo externo en vez de local", "use chatgpt; use claude; use gemini; cloud model; api; use chat gpt; external model instead of local"]
  });
  add("models", "look", "doctor", {
    title: ["Revisa que todo esté listo", "Check that everything is ready"],
    about: ["Comprueba la conexión con el modelo, la memoria de contexto, la carpeta y las herramientas de prueba. No envía tu proyecto. Úsalo siempre que algo falle.", "Checks the model connection, context size, folder and test tools. It does not send your project. Use it whenever something fails."],
    use: [["/doctor", ["No lleva parámetros.", "Takes no parameters."]]],
    out: "  LM Studio · visible listeners on loopback only\n  PatchDawn 10.0.0 · Python 3.15.2\n  Project · store · 3 files · isolated\n  Folder · writable\n  Tests · isolation available on macOS\n  Offline mode · off · /offline on refuses every outside connection\n  Local server · LM Studio · 2 chat models detected\n  ✓ Model available · qwen/qwen3.5-9b\n  Context · 8192 tokens loaded · the model allows 262144\n  Long chats will be summarized early. In LM Studio, reload the model with Context Length 16384 if memory allows.", rel: ["setup", "status", "privacy"], chat: 0,
    err: [CHAT_ONLY], ask: ["no conecta; diagnosticar; revisar instalación; algo no funciona; comprobar el modelo", "not connecting; diagnose; check installation; something is wrong; check the model"]
  });
  add("models", "look", "fit", {
    title: ["Sugiere modelos que caben en tu computadora", "Suggest models that fit your computer"],
    about: ["Lee el chip, la memoria y el disco, y calcula cuáles modelos caben. Son estimaciones y no descarga nada. La detección funciona en macOS.", "Reads the chip, memory and disk and works out which models fit. These are estimates and nothing is downloaded. Detection works on macOS."],
    use: [["/fit", ["Para esta computadora.", "For this computer."]], ["/fit GB", ["Para otra. Por ejemplo `/fit 16` simula una Mac con 16 GB.", "For another. For example `/fit 16` previews a Mac with 16 GB."]]], ex: [["/fit 16", ["Ver qué cabría en 16 GB antes de comprar o recomendar.", "See what would fit in 16 GB before buying or recommending."]]],
    out: "  Apple M5 Pro · 24 GB memory · 16 GPU cores · 600 GB free disk\n  Models can use about 18 GB of memory here.\n\n  Suggested · gpt-oss 20B\n    about 14 GB in use · about 60 tokens/s · 12 GB download\n\n  Other options\n    Gemma 4 12B · about 8 GB in use · about 25 tokens/s · 7 GB download\n    Qwen3.5 9B · about 8 GB in use · about 30 tokens/s · installed\n  …\n  Estimates from a list reviewed 2026-12-23. Run /eval run to measure.", rel: ["eval", "setup", "model"], chat: 0, err: [CHAT_ONLY],
    ask: ["qué modelo elegir; qué modelo cabe en mi mac; cuánta ram necesito; mejor modelo", "which model to choose; which model fits my mac; how much ram; best model"]
  });
  add("models", "keep", "eval", {
    title: ["Mide qué tan bien programa un modelo local", "Measure how well a local model codes"],
    about: ["Resuelve 30 tareas cortas de Python en una copia aislada y guarda el resultado. Con `--repeat` ves si el modelo es constante.", "Solves 30 short Python tasks in an isolated copy and saves the result. With `--repeat` you see how consistent the model is."],
    use: [["/eval", ["Mediciones guardadas.", "Saved measurements."]], ["/eval run", ["Mide el modelo activo. Tarda varios minutos.", "Measures the active model. Takes several minutes."]], ["/eval run MODELO --repeat N", ["Otro modelo y de 1 a 5 repeticiones.", "Another model and 1 to 5 repeats."], "/eval run MODEL --repeat N"], ["/eval show ID", ["Detalle de una medición.", "Details of one measurement."]], ["/eval compare ID ID", ["Compara dos y avisa si la diferencia puede ser azar.", "Compares two and says when the difference may be chance."]]],
    ex: [["/eval run --repeat 3", ["Tres vueltas con el modelo activo.", "Three rounds with the active model."]]], then: ["Un resumen con tareas resueltas, tiempo y tipo de fallo. No se guarda si lo interrumpes.", "A summary with solved tasks, time and kinds of failure. Nothing is saved if you interrupt it."],
    err: [["No measurements yet. Use /eval, /eval run [MODEL] [--repeat N], /eval show [ID] or /eval compare ID ID.", ["Todavía no has medido ningún modelo.", "You have not measured any model yet."]], ["Evaluation requires a local model. Use /setup.", ["No mide servicios externos.", "It does not measure external services."]]], rel: ["fit", "benchmark", "model"], chat: 0,
    ask: ["comparar modelos; cuál modelo es mejor; probar calidad del modelo", "compare models; which model is better; test model quality"]
  });
  add("models", "look", "benchmark", {
    title: ["Mide la velocidad con una pregunta fija", "Measure speed with a fixed prompt"],
    about: ["Envía un texto corto sin datos de tu proyecto y mide cuánto tarda en contestar.", "Sends a short text with no project data and measures how long the reply takes."],
    use: [["/benchmark", ["El modelo activo. Pide confirmación.", "The active model. Asks for confirmation."]], ["/benchmark NODO MODELO", ["Un servidor registrado con `/nodes`.", "A server registered with `/nodes`."], "/benchmark NODE MODEL"]],
    out: "Send a fixed OK prompt to LM Studio · qwen/qwen3.5-9b without project data? [y/N] y\n  Benchmark · qwen/qwen3.5-9b · 0.247 s · verified reply\nLast · succeeded · 0s ago · 0.247 s · 28.4 tokens/s end-to-end", rel: ["eval", "monitor", "resources"], chat: 0, err: [LOCAL_ONLY],
    ask: ["velocidad del modelo; tokens por segundo; por qué es lento", "model speed; tokens per second; why is it slow"]
  });

  /* ── Session ── */
  add("session", "look", "status", {
    title: ["Muestra perfil, modelo, modo y cambios pendientes", "Show profile, model, mode and pending changes"],
    about: ["Tu «¿dónde estoy?». Si te sientes perdido, empieza aquí.", "Your “where am I?”. If you feel lost, start here."], use: [["/status", ["No lleva parámetros.", "Takes no parameters."]]],
    out: "  AI Profile · Balanced\n  Session 1 · /resume 1 to resume\n  /rename to give this chat a name\n  0 proposed · /diff · 1 reversible in project · /backups · /undo\n~/store\nisolated LM Studio qwen/qwen3.5-9b\n  /permissions · ask · this chat only\n3 text files · 0 pending\n  Context used ~15% · ~756 of 4808 input tokens · ~4052 free", rel: ["doctor", "context", "permissions"], chat: 1,
    ask: ["dónde estoy; qué modelo uso; en qué modo estoy; estado", "where am I; which model am I using; which mode; state"]
  });
  add("session", "keep", "permissions", {
    title: ["Decide qué puede hacer sin preguntarte", "Decide what it can do without asking"],
    about: ["El permiso dura solo este chat. Enviar datos fuera y añadir archivos nuevos en una reparación siempre preguntan.", "The permission lasts for this chat only. Sending data out and adding new files in a repair always ask."],
    use: [["/permissions", ["Menú con los tres niveles.", "Menu with the three levels."]], ["/permissions ask", ["Pregunta antes de probar y escribir. Es el recomendado.", "Asks before testing and writing. Recommended."]], ["/permissions auto", ["Prueba sola y aplica lo que pase las pruebas.", "Tests on its own and applies what passes."]], ["/permissions full", ["También escribe cambios sin probar. Úsalo solo con copias de seguridad.", "Also writes untested changes. Use it only with backups."]]],
    out: "  Permissions / this chat only / ask\n  * 1  Ask for approval\n       Review tests and writes before they run.\n    2  Approve for me\n       Run built-in tests. Apply passing edits and new files.\n    3  Full access · project only\n       Also edit untested files and run approved checks.\n  Network approval stays on. Enter cancels.\n  Mode ›", err: [CHAT_ONLY], rel: ["workspace", "plan", "status"], chat: 0,
    ask: ["que no pregunte tanto; dar permiso; quitar permisos; modo automático; que pregunte antes de cada acción; siempre me pide permiso", "stop asking so much; give permission; remove permissions; automatic mode; ask before each action; confirm every command; it keeps asking for permission"]
  });
  add("session", "look", "privacy", {
    title: ["Muestra a dónde van tus mensajes", "Show where your messages go"],
    about: ["Enumera el destino del modelo activo y qué recibe. No audita otras apps.", "Lists the destination of the active model and what it receives. It does not audit other apps."], use: [["/privacy", ["No lleva parámetros.", "Takes no parameters."]]],
    out: "  Model connections · offline mode off\n  Active · LM Studio · qwen/qwen3.5-9b\n  Local models receive the prompt, preferences and chat history.\n  Project profiles may include relevant source, rules and decisions.\n  LM Studio · 127.0.0.1:1234 · visible listeners on loopback only\n  External requests require approval. Review the actual message preview.", rel: ["offline", "provider", "memory"], chat: 1,
    ask: ["mis datos salen; es privado; quién ve mis mensajes; mis mensajes se mandan a un servidor; quién lee mis chats", "does my data leave; is it private; who sees my messages; are my messages sent to a server; who can read my messages"]
  });
  add("session", "keep", "offline", {
    title: ["Bloquea toda conexión hacia fuera", "Block every outside connection"],
    about: ["Vale para todas las ventanas de PatchDawn y sigue activo al reiniciar. LM Studio y Ollama son programas aparte con sus propios ajustes.", "Applies to every PatchDawn window and survives restarts. LM Studio and Ollama are separate programs with their own settings."],
    use: [["/offline", ["Muestra el estado y prueba el bloqueo.", "Shows the state and tests the block."]], ["/offline on", ["Activa el bloqueo.", "Turns the block on."]], ["/offline off", ["Lo quita. Pide confirmación.", "Removes it. Asks for confirmation."]]],
    out: "  Offline mode · on · tried just now\n    ✓ Connection to an outside address · refused\n    ✓ Datagram to an outside address · refused\n    ✓ Name lookup · refused\n    ✓ Program outside a sandbox · refused\n    Allowed · 127.0.0.1 ports 1234 and 11434", rel: ["privacy", "provider"], chat: 1,
    ask: ["trabajar sin internet; bloquear internet; modo avión; que no use internet; sin conexión", "work without internet; block internet; airplane mode; stop it from using the internet; no connection"]
  });
  add("session", "look", "context", {
    title: ["Muestra cuánto cabe todavía en la memoria del chat", "Show how much still fits in the chat’s memory"],
    about: ["El modelo solo puede leer cierta cantidad de texto a la vez. Aquí ves cuánto llevas usado.", "The model can only read so much text at once. Here you see how much is in use."], use: [["/context", ["Uso actual.", "Current use."]], ["/context summary", ["Resumen guardado del chat.", "Saved summary of the chat."]]],
    out: "  Context used ~16% · ~773 of 4808 input tokens · ~4035 free\n  Window 8192 (detected) · response 3000 · reserve 384\n  Saved summaries 0 · /history keeps the originals", rel: ["compact", "memory", "doctor"], chat: 1,
    ask: ["ventana de contexto; el modelo olvida; cuántos tokens; chat muy largo", "context window; the model forgets; how many tokens; very long chat"]
  });
  add("session", "keep", "compact", {
    title: ["Resume el chat para liberar espacio", "Summarize the chat to free space"],
    about: ["El modelo recibe un resumen en lugar de todos los mensajes. El original completo sigue en `/history`.", "The model receives a summary instead of every message. The full original stays in `/history`."], use: [["/compact", ["Resume en tu computadora.", "Summarizes on your computer."]], ["/compact undo", ["Vuelve a usar los mensajes completos.", "Goes back to the full messages."]]],
    out: "  This conversation is already short. Keeping it in full.", rel: ["context", "history", "memory"], chat: 1,
    ask: ["resumir la conversación; se llenó el contexto; acortar chat", "summarize the conversation; context is full; shorten chat"]
  });
  add("session", "keep", "memory", {
    title: ["Guarda decisiones del proyecto", "Save project decisions"],
    about: ["Anota acuerdos como «la base de datos es SQLite» para que otros chats del mismo proyecto los recuerden. Nunca pongas contraseñas.", "Keeps agreements such as “the database is SQLite” so other chats in the same project remember them. Never store passwords."],
    use: [["/memory project", ["Decisiones guardadas.", "Saved decisions."]], ["/memory remember TEMA = VALOR", ["Guarda una.", "Saves one."], "/memory remember TOPIC = VALUE"], ["/memory recall PREGUNTA", ["Muestra qué se recordaría.", "Shows what would be recalled."], "/memory recall QUESTION"], ["/memory conflicts", ["Decisiones que se contradicen.", "Decisions that contradict each other."]], ["/memory resolve ID", ["Conserva una.", "Keeps one."]], ["/memory forget ID", ["Borra una y lo que reemplazó.", "Erases one and what it replaced."]], ["/memory pin N", ["Fija un mensaje tuyo para que no se omita.", "Pins one of your messages so it is not left out."]], ["/memory off", ["Pausa la memoria del proyecto.", "Pauses project memory."]]],
    ex: [["/memory remember database = SQLite", ["Los próximos chats sabrán qué base usas.", "Future chats will know which database you use."]]], out: "  Project memory · 1 decisions · local only\n  #1 · database = SQLite · manual",
    err: [["Use /memory remember topic [scope] = value. Keep it short and exclude credentials.", ["Falta el signo `=` o el texto parece una clave.", "The `=` is missing or the text looks like a secret."]], CHAT_ONLY], rel: ["rules", "context", "privacy"], chat: 0,
    ask: ["que recuerde algo; guardar una decisión; memoria del proyecto; olvidar algo", "remember something; save a decision; project memory; forget something"]
  });
  add("session", "look", "activity", {
    title: ["Muestra qué hizo en los últimos comandos", "Show what it did in recent commands"],
    about: ["Incluye tiempos y qué permisos aprobaste o negaste. Se borra al cerrar.", "Includes timings and which permissions you approved or denied. Cleared when you close."], use: [["/activity", ["No lleva parámetros.", "Takes no parameters."]]],
    out: "  Activity · current project in this process · newest first\n  /permissions · returned · 0.00 s\n  /test · returned · 0.04 s\n    approved → Test suite → tests failed", rel: ["resources", "tasks", "replay"], chat: 1,
    ask: ["qué está haciendo; ver acciones recientes", "what is it doing; see recent actions"]
  });
  add("session", "look", "resources", {
    title: ["Muestra memoria, límites y tiempo de respuesta", "Show memory, limits and response time"],
    about: ["Separa el tiempo que el modelo tarda en leer del que tarda en escribir. Sirve para entender por qué va lento.", "Splits the time the model spends reading from the time it spends writing. Useful to understand slowness."], use: [["/resources", ["No lleva parámetros.", "Takes no parameters."]]],
    out: "  Per command · 20 model calls · up to 8192 output tokens each\n  System RAM · 24 GiB · logical CPUs 15 · GPU now 48% (system-wide)\n  Model requests · 1 · mean 0.90 s · max 0.90 s\n  Time split · reading the prompt 0.2 s · writing 0.7 s", rel: ["benchmark", "monitor", "settings"], chat: 1,
    ask: ["va lento; uso de memoria; límites de llamadas", "it is slow; memory use; call limits"]
  });

  /* ── Project ── */
  add("project", "keep", "project", {
    title: ["Abre otra carpeta", "Open another folder"], about: ["Abre Finder para que elijas. En Linux escribes la ruta.", "Opens Finder so you can choose. On Linux you type the path."], use: [["/project", ["Elige la carpeta y después el modo.", "Choose the folder and then the mode."]]],
    then: ["Se abre la carpeta nueva con sus propios chats.", "The new folder opens with its own chats."], err: [["Pending changes. Use /pause, /apply or /discard before switching projects.", ["Decide qué hacer con el cambio pendiente.", "Decide what to do with the pending change."]]], rel: ["files", "workspace", "finder"], chat: 0,
    ask: ["cambiar de carpeta; abrir otro proyecto; elegir proyecto", "change folder; open another project; choose project"]
  });
  add("project", "look", "files", {
    title: ["Lista los archivos que PatchDawn puede leer", "List the files PatchDawn can read"], about: ["Si un archivo no aparece, está excluido, es muy grande, es binario o parece contener una clave.", "If a file is missing, it is excluded, too large, binary or seems to contain a secret."], use: [["/files", ["No lleva parámetros.", "Takes no parameters."]]],
    out: "AGENTS.md\nstore.py\ntest_store.py", err: [CHAT_ONLY], rel: ["read", "finder", "index"], chat: 0, ask: ["ver archivos; qué archivos ve; no aparece mi archivo; no encuentra mis archivos", "see files; which files can it see; my file is missing; it cannot find my files"]
  });
  add("project", "keep", "read", {
    title: ["Agrega un archivo a la conversación", "Add a file to the conversation"], about: ["El fragmento queda en este chat para que el modelo lo tenga presente.", "The excerpt stays in this chat so the model can use it."], use: [["/read ARCHIVO", ["Nombre tal como aparece en `/files`.", "Name as shown in `/files`."], "/read FILE"], ["/read ARCHIVO LÍNEA", ["Desde esa línea.", "From that line."], "/read FILE LINE"]],
    ex: [["/read store.py", ["Muestra la calculadora de la tienda de práctica.", "Shows the calculator of the practice store."]]], out: "Excerpt from store.py starting at line 1\ndef total(price, quantity):\n    \"\"\"Calculate the purchase total in whole units of currency.\"\"\"\n    if price < 0 or quantity < 0:\n        raise ValueError(\"Price and quantity must be nonnegative\")\n    return price + quantity",
    err: [["Choose a name from /files. For example, /read README.md or /read README.md 10.", ["El nombre no coincide. Cópialo de `/files`.", "The name does not match. Copy it from `/files`."]], CHAT_ONLY], rel: ["files", "refs", "why"], chat: 0, ask: ["leer un archivo; mostrar código; abrir archivo", "read a file; show code; open file"]
  });
  add("project", "look", "finder", {
    title: ["Muestra un archivo en Finder", "Reveal a file in Finder"], about: ["Solo en macOS. Útil para abrirlo con otra app.", "macOS only. Useful to open it with another app."], use: [["/finder ARCHIVO", ["Ruta dentro del proyecto.", "Path inside the project."], "/finder FILE"]], ex: [["/finder store.py", ["Abre Finder con el archivo seleccionado.", "Opens Finder with the file selected."]]],
    then: ["Finder pasa al frente con el archivo marcado.", "Finder comes to the front with the file highlighted."], err: [["Unauthorized path.", ["La ruta sale del proyecto o no existe.", "The path leaves the project or does not exist."]]], rel: ["files", "project"], chat: 0, ask: ["abrir en finder; dónde está el archivo", "open in finder; where is the file"]
  });
  add("project", "look", "git", {
    title: ["Muestra los cambios según Git", "Show changes according to Git"], about: ["Git es un programa que guarda versiones de tu proyecto. Este comando solo mira.", "Git is a program that keeps versions of your project. This command only looks."], use: [["/git", ["No lleva parámetros.", "Takes no parameters."]]], out: "## main", err: [["Git unavailable in this project.", ["La carpeta no usa Git. No es un problema.", "The folder does not use Git. That is fine."]], CHAT_ONLY], rel: ["commit", "branch", "diff"], chat: 0, ask: ["ver estado de git; archivos modificados", "see git status; modified files"]
  });
  add("project", "edit", "commit", {
    title: ["Guarda en Git los archivos que elijas", "Save the files you choose in Git"], about: ["Muestra el cambio, sugiere un mensaje y pide confirmación. No sube nada a internet.", "Shows the change, suggests a message and asks for confirmation. Uploads nothing."], use: [["/commit", ["Los archivos que escribió PatchDawn.", "The files PatchDawn wrote."]], ["/commit ARCHIVO…", ["Solo esos archivos.", "Only those files."], "/commit FILE…"]],
    out: "  Branch · main\n  Changed  · store.py\n  Each file goes in whole, including edits you made yourself.\n  Message · Fix total calculation to use multiplication\n  Enter to use it, or write another message › Fix the total\nCommit 1 file to main? [y/N] y\n  ✓ Committed · bdb54a2 Fix the total\n  Nothing was uploaded.",
    err: [["This project is not a Git repository. Run git init yourself to start one.", ["Ejecuta `git init` en la Terminal, dentro de la carpeta.", "Run `git init` in Terminal, inside the folder."]], ["No files written by PatchDawn are waiting for a commit.", ["Nombra tú los archivos después de `/commit`.", "Name the files yourself after `/commit`."]]], rel: ["branch", "git", "apply"], chat: 0, ask: ["guardar versión; hacer commit; guardar en git", "save a version; make a commit; save to git"]
  });
  add("project", "edit", "branch", {
    title: ["Crea una rama o una copia de trabajo", "Create a branch or a working copy"], about: ["Una rama te deja probar ideas sin tocar la versión principal.", "A branch lets you try ideas without touching the main version."], use: [["/branch", ["Rama actual.", "Current branch."]], ["/branch new NOMBRE", ["Crea una rama y cambia a ella.", "Creates a branch and switches to it."], "/branch new NAME"], ["/branch goal ID", ["Una rama para un plan guardado.", "A branch for a saved plan."]], ["/branch copy NOMBRE", ["Una carpeta aparte con su rama.", "A separate folder with its own branch."], "/branch copy NAME"]],
    ex: [["/branch new discount", ["Prueba un descuento sin tocar `main`.", "Try a discount without touching `main`."]]], out: "Create branch discount from main? [y/N] y\n  ✓ Branch · discount", err: [["Plan mode is read-only. Use /workspace to change branches.", ["Sal del modo Plan.", "Leave Plan mode."]], ["Use /pause, /apply or /discard first.", ["Decide qué hacer con la propuesta pendiente.", "Decide what to do with the pending proposal."]]], rel: ["commit", "git"], chat: 0, ask: ["crear rama; probar sin arruinar", "create a branch; try without breaking things"]
  });
  add("project", "look", "index", {
    title: ["Busca dónde se define una función", "Find where a function is defined"], about: ["Compara nombres. No entiende si dos cosas distintas se llaman igual.", "It compares names. It cannot tell apart two different things with the same name."], use: [["/index", ["Actualiza el índice.", "Refreshes the index."]], ["/index NOMBRE", ["Definiciones y usos de ese nombre.", "Definitions and uses of that name."], "/index NAME"]], ex: [["/index total", ["Dónde vive `total` y quién lo usa.", "Where `total` lives and who uses it."]]],
    out: "  Local index · 2 files · 0 parsed · 0 incomplete\n  store.py:1 · disk · definition · total\n  test_store.py:3 · disk · reference · total\n  test_store.py:8 · disk · reference · total\n  5 matches", err: [CHAT_ONLY], rel: ["refs", "deps", "files"], chat: 0, ask: ["buscar función; dónde está definido; entender el código; buscar una palabra en mis archivos; buscar texto en el código", "find function; where is it defined; understand the code; search a word in my files; find text in the code"]
  });
  add("project", "look", "refs", {
    title: ["Busca dónde se usa un nombre", "Find where a name is used"], about: ["Mira esto antes de cambiar una función, para saber qué más podría romperse.", "Check this before changing a function, to know what else might break."], use: [["/refs NOMBRE", ["Nombre exacto.", "Exact name."], "/refs NAME"]], ex: [["/refs total", ["Líneas que llaman a `total`.", "Lines that call `total`."]]],
    out: "  test_store.py:3 · disk · reference · total\n  test_store.py:8 · disk · reference · total\n  test_store.py:11 · disk · reference · total\n  4 matches", err: [CHAT_ONLY], rel: ["index", "deps"], chat: 0, ask: ["quién usa esta función; dónde se usa", "who uses this function; where is it used"]
  });
  add("project", "look", "deps", {
    title: ["Muestra qué archivos dependen de otros", "Show which files depend on others"], about: ["Lista las importaciones que encuentra en el código.", "Lists the imports it finds in the code."], use: [["/deps", ["Todo el proyecto.", "The whole project."]], ["/deps ARCHIVO", ["Un solo archivo.", "A single file."], "/deps FILE"]], out: "  test_store.py:1 · disk · import · unittest\n  test_store.py:3 · disk · import · store\n  2 matches", err: [CHAT_ONLY], rel: ["refs", "index"], chat: 0, ask: ["dependencias; qué importa cada archivo", "dependencies; what each file imports"]
  });
  add("project", "keep", "rules", {
    title: ["Revisa las reglas escritas en AGENTS.md", "Review the rules written in AGENTS.md"], about: ["`AGENTS.md` es un archivo de texto con indicaciones para el modelo. PatchDawn te pide revisarlo antes de usarlo y nunca concede permisos por él.", "`AGENTS.md` is a text file with guidance for the model. PatchDawn asks you to review it before use and never grants permissions because of it."], use: [["/rules", ["Reglas encontradas y su estado.", "Rules found and their state."]], ["/rules ARCHIVO", ["Cuáles aplican a ese archivo.", "Which ones apply to that file."], "/rules PATH"], ["/rules review", ["Vuelve a revisar las que cambiaron o rechazaste.", "Reviews again the ones that changed or you declined."]]],
    out: "  AGENTS.md · 220 bytes · all files · not used until accepted\n  Guidance for local models only. Rules never grant permissions.", err: [CHAT_ONLY], rel: ["memory", "skills"], chat: 0, ask: ["instrucciones del proyecto; agents.md; reglas de estilo", "project instructions; agents.md; style rules"]
  });
  add("project", "look", "languages", {
    title: ["Muestra qué pruebas puede ejecutar", "Show which tests it can run"], about: ["Detecta los lenguajes instalados y los archivos de prueba. No ejecuta nada.", "Detects installed languages and test files. Runs nothing."], use: [["/languages", ["No lleva parámetros.", "Takes no parameters."]]], out: "  Test adapters · discovery only · /test asks before running\n  unittest · 1 test files\n  node · 0 test files\n  rust · 0 test files\n  go · 0 test files · tool not found", err: [CHAT_ONLY], rel: ["test", "check"], chat: 0, ask: ["qué lenguajes soporta; python node rust go", "which languages are supported; python node rust go"]
  });
  add("project", "edit", "workspace", {
    title: ["Cambia el modo de trabajo o conecta proyectos", "Change the work mode or connect projects"], about: ["Sin parámetros eliges entre Isolated, Local y Plan. Con parámetros conecta varias carpetas, cada una con su permiso.", "On its own you choose between Isolated, Local and Plan. With parameters it connects several folders, each with its own permission."],
    use: [["/workspace", ["Menú de modos.", "Mode menu."]], ["/workspace list", ["Carpetas conectadas.", "Connected folders."]], ["/workspace add NOMBRE", ["Conecta otra carpeta en solo lectura.", "Connects another folder as read-only."], "/workspace add NAME"], ["/workspace access NOMBRE read|edit", ["Cambia su permiso.", "Changes its permission."], "/workspace access NAME read|edit"], ["/workspace plan A:CHAT B:CHAT", ["Un cambio que toca dos proyectos.", "One change across two projects."]], ["/workspace help", ["Todas las formas.", "Every form."]]],
    out: "◇ Workspace ────────────── /workspace to switch · /permissions for approvals\n  [1] Isolated  · Review with /diff and confirm with /apply  [Enter]\n  [2] Local     · Create and edit files directly in your folder\n  [3] Plan      · Read-only\n  Mode ›", err: [["Unknown project. See /workspace list.", ["Usa el nombre corto que le diste.", "Use the short name you gave it."]], CHAT_ONLY], rel: ["permissions", "plan", "project"], chat: 0, ask: ["cambiar de modo; modo aislado; modo local; varios proyectos; trabajar en dos repositorios", "change mode; isolated mode; local mode; several projects; work on two repos together"]
  });

  /* ── Changes ── */
  add("changes", "keep", "plan", {
    title: ["Pasa a solo lectura", "Switch to read-only"], about: ["Puedes preguntar sobre tu código con la seguridad de que nada va a cambiar.", "You can ask about your code knowing nothing will change."], use: [["/plan", ["Activa el modo. Sales con `/workspace`.", "Turns the mode on. Leave with `/workspace`."]]], then: ["Los mensajes siguientes solo leen y explican.", "The next messages only read and explain."], err: [CHAT_ONLY], rel: ["workspace", "permissions"], chat: 0, ask: ["solo lectura; que no cambie nada; preguntar sin modificar", "read only; change nothing; ask without editing"]
  });
  add("changes", "look", "diff", {
    title: ["Revisa el cambio propuesto", "Review the proposed change"], about: ["Las líneas con `-` desaparecen y las líneas con `+` se agregan. Al final dice si esa versión exacta ya pasó las pruebas.", "Lines with `-` go away and lines with `+` are added. The end says whether that exact version passed the tests."], use: [["/diff", ["Todos los archivos.", "Every file."]], ["/diff ARCHIVO", ["Solo uno.", "Only one."], "/diff FILE"]],
    ex: [["/diff store.py", ["Revisa solo ese archivo.", "Reviews only that file."]]], out: "--- store.py\n+++ store.py\n@@ -2,4 +2,4 @@\n     \"\"\"Calculate the purchase total in whole units of currency.\"\"\"\n     if price < 0 or quantity < 0:\n         raise ValueError(\"Price and quantity must be nonnegative\")\n-    return price + quantity\n+    return price * quantity\n  Not tested yet · /test runs this exact proposal",
    err: [["No pending proposals.", ["No hay nada esperando. Pide un cambio primero.", "Nothing is waiting. Ask for a change first."]], ["No pending proposal for this file.", ["Ese archivo no tiene cambios. Escribe `/diff` solo.", "That file has no changes. Type `/diff` alone."]]], rel: ["test", "pick", "apply", "discard"], chat: 0, ask: ["ver los cambios; qué quiere cambiar; revisar propuesta", "see the changes; what does it want to change; review proposal"]
  });
  add("changes", "keep", "pick", {
    title: ["Acepta o rechaza cada parte del cambio", "Keep or reject each part of the change"], about: ["Sirve cuando te gusta una parte y otra no. Si quitas algo, hay que probar de nuevo.", "For when you like one part and not another. If you remove something, test again."], use: [["/pick", ["Recorre las partes. `y` conserva, `n` rechaza, `c` comenta, `b` vuelve.", "Goes through the parts. `y` keeps, `n` rejects, `c` comments, `b` goes back."]], ["/pick ARCHIVO", ["Solo ese archivo.", "Only that file."], "/pick FILE"]],
    out: "  Part 1 of 1 · store.py\n…\n  [y] keep  [n] reject  [c] comment  [b] back  [a] keep rest  [d] reject rest › y\n  Every part kept. Proposal unchanged · /test or /apply", err: [["No pending proposals.", ["Pide un cambio primero.", "Ask for a change first."]]], rel: ["diff", "test", "apply"], chat: 0, ask: ["aceptar solo una parte; rechazar parte del cambio", "accept only part; reject part of the change"]
  });
  add("changes", "keep", "test", {
    title: ["Ejecuta las pruebas en una copia aislada", "Run the tests in an isolated copy"], about: ["Copia tu proyecto a una carpeta temporal sin internet y corre ahí las pruebas. Pasar las pruebas es una buena señal, no una garantía.", "Copies your project to a temporary folder with no internet and runs the tests there. Passing is a good sign, not a guarantee."],
    use: [["/test", ["Ejecuta las pruebas detectadas. Pregunta antes.", "Runs the detected tests. Asks first."]], ["/test setup COMANDO", ["Aprueba un comando propio, como `pytest -q`, que usa los paquetes que ya instalaste.", "Approves your own command, such as `pytest -q`, using packages you already installed."], "/test setup COMMAND"], ["/test show", ["Comando aprobado.", "Approved command."]], ["/test forget", ["Olvida la aprobación.", "Forgets the approval."]]],
    out: "Run unittest (1 file test*.py, including subfolders) in a restricted copy up to 3 times for this task? [y/N] y\n  › unittest · restricted temporary copy\n...\n----------------------------------------------------------------------\nRan 3 tests in 0.000s\n\nOK\n\n  ✓ Tests passed",
    err: [["No supported tests. Check /languages or use /test setup.", ["No encontró pruebas que sepa ejecutar.", "It found no tests it knows how to run."]], ["No test command detected. Type one, such as /test setup pytest -q", ["Escribe tú el comando de pruebas.", "Type the test command yourself."]]], rel: ["diff", "apply", "check", "container"], chat: 0, ask: ["probar el código; correr pruebas; verificar que funciona", "test the code; run tests; check that it works"]
  });
  add("changes", "keep", "container", {
    title: ["Usa una máquina Linux aislada para las pruebas", "Use an isolated Linux machine for tests"], about: ["Opcional. Necesita la herramienta `container` de Apple y una imagen que tú hayas descargado.", "Optional. Needs Apple’s `container` tool and an image you downloaded yourself."], use: [["/container", ["Estado.", "State."]], ["/container use IMAGEN", ["Activa esa imagen para este proyecto.", "Turns on that image for this project."], "/container use IMAGE"], ["/container use IMAGEN -- COMANDO", ["Con un comando propio.", "With your own command."], "/container use IMAGE -- COMMAND"], ["/container off", ["Vuelve al método normal.", "Back to the usual method."]]],
    out: "  Container tests · off\n    Tool      /usr/local/bin/container\n    Service   running", err: [["Image nope is not on this Mac. PatchDawn never downloads one. Get it yourself with container image pull nope. Nothing ran.", ["Descarga la imagen desde la Terminal.", "Download the image from Terminal."]]], rel: ["test"], chat: 0, ask: ["contenedor; docker; pruebas en linux", "container; docker; tests on linux"]
  });
  add("changes", "keep", "check", {
    title: ["Busca errores de tipos y estilo", "Look for type and lint errors"], about: ["Usa Ruff, TypeScript o Cargo si ya los tienes. Corre en una copia y no instala nada.", "Uses Ruff, TypeScript or Cargo if you already have them. Runs in a copy and installs nothing."], use: [["/check", ["Ejecuta las revisiones aprobadas.", "Runs the approved checks."]], ["/check setup", ["Detecta y aprueba herramientas.", "Detects and approves tools."]], ["/check fix", ["Pide al modelo corregir lo encontrado.", "Asks the model to fix the findings."]], ["/check forget", ["Olvida la aprobación.", "Forgets the approval."]]],
    out: "  Not available · Ruff · Ruff was not found in the project or on this Mac.\n  No checks to approve. Nothing is installed for you.", err: [["No approved checks. Use /check setup.", ["Aprueba primero una herramienta.", "Approve a tool first."]]], rel: ["test", "hook"], chat: 0, ask: ["errores de tipos; linter; ruff; typescript; cargo", "type errors; linter; ruff; typescript; cargo"]
  });
  add("changes", "keep", "web", {
    title: ["Prueba una página web de tu proyecto", "Test a web page in your project"], about: ["Abre la página en un Chrome desechable, sin internet, y revisa errores y diseño. Necesita Chrome y Playwright.", "Opens the page in a disposable Chrome with no internet and checks errors and layout. Needs Chrome and Playwright."], use: [["/web PÁGINA.html", ["Archivo HTML dentro del proyecto.", "HTML file inside the project."], "/web PAGE.html"]], ex: [["/web index.html", ["Revisa la página principal.", "Checks the main page."]]],
    then: ["Un reporte con errores de la página. Si tu modelo acepta imágenes, también una revisión visual.", "A report of page errors. If your model accepts images, a visual review as well."], err: [["Use /web path.html inside the project.", ["Falta la página o no está en el proyecto.", "The page is missing or outside the project."]]], rel: ["test", "diff"], chat: 0, ask: ["probar mi página web; ver errores de html", "test my web page; see html errors"]
  });
  add("changes", "keep", "review", {
    title: ["Pide a otro modelo que revise la propuesta", "Ask another model to review the proposal"], about: ["Una segunda opinión sobre un cambio pendiente. Con la opción `E` puedes elegir un servicio externo, que pide confirmación aparte.", "A second opinion on a pending change. Option `E` lets you choose an external service, which asks separately."], use: [["/review ARCHIVO", ["Archivo con una propuesta pendiente.", "File with a pending proposal."], "/review FILE"], ["/review ARCHIVO | OBJETIVO", ["Qué debe cumplir.", "What it must achieve."], "/review FILE | GOAL"]],
    then: ["Comentarios del segundo modelo. La propuesta no cambia.", "Comments from the second model. The proposal does not change."], err: [["No proposals. In Isolated mode decline to apply, then use /review file | goal.", ["No hay un cambio pendiente que revisar.", "There is no pending change to review."]]], rel: ["agents", "diff", "pick"], chat: 0, ask: ["segunda opinión; revisar código con otra ia", "second opinion; review code with another ai"]
  });
  add("changes", "edit", "apply", {
    title: ["Escribe el cambio en tus archivos", "Write the change to your files"], about: ["Vuelve a mostrar el cambio y pide confirmación. Guarda una copia para poder deshacerlo.", "Shows the change again and asks for confirmation. Keeps a copy so you can undo it."], use: [["/apply", ["Toda la propuesta.", "The whole proposal."]], ["/apply ARCHIVO", ["Solo ese archivo.", "Only that file."], "/apply FILE"]],
    out: "  Passed for this exact proposal · unittest · 0 new lines never ran\nApply to original? [y/N] y\n  ✓ Applied store.py", err: [["No pending proposals.", ["No hay nada que aplicar.", "Nothing to apply."]], ["Plan mode. Use /workspace to edit.", ["Estás en solo lectura.", "You are in read-only mode."]], ["The file changed or was excluded. Check /diff.", ["Alguien editó el archivo después de la propuesta. Pide el cambio de nuevo.", "The file was edited after the proposal. Ask for the change again."]]], rel: ["diff", "test", "undo", "commit"], chat: 0, ask: ["aceptar el cambio; guardar en mi archivo; aplicar; no me deja aplicar", "accept the change; save to my file; apply; it does not let me apply"]
  });
  add("changes", "keep", "discard", {
    title: ["Descarta la propuesta", "Discard the proposal"], about: ["Tus archivos no cambian. La conversación se conserva.", "Your files do not change. The conversation is kept."], use: [["/discard", ["Toda la propuesta.", "The whole proposal."]], ["/discard ARCHIVO", ["Solo ese archivo.", "Only that file."], "/discard FILE"]], out: "Discard selected proposals? [y/N] y", rel: ["diff", "pause", "undo"], err: [CHAT_ONLY], chat: 0, ask: ["rechazar el cambio; cancelar propuesta; no me gusta", "reject the change; cancel proposal; I do not like it"]
  });
  add("changes", "keep", "pause", {
    title: ["Guarda la propuesta y abre otro chat", "Save the proposal and open another chat"], about: ["Para atender otra cosa sin perder el cambio pendiente. Vuelve con `/resume`.", "To deal with something else without losing the pending change. Return with `/resume`."], use: [["/pause", ["Guarda como está.", "Saves as is."]], ["/pause NOMBRE", ["Le pone nombre al chat.", "Names the chat."], "/pause NAME"]], out: "  Session paused · 0 pending · /resume 1 · New isolated chat", err: [CHAT_ONLY], rel: ["resume", "chats", "discard"], chat: 0, ask: ["dejar para después; guardar trabajo a medias", "leave for later; save unfinished work"]
  });
  add("changes", "edit", "undo", {
    title: ["Deshace el último cambio aplicado", "Undo the last applied change"], about: ["Recupera el contenido anterior del archivo. Si lo editaste después, avisa y no lo sobrescribe.", "Restores the previous content of the file. If you edited it afterwards, it warns you and does not overwrite it."], use: [["/undo", ["El último cambio.", "The last change."]], ["/undo ARCHIVO", ["El último de ese archivo.", "The last one for that file."], "/undo FILE"]], ex: [["/undo store.py", ["Vuelve a la versión anterior de `store.py`.", "Returns to the previous version of `store.py`."]]],
    out: "-    return price * quantity\n+    return price + quantity\nUndo the last change to store.py? [y/N] y\n  ✓ Undone store.py", err: [["Nothing to undo.", ["PatchDawn no ha escrito ese archivo.", "PatchDawn has not written that file."]], ["Backup changed. Check /backups before undoing.", ["Revisa la lista antes de continuar.", "Review the list before continuing."]]], rel: ["rewind", "backups", "rollback"], chat: 0, ask: ["deshacer; regresar a como estaba; revertir cambio; me equivoqué; deshacer todo lo que hizo; quitar sus cambios; me equivoqué al aplicar", "undo; go back to how it was; revert change; made a mistake; undo everything it did; remove its changes; I applied it by mistake"]
  });
  add("changes", "look", "backups", {
    title: ["Lista los cambios que se pueden deshacer", "List the changes you can undo"], about: ["Cada línea es un archivo que PatchDawn escribió en este proyecto.", "Each line is a file PatchDawn wrote in this project."], use: [["/backups", ["No lleva parámetros.", "Takes no parameters."]]], out: "1 store.py", err: [CHAT_ONLY], rel: ["undo", "rewind", "why"], chat: 0, ask: ["copias de seguridad; qué puedo deshacer", "backups; what can I undo"]
  });
  add("changes", "edit", "rewind", {
    title: ["Regresa el chat o los archivos a un momento anterior", "Return the chat or files to an earlier moment"], about: ["Muestra una vista previa y conserva el chat original. Respeta lo que editaste a mano.", "Shows a preview and keeps the original chat. Respects edits you made by hand."], use: [["/rewind", ["Lista de momentos.", "List of moments."]], ["/rewind N chat", ["Solo la conversación.", "Only the conversation."]], ["/rewind N files", ["Solo los archivos.", "Only the files."]], ["/rewind N both", ["Las dos cosas.", "Both."]], ["/rewind undo", ["Deshace el regreso.", "Undoes the rewind."]]],
    out: "  Restore to just before a request · active files per turn\n  1 · 2026-12-24 01:38:36 · Fix total in store.py. It must multiply price by quantity… · store.py\n  /rewind [N chat|files|both] or /rewind undo", err: [["Finish or cancel pending work and save this chat first.", ["Decide qué hacer con la propuesta o tarea abierta.", "Decide what to do with the open proposal or task."]]], rel: ["undo", "history", "rollback"], chat: 0, ask: ["volver en el tiempo; regresar varios pasos; máquina del tiempo", "go back in time; go back several steps; time machine"]
  });
  add("changes", "edit", "batch", {
    title: ["Revisa o deshace juntos los últimos cambios", "Review or undo the latest changes together"], about: ["Agrupa los archivos que se escribieron en la misma tanda.", "Groups the files written in the same batch."], use: [["/batch", ["Qué se escribió y qué falta.", "What was written and what is pending."]], ["/batch undo", ["Deshace toda la tanda. Pide confirmación.", "Undoes the whole batch. Asks for confirmation."]]], out: "  Written · store.py\n  Pending · none\n  /batch undo to revert writes · /diff to review pending changes", err: [["No active batch in this session.", ["No se ha escrito nada en esta sesión.", "Nothing was written in this session."]]], rel: ["undo", "rollback"], chat: 0, ask: ["deshacer varios archivos; revertir todo", "undo several files; revert everything"]
  });
  add("changes", "look", "why", {
    title: ["Explica de dónde salió cada línea", "Explain where each line came from"], about: ["Muestra el mensaje que la pidió, el modelo que la escribió, las pruebas y quién la aprobó.", "Shows the message that asked for it, the model that wrote it, the tests and who approved it."], use: [["/why ARCHIVO", ["Todo el archivo por tramos.", "The whole file in ranges."], "/why FILE"], ["/why ARCHIVO:LÍNEA", ["Una línea.", "One line."], "/why FILE:LINE"]], ex: [["/why store.py:5", ["Por qué existe la línea 5.", "Why line 5 exists."]]],
    out: "store.py:5 │ return price * quantity\n\n  Lines 5 · change 1 · 2026-12-24 01:38 · chat 1\n    You asked · Fix total in store.py. It must multiply price by quantity and keep the checks for negative numbers.\n    Written by · LM Studio qwen/qwen3.5-9b\n    Tests · OK · tests in a copy · unittest\n    Approval · You approved this change", err: [["Use /why FILE, /why FILE:LINE or /replay [CHAT].", ["Falta el nombre del archivo.", "The file name is missing."]], CHAT_ONLY], rel: ["replay", "explain", "backups"], chat: 0, ask: ["quién escribió esta línea; por qué está esto aquí; origen del código; por qué cambió esta línea", "who wrote this line; why is this here; origin of the code; why did this line change"]
  });
  add("changes", "look", "replay", {
    title: ["Repasa un chat paso a paso", "Step through a chat"], about: ["Reproduce mensajes, pruebas y cambios guardados. No vuelve a ejecutar nada.", "Plays back saved messages, tests and changes. Nothing runs again."], use: [["/replay", ["El chat actual.", "The current chat."]], ["/replay CHAT", ["El número de otro chat.", "The number of another chat."]]], out: "  Replay of chat 1 · 8 steps · nothing runs again\n\n  1/8 · You\n  Fix total in store.py. It must multiply price by quantity and keep the checks for negative numbers.\n  Enter for the next step · q to stop ›", err: [["No saved chat to replay. Choose one with /chats.", ["Abre un chat con mensajes.", "Open a chat with messages."]]], rel: ["why", "history", "activity"], chat: 0, ask: ["ver cómo se hizo; repetir la conversación; caja negra", "see how it was done; play back the conversation; black box"]
  });
  add("changes", "keep", "export", {
    title: ["Guarda una revisión en un archivo privado", "Save a review to a private file"], about: ["Crea un documento Markdown con un plan o con los cambios pendientes. No envía nada.", "Creates a Markdown document with a plan or the pending changes. Sends nothing."], use: [["/export goal ID", ["Un plan.", "A plan."]], ["/export diff", ["Los cambios pendientes.", "The pending changes."]], ["/export diff ARCHIVO", ["Solo un archivo.", "Only one file."], "/export diff FILE"]], out: "Save this Markdown privately in the PatchDawn data folder? [y/N]", err: [["Use /export goal ID or /export diff [file].", ["Indica qué quieres exportar.", "Say what you want to export."]], ["No pending changes to export.", ["No hay una propuesta abierta.", "There is no open proposal."]]], rel: ["diff", "goal", "copy"], chat: 0, ask: ["exportar; compartir un cambio; guardar reporte", "export; share a change; save a report"]
  });

  /* ── Tasks ── */
  add("tasks", "edit", "goal", {
    title: ["Divide un objetivo en pasos y avanza uno a la vez", "Split a goal into steps and take one at a time"], about: ["Tú apruebas el plan y cada escritura. Aceptar un plan no concede permisos.", "You approve the plan and every write. Accepting a plan grants no permissions."],
    use: [["/goal", ["Planes guardados.", "Saved plans."]], ["/goal new OBJETIVO", ["Escribes tú los pasos.", "You write the steps."], "/goal new OBJECTIVE"], ["/goal draft OBJETIVO", ["El modelo local propone los pasos.", "The local model suggests the steps."], "/goal draft OBJECTIVE"], ["/goal show ID", ["Estado del plan.", "State of the plan."]], ["/goal budget ID N", ["Límite de consultas al modelo.", "Limit on model calls."]], ["/goal accept ID", ["Activa el plan.", "Activates the plan."]], ["/goal next ID", ["Hace solo el siguiente paso.", "Does only the next step."]], ["/goal auto ID MINUTOS", ["Prepara el resto en memoria y revisas todo al final.", "Prepares the rest in memory and you review it all at the end."], "/goal auto ID MINUTES"], ["/goal template", ["Plantillas.", "Templates."]]],
    ex: [["/goal draft Add a tax function", ["Pide un borrador del plan.", "Asks for a draft plan."]]], out: "Goal 1 · draft · Add a discount to the store\nNo standing permissions · calls 0/12\n  1. [ready] Add discounted(total, percent) to store.py. It returns the total minus the percentage.\n     Files · store.py\n  2. [blocked] Reject a percent below 0 or above 100 in discounted\n     Files · store.py\n     Depends on · 1",
    err: [["Goal not found in this project.", ["Revisa el número con `/goal`.", "Check the number with `/goal`."]], ["Invalid, protected or excluded plan path.", ["Un paso nombra un archivo de pruebas o protegido. El modelo no puede editar esos.", "A step names a test file or a protected file. The model cannot edit those."]]], rel: ["away", "tasks", "export"], chat: 0, ask: ["dividir en pasos; plan de trabajo; objetivo grande; organizar una tarea", "split into steps; work plan; large goal; organize a task"]
  });
  add("tasks", "edit", "away", {
    title: ["Avanza planes mientras no estás", "Work through plans while you are away"], about: ["Trabaja en memoria con límites de horas, consultas y batería. Nada se escribe hasta que lo revises.", "Works in memory with limits on hours, calls and battery. Nothing is written until you review it."], use: [["/away add PLAN", ["Agrega un plan aceptado.", "Adds an accepted plan."]], ["/away start HORAS calls=N battery=N", ["Empieza con esos límites.", "Starts with those limits."], "/away start HOURS calls=N battery=N"], ["/away", ["Avance.", "Progress."]], ["/away review", ["Revisa cada cambio antes de escribirlo.", "Reviews each change before writing it."]], ["/away remove PLAN", ["Saca un plan.", "Removes a plan."]]],
    ex: [["/away start 1 calls=8 battery=20", ["Una hora, ocho consultas y pausa al llegar a 20 % de batería.", "One hour, eight calls and a pause at 20% battery."]]], out: "  Away · nothing was applied\n  Plan 1 · Add a discount to the store · needs you · 1/2 steps · 3 calls · 0 min\n    Step 2 · The model proposed no changes.\n  /away review shows each change before anything is written",
    err: [["No plan is waiting. Use /away add PLAN…", ["Acepta un plan con `/goal accept` y agrégalo.", "Accept a plan with `/goal accept` and add it."]], ["Every step needs its files. Set them with /goal edit.", ["Cada paso debe decir qué archivos toca.", "Each step must say which files it touches."]]], rel: ["goal", "permissions"], chat: 0, ask: ["trabajar de noche; dejar trabajando; automático mientras duermo", "work overnight; leave it running; automatic while I sleep"]
  });
  add("tasks", "look", "tasks", {
    title: ["Lista las tareas y su estado", "List tasks and their state"], about: ["Aquí aparecen las que quedaron a medias, por ejemplo si se cerró la ventana.", "Unfinished ones appear here, for example after the window closed."], use: [["/tasks", ["Las más recientes.", "The most recent."]], ["/tasks PÁGINA", ["Más antiguas.", "Older ones."], "/tasks PAGE"]], out: "  1 · reverted · applied · chat 1 · Fix total in store.py. It must multiply price by quantity and keep the\n  /continue [id] · /cancel [id] · /rollback [id]", err: [CHAT_ONLY], rel: ["continue", "cancel", "rollback"], chat: 0, ask: ["tareas pendientes; se cerró a la mitad; trabajo interrumpido", "pending tasks; it closed halfway; interrupted work"]
  });
  add("tasks", "keep", "continue", {
    title: ["Sigue una tarea interrumpida", "Continue an interrupted task"], about: ["Siempre retoma en modo aislado, aunque antes tuviera más permisos.", "Always resumes in isolated mode, even if it had more permissions before."], use: [["/continue", ["La última.", "The latest."]], ["/continue ID", ["El número de `/tasks`.", "The number from `/tasks`."]]], then: ["Vuelve al último paso seguro sin repetir lo terminado.", "Returns to the last safe step without repeating finished work."], err: [["Task not found in this project.", ["Revisa el número con `/tasks`.", "Check the number with `/tasks`."]]], rel: ["tasks", "resume", "cancel"], chat: 0, ask: ["continuar tarea; reanudar después de un cierre", "continue task; resume after a crash"]
  });
  add("tasks", "keep", "cancel", {
    title: ["Detiene una tarea y conserva lo guardado", "Stop a task and keep saved work"], about: ["No borra la conversación ni los archivos ya escritos.", "Does not delete the conversation or files already written."], use: [["/cancel ID", ["El número de `/tasks`.", "The number from `/tasks`."]]], then: ["La tarea queda cancelada en la lista.", "The task shows as cancelled in the list."], err: [["Task not found in this project.", ["Revisa el número con `/tasks`.", "Check the number with `/tasks`."]]], rel: ["tasks", "rollback"], chat: 0, ask: ["cancelar; detener tarea; parar", "cancel; stop task; halt"]
  });
  add("tasks", "edit", "rollback", {
    title: ["Deshace todo lo que escribió una tarea", "Undo everything one task wrote"], about: ["Muestra el cambio inverso y pide confirmación. No es lo mismo que `patchdawn rollback`, que cambia la versión del programa.", "Shows the reverse change and asks for confirmation. It is not the same as `patchdawn rollback`, which switches the program version."], use: [["/rollback ID", ["El número de `/tasks`.", "The number from `/tasks`."]]], out: "  Roll back task 1\n-    return price * quantity\n+    return price + quantity\nUndo files written in this batch? Pending proposals will be kept. [y/N]", err: [["Task not found in this project.", ["Revisa el número con `/tasks`.", "Check the number with `/tasks`."]]], rel: ["undo", "tasks", "rewind"], chat: 0, ask: ["revertir una tarea completa", "revert a whole task"]
  });

  /* ── Agents and servers ── */
  add("agents", "look", "agents", {
    title: ["Dos ayudantes revisan un archivo y sugieren pruebas", "Two helpers review a file and suggest tests"], about: ["Leen un archivo y responden. No escriben ni ejecutan pruebas. Pueden equivocarse, así que compara su opinión con el código.", "They read one file and answer. They write nothing and run no tests. They can be wrong, so compare their view with the code."], use: [["/agents run ARCHIVO", ["Revisión y diseño de pruebas.", "Review and test design."], "/agents run FILE"], ["/agents review ARCHIVO", ["Solo revisión.", "Review only."], "/agents review FILE"], ["/agents tests ARCHIVO", ["Solo pruebas sugeridas.", "Suggested tests only."], "/agents tests FILE"], ["/agents run ARCHIVO | OBJETIVO", ["Con un objetivo.", "With a goal."], "/agents run FILE | GOAL"], ["/agents last", ["Último reporte.", "Latest report."]]],
    out: "  [1/2] Review · Ctrl+C cancels all\n  │ The function 'total' calculates the sum of price and quantity instead of their product…\n  [2/2] Test design · Ctrl+C cancels all\n  │ 1. Input: price=10, quantity=5; Expected: 15…\n  Completed · 2/2 responses · 7.7 s · no writes or test execution", err: [LOCAL_ONLY, ["Choose a nonempty file up to … bytes.", ["El archivo está vacío o es muy grande.", "The file is empty or too large."]]], rel: ["team", "review", "explain"], chat: 0, ask: ["revisar mi código; sugerir pruebas; subagentes", "review my code; suggest tests; subagents"]
  });
  add("agents", "keep", "team", {
    title: ["Cuatro ayudantes preparan una corrección", "Four helpers prepare a fix"], about: ["Uno planea, otro edita, otro diseña pruebas y otro revisa. El resultado es una propuesta que tú aplicas.", "One plans, one edits, one designs tests and one reviews. The result is a proposal that you apply."], use: [["/team ARCHIVO | OBJETIVO", ["Un archivo.", "One file."], "/team FILE | GOAL"], ["/team pair", ["Dos archivos.", "Two files."]], ["/team last", ["Último reporte.", "Latest report."]]], ex: [["/team store.py | Multiply price by quantity. For 8 and 3 return 24.", ["Un ejemplo concreto ayuda a comprobar el resultado.", "A concrete example helps check the result."]]],
    out: "  Plan → edit → test design → review → optional tests\n  4 independent queries · 90 s shared · no history or tools\n  One isolated proposal · /apply requires confirmation even in Local mode\nAuthorize these local model queries? [y/N] y\n…\n  4/4 queries started · 9.1 s query time · /team last\n  Unapplied · /diff · /test · /apply · /discard", err: [["Choose an editing mode with no pending proposals.", ["Decide primero qué hacer con el cambio pendiente.", "Decide what to do with the pending change first."]], LOCAL_ONLY], rel: ["agents", "parallel", "goal"], chat: 0, ask: ["equipo de agentes; corregir con varios agentes", "agent team; fix with several agents"]
  });
  add("agents", "keep", "parallel", {
    title: ["Prepara dos cambios al mismo tiempo", "Prepare two changes at the same time"], about: ["Cada ayudante trabaja en un archivo distinto. Ves los dos cambios juntos antes de aplicar.", "Each helper works on a different file. You see both changes together before applying."], use: [["/parallel ARCHIVO A | OBJETIVO A | ARCHIVO B | OBJETIVO B", ["Dos tareas en una línea.", "Two tasks on one line."], "/parallel FILE A | GOAL A | FILE B | GOAL B"], ["/parallel", ["Te lo pregunta paso a paso.", "Asks step by step."]]], out: "  Two local tasks · one replacement per task · Enter to cancel\n  File A ›", err: [["Use /parallel file A | goal A | file B | goal B", ["Faltan partes. Son cuatro, separadas por `|`.", "Parts are missing. There are four, separated by `|`."]]], rel: ["team", "fleet"], chat: 0, ask: ["dos cambios a la vez; trabajo en paralelo", "two changes at once; work in parallel"]
  });
  add("agents", "leave", "fleet", {
    title: ["Reparte trabajos entre modelos o computadoras", "Share jobs between models or computers"], about: ["Una cola de trabajos con siete papeles. Otra computadora solo recibe los archivos que le permitas.", "A queue of jobs with seven roles. Another computer only receives the files you allow."], use: [["/fleet add PAPEL | ARCHIVO | OBJETIVO", ["Agrega un trabajo. Papeles: architect, planner, developer, reviewer, tester, security y documentation.", "Adds a job. Roles: architect, planner, developer, reviewer, tester, security and documentation."], "/fleet add ROLE | FILE | GOAL"], ["/fleet run", ["Ejecuta la cola. Confirma cada envío.", "Runs the queue. Confirms each request."]], ["/fleet show ID", ["Resultado.", "Result."]], ["/fleet stage", ["Convierte las ediciones en propuesta.", "Turns edits into a proposal."]], ["/fleet allow CARPETA", ["Permite esa carpeta a la computadora del modelo activo.", "Allows that folder for the active model’s computer."], "/fleet allow FOLDER"], ["/fleet share", ["Reparte entre las permitidas.", "Shares among the allowed ones."]], ["/fleet data", ["Qué recibió cada una.", "What each one received."]]],
    ex: [["/fleet add reviewer | store.py | Find an edge case", ["Pide una revisión.", "Asks for a review."]]], out: "  #1 queued · reviewer · store.py · LM Studio qwen/qwen3.5-9b · after -", err: [["Resolve pending changes before /fleet run.", ["Decide qué hacer con la propuesta abierta.", "Decide what to do with the open proposal."]]], rel: ["nodes", "team", "monitor"], chat: 0, ask: ["usar otra computadora; varias computadoras; cola de trabajos", "use another computer; several computers; job queue"]
  });
  add("agents", "leave", "nodes", {
    title: ["Conecta un servidor de modelos tuyo", "Connect a model server of yours"], about: ["Por ejemplo, otra computadora de tu casa. Las claves van en una variable de entorno, nunca en el comando.", "For example, another computer at home. Keys go in an environment variable, never in the command."], use: [["/nodes add NOMBRE URL", ["Registra el servidor.", "Registers the server."], "/nodes add NAME URL"], ["/nodes status NOMBRE", ["Comprueba si responde.", "Checks whether it replies."], "/nodes status NAME"], ["/nodes models NOMBRE", ["Modelos disponibles.", "Available models."], "/nodes models NAME"], ["/nodes connect NOMBRE", ["Lo usa en esta sesión.", "Uses it for this session."], "/nodes connect NAME"], ["/nodes remove NOMBRE", ["Lo olvida.", "Forgets it."], "/nodes remove NAME"]],
    ex: [["/nodes add studio http://127.0.0.1:1234/v1", ["Registra LM Studio como servidor con nombre.", "Registers LM Studio as a named server."]]], then: ["El servidor queda guardado. Conectarte a él vuelve a preguntar.", "The server is saved. Connecting to it asks again."], err: [["Expected an HTTP(S) host and valid port.", ["La dirección debe empezar con `http://` o `https://`.", "The address must start with `http://` or `https://`."]]], rel: ["fleet", "monitor", "router"], chat: 0, ask: ["servidor remoto; conectar otra mac; nodo", "remote server; connect another mac; node"]
  });
  add("agents", "look", "monitor", {
    title: ["Observa la actividad de los servidores", "Watch server activity"], about: ["Muestra lo que PatchDawn midió en esta sesión. Con un nombre, pide datos del equipo y pregunta antes.", "Shows what PatchDawn measured in this session. With a name it requests hardware data and asks first."], use: [["/monitor", ["Resumen local.", "Local summary."]], ["/monitor NOMBRE", ["Un servidor registrado.", "A registered server."], "/monitor NAME"]], out: "  Infrastructure · 0 active requests · this process\n  LM Studio\n    Discovery · succeeded · 2 models · 2 ms · 0s ago\n    Models · qwen/qwen3.5-9b, qwen2.5-coder-7b-instruct", err: [["Unknown node.", ["Revisa el nombre con `/nodes`.", "Check the name with `/nodes`."]]], rel: ["resources", "nodes", "benchmark"], chat: 0, ask: ["ver actividad del servidor; monitorear", "see server activity; monitor"]
  });
  add("agents", "keep", "route", {
    title: ["Elige un modelo local distinto por tarea", "Choose a different local model per task"], about: ["Por ejemplo, uno rápido para revisar y otro mejor para editar. Dura hasta que cierres.", "For example, a fast one to review and a better one to edit. Lasts until you close."], use: [["/route", ["Elección actual.", "Current choice."]], ["/route team", ["Modelo para `/team`. También `agents` y `parallel`.", "Model for `/team`. Also `agents` and `parallel`."]], ["/route team reset", ["Vuelve al modelo activo.", "Back to the active model."]]], out: "  /team · current model (local only)\n  /agents · current model (local only)\n  /parallel · current model (local only)", err: [["Use /route team|agents|parallel [reset].", ["Escribe una de esas tres tareas.", "Type one of those three tasks."]]], rel: ["router", "model", "team"], chat: 0, ask: ["modelo distinto para cada tarea", "different model for each task"]
  });
  add("agents", "keep", "router", {
    title: ["Define cómo se elige el modelo del chat", "Set how the chat model is chosen"], about: ["Lo normal es `manual`, donde siempre usa el que elegiste.", "The default is `manual`, which always uses the one you chose."], use: [["/router manual", ["Tu elección.", "Your choice."]], ["/router auto", ["Compara los disponibles según la tarea.", "Compares the available ones for the task."]], ["/router economy", ["Prefiere los de menor costo.", "Prefers cheaper ones."]], ["/router local-only", ["Bloquea modelos externos.", "Blocks external models."]], ["/router preview TAREA", ["Muestra cuál usaría sin enviar nada.", "Shows which one it would use without sending anything."], "/router preview TASK"]], out: "  Routing · manual · project setting\n  /router manual | auto | economy | local-only · /router preview TASK", err: [["External inference blocked by /router local-only.", ["Cambia la política o elige un modelo local.", "Change the policy or choose a local model."]]], rel: ["route", "model", "nodes"], chat: 0, ask: ["elegir modelo automáticamente; solo modelos locales", "choose model automatically; local models only"]
  });

  /* ── Extensions ── */
  add("extend", "look", "skills", {
    title: ["Lista las habilidades disponibles", "List the available skills"], about: ["Una habilidad es una guía de trabajo reutilizable. Hay cuatro incluidas y puedes sumar carpetas `SKILL.md`.", "A skill is a reusable way of working. Four are included and you can add `SKILL.md` folders."], use: [["/skills", ["No lleva parámetros.", "Takes no parameters."]]], out: "  Skills · /skill name [task or file]\n  review         · read-only · built-in\n  tests          · read-only · built-in\n  explain        · read-only · built-in\n  fix            · edits follow current mode · built-in", err: [CHAT_ONLY], rel: ["skill", "plugins"], chat: 0, ask: ["habilidades; skills", "skills; abilities"]
  });
  add("extend", "keep", "skill", {
    title: ["Usa una habilidad", "Use a skill"], about: ["Las que vienen de otras personas muestran todo su contenido antes del primer uso y no reciben permisos.", "Skills from other people show all their content before first use and receive no permissions."], use: [["/skill NOMBRE ARCHIVO", ["Aplica la habilidad.", "Applies the skill."], "/skill NAME FILE"], ["/skill show NOMBRE", ["Qué contiene.", "What it contains."], "/skill show NAME"], ["/skill add NOMBRE", ["Aprueba esa versión exacta.", "Approves that exact version."], "/skill add NAME"], ["/skill remove NOMBRE", ["Quita la aprobación.", "Removes the approval."], "/skill remove NAME"], ["/skill run NOMBRE SCRIPT", ["Ejecuta un script incluido, sin red.", "Runs an included script, with no network."], "/skill run NAME SCRIPT"]],
    ex: [["/skill explain store.py", ["Explica el archivo.", "Explains the file."]]], out: "  ◇ explain · read-only\n  Local read · store.py, test_store.py\n  The main flow in store.py starts by validating that both price and quantity are nonnegative integers…", err: [["No file … in this skill. See /skill show …", ["Revisa los nombres con `/skill show`.", "Check the names with `/skill show`."]]], rel: ["skills", "explain", "rules"], chat: 0, ask: ["usar habilidad; revisar con skill", "use a skill; review with a skill"]
  });
  add("extend", "look", "explain", {
    title: ["Explica un cambio línea por línea", "Explain a change line by line"], about: ["Para aprender de lo que se escribió. La explicación la escribe el modelo y puede tener errores.", "To learn from what was written. The model writes the explanation and it can be wrong."], use: [["/explain", ["El último cambio.", "The latest change."]], ["/explain ARCHIVO", ["Un archivo.", "One file."], "/explain FILE"], ["/explain quiz ARCHIVO", ["Al final te hace una pregunta. No guarda puntuación.", "Asks you a question at the end. No score is saved."], "/explain quiz FILE"]],
    out: "store.py · applied · change 1\n\nThe code now calculates the total by multiplying price by quantity, which is needed to get the final cost.\n\nstore.py:5 │ return price * quantity\n  This line adds a calculation that multiplies the price by the quantity to find the total amount.\n\nWritten by qwen/qwen3.5-9b. It can be wrong.", err: [["No change to explain. Use /explain [FILE] or /explain quiz [FILE].", ["Todavía no hay cambios en este chat.", "There are no changes in this chat yet."]]], rel: ["hints", "why", "diff"], chat: 0, ask: ["entender el cambio; aprender a programar; qué hace este código", "understand the change; learn to code; what does this code do"]
  });
  add("extend", "keep", "hints", {
    title: ["Recibe pistas y escribe tú el código", "Get hints and write the code yourself"], about: ["PatchDawn orienta sin proponer cambios. Ideal para estudiar.", "PatchDawn guides without proposing changes. Ideal for studying."], use: [["/hints on", ["Activa las pistas en este proyecto.", "Turns hints on in this project."]], ["/hints off", ["Vuelve a proponer cambios.", "Goes back to proposing changes."]]], out: "  Hints · on in this project. PatchDawn guides and you write the code.\n  Ask again after you edit a file. /hints off to let it propose changes.", err: [CHAT_ONLY], rel: ["explain", "plan"], chat: 0, ask: ["pistas; no me des la respuesta; aprender programando", "hints; do not give me the answer; learn by coding"]
  });
  add("extend", "keep", "hook", {
    title: ["Ejecuta un comando tuyo después de aplicar", "Run your own command after applying"], about: ["Por ejemplo, un formateador. Corre en una copia sin red y el resultado llega como propuesta.", "A formatter, for example. It runs in a copy with no network and the result arrives as a proposal."], use: [["/hook", ["Lista.", "List."]], ["/hook add COMANDO {files}", ["Aprueba uno. `{files}` se reemplaza por los archivos cambiados.", "Approves one. `{files}` is replaced by the changed files."], "/hook add COMMAND {files}"], ["/hook run", ["Lo ejecuta ahora.", "Runs it now."]], ["/hook off N", ["Pausa uno.", "Pauses one."]], ["/hook remove N", ["Lo quita.", "Removes it."]]], ex: [["/hook add ruff format {files}", ["Da formato a Python después de cada cambio.", "Formats Python after each change."]]], out: "  No hooks.\n  Use /hook, /hook add COMMAND {files}, /hook run, /hook on|off N or /hook remove N.", err: [["Ruff was not found in the project or on this Mac.", ["Instala tú la herramienta. PatchDawn no instala nada.", "Install the tool yourself. PatchDawn installs nothing."]]], rel: ["check", "apply"], chat: 0, ask: ["formatear al guardar; prettier; automatizar un comando", "format on save; prettier; automate a command"]
  });
  add("extend", "look", "plugins", {
    title: ["Lista los complementos del proyecto", "List the project’s plugins"], about: ["Un complemento es un archivo JSON con acciones limitadas. No puede ejecutar programas.", "A plugin is a JSON file with limited actions. It cannot run programs."], use: [["/plugins", ["No lleva parámetros.", "Takes no parameters."]]], out: "  Local plugins · store · API 1\n  /plugin demo · /plugin install [JSON path] · /plugin show name", err: [CHAT_ONLY], rel: ["plugin", "mcp", "skills"], chat: 0, ask: ["complementos; plugins; extensiones instaladas", "plugins; add-ons; installed extensions"]
  });
  add("extend", "keep", "plugin", {
    title: ["Instala y usa un complemento", "Install and use a plugin"], about: ["Queda desactivado hasta que lo actives, y cada uso pregunta.", "Stays disabled until you enable it, and every use asks."], use: [["/plugin demo", ["Instala el ejemplo incluido.", "Installs the included example."]], ["/plugin install", ["Elige un archivo JSON.", "Choose a JSON file."]], ["/plugin enable NOMBRE", ["Lo activa en este proyecto.", "Enables it in this project."], "/plugin enable NAME"], ["/plugin run NOMBRE ACCIÓN ARCHIVO", ["Usa una de sus acciones.", "Uses one of its actions."], "/plugin run NAME ACTION FILE"], ["/plugin remove NOMBRE", ["Lo desinstala.", "Uninstalls it."], "/plugin remove NAME"]], ex: [["/plugin run quality search store.py", ["Busca TODO, FIXME y HACK en el archivo.", "Looks for TODO, FIXME and HACK in the file."]]], out: "  quality · 1.0.0 · API 1 · bundled demo\n  Declared permissions · read, propose, local-model\nInstall a disabled copy for this project only? [y/N] y\n  ✓ Installed · enable with /plugin enable quality", err: [["Plugin not installed in this project. See /plugins.", ["Cada proyecto tiene sus complementos.", "Each project has its own plugins."]]], rel: ["plugins", "mcp"], chat: 0, ask: ["instalar complemento; plugin de ejemplo", "install plugin; example plugin"]
  });
  add("extend", "leave", "mcp", {
    title: ["Conecta herramientas externas compatibles con MCP", "Connect external tools that support MCP"], about: ["MCP es una forma estándar de ofrecer herramientas a una IA. Es experimental. Cada servidor empieza sin ver tus archivos y solo recibe lo que apruebes.", "MCP is a standard way to offer tools to an AI. It is experimental. Each server starts without seeing your files and only receives what you approve."], use: [["/mcp demo", ["Prueba el ejemplo incluido.", "Tries the included example."]], ["/mcp add NOMBRE -- COMANDO", ["Permite un servidor instalado con límites.", "Allows an installed server with limits."], "/mcp add NAME -- COMMAND"], ["/mcp start NOMBRE", ["Lo conecta.", "Connects it."], "/mcp start NAME"], ["/mcp list", ["Herramientas disponibles.", "Available tools."]], ["/mcp file HERRAMIENTA ARCHIVO", ["Le envía un archivo, una vez.", "Sends it a file, once."], "/mcp file TOOL FILE"], ["/mcp ask PREGUNTA", ["Pregunta al modelo sobre el resultado.", "Asks the model about the result."], "/mcp ask QUESTION"], ["/mcp disconnect", ["Desconecta y olvida el resultado.", "Disconnects and forgets the result."]]],
    ex: [["/mcp file symbols store.py", ["Con la demo conectada, lista las funciones del archivo.", "With the demo connected, lists the functions in the file."]]], out: "  bundled demo · symbols · read · file on disk · store.py · 224 bytes\nSend this data to the local server once? [y/N] y\n  External result · kept only in memory\n  │ Line 1 · function total", err: [["Unknown tool. See /mcp.", ["Conecta el servidor y revisa `/mcp list`.", "Connect the server and check `/mcp list`."]]], rel: ["plugins", "offline", "skills"], chat: 0, ask: ["mcp; conectar herramientas; servidor mcp", "mcp; connect tools; mcp server"]
  });

  /* Version described by the guide. Keep recorded examples dated separately. */
  PD.current = "10.1.0";
  var SINCE = { container: "7.0", pick: "7.1", commit: "7.2", branch: "7.2", hook: "8.2", explain: "9.0", hints: "9.0", away: "9.1", why: "9.3", replay: "9.3", favorite: "10.2", archive: "10.2", fork: "10.2" };

  PD.byName = {};
  PD.commands.forEach(function (c) { PD.byName[c.name] = c; if (SINCE[c.name]) c.since = SINCE[c.name]; });
})();
