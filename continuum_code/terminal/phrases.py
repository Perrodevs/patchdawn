"""What people type when they look for an action, in Spanish and English.

Only data. Matching lives in discovery.py. Phrases describe a wish or a
situation, without accents, because the search folds them away.
"""

# Each key is the text a suggestion types. None of them widens permissions.
ASKS = {
    "/chats": """
        ver mis chats anteriores; mis chats; show my old chats; my chats;
        buscar un chat; encontrar una conversacion anterior; recuperar una
        conversacion; donde hable de algo; recover a conversation; the chat about
        something; ver mis conversaciones guardadas; volver a una charla vieja;
        perdi mi chat; donde quedo lo que hable el otro dia; abrir otra platica;
        find a chat; search old conversations; open a saved chat; go back to a
        previous conversation; lost my chat; where did my conversations go;
        something we talked about another day; no encuentro lo que platicamos;
        aquella charla del mes pasado; se que escribi una palabra pero no donde; en
        que chat dije algo; todas mis conversaciones; lista de charlas; I typed
        something once; which chat mentioned it; all my chats; that talk we had last
        month; everything I talked about; list of my conversations; la charla sobre
        algo; lo que hablamos de un tema; en donde platicamos eso; buscar entre mis
        chats; ver todo lo que he platicado; the talk about something; where did we
        discuss it; look through my chats; browse my chats; the chat that mentioned
        a word; chats from last week; old talks; Abre un chat guardado o buscalo por
        palabras; Open a saved chat or find it by words; Open saved chats Search by
        title or message
    """,
    "/resume": """
        retomar la ultima conversacion; recuperar el ultimo chat; seguir donde me
        quede; continuar mi chat; cerre la ventana sin querer; se cerro la terminal;
        I closed the window by accident; resume the last conversation; continue
        where I left off; pick up the last chat; reopen the latest chat; seguir con
        lo de ayer; se apago la computadora y quiero seguir; donde ibamos; en que
        nos quedamos; continuar desde el mismo punto; my computer restarted; I shut
        my laptop; keep going from yesterday; where were we; continue from the same
        point; continuar despues de que se fue la luz; volver al chat que tenia
        abierto; seguir en el mismo chat; go on after a power cut; back to the chat
        I had open; continue after the power went out; turn it back on and continue;
        Vuelve al ultimo chat o al que tu elijas; Return to your latest chat or one
        you choose; Open the latest chat
    """,
    "/history": """
        ver mensajes; ver los mensajes anteriores; leer lo que ya hablamos en este
        chat; subir en la conversacion; que dije antes; historial; see messages;
        earlier messages in this chat; read what we said; scroll up; what did I say
        before; volver a leer el principio del chat; releer el inicio de esta
        charla; que me dijiste al principio; lo que me respondiste hace rato; show
        me the start again; reread the beginning of this talk; what did you tell me
        at the start; go back to the top of this chat; leer una respuesta vieja de
        este chat; subir a lo que dijo antes; ver lo de arriba; read an old answer;
        scroll to earlier messages; what was said above; previous answers; Lee los
        mensajes del chat abierto; Read the messages of the open chat; Messages in
        this chat
    """,
    "/history search": """
        buscar una palabra en este chat; encontrar algo que dije en este chat; find
        a word in this chat; search this chat; look for something I said here; donde
        menciono un numero en este chat; find where this chat mentions a word;
        locate a number in this chat
    """,
    "/new": """
        empezar un chat nuevo; volver a empezar; begin again; empezar de nuevo; otra
        conversacion desde cero; limpiar el chat; hablar de otra cosa; start a new
        chat; start over; begin a fresh conversation; clear the chat; blank chat;
        talk about something else; tema nuevo; hoja en blanco; borron y cuenta
        nueva; ya termine con este tema; clean page; another subject; new topic;
        clean slate; finished with this subject; olvida este tema; hablar de algo
        totalmente distinto; forget this subject; something completely different;
        open an empty chat; clean start; Empieza un chat nuevo
    """,
    "/rename": """
        cambiar el nombre del chat; ponerle titulo a la conversacion; nombrar este
        chat; rename the chat; name this conversation; give the chat a title; label
        this chat; que este chat se llame tarea; como le pongo nombre; call this
        talk homework; change what this chat is called; reconocer este chat despues;
        ponerle encabezado; identificar esta charla; recognise this chat later; put
        a heading; identify this talk; mark this chat to find it later; Ponle nombre
        al chat; Give the chat a name; Give this chat a name
    """,
    "/sessions": """
        lista de sesiones; ver los numeros de chat; list sessions; chat numbers; ver
        todos los chats guardados; all saved talks; Lista los chats con su comando
        para abrirlos; List chats with the command that opens each one; List saved
        chats with resume shortcuts
    """,
    "/favorite": """
        marcar como favorito; guardar este chat en favoritos; poner una estrella;
        fijar este chat; tener este chat a la mano; no perder de vista este chat;
        quitar de favoritos; mark as favorite; star this chat; pin this
        conversation; keep this chat at hand; remove from favorites; add to
        favorites; mi chat preferido; Keep a chat at hand; Ten un chat a la mano
    """,
    "/archive": """
        archivar este chat; ocultar una conversacion; esconder este chat; quitar un
        chat de la lista; limpiar mi lista de chats; ya no necesito este chat;
        desarchivar un chat; archive this chat; hide a conversation; remove a chat
        from the list; tidy up my chats; bring back an archived chat; unarchive;
        borrar un chat; eliminar una conversacion; delete a chat; Hide a chat
        without deleting it; Oculta un chat sin borrarlo
    """,
    "/fork": """
        hacer una copia de este chat; duplicar la conversacion; bifurcar el chat;
        probar otra idea sin perder este chat; seguir desde un mensaje anterior;
        crear una rama de la conversacion; copy this chat; duplicate the
        conversation; branch this chat; try another idea without losing this chat;
        continue from an earlier message; split the conversation; Continue in a copy
        of this chat; Continua en una copia del chat
    """,
    "/sessions favorites": """
        ver mis chats favoritos; lista de favoritos; show my favorite chats; starred
        chats
    """,
    "/sessions archived": """
        ver los chats archivados; donde estan mis chats archivados; show archived
        chats; hidden chats
    """,
    "/sessions projects": """
        chats por proyecto; en que proyecto hable de eso; que carpetas tienen chats;
        chats by project; which folders have chats
    """,
    "/btw ": """
        pregunta rapida sin guardar; preguntar algo aparte; duda que no se guarde en
        el chat; quick question without saving; side question; ask something off the
        record; temporary question; que no quede registro; una pregunta tonta que no
        se guarde; no guardar esta pregunta; do not save this question; silly
        question not stored; without leaving a trace; algo que no quede en el
        registro; preguntar algo penoso; ask something embarrassing; a small thing
        off the record; do not keep this one; Pregunta algo sin guardarlo en el
        chat; Ask something without saving it in the chat; Ask without saving
        Example: btw Why is the sky blue?
    """,
    "/copy": """
        copiar la respuesta; copiar al portapapeles; pegar la respuesta en otra
        aplicacion; copiar lo ultimo que contesto; copy the reply; copy the last
        answer; clipboard; paste the answer into another app; poner la respuesta en
        un correo; llevarme el ultimo mensaje; pegar en word; put the answer in an
        email; grab the last reply; take the answer to another program; pegar en
        whatsapp; mandarle la respuesta a un amigo; paste it in whatsapp; send the
        reply to a friend; Copia la ultima respuesta guardada; Copy the latest saved
        reply; Copy the last saved reply to the clipboard
    """,
    "/profile": """
        cambiar de perfil; elegir otra personalidad; cambiar como habla la ia;
        switch profiles; change how the ai talks; pick another personality; Elige o
        crea un perfil de IA; Choose or create an AI profile; AI Profiles Balanced,
        Developer, Companion or custom; elige tu estilo de ia; choose your ai style;
        how the ai behaves
    """,
    "/profile new": """
        crear un tutor; crear mi propio asistente; crear un personaje; hacer un
        perfil propio; un profesor de matematicas; create a tutor; make my own
        assistant; create a character; custom profile; a teacher for a subject; que
        se comporte como maestro de ingles; que actue como un experto; que hable
        como pirata; que me ensene quimica; act like an english teacher; behave like
        an expert; pretend to be someone; an assistant for chemistry; que se porte
        como experto en cocina; una ia que sea maestro de historia; quiero un
        entrenador; behave like a cooking expert; an ai that acts as a history
        teacher; a coach; give it a role
    """,
    "/profile Companion": """
        solo platicar; chatear sin proyecto; conversar sin abrir codigo; just chat;
        talk without a project; chat without code; casual conversation; no tengo
        proyecto; solo quiero hablar; no quiero programar; nomas platicar un rato; I
        have no project; I only want to talk; not here to code; just want a
        conversation; hablar de la vida; nada tecnico; solo para conversar; chat
        about life; nothing technical; only for conversation; be my friend
    """,
    "/profile Balanced": """
        quiero programar; programar en un proyecto; trabajar en mi proyecto; I want to
        code; work on my project;
        volver a programar; usar herramientas de proyecto; trabajar con codigo otra
        vez; go back to coding; use project tools; work on code again
    """,
    "/language": """
        cambiar el idioma; poner el programa en español; hablame en español; cambiar a
        ingles; quiero verlo en español; elegir idioma; en que idioma esta; change the
        language; switch to spanish; switch to english; put the program in spanish;
        choose a language; interface language; Choose Spanish or English; Elige español
        o inglés; Elige el idioma del programa; Choose the language of the program
    """,
    "/theme": """
        cambia el tema; cambiar el tema del programa; ver los temas; change the theme;
        cambiar el fondo; cambiar el tema; elegir otro mundo; poner el espacio de
        fondo; imagen de atras; ver los temas; fondo oscuro; dark background; change
        the background; change the theme; pick another world; wallpaper; scenery
        behind the text; me aburre el fondo; ver planetas; estrellas; nieve;
        galaxia; agujero negro; decorar la pantalla; algo mas bonito detras del
        texto; planets behind the words; stars; snow; galaxy; black hole; something
        prettier behind the text; bored of the background; decorate the screen; otro
        dibujo detras del texto; algo colorido; el mar de fondo; cielo de noche;
        atardecer; ciudad; bosque; tren; jardin; a different drawing behind the
        text; something colorful; ocean; night sky; sunset; city; forest; prettier
        screen; Cambia el mundo del fondo; Change the background world; Choose one
        of 21 worlds, with a live preview
    """,
    "/theme Original": """
        volver al simbolo de infinito; quitar el tema; fondo original; dejar el
        fondo como estaba; back to the infinity logo; remove the theme; original
        background; default look
    """,
    "/settings": """
        abrir los ajustes; configuracion; preferencias; opciones; cambiar colores;
        letra mas facil de leer; open settings; configuration; preferences; options;
        change colors; cambiar la apariencia; personalizar la pantalla; customize
        how it looks; adjust the screen; configurar el programa; ver todas las
        opciones; adjust the program; all options; Abre los ajustes; Settings and
        banner colors
    """,
    "/settings Banner": """
        cambiar el letrero; cambiar el color del titulo; hacer mas grande el nombre;
        cambiar el logo de arriba; poner mi propio logo; put my own logo; change the
        banner; color of the title; bigger logo; letters at the top; name at the
        top; el nombre en verde; el nombre grande de otro color; letras grandes de
        arriba; make the title green; the big word at the top; big letters in
        another color; no me gustan las letras grandes de arriba; otro estilo para
        el titulo; quitar el letrero; I dislike the big letters at the top; another
        style for the title; hide the banner
    """,
    "/settings Accessibility": """
        accesibilidad; no veo bien la pantalla; colores claros; modo claro; lector
        de pantalla; daltonismo; mas contraste; letra dificil de leer;
        accessibility; hard to read; light mode; screen reader; color blind; poor
        eyesight; more contrast; easier to see; no distingo rojo de verde; no
        distingo los colores; las letras se ven borrosas; me cuesta leer; ver mejor;
        cannot tell red from green; letters look blurry; I cannot see well; colors
        are hard to tell apart; fondo blanco; pantalla blanca porque hay sol; letras
        oscuras en pantalla clara; soy daltonico; soy ciego; que lea en voz alta;
        white background; bright screen for the sun; dark letters on a light screen;
        I am colorblind; I am blind; read aloud; day mode
    """,
    "/ambient off": """
        quita las animaciones; apagar las animaciones; turn off the animations;
        quitar la animacion; quitar el fondo animado; que deje de moverse; apagar el
        fondo; ahorrar bateria; me marea el movimiento; turn off the animation; stop
        the moving background; no motion; save battery; stop things moving; me
        mareo; la pantalla se mueve mucho; me distrae; todo se mueve; congelar el
        fondo; it makes me dizzy; the screen keeps moving; it is distracting; freeze
        the background; too much movement; me molestan las estrellas que se mueven;
        que todo se quede quieto; sin movimiento; the moving stars bother me; keep
        everything still; stay still; switch off all movement; Muestra u oculta la
        escena de fondo; Show or hide the background scene; Welcome scene and
        indicator on or off; quitar la escena de bienvenida; turn off the welcome
        scene; hide the welcome screen
    """,
    "/ambient on": """
        encender la animacion; que vuelva el fondo animado; turn the animation back
        on; bring back the moving background
    """,
    "/effects off": """
        quitar los efectos; apagar las luces; que no cambie de color cuando trabaja;
        turn off effects; stop the lights; no reactive colors; Activa o apaga las
        luces que reaccionan al trabajo; Turn the lights that react to work on or
        off; Reactive lighting on or off
    """,
    "/help": """
        que puedes hacer; que puede hacer este programa; muestra los comandos; what can
        you do; show the commands;
        ayuda; no se que escribir; que puedo hacer aqui; primeros pasos; como se usa
        esto; help; what can I do here; how does this work; first steps; getting
        started; estoy perdido; no se que hacer; acabo de abrir el programa; soy
        nuevo; que es esto; por donde empiezo; manual; tutorial; I am lost; I just
        opened it; now what; I am new here; what is this; do not know what to do;
        guide me; no se usar esto; repite las instrucciones; repeat the
        instructions; perdido en el programa; ensename a usarlo; lost in the
        program; how do I use this; teach me how to use it; Muestra ayuda y la lista
        de comandos; Show help and the list of commands; Get started Say what you
        want; empezar a usar la herramienta; begin using the tool; get started
    """,
    "/help all": """
        lista de todos los comandos; ver los comandos; list every command; show all
        commands
    """,
    "/exit": """
        salir; cerrar el programa; como salgo de aqui; terminar y guardar; quit;
        close the program; how do I get out; leave the app; save and close; ya
        termine por hoy; adios; me voy; apagar el programa; terminar la sesion;
        hasta manana; done for today; bye; goodbye; end the session; finish for the
        day; shut it down; see you tomorrow; ya me voy a comer; parar por hoy;
        cerrar todo; hasta luego; stop for today; stop and go to dinner; close
        everything; I have to go; time to leave; log out; Guarda y cierra PatchDawn;
        Save and close PatchDawn; Save and exit
    """,
    "/setup": """
        conectar un modelo; conectar lm studio; conectar ollama; configurar la ia
        por primera vez; instalar un modelo local; connect a model; set up lm
        studio; set up ollama; first time setup; hook up a local ai server; ya
        instale ollama y ahora que; que use lm studio; vincular ollama; primera vez
        que lo uso; just installed ollama; make it use lm studio; link it to my
        local server; use my local ai; decirle donde esta mi ia local; tengo lm
        studio abierto y no lo usa; conectar mi servidor local; tell it where my
        local ai is; lm studio is open but it is not used; connect the server on
        this computer; Conecta LM Studio u Ollama y recuerda el modelo; Connect LM
        Studio or Ollama and remember the model; Choose and remember a local model
    """,
    "/model": """
        cambiar de modelo; usar otro modelo; un modelo mas rapido; usar otra ia;
        switch model; use another model; faster model; change the ai; different ai;
        una ia mas lista; esta ia es muy tonta; una mas inteligente; un modelo mas
        grande; un modelo mas pequeno; smarter ai; this ai is dumb; swap the model;
        replace the ai; bigger model; smaller model; probar otra ia; elegir entre
        las ias instaladas; cambiar de ia; try a different ai; pick another
        installed ai; switch to another ai; Cambia de modelo durante esta sesion;
        Switch models for this session; Choose a model from the current provider
    """,
    "/provider": """
        usar chatgpt; usar chat gpt; use chat gpt; usar claude; usar gemini; modelo
        en la nube; cambiar de proveedor; poner una clave de api; use chatgpt; use
        claude; use gemini; cloud model; switch provider; api key; external model;
        pago claude y quiero usarlo aqui; tengo cuenta de chatgpt; usar mi
        suscripcion; I pay for claude; I have a subscription; use my openai account;
        use a paid ai; usar una ia de internet; conectar con openai; use an online
        ai; connect to openai; use my chatgpt subscription; use a company in the
        cloud; Cambia de proveedor, local o externo; Switch provider, local or
        external; Switch providers; cambiar de donde viene la ia; where the ai comes
        from; change the ai service
    """,
    "/effects": """
        Lights that follow the AI; luces que siguen a la ia; reactive lights
    """,
    "/doctor": """
        Doctor mode; modo doctor; Check that everything works; revisa que todo funcione; chequeo de la app; autochequeo; hazte un chequeo; run a full check; self check; revisate; check yourself; comprobar todas las funciones;
        no conecta; no responde el modelo; algo no funciona; revisar la conexion;
        diagnosticar; por que no contesta; se perdio la conexion; lleva mucho
        pensando; lost connection; port refused; it has been thinking for a long
        time; not connecting; model does not answer; something is wrong; check the
        connection; diagnose; why is there no reply; no pasa nada cuando escribo;
        mando mensajes y no regresa nada; no hay respuesta; se quedo callado; nada
        funciona; no sirve; no jala; nothing comes back; no answer; it stays silent;
        nothing happens when I type; is it broken; it does not work; it stopped
        responding; la ia no contesta; arreglar que no responde; se quedo trabada;
        the ai gives no answer; fix no reply; it does not reply; it is stuck; it
        froze; ai is broken; Revisa que todo este listo; Check that everything is
        ready; Check the server, model and test environment; revisar el servidor el
        modelo y el entorno; check server model and environment; is everything
        ready; health check
    """,
    "/fit": """
        que modelo me conviene; que modelo aguanta mi mac; que modelo descargar;
        cuanta memoria ram necesito; mejor modelo para mi computadora; which model
        should I download; which model runs on my mac; best model for this computer;
        how much ram do I need; recommend a model; que ia aguanta mi laptop; mi
        computadora puede con este modelo; que ia sirve para mi compu; which ai can
        my laptop handle; will it run on my pc; is my computer strong enough; which
        ai works on this machine; tengo una compu vieja; que ia le queda a mi
        maquina; que ia descargo; old laptop with little memory; advice about which
        ai to download; ai for a slow computer; light model; Sugiere modelos que
        caben en tu computadora; Suggest models that fit your computer; Find local
        models that suit this Mac; encontrar una ia para esta mac; find a local ai
        for this mac; a brain for this computer
    """,
    "/library": """
        ver mis documentos; mi biblioteca; que documentos tengo guardados; see my
        documents; my library; which documents did I add; Ask your own documents and
        get quotes; Pregunta a tus documentos y recibe citas
    """,
    "/library add": """
        anade un documento a mi biblioteca; agregar un pdf; meter un documento;
        anadir un archivo a la biblioteca; add a document to my library; add a pdf;
        leer un pdf; abrir un pdf; subir un documento; agregar mis apuntes; que lea un
        archivo de word; cargar una presentacion; read a pdf; open a pdf; upload a
        document; add my notes; read a word file; load a presentation; import a
        transcript; importar una transcripcion
    """,
    "/library ask ": """
        preguntar a mis documentos; pregunta sobre mi pdf; que dicen mis apuntes;
        ask my documents; ask about my pdf; what do my notes say;
        preguntar sobre un pdf; que dice mi documento; resumir un pdf; resumir mis
        apuntes; respuestas con citas; buscar la respuesta en mis apuntes; ask about a
        pdf; what does my document say; summarize a pdf; summarize my notes; answers
        with sources; find the answer in my notes
    """,
    "/library remove ": """
        borrar un documento de la biblioteca; quitar un pdf; remove a document from the
        library; delete a pdf from here
    """,
    "/study": """
        estudiar mis apuntes; quiero estudiar; tarjetas de estudio; quiero repasar;
        study my notes; I want to study; flashcards; help me review my notes;
        estudiar mis apuntes; estudiar para un examen; que tengo que repasar hoy;
        mis tarjetas de estudio; study my notes; study for an exam; what do I have to
        review today; my study cards; my flashcards; Learn from your documents with
        cards and exams; Aprende de tus documentos con tarjetas y examenes
    """,
    "/study new": """
        estudiar este pdf; estudiar un documento; estudiar con mi pdf; crea tarjetas
        de estudio con mis apuntes; study this pdf; study a document;
        hacer tarjetas de estudio; crear preguntas de mis apuntes; crear un examen de
        un pdf; generar un cuestionario de mi documento; make flashcards; create
        questions from my notes; make an exam from a pdf; generate a quiz from my
        document
    """,
    "/study review": """
        repasar mis tarjetas; continuar el repaso; seguir estudiando; review my cards;
        continue my review; practice my flashcards; keep studying
    """,
    "/study exam": """
        examen de mis apuntes; hazme un examen de mis apuntes; examen con mis
        documentos; quiz me on my notes; exam from my notes;
        hacer un examen de practica; ponme a prueba con mis apuntes; continuar mi
        examen; take a practice exam; test me on my notes; continue my exam
    """,
    "/study progress": """
        ver mi progreso de estudio; cuanto he estudiado; que tan bien voy estudiando;
        see my study progress; how much have I studied; how well am I learning
    """,
    "/research": """
        ver mis investigaciones; investigaciones guardadas; see my research; saved
        research; Compare sources on a question; Compara fuentes sobre una pregunta
    """,
    "/research deep ": """
        investigar a fondo; investigacion profunda; un informe con muchas fuentes;
        deep research; research in depth; a report with many sources
    """,
    "/research verify ": """
        verificar una afirmacion; comprobar si algo es verdad; es cierto que; es un
        mito; fact check; check if something is true; is it true that; is it a myth
    """,
    "/research sources": """
        elegir donde investigar; configurar searxng; usar mi buscador; choose where to
        research; set up searxng; use my own search engine
    """,
    "/study research ": """
        estudiar una investigacion; tarjetas de una investigacion; study my research;
        cards from a research
    """,
    "/research ": """
        investigar un tema; hacer una investigacion; buscar en wikipedia; buscar en
        internet; comparar varias fuentes; investigar con referencias; research a
        topic; do some research; search wikipedia; search the web; look it up on the
        internet; compare several sources; write a report with references
    """,
    "/tune": """
        que tan rapido va mi modelo; por que esta lento el modelo; velocidad del
        modelo; rendimiento; cuantas palabras por segundo; how fast is my model; why
        is the model slow; model speed; performance; tokens per second; See how each
        model performs here; Mira como rinde cada modelo aqui
    """,
    "/tune setup": """
        ayudame a elegir modelo; que modelo uso para programar; cual modelo uso para
        estudiar; configurar segun mi computadora; elegir el modelo paso a paso; help
        me choose a model; which model should I use for coding; which model for
        studying; set up for my computer; choose a model step by step
    """,
    "/eval case add": """
        guardar este error como prueba; crear un caso de prueba con este arreglo; que
        no se repita este error; save this bug as a test; make a test case from this
        fix; turn this fix into a case
    """,
    "/eval case run": """
        probar un modelo con mis errores; probar mis casos; try a model with my own
        bugs; run my own cases
    """,
    "/eval": """
        comparar modelos; que modelo programa mejor; medir la calidad del modelo;
        probar que tan bueno es; compare models; which model codes better; measure
        model quality; how good is this model; cual ia es mejor; poner a competir
        dos modelos; which ai is better; put two models against each other; Mide que
        tan bien programa un modelo local; Measure how well a local model codes;
        Measure local models with fixed tasks; evaluar modelos con tareas fijas;
        examen para modelos; test models with fixed questions; exam for models;
        score a model
    """,
    "/benchmark": """
        velocidad del modelo; tokens por segundo; que tan rapido responde; model
        speed; tokens per second; how fast is it; Mide la velocidad con una pregunta
        fija; Measure speed with a fixed prompt; Measure a fixed inference; cuanto
        tarda el modelo; probar la velocidad con una pregunta fija; how long does
        the model take; time a single question; speed test
    """,
    "/status": """
        que modelo estoy usando; en que modo estoy; donde estoy; estado actual; en
        que perfil estoy; which model am I using; which mode am I in; where am I;
        current state; what is active now; no recuerdo que ia esta activa; cual ia
        es esta; que ia eres; con quien estoy hablando; which ai is active; who am I
        talking to; which ai are you; which model is this; cual ia estoy usando
        ahorita; quien eres; who are you; which ai is this; Muestra perfil, modelo,
        modo y cambios pendientes; Show profile, model, mode and pending changes;
        Show the project, model and pending changes; ver el proyecto el modelo y los
        cambios pendientes; cambios pendientes del proyecto; resumen de como voy;
        pending changes; overview; see what we are doing
    """,
    "/permissions": """
        que no pregunte tanto; que deje de preguntarme todo; no me preguntes; que
        pregunte antes de hacer algo; siempre me pide permiso; cambiar los permisos;
        aprobar automaticamente; quitarle permisos; stop asking so much; ask before
        doing anything; it keeps asking for permission; change permissions; approve
        automatically; confirm every action; ya me canse de confirmar; confirmar
        cada paso; que no haga nada sin avisarme; tengo miedo de que haga algo sin
        preguntar; que me avise antes; que no haga cosas sin pedir permiso; tired of
        confirming; do not do anything without asking; warn me first; too many
        questions; confirm every step; afraid it will act alone; decir que si a cada
        rato; menos confirmaciones; que me consulte siempre; dejame decidir a mi;
        pideme permiso primero; saying yes all the time; fewer confirmations; ask me
        first every time; let me decide; consult me; Decide que puede hacer sin
        preguntarte; Decide what it can do without asking; Approval mode ask, auto
        or full project access; cuanto control tiene la ia; how much control the ai
        has; approval mode
    """,
    "/privacy": """
        que nadie vea mis datos; quien ve mis datos; who sees my data;
        es privado; es seguro; me preocupa que lean mis mensajes; is it safe; quien
        ve mis mensajes; a donde van mis datos; quien puede leer lo que escribo;
        mandan mi informacion; is it private; who sees my messages; where does my
        data go; who can read what I type; is anything sent to a server; una empresa
        lee mis mensajes; me espian; alguien ve lo que escribo; mis datos
        personales; a company reads my messages; is someone spying on me; is my chat
        safe; personal data; do you share my messages; worried about my data; mi
        texto sale de mi computadora; mis palabras salen de aqui; se manda lo que
        escribo a alguien; mantener todo en secreto; does my text leave my computer;
        do my words leave this machine; is my text sent to somebody; keep my chat
        private; Muestra a donde van tus mensajes; Show where your messages go;
        Inspect model destinations and local listening addresses; a donde manda las
        cosas la ia; donde escucha el modelo; where the ai sends things; listening
        addresses
    """,
    "/offline on": """
        trabajar sin internet; usar sin internet; bloquear internet; modo avion; que
        no use la red; sin conexion; work without internet; use it without internet;
        block the internet; airplane mode; no network; stop outside connections; go
        offline; estoy en un avion; que no intente conectarse; cortar la conexion;
        trabajar desconectado; I am on a plane; no connection attempts; disable the
        connection; avoid connecting; que nada salga a internet; asegurar que no se
        conecte; sin cable de red; make sure nothing goes to the web; guarantee no
        connection; unplugged; keep it local only; Bloquea toda conexion hacia
        fuera; Block every outside connection; Refuse every outside connection
    """,
    "/offline off": """
        volver a conectar el internet; quitar el modo sin conexion; permitir
        internet otra vez; allow the internet again; leave offline mode; go back
        online
    """,
    "/context": """
        cuanto le cabe al chat; cuanto falta para que se llene la memoria; cuantos
        tokens llevo; por que olvida lo que dije; cuantas palabras le caben; it
        forgot what I said; how full is the chat; how much room is left; how many
        tokens; why does it forget; context window; cuanto espacio queda; ya casi se
        llena; how much space is left; is it almost full; Muestra cuanto cabe
        todavia en la memoria del chat; Show how much still fits in the chat’s
        memory; Show usage and reserve; uso y reserva; cuanto llevamos usado; usage
        and reserve; how much is used; how many words fit
    """,
    "/context messages": """
        quitar un mensaje del contexto; que ignore un mensaje; fijar un mensaje;
        elegir que mensajes lee el modelo; leave a message out; ignore a message;
        pin a message; choose which messages the model reads
    """,
    "/context ": """
        que ve el modelo; que esta leyendo el modelo; que le mandas al modelo; what
        does the model see; what does the model read; what is sent to the model
    """,
    "/remember ": """
        recuerda que estudio por las noches; recuerda que me gusta algo; recuerda
        que soy; recuerda que vivo; remember that I like something; remember that I am;
        recuerda algo sobre mi; que sepa como me llamo; guardar mis gustos; que se
        acuerde de mi; que recuerde que soy principiante; recordar mis preferencias
        en todos los chats; decirle quien soy; remember something about me; know my
        name; save my preferences; tell it who I am; remember who I am; keep facts
        about me; que me conozca; get to know me; Save something about you; Guarda
        algo sobre ti
    """,
    "/remember": """
        que sabe de mi; ver lo que recuerda sobre mi; borrar lo que sabe de mi; what
        does it know about me; see what it remembers about me; delete what it knows
        about me
    """,
    "/map": """
        ver la estructura del proyecto; mapa del proyecto; como esta organizado este
        proyecto; arquitectura del codigo; como se conectan los archivos; por donde
        empiezo a leer este codigo; project structure; map of the project; how is
        this project organized; code architecture; how do the files connect; where do
        I start reading this code; See how files connect; Mira como se conectan los
        archivos
    """,
    "/map impact ": """
        que se rompe si cambio este archivo; que afecta este cambio; que archivos usan
        esta funcion; what breaks if I change this file; what does this change
        affect; impact of a change
    """,
    "/map routes": """
        rutas de mi api; ver los endpoints; que direcciones tiene mi pagina; list my
        api routes; show the endpoints
    """,
    "/compact": """
        resumir la conversacion; acortar el chat; el chat esta muy largo; se lleno
        el contexto; summarize the conversation; shorten the chat; chat is too long;
        context is full; make it shorter; me salio un aviso de que el chat es muy
        largo; hacer mas chica la conversacion; reducir el chat; warning that the
        chat is too long; make this talk smaller; reduce the conversation; la
        platica crecio mucho; hacer mas pequeno el chat; the talk grew too big; make
        a long talk smaller; Resume el chat para liberar espacio; Summarize the chat
        to free space; Summarize locally
    """,
    "/memory": """
        que recuerde algo; guardar una decision del proyecto; que no olvide esto;
        ver lo que recuerda; olvidar un recuerdo; borrar un recuerdo guardado;
        remove a saved memory; remember something; save a project decision; do not
        forget this; what does it remember; forget something; siempre repito la
        misma regla; guardar esta regla para siempre; recuerda esto siempre; no
        quiero repetir lo mismo; I keep repeating the same rule; always remember
        this rule; remember my preference; never forget this rule; que tenga en
        mente una regla; que aprenda una regla; keep a rule in mind; learn a rule;
        never forget it; Guarda decisiones del proyecto; Save project decisions;
        Project decisions, history, scopes, conflicts, search and pins; decisiones e
        historia del proyecto; fijar una decision; project decisions and history;
        pin a decision; notes about the project
    """,
    "/activity": """
        que ha estado haciendo; ver acciones recientes; what has it been doing;
        recent actions; Muestra que hizo en los ultimos comandos; Show what it did
        in recent commands; Inspect recent roles, permissions, timing and recovery;
        que estamos haciendo; historial de permisos; what are we doing now; what
        happened recently; timing
    """,
    "/resources": """
        va lento; cuanta memoria usa; cuanto tarda; cuantas llamadas lleva; it is
        slow; memory use; how long does it take; call limits; Muestra memoria,
        limites y tiempo de respuesta; Show memory, limits and response time; View
        model budgets, elapsed time and CLI memory; presupuesto tiempo y memoria;
        creditos usados; cuanto llevamos gastado; budget time and memory; credits
        used; how much are we using; usage so far
    """,
    "/project": """
        abrir mi proyecto; cambiar de carpeta; open my project; switch folder;
        abrir otra carpeta; cambiar de proyecto; elegir una carpeta; trabajar en
        otro proyecto; open another folder; change project; choose a folder; work on
        a different project; tengo otra app en otra carpeta; cambiar a mi otra
        aplicacion; my other app is in another folder; switch to my other app; move
        to a second project; usar los archivos de otra aplicacion; ir a la carpeta
        de otro trabajo; use the files of another app; go to the folder of another
        job; load a different project; Abre otra carpeta; Switch folders in Finder
    """,
    "/files": """
        ver los archivos; que archivos hay; que archivos puede leer; no aparece mi
        archivo; list files; which files are there; which files can it see; my file
        is missing; puede ver mis documentos; que documentos tiene; comprobar que ve
        mis archivos; does it see my documents; list my docs; confirm my files are
        here; check my docs; que archivos tiene el proyecto; que alcanza a ver;
        arbol de carpetas; folder tree; which files are in the project; what is it
        able to see; Lista los archivos que PatchDawn puede leer; List the files
        PatchDawn can read; List available files; que archivos puedo usar aqui;
        which files can I use here
    """,
    "/read ": """
        leer un archivo; mostrarle un archivo; abrir un documento; agregar un
        archivo al chat; read a file; show it a file; open a document; add a file to
        the chat; mira este archivo; que lea mi documento; que vea mis notas; look
        at this file; check this document; open my notes; dale este archivo; que
        revise mi archivo; give it this file; have it look at my file; Agrega un
        archivo a la conversacion; Add a file to the conversation; Include a file in
        chat see files for names
    """,
    "/finder": """
        abrir en finder; donde esta guardado el archivo; ver la carpeta en finder;
        open in finder; where is the file saved; reveal the file; Muestra un archivo
        en Finder; Reveal a file in Finder; Reveal a project file in Finder; abrir
        un archivo del proyecto en la mac; show the file in the mac file browser
    """,
    "/git": """
        archivos modificados segun git; estado de git; git status; files changed in
        git; Muestra los cambios segun Git; Show changes according to Git; Show Git
        changes
    """,
    "/commit": """
        haz un commit; hacer commit; make a commit; commit the changes;
        guardar en git; hacer un commit; guardar una version; save to git; make a
        commit; keep a version; save my work in git; guardar esta version del
        proyecto; punto de guardado; store this version; snapshot in git; save
        point; registrar mi avance con git; guardar este momento del proyecto;
        record my progress with git; log my progress; save this moment of the
        project; Guarda en Git los archivos que elijas; Save the files you choose in
        Git; Save files to Git after you review them optionally name files
    """,
    "/branch": """
        crear una rama; probar una idea sin arruinar nada; trabajar en una copia
        aparte; create a branch; try an idea without breaking things; separate
        working copy; experiment safely; probar algo arriesgado; sin romper mi
        proyecto; hacer un experimento; try something risky; without ruining my
        project; run an experiment; playground; probar una idea loca; una version
        paralela del proyecto; test a crazy idea; parallel version of the project;
        play without risk; Crea una rama o una copia de trabajo; Create a branch or
        a working copy; Git branches
    """,
    "/index": """
        donde esta definida una funcion; buscar una funcion en el codigo; buscar en
        el proyecto; where is a function defined; find a function in the code;
        search the project; Busca donde se define una funcion; Find where a function
        is defined; Refresh the local code index or look up a symbol
    """,
    "/refs ": """
        donde se usa esta funcion; quien llama a esta funcion; where is this
        function used; who calls this function; find references; Busca donde se usa
        un nombre; Find where a name is used; Find references by name
    """,
    "/deps": """
        See what each file needs;
        que archivos dependen de otros; dependencias; que importa este archivo;
        which files depend on others; dependencies; what does this file import;
        Muestra que archivos dependen de otros; Show which files depend on others;
        Show dependencies; que necesita estar instalado; de que depende; what does
        it need; what depends on this
    """,
    "/rules": """
        instrucciones del proyecto; reglas del proyecto; agents.md; project
        instructions; project rules; Revisa las reglas escritas en AGENTS.md; Review
        the rules written in AGENTS.md; Show active AGENTS.md rules; revisar las
        reglas de agents md; check the rules in agents md; style rules
    """,
    "/languages": """
        que lenguajes soporta; sirve para python; which languages work; does it
        support javascript; Muestra que pruebas puede ejecutar; Show which tests it
        can run; Detect runtimes and test files without running code; adivinar que
        herramientas usa el proyecto; detectar el entorno; que necesito para probar;
        detect the tools and tests; guess the environment; which test files are
        there
    """,
    "/workspace": """
        cambiar el modo de edicion; trabajar en dos proyectos a la vez; modo
        aislado; que escriba directo en mis archivos; write directly to my files;
        conectar otro proyecto; change the editing mode; work on two projects;
        isolated mode; connect another project; Cambia el modo de trabajo o conecta
        proyectos; Change the work mode or connect projects; Editing permissions;
        quien puede cambiar cosas aqui; permisos de edicion; who can change things
        here; connected projects
    """,
    "/plan": """
        que solo lea; que no cambie nada; preguntar sin modificar archivos; read
        only; do not change anything; look but do not edit; ask without editing;
        Pasa a solo lectura; Switch to read-only; Enable read-only mode; modo solo
        lectura; que no pueda editar; turn off editing; stop it from editing; look
        only mode
    """,
    "/diff": """
        ensename los cambios; muestra los cambios; show me the changes;
        ver los cambios; que quiere cambiar; que archivos va a cambiar; which files
        will it change; revisar la propuesta; ver que modifico; see the changes;
        what does it want to change; review the proposal; show the edits; what is
        different; que va a modificar antes de aceptar; que vas a tocar; vista
        previa del cambio; what will be modified before I agree; preview the change;
        show me first; ver las modificaciones que sugiere; que es lo que cambio;
        look at the modifications; what is going to change; what did it edit; Revisa
        el cambio propuesto; Review the proposed change; Review proposals optionally
        specify a file
    """,
    "/pick": """
        aceptar solo una parte; rechazar parte del cambio; elegir que cambios
        quiero; quedarme con la mitad; accept only part; reject part of the change;
        choose which changes to keep; keep half of it; me gusta el primer cambio
        pero no el segundo; tomar unos cambios y dejar otros; solo algunos cambios;
        I like the first change but not the second; take some changes and leave
        others; only some of the changes; Acepta o rechaza cada parte del cambio;
        Keep or reject each part of the change; Keep, reject or comment on each part
        optionally specify a file
    """,
    "/apply": """
        aplicar los cambios; aceptar la propuesta; guardar los cambios en mis
        archivos; escribir el cambio; apply the changes; accept the proposal; save
        the changes to my files; write it to disk; use the suggestion; me gusta
        ponlo en mi archivo; si hazlo; pasalo al archivo real; usar esta propuesta;
        I like it put it in the file; go ahead; make it real; yes do it; write the
        proposal to the real file; estoy de acuerdo; di que si al cambio; esta bien
        dejalo asi; I agree with the change; say yes to the change; looks good;
        accept everything; Escribe el cambio en tus archivos; Write the change to
        your files; Apply proposals optionally specify a file
    """,
    "/discard": """
        rechazar los cambios; descartar la propuesta; no me gusta lo que propone;
        tirar la sugerencia; reject the changes; discard the proposal; I do not like
        the suggestion; throw it away; refuse the change; odio esta propuesta; no
        quiero esto; esta horrible; no sirve lo que propuso; I hate this proposal; I
        do not want this; get rid of the suggestion; no thanks; terrible idea; no
        quiero la propuesta; no necesito eso; di que no al cambio; I do not need
        that; say no to the change; do not want the proposal; forget that change;
        Descarta la propuesta; Discard proposals optionally specify a file; borrar
        las sugerencias de un archivo; delete the suggestions for a file; drop the
        suggestions
    """,
    "/pause": """
        dejar el cambio para despues; guardar el trabajo a medias; seguir otro dia;
        save my work for tomorrow; leave the change for later; save unfinished work;
        Guarda la propuesta y abre otro chat; Save the proposal and open another
        chat; Save pending changes and start a chat; guardar los cambios y abrir
        otro chat; save the changes and open a chat; park this change
    """,
    "/undo": """
        deshacer; deshacer el ultimo cambio; regresar como estaba; me equivoque al
        aplicar; que pasa si me equivoco; echar para atras; quitar lo que hizo;
        undo; undo the last change; put it back how it was; I applied it by mistake;
        revert what it did; reverse the last edit; aplique algo sin querer; fue por
        accidente; me arrepenti; quitar lo ultimo que hizo; applied by accident; I
        regret it; oops; take it back; cancel what I just accepted; se rompio mi
        archivo y lo quiero como estaba; regresa mi archivo como antes; fue un
        error; it broke my file; bring my file back as before; the last change was a
        mistake; Deshace el ultimo cambio aplicado; Undo the last applied change;
        Undo the last change optionally specify a file
    """,
    "/redo": """
        rehacer; rehacer el cambio; recuperar lo que deshice; poner otra vez lo que
        quite; me arrepenti de deshacer; redo; redo the change; bring back what I
        undid; I did not want to undo that; Recupera lo que acabas de deshacer; Bring
        back what you just undid
    """,
    "/timeline": """
        historial de cambios de mis archivos; linea de tiempo; versiones de mis
        archivos; ver como estaban mis archivos; comparar versiones; que cambio desde
        ayer; guardar un punto de restauracion; crear un punto de control; file
        history; timeline of my files; versions of my files; see how my files were;
        compare versions; what changed since yesterday; save a restore point; create a
        checkpoint; Mira como estaban tus archivos en cada momento; See how your files
        were at each moment
    """,
    "/restore": """
        restaurar un archivo; restaurar una version anterior; restaurar la pagina;
        recuperar una version vieja; volver a la version original; recuperar un
        archivo que borre; restore a file; restore an earlier version; restore the
        page; recover an old version; return to the original version; get back a file
        I deleted; Regresa tus archivos a un momento anterior; Return your files to an
        earlier moment
    """,
    "/proof": """
        recibo de lo que hizo; comprobante de los cambios; ver que se comprobo; prueba
        de lo que hizo la IA; que probaste de verdad; esta comprobado; exportar el
        recibo; receipt of the work; proof of what it did; what was really checked;
        show me the evidence; was this verified; export the receipt; Mira que se hizo
        y que se comprobo; See what was done and checked
    """,
    "/run": """
        ejecutar un archivo; correr mi programa; ejecuta este script; ver que imprime
        mi programa; run a file; run my program; execute this script; see what my
        program prints; launch the script; Ejecuta uno de tus archivos en una copia
        aparte; Run one of your files in a separate copy
    """,
    "/move": """
        mover un archivo; cambiar un archivo de carpeta; renombrar un archivo; cambiar
        el nombre de un archivo; move a file; put a file in another folder; rename a
        file; change the name of a file; Mueve o renombra un archivo; Move or rename a
        file
    """,
    "/delete": """
        borrar un archivo; eliminar un archivo; quitar un archivo del proyecto; delete
        a file; remove a file from the project; erase a file; Borra uno de tus
        archivos; Delete one of your files
    """,
    "/rewind": """
        volver varios pasos atras; regresar en el tiempo; volver a como estaba hace
        varios mensajes; go back several steps; go back in time; how everything was
        a few messages ago; restore an earlier point; como estaba hace una hora;
        regresar a hace rato; volver a un punto anterior; la version de ayer; how
        things were an hour ago; earlier today; back to a previous point; the
        version from yesterday; regresar todo a como estaba antes; put everything
        back as before; Regresa el chat o los archivos a un momento anterior; Return
        the chat or files to an earlier moment; Preview or restore a turn; ver o
        recuperar un turno; volver al turno anterior; go back a turn; restore a
        turn; preview an earlier turn
    """,
    "/backups": """
        copias de seguridad; que cambios puedo deshacer; backups; what can I undo;
        earlier copies of my files; Lista los cambios que se pueden deshacer; List
        the changes you can undo; List reversible changes in this project; cambios
        reversibles del proyecto; historial de cambios que puedo deshacer;
        reversible changes; history of undoable changes
    """,
    "/batch": """
        deshacer varios archivos juntos; revisar todo lo que cambio de una vez; undo
        several files at once; review the whole batch; Revisa o deshace juntos los
        ultimos cambios; Review or undo the latest changes together; Review or undo
        the latest session batch; revisar o deshacer los ultimos cambios juntos;
        todo lo que cambio en esta sesion; every change of this session together
    """,
    "/test": """
        correr las pruebas; probar el codigo; verificar que funciona; comprobar que
        mi programa sirve; run the tests; test the code; check that it works; does
        my program work; saber si mi calculadora funciona; funciona mi programa;
        asegurarme de que sirve; ver si corre; does my calculator work; try my
        program; see if it runs; try it out; make sure it works; quiero estar seguro
        de que mi juego funciona; probar mi aplicacion; be sure my game works; try
        my app; confirm it behaves correctly; Ejecuta las pruebas en una copia
        aislada; Run the tests in an isolated copy; Run tests in a restricted copy
    """,
    "/check": """
        buscar errores en el codigo; errores de tipos; revisar errores de escritura;
        linter; find mistakes in the code; type errors; lint; typos in the code;
        errores de dedo en el codigo; faltas de ortografia; revisar que este bien
        escrito; typing mistakes in my program; spelling mistakes; is my code
        written correctly; errores tontos en lo que programe; revisar sin ejecutar;
        silly mistakes in what I programmed; look for errors without running it;
        Busca errores de tipos y estilo; Look for type and lint errors; Find type
        and lint errors in a copy
    """,
    "/web": """
        probar mi pagina web; ver si mi pagina tiene errores; test my web page; is
        my website broken; page errors; un boton de mi pagina no hace nada; mi sitio
        no carga; revisar mi html; a button on my page does nothing; my site does
        not load; the web button is not working; check my html; mi pagina se ve
        rota; probar el sitio; my page looks broken; try the website and see its
        errors; Prueba una pagina web de tu proyecto; Test a web page in your
        project; Test a page in a local copy; probar la pagina en una copia; probar
        localmente; test locally; try the page in a copy
    """,
    "/container": """
        correr las pruebas en docker; contenedor linux; run tests in docker; linux
        container; Usa una maquina Linux aislada para las pruebas; Use an isolated
        Linux machine for tests; Optional Linux container for tests use IMAGE [--
        COMMAND] off
    """,
    "/review": """
        segunda opinion; que otra ia revise el cambio; revisar con otro modelo;
        second opinion; have another ai review the change; review with another
        model; no confio en la propuesta; que otro modelo opine; que alguien mas lo
        vea; I do not trust this change; let another ai look; double check the
        proposal; get another opinion; que alguien mas revise el cambio; preguntarle
        a una segunda ia; somebody else should check the change; ask a second ai
        about it; a friend reviews the change; Pide a otro modelo que revise la
        propuesta; Ask another model to review the proposal; Review a proposal with
        another model; comparar con lo que dice otro modelo; compare with what
        another model says
    """,
    "/agents": """
        revisar mi codigo; que sugiera pruebas; review my code; suggest tests;
        helpers that inspect a file; ayudantes que revisen mi archivo; Dos ayudantes
        revisan un archivo y sugieren pruebas; Two helpers review a file and suggest
        tests; Review code and design tests with local subagents; ayudantes locales
        que revisan y proponen pruebas; compare with another reviewer; local helpers
    """,
    "/team": """
        varios agentes que arreglen un error; equipo de agentes; several agents fix
        a bug; agent team; Cuatro ayudantes preparan una correccion; Four helpers
        prepare a fix; Coordinate a fix; coordinar una correccion; coordinar
        cambios; coordinate changes; a group of helpers
    """,
    "/parallel": """
        dos cambios al mismo tiempo; two changes at the same time; Prepara dos
        cambios al mismo tiempo; Prepare two changes at the same time; Preview two
        local edits together in parallel; ver dos ediciones lado a lado; split view
        for edits; two edits side by side; editar dos archivos juntos
    """,
    "/explain": """
        explicar el codigo; que hace este codigo; entender el cambio; aprender a
        programar; explicame linea por linea; explain the code; what does this code
        do; understand the change; learn to code; walk me through it; no entiendo
        las lineas nuevas; que significa este codigo; en palabras sencillas; I do
        not understand the new lines; what does this mean; in simple words; explain
        it like I am five; que hace esta funcion; explicalo facil; what does this
        function do; explain it simply; in easy words; Explica un cambio linea por
        linea; Explain a change line by line
    """,
    "/explain quiz": """
        hazme un examen del codigo; ponme preguntas para practicar; quiz me on the
        code; test what I understood
    """,
    "/hints on": """
        dame pistas; no me des la respuesta; ayudame con la tarea sin darme la
        respuesta; quiero resolverlo yo; teach me to code; aprender haciendolo solo;
        give me hints; do not give me the answer; I want to solve it myself; small
        clues; ayuda sin decirme la solucion; no me digas la respuesta; sin darme el
        codigo; soy estudiante; help without the solution; without giving me the
        code; point me in the right direction; I am a student; quiero llegar solo a
        la respuesta; practicar con pistas; estoy estudiando; reach the answer on my
        own; practice with clues; I am studying; do not spoil it; Recibe pistas y
        escribe tu el codigo; Get hints and write the code yourself; Get hints and
        write the code yourself on off; activar pistas; quitar sugerencias de
        codigo; toggle hints; no code suggestions
    """,
    "/why": """
        quien escribio esta linea; por que esta esto aqui; quien cambio esto; de
        donde salio este codigo; who wrote this line; why is this here; who changed
        this; where did this code come from; quien puso esta linea rara; de donde
        salio esto; para que es esta linea; who put this here; strange line; what is
        this line for; who added this; la razon de esta linea; quien es el autor;
        reason for this line; who is the author; motive; Explica de donde salio cada
        linea; Explain where each line came from; See the message, tests and
        approval behind each line; contexto y pruebas de cada linea; the message and
        tests behind a line; history of a line
    """,
    "/replay": """
        ver paso a paso lo que hizo; reproducir un chat; repetir la sesion; see step
        by step what it did; replay a chat; play back the session; Repasa un chat
        paso a paso; Step through a chat; Replay a saved chat step by step; repasar
        un chat guardado paso a paso; review a saved chat step by step; relive the
        chat
    """,
    "/goal": """
        dividir una tarea en pasos; hacer un plan; planear algo grande; objetivo;
        split a task into steps; make a plan; plan something big; break down a large
        job; no se por donde empezar esta tarea enorme; es un trabajo muy grande;
        paso a paso; lista de pasos; organizar un proyecto grande; huge task where
        do I begin; organize a big project; list of steps; do not know where to
        start with this job; construir una app grande poco a poco; cortar un trabajo
        en pedazos; build a big app little by little; cut a job into pieces; where
        do I begin with this project; Divide un objetivo en pasos y avanza uno a la
        vez; Split a goal into steps and take one at a time; Plan and run one step;
        revisar un paso; ejecutar un paso del plan; run one step; plan and run a
        step
    """,
    "/away": """
        trabajar de noche; que siga trabajando mientras duermo; dejarlo trabajando
        solo; work overnight; keep working while I sleep; leave it running; run
        while I am away; que avance mientras duermo; me voy a dormir sigue tu;
        cuando yo no este; make progress overnight; work without me; continue while
        I am not here; dejar una cola de trabajos; que trabaje toda la noche; leave
        a queue of jobs; work all night; while I sleep; Avanza planes mientras no
        estas; Work through plans while you are away; Run several plans while you
        are away add PLAN start [HOURS] review
    """,
    "/tasks": """
        See unfinished work; ver trabajo sin terminar;
        tareas pendientes; que quedo sin terminar; se cerro a la mitad; pending
        tasks; what is unfinished; it closed halfway; Lista las tareas y su estado;
        List tasks and their state; List tasks and checkpoints; ver tareas y puntos
        de control; ver todas mis tareas; see all my tasks; checkpoints
    """,
    "/continue": """
        Go on with unfinished work; seguir un trabajo sin terminar;
        continuar una tarea interrumpida; continue an interrupted task; resume after
        a crash; Sigue una tarea interrumpida; Resume a task in isolation
    """,
    "/cancel": """
        cancelar la tarea; parar lo que esta haciendo; cancel the task; stop what it
        is doing; ya basta; que se detenga la tarea; make it stop; abort the task;
        Detiene una tarea y conserva lo guardado; Stop a task and keep saved work;
        detener la tarea y guardar lo hecho; stop the task and keep the saved work
    """,
    "/rollback": """
        deshacer una tarea completa; undo a whole task; Deshace todo lo que escribio
        una tarea; Undo everything one task wrote; Review and undo one task’s writes
    """,
    "/export": """
        compartir una revision; guardar un reporte; exportar los cambios a un
        archivo; mandarle esto a alguien; share a review; save a report; export the
        changes to a file; send this to a friend; guardarlo en un archivo aparte;
        mandar el resultado por correo; reporte en pdf; save it as a separate file;
        email the result; report as pdf; Guarda una revision en un archivo privado;
        Save a review to a private file; Save a private review file; guardar una
        revision privada; guardar notas en un archivo; save a private review; save
        notes to a file
    """,
    "/fleet": """
        Give a list of tasks to AI helpers;
        usar varias computadoras; repartir el trabajo entre equipos; que ayude mi
        otra computadora; use several computers; share work with another computer;
        use my second machine; usar mis dos computadoras; que las dos trabajen; both
        computers working; run part of this on my other computer; two machines; usar
        la fuerza de mi otra pc; que dos computadoras cooperen; use the power of my
        other pc; make two computers cooperate; Reparte trabajos entre modelos o
        computadoras; Share jobs between models or computers; Queue scoped roles on
        selected models
    """,
    "/nodes": """
        conectar un servidor de modelos en otra mac; servidor remoto; connect a
        model server on another mac; remote server; Conecta un servidor de modelos
        tuyo; Connect a model server of yours; Register, inspect or connect
        inference servers; asignar roles a una ia; registrar un servidor; assign
        roles to an ai; register a server; inference servers
    """,
    "/monitor": """
        See how busy your AI and other computers are;
        ver la actividad del servidor; see server activity; Observa la actividad de
        los servidores; Watch server activity; Inspect measured node activity; que
        tan ocupado esta cada servidor; how busy each part is; hardware activity;
        server load
    """,
    "/route": """
        un modelo distinto para cada tarea; a different model for each task; Elige
        un modelo local distinto por tarea; Choose a different local model per task;
        Choose local task models; elegir como se reparten las tareas; que modelo
        hace cada cosa; pick a way to send each task; which model does what; assign
        models to roles
    """,
    "/router": """
        Let PatchDawn choose the AI for each message;
        que elija el modelo automaticamente; choose the model automatically; Define
        como se elige el modelo del chat; Set how the chat model is chosen; Select a
        chat routing policy or preview a task; reglas para elegir modelo; policy to
        choose the model; preview which model a task gets
    """,
    "/skills": """
        ver las habilidades; que habilidades hay; list skills; which skills are
        there; Lista las habilidades disponibles; List the available skills; List
        your skills and the SKILL.md files found
    """,
    "/skill": """
        usar una habilidad; agregar una habilidad; use a skill; add a skill; Usa una
        habilidad
    """,
    "/hook": """
        formatear el codigo al guardar; ejecutar algo despues de aplicar;
        automatizar un comando; format the code after saving; run something after
        applying; automate a command; Ejecuta un comando tuyo despues de aplicar;
        Run your own command after applying; Run your own command after applying add
        COMMAND {files} run remove N; ejecutar mi propia orden despues de aplicar;
        run my own command after applying; run my formatter
    """,
    "/plugins": """
        See the tools added to this project;
        ver complementos instalados; extensiones; installed add-ons; extensions;
        Lista los complementos del proyecto; List the project’s plugins; List
        project plugins
    """,
    "/plugin": """
        Add and use tools of your own; anadir una herramienta propia;
        instalar un complemento; install a plugin; Instala y usa un complemento;
        Install and use a plugin; Install and use local extensions
    """,
    "/mcp": """
        conectar herramientas externas; conectar un servidor mcp; connect external
        tools; connect an mcp server; Conecta herramientas externas compatibles con
        MCP; Connect external tools that support MCP; Connect tools
    """,
}

# Suggestions that type more than a command name say what that choice does.
DOES = {
    "/library add": "Choose a document to read on this computer",
    "/library ask ": "Answer from your documents, with quotes",
    "/library remove ": "Erase a document and its index from here",
    "/study new": "Make checked questions from your documents",
    "/study review": "Go over the cards that are due",
    "/study exam": "Take a test, or continue a paused one",
    "/study progress": "See what you remember and what comes next",
    "/research deep ": "Search many places and look again",
    "/research verify ": "Check a statement against several sources",
    "/research sources": "Choose where to look, or add your own server",
    "/study research ": "Make cards from what a research could support",
    "/research ": "Write a question to answer from several sources",
    "/tune setup": "Answer two questions and get a measured suggestion",
    "/eval case add": "Keep a proven fix to test models with it",
    "/eval case run": "Try a model with your saved cases",
    "/context messages": "Choose the messages the model reads",
    "/map impact ": "List what a file or symbol can affect",
    "/map routes": "List the web addresses found in the code",
    "/sessions favorites": "List your favorite chats",
    "/sessions archived": "List archived chats · /archive brings one back",
    "/sessions projects": "List folders with chats in this profile",
    "/ambient off": "Stop the animated background",
    "/ambient on": "Show the animated background",
    "/effects off": "Stop the lights that react to work",
    "/explain quiz": "Answer questions about the latest change",
    "/help all": "All commands by task",
    "/history search": "Find words in this chat",
    "/hints on": "Get hints and write the code yourself",
    "/offline off": "Allow outside connections again",
    "/offline on": "Refuse every outside connection",
    "/profile Balanced": "Return to project tools",
    "/profile Companion": "Chat without a project or tools",
    "/profile new": "Create your own AI profile",
    "/settings Accessibility": "Colors, contrast, motion and screen reader",
    "/settings Banner": "Size, style and colors of the banner",
    "/theme Original": "Return to the infinity logo",
}

# Words that say nothing about the action, folded and without accents.
FILLER = """
    a about after ahora al algo alguien all also am and ante antes aqui are as asi
    at be been before bit but by cada can cannot como con cosa cosas could cual
    cuando cuanto de del deseo did didn dime do does doesn don donde el ella en era
    es esa ese eso esta estaba estamos estan estas este esto estoy favor for from
    gusta gustaria ha hacer hacerlo has have hay he hello her hey hola how i id if
    im in into is isn it its ive just know la las le les let like little ll lo los m
    many mas me mi mis much mucha mucho muy my necesito need no nos not now o of ok
    okay on only or our para patchdawn pd pero please poco poder podria por porque
    puede puedo que quien quiera quieres quiero quisiera rato re really right s
    saber se ser should si so some somebody someone su sus t tan te tengo that the
    their them then there they thing things this to tu un una uno unos us using ve
    vez via want was we what when where which who why will with won would y ya yo
    you your
"""
STOP = frozenset(FILLER.split())

# Words that ask for the same thing. The first match in ASKS still weighs more.
SAME = [
    "chat charla platica conversacion conversation discussion thread dialogo",
    "hablar platicar conversar talk chatear hable platique discutir discuss",
    "mensaje message text texto escribir write typed",
    "buscar encontrar hallar localizar ubicar find search locate look seek",
    "recuperar retomar reabrir recover resume reopen restaurar restore volver return back regresar",
    "viejo anterior pasado antiguo previo old previous earlier past older ayer yesterday",
    "nombre titulo etiqueta apodo name title label nickname",
    "fondo tema mundo background theme world wallpaper scene scenery escena paisaje imagen picture image foto photo backdrop",
    "letrero banner logo logotipo header encabezado cartel sign",
    "color colores colour tono verde azul rojo green blue red amarillo yellow morado purple rosa pink naranja orange",
    "animacion movimiento mover animation motion moving animado animated parpadeo flicker blink",
    "quitar apagar desactivar detener parar frenar remove off disable stop halt",
    "encender activar prender enable activate",
    "deshacer revertir undo revert reverse contrario atras",
    "borrar eliminar delete erase",
    "rechazar descartar negar denegar reject discard refuse decline deny ignorar ignore",
    "aceptar aprobar accept approve",
    "cambio modificacion edicion change edit modification alterar alter modify",
    "propuesta sugerencia consejo idea proposal suggestion advice",
    "archivo fichero documento file document doc papel",
    "carpeta directorio folder directory",
    "internet red network web online conexion connection wifi",
    "privado privacidad private privacy secreto confidential secret espiar spy",
    "permiso permission autorizacion acceso access allow permitir",
    "preguntar ask question pregunta duda consulta query",
    "guardar save salvar keep conservar registro record rastro trace",
    "copiar copy",
    "salir cerrar quit exit close leave irme terminar",
    "modelo ia model ai llm inteligencia bot asistente assistant",
    "rapido veloz fast quick speed velocidad breve brief",
    "lento tarda slow",
    "computadora ordenador compu equipo mac laptop computer machine pc maquina",
    "prueba probar test testing",
    "error fallo falla bug mistake problem problema equivocacion wrong roto broken descompuesto",
    "codigo code programa program script",
    "explicar explain entender understand comprender aclarar clarify significa mean",
    "pista hint clue ayudita",
    "noche night overnight dormir sleep madrugada",
    "paso step parte part etapa",
    "mitad half parte part",
    "plan planear planificar",
    "dividir partir separar split divide break",
    "tarea task job trabajo work",
    "respuesta contestar reply answer response contesto respondio respond",
    "resumir resumen acortar reducir summarize shorten corto short shrink condense",
    "largo long",
    "recordar recuerde remember memoria memory memorizar",
    "olvidar forget",
    "ajuste configuracion opcion preferencia setting option preference configuration",
    "elegir escoger choose pick select",
    "crear hacer haz hazme inventar create make build design disenar",
    "agregar anadir anade anademe add append",
    "conectar connect enlazar vincular link hook",
    "leer read",
    "ver mostrar show see view display",
    "abrir open",
    "ultimo reciente last latest recent",
    "nuevo new cero fresh blank vacio empty",
    "empezar comenzar iniciar start begin inicio principio beginning",
    "compartir enviar mandar pasar share send",
    "funcionar servir work works correr run compatible",
    "linea line renglon",
    "pagina sitio page site website",
    "revisar review inspect check verificar verify comprobar examinar",
    "rama branch",
    "letra leer lectura legible readable fuente font",
    "vista ojos vision eyesight eyes borroso blurry ciego blind",
    "comparar compare versus",
    "mejor best better recomendar recommend conviene",
    "espacio room cabe caben fit capacidad capacity",
    "personalidad personaje caracter personality character persona",
    "maestro profesor tutor teacher ensenar teach coach",
    "varios multiples several multiple",
    "diario reporte informe report pdf",
    "amigo companero friend coworker colleague",
    "origen origin vino came salio",
    "separado aparte separate apart",
]
