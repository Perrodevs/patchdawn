# PatchDawn · Roadmap de 5.1 a 10.0

Propuesta del 23 de diciembre de 2026. **De la 5.1 a la 6.0 ya están hechas** en local. Lo demás sigue siendo un plan. Los números de versión marcan un orden, no fechas.

## Para quién es

El público principal son programadores que trabajan en inglés. La consola, la ayuda y el README ya están en ese idioma. Para ajustar el orden se revisaron unos 50 hilos de Hacker News y 20 peticiones de GitHub en inglés. No incluye Reddit ni YouTube, y ahí opina sobre todo gente experta.

| Lo que piden | Qué cambia en el plan |
|---|---|
| Deshacer lo que hizo el agente, también en archivos que Git no sigue [2][3] | Rebobinar se adelanta a la **6.1** |
| Que un modelo local no entre en bucles ni falle al editar | Hecho en la 5.2. `/eval` sigue midiéndolo |
| Menos preguntas de permiso sin perder protección | El aislamiento de macOS ya cubre las pruebas. Falta un modo sin red para todo el programa, en la **6.2** |
| Que no haya conexiones por sorpresa y que el modo local funcione sin internet | Se comprueba y se explica en la **6.2** |
| Saber qué modelo cabe en su equipo | Hecho con `/fit` en la 5.1 |
| Código visible, licencia clara y desinstalación completa | Requisitos antes de publicar |

El contenedor opcional pasa a la **7.0**. Colas, varias máquinas y el modo de aprendizaje quedan al final, porque encontré poca demanda.

## La idea

PatchDawn puede ser **el agente de terminal que funciona bien con modelos pequeños en tu propia Mac, no toca nada sin permiso y siempre se puede deshacer**. No conviene competir con Claude Code o Codex en tamaño. Sí se puede ganar en privacidad, control y claridad.

La investigación apunta a cuatro necesidades.

1. **Poder comprobar.** El 48 % de quienes respondieron a Stack Overflow confía en la IA cuando puede validar la respuesta con facilidad. Solo el 16 % extiende esa confianza a la mayoría de las tareas de poca importancia [1].
2. **Poder volver atrás.** Que regrese `/undo` a Codex tiene 515 votos. Rebobinar chat y archivos juntos tiene 236 [2][3].
3. **Que lo local funcione de verdad.** Dos hilos sobre modelos locales reunieron 1 596 y 1 318 puntos en Hacker News [4][5]. Los fallos más citados son el contexto pequeño, la lentitud y las ediciones mal formadas [6][7].
4. **Usar los mismos archivos en todas las herramientas.** Soporte para `AGENTS.md` fue la petición más votada que encontré en Claude Code, con 5 196 votos. Ya está cerrada [8].

## Resumen

| Versión | Nombre | Qué vas a notar | Tamaño |
|---|---|---|---|
| **5.1** | Medir | Sabes qué modelo resuelve más tareas en tu Mac | Mediano |
| **5.2** | Ediciones fiables | Menos «no se propusieron cambios» | Mediano |
| **5.3** | Más rápido | Menos espera y avisos claros de contexto | Mediano |
| **5.4** | AGENTS.md completo | Tus reglas valen en cada carpeta | Pequeño |
| **6.0** | Pruebas de proyectos reales | `/test` y `/goal auto` sirven con dependencias | Grande |
| **6.1** | Rebobinar | Vuelves a un momento, con chat y archivos | Grande |
| **6.2** | Diagnósticos y modo sin red | Los errores de tipos se ven antes de aplicar | Mediano |
| **7.0** | Contenedor opcional | Aislamiento más fuerte para código dudoso | Grande |
| **7.1** | Revisión por partes | Aceptas solo los trozos que te gustan | Mediano |
| **7.2** | Git con permiso | Commits y ramas sin salir de PatchDawn | Mediano |
| **7.3** | Para todos | Lector de pantalla, tema claro y avisos | Mediano |
| **8.0** | Skills abiertas | Usas skills hechas para otras herramientas | Mediano |
| **8.1** | En tu editor | PatchDawn dentro de Zed, JetBrains o Neovim | Grande |
| **8.2** | Conexiones y automatismos | MCP de terceros y acciones propias | Grande |
| **8.3** | Linux | La misma consola en Linux | Grande |
| **9.0** | Aprender | Entiendes el código que aceptas | Mediano |
| **9.1** | Trabajo largo | Dejas una cola y revisas al volver | Grande |
| **9.2** | Varios equipos | Repartes trabajo entre tus máquinas | Grande |
| **9.3** | Caja negra | Ves qué hizo el agente y por qué | Mediano |
| **10.0** | Estable | Otras personas pueden confiar en él | Grande |

## 5.x · Que el modelo local rinda más

Va primero porque todo lo demás depende de que el modelo acierte.

### 5.1 · Medir · hecha

- `/eval` ejecuta unas 30 tareas pequeñas y fijas con el modelo elegido.
- Muestra aciertos, tiempo, llamadas y tipo de fallo. Compara con la vez anterior.
- `/setup` recomienda modelos según la memoria de la Mac y tus propios resultados.

**Por qué.** En las pruebas de la 5.0, Qwen no propuso cambios en dos de tres proyectos durante una de las rondas. Sin medir no sabremos si las próximas versiones mejoran algo.

**Está lista cuando** tres ejecuciones con el mismo modelo dan resultados parecidos y un error introducido a propósito baja la nota.

### 5.2 · Ediciones fiables · hecha

- Cada línea que ve el modelo lleva una marca corta. El modelo cita la marca en vez de copiar el texto exacto.
- Si una edición falla, recibe solo el fragmento correcto y vuelve a intentarlo.
- Se prueba contra el formato actual y se queda el que gane en `/eval`.

**Por qué.** En una comparación con 16 modelos, este formato superó al de parches en 14. Frente al reemplazo de texto exacto, que es el que usa PatchDawn, la ventaja fue menor y algunos modelos empeoraron [9]. Por eso hay que medir antes de cambiar.

**Está lista cuando** suben los aciertos en al menos dos modelos locales y ninguno baja de forma clara.

### 5.3 · Más rápido · hecha

- La parte fija del mensaje queda siempre al principio, para que el servidor pueda reutilizarla.
- `/doctor` avisa si el servidor usa menos contexto del que admite el modelo.
- La consola separa el tiempo de lectura del tiempo de escritura.
- El resumen automático se ajusta a ventanas de 8 000 a 32 000 tokens.

**Por qué.** Algunos servidores cargan solo unos 4 000 tokens por defecto y recortan el historial sin avisar [7]. En Mac, hay usuarios que señalan la lectura de mensajes largos como lo más lento [10].

**Está lista cuando** el segundo mensaje de un chat largo tarda bastante menos que el primero y ninguna conversación se queda sin espacio para responder.

### 5.4 · AGENTS.md completo · hecha

- Se aplica el archivo más cercano a cada carpeta, como indica el estándar [11].
- `/rules` muestra qué instrucciones están activas y de dónde salen.
- Si un archivo de reglas cambia, PatchDawn enseña la diferencia antes de usarla.
- También se respeta `.agentignore`, además de `.continuumignore`.

**Por qué.** Hoy PatchDawn solo da prioridad a `AGENTS.md` al leer archivos. Excluir archivos privados tiene 474 votos en Codex y `.agentignore` fue la idea más apoyada del hilo [12].

**Está lista cuando** una regla de subcarpeta gana a la general y ninguna regla puede conceder permisos.

## 6.x · Que sirva con proyectos de verdad

### 6.0 · Pruebas de proyectos reales · hecha

- Usa en modo lectura las dependencias que ya tienes, como `node_modules`, un entorno virtual o los paquetes de Cargo.
- Tú apruebas un comando de pruebas por proyecto. Si cambia, vuelve a preguntar.
- Sin internet, sin acceso a tu carpeta personal y con límite de tiempo.

**Por qué.** Es el mayor límite de hoy. La copia restringida no pudo ejecutar completas las pruebas de los proyectos reales que probamos en la 5.0.

**Está lista cuando** funcionan al menos tres proyectos reales de Node, Python y Rust, y un paquete malicioso de prueba no logra leer ni enviar datos.

### 6.1 · Rebobinar

- `/rewind` muestra momentos con hora, mensaje y archivos cambiados.
- Eliges volver el chat, los archivos o ambos. Primero ves qué se va a deshacer.
- Lo que editaste tú a mano se conserva. También puedes deshacer el rebobinado.

**Por qué.** PatchDawn ya tiene `/undo` y `/rollback`, pero por separado del chat. Aquí puede destacar frente a otras herramientas [2][3].

**Está lista cuando** supera las mismas pruebas de cierre forzado que la 4.5, con más de 1 000 cortes.

### 6.2 · Diagnósticos y modo sin red

- Lee errores de herramientas que ya tengas, como el comprobador de TypeScript, Ruff o `cargo check`.
- Los muestra junto al diff y se los pasa al modelo para corregir.
- Un modo sin red corta toda conexión que no sea el servidor local y lo demuestra en `/doctor`.
- Más adelante, renombrar y buscar referencias mediante servidores de lenguaje.

**Por qué.** Es la petición abierta más votada que encontré en Codex, con 519 votos [15].

**Está lista cuando** detecta errores que las pruebas no ven y nunca instala nada.

## 7.x · Que revisar sea fácil

### 7.0 · Contenedor opcional · hecha

- Usa la herramienta `container` de Apple si está instalada. Cada contenedor corre en una máquina virtual ligera [13].
- Es opcional. PatchDawn nunca la instala por su cuenta.

**Por qué.** `sandbox-exec`, la base actual, está marcado como obsoleto por Apple, aunque sigue funcionando [14]. Hace falta un plan B.

**Está lista cuando** las mismas pruebas de seguridad pasan con los dos métodos.

### 7.1 · Revisión por partes · hecha

- Aceptas o rechazas cada trozo del diff y puedes dejar un comentario para que lo corrija.
- Si eliges solo una parte, las pruebas se repiten con esa selección.
- Cada cambio indica qué pruebas pasaron y qué líneas nuevas no cubre ninguna.

**Por qué.** En un informe de LinearB se aceptó el 32,7 % de los cambios hechos con IA, frente al 84,4 % de los humanos [16]. Los comentarios sobre el diff tienen 148 votos en Zed [17].

**Está lista cuando** una selección parcial nunca aparece como verificada sin volver a probarla.

### 7.2 · Git con permiso · hecha

- `/commit` propone archivos y mensaje, y tú confirmas.
- Cada plan puede trabajar en su propia rama o copia de trabajo.
- Nunca sube nada, reescribe el historial ni borra ramas por su cuenta.

**Por qué.** Abrir una sesión en su propia copia de trabajo reunió 113 votos en Codex [18].

**Está lista cuando** tus cambios sin guardar quedan intactos en todas las pruebas.

### 7.3 · Para todos · escrita, sin probar con VoiceOver por decisión de Pollito, falta decidir el español

- Modo para lector de pantalla, sin dibujos ni texto que se reescribe.
- Tema claro, colores para daltonismo y teclas de Vim opcionales.
- Aviso de macOS cuando termina o necesita tu respuesta, sin mostrar contenido privado.
- Interfaz en español si decides cambiar la regla actual de consola en inglés.

**Por qué.** Las teclas de Vim tienen 190 votos en OpenCode [19]. Hay peticiones de lector de pantalla en Claude Code y de tema claro en Crush [20][21].

**Está lista cuando** una persona que usa VoiceOver completa un cambio sin ayuda.

## 8.x · Que se conecte con lo demás

### 8.0 · Skills abiertas · hecha

- Lee el formato `SKILL.md`, que ya usan varias herramientas [22].
- Antes de activar una skill ves su contenido, sus archivos y lo que pide.
- Queda fijada a esa versión exacta. Un cambio exige otra revisión.
- Los scripts incluidos no se ejecutan sin permiso aparte.

**Por qué.** Skills es una de las peticiones más votadas en Gemini CLI, OpenCode y Zed. También hay ataques reales, y OWASP mantiene una lista de sus diez riesgos principales [23].

**Está lista cuando** un grupo de skills maliciosas de prueba no consigue permisos, archivos ni red.

### 8.1 · En tu editor · escrita, falta probarla en dos editores

- PatchDawn habla ACP, el protocolo para usar un agente dentro de editores como Zed, JetBrains y Neovim [24].
- Los permisos y el diff siguen siendo los de PatchDawn.

**Por qué.** ACP reunió 437 votos en Claude Code y es la petición más votada en Crush, con 82 [25][26].

**Está lista cuando** el mismo cambio funciona en dos editores y rechazar allí tiene el mismo efecto que en la terminal.

### 8.2 · Conexiones y automatismos · escrita, falta probar cinco servidores conocidos

- Se retoman los servidores MCP de terceros, uno por uno y con permisos mínimos.
- Reglas propias, por ejemplo «al aplicar, ejecuta el formateador». Ves el comando exacto antes de activarlo.

**Por qué.** Los automatismos tienen 525 votos en Codex [27]. MCP es la petición más votada en Aider [28].

**Está lista cuando** funcionan cinco servidores conocidos y uno malicioso queda contenido.

### 8.3 · Linux · escrita, pasa en Debian y Alpine, falta una máquina física

- La misma consola y los mismos permisos, con el aislamiento propio de Linux.
- Si el sistema no puede aislar las pruebas, PatchDawn lo dice y no las ejecuta.

**Por qué.** La aplicación de Codex para Linux reunió 955 votos y la de Claude, 497 [29][30].

**Está lista cuando** pasa todas las pruebas en dos distribuciones y en una máquina física.

## 9.x · Que te ayude a largo plazo

### 9.0 · Aprender · escrita, falta probarla con principiantes

- `/explain` explica un cambio con palabras sencillas y enlaza cada idea con su línea.
- Modo pistas: te guía y deja que tú escribas.
- Preguntas cortas opcionales después de un cambio, sin puntuaciones que presionen.

**Por qué.** En un estudio de Anthropic con 52 personas, quienes usaron IA sacaron un 17 % menos en una prueba de comprensión. Quienes pedían explicaciones conservaron más [31]. Es un estudio pequeño, pero casi ninguna herramienta atiende esto y encaja con quien está empezando.

**Está lista cuando** cinco principiantes explican un cambio mejor que sin este modo.

### 9.1 · Trabajo largo · escrita, falta una noche completa

- Una cola de planes con límites de tiempo, llamadas y energía.
- Al volver ves un resumen de lo terminado, lo detenido y lo que necesita tu decisión.
- Nada se aplica mientras no estás.

**Por qué.** La gente apaga las confirmaciones cuando son demasiadas, y ahí llegan los accidentes [32]. Una sola revisión clara al final cansa menos.

**Está lista cuando** una noche completa de trabajo termina sin escrituras sin aprobar y se puede reanudar tras apagar la Mac.

### 9.2 · Varios equipos · escrita, falta probarla entre máquinas distintas

- Reparte tareas entre tu Mac, otra Mac y un nodo Linux.
- Cada equipo tiene su permiso y ves qué datos recibe.
- Incluye la prueba pendiente con la PS4 Slim, sin prometer que tenga potencia suficiente.

**Está lista cuando** desconectar un equipo a mitad del trabajo no pierde ni duplica nada.

### 9.3 · Caja negra · hecha

- `/why ARCHIVO` muestra el mensaje, la decisión, las pruebas y la aprobación detrás de cada cambio.
- Repite una sesión paso a paso, siempre en local.

**Por qué.** Stroq, un auditor local de lo que hizo un agente, y Mindwalk, que repite sesiones, tuvieron 96 y 162 puntos en Hacker News [33].

**Está lista cuando** cada línea escrita por PatchDawn tiene un origen y el registro no guarda credenciales.

## 10.0 · Estable · escrita, falta la firma, la revisión externa y las 20 personas

No añade funciones grandes. Es la promesa de que otras personas pueden usarlo.

- Comandos, archivos y datos con compatibilidad garantizada durante toda la serie 10.
- Instalación sencilla y firmada, actualización y vuelta atrás.
- Revisión de seguridad por alguien ajeno al proyecto.
- Al menos 20 personas usándolo durante un mes, con sus problemas graves resueltos.
- Resultados de `/eval` publicados, incluidos los fallos.

## Orden recomendado

1. **6.1**, rebobinar chat y archivos juntos. Es lo más pedido y PatchDawn ya tiene la mitad del trabajo.
2. **6.2**, diagnósticos y modo sin red.
3. **Enseñarlo a cinco programadores de habla inglesa**, con nombre definitivo, y ajustar el resto con lo que digan.
4. **7.1**, revisión por partes.

## Lo que no conviene hacer

- **Un modo que lo apruebe todo sin preguntar.** Un recuento documenta nueve casos de datos destruidos por agentes en catorce meses [32].
- **Prometer que un modelo local iguala a los mejores en la nube.** Quienes lo usan a diario dicen que rinde en tareas pequeñas y es menos constante [5].
- **Telemetría activada por defecto.** Fue una queja repetida al lanzar Ante, un agente que funciona sin conexión [34].
- **Aplicación de escritorio o móvil antes de la 10.0.** Dividiría el esfuerzo.
- **Más mundos animados por ahora.** Los actuales ya dan identidad y ninguna petición que vi iba por ahí.

## Decisiones de Pollito

1. **El nombre.** Pollito eligió PatchDawn para evitar confusiones con [Continuum](https://continuumcode.ai/). Sigue pendiente la prueba de dictado con programadores angloparlantes.
2. **Cuándo publicar.** El repositorio sigue privado. Falta probar la instalación en otra Mac.

## Límites de esta investigación

- Los votos se consultaron el 23 de diciembre de 2026 y representan a usuarios de otras herramientas, no de PatchDawn.
- Hacker News atrae a personas técnicas. Las búsquedas no devolvieron hilos de Reddit y apenas datos sobre desarrolladores hispanohablantes.
- LinearB, Adversa y varias guías venden productos relacionados. Leí la página de LinearB, no su informe completo. La fuente 10 es el caso de un usuario, no un estudio.

## Fuentes

1. [Stack Overflow · Encuesta 2026, IA](https://survey.stackoverflow.co/2026/ai)
2. [Codex #9203 · Recuperar /undo](https://github.com/openai/codex/issues/9203)
3. [Codex #11626 · /rewind](https://github.com/openai/codex/issues/11626)
4. [Hacker News · Running local models is good now](https://news.ycombinator.com/item?id=48555993)
5. [Hacker News · ¿Alguien reemplazó Claude o GPT con un modelo local?](https://news.ycombinator.com/item?id=48542100)
6. [PatchPal · Técnicas para ventanas pequeñas](https://wpnews.pro/news/harness-tricks-for-coding-agents-on-local-models-with-small-context-windows)
7. [Local Coding Agent: Weak Model? No, Bad Plumbing](https://dev.to/eryk_kubiak_c9663554a1ff4/local-coding-agent-weak-model-no-bad-plumbing-1l3j)
8. [Claude Code #6235 · AGENTS.md](https://github.com/anthropics/claude-code/issues/6235)
9. [The harness problem · Formatos de edición](https://blog.can.ac/2026/02/12/the-harness-problem/)
10. [LM Studio #506 · Lectura lenta con MLX](https://github.com/lmstudio-ai/lmstudio-js/issues/506)
11. [AGENTS.md](https://agents.md/)
12. [Codex #2847 · Excluir archivos sensibles](https://github.com/openai/codex/issues/2847)
13. [Apple container](https://github.com/apple/container)
14. [Comparación de aislamientos para agentes](https://agentpatterns.ai/security/sandbox-runtime-comparison/)
15. [Codex #8745 · LSP](https://github.com/openai/codex/issues/8745)
16. [LinearB · Revisión de código con IA](https://linearb.io/resources/ai-code-review-bottleneck)
17. [Zed #59157 · Comentarios en el diff](https://github.com/zed-industries/zed/issues/59157)
18. [Codex #12862 · Copias de trabajo](https://github.com/openai/codex/issues/12862)
19. [OpenCode #1764 · Teclas de Vim](https://github.com/anomalyco/opencode/issues/1764)
20. [Claude Code #11002 · Lector de pantalla](https://github.com/anthropics/claude-code/issues/11002)
21. [Crush #755 · Tema claro](https://github.com/charmbracelet/crush/issues/755)
22. [Agent Skills](https://agentskills.io/home)
23. [OWASP Agentic Skills Top 10](https://owasp.org/www-project-agentic-skills-top-10/)
24. [Agent Client Protocol](https://agentclientprotocol.com/)
25. [Claude Code #6686 · ACP](https://github.com/anthropics/claude-code/issues/6686)
26. [Crush #990 · ACP](https://github.com/charmbracelet/crush/issues/990)
27. [Codex #2109 · Automatismos](https://github.com/openai/codex/issues/2109)
28. [Aider #3314 · MCP](https://github.com/Aider-AI/aider/issues/3314)
29. [Codex #11023 · Linux](https://github.com/openai/codex/issues/11023)
30. [Claude Code #65697 · Linux](https://github.com/anthropics/claude-code/issues/65697)
31. [Anthropic · Asistencia de IA y aprendizaje](https://www.anthropic.com/research/AI-assistance-coding-skills)
32. [Adversa · Nueve incidentes con agentes](https://adversa.ai/blog/ai-coding-agent-incidents/)
33. Hacker News · [Stroq](https://news.ycombinator.com/item?id=50380704) y [Mindwalk](https://news.ycombinator.com/item?id=48878682)
34. [Hacker News · Ante](https://news.ycombinator.com/item?id=49245437)
