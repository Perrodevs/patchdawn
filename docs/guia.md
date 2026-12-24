# Tu primera conversación en PatchDawn

[English](guide.md) · [Instalar PatchDawn](#conecta-tu-modelo) · [Comandos en inglés](reference.md#command-guide)

Prueba cómo recuperar un chat al que nunca le pusiste nombre. Para practicar solo necesitas un navegador. El simulador usa respuestas de ejemplo y deja intactos tus archivos.

## Simulador

[Abre la terminal simulada](https://perrodevs.github.io/patchdawn/#/es/terminal). Puedes practicar sin instalar PatchDawn. Para probarla sin conexión, [descarga el ZIP del proyecto](https://github.com/Perrodevs/patchdawn/archive/refs/heads/main.zip), descomprímelo y abre **docs → index.html**. Conserva la carpeta completa. Elige **ES** y luego **Terminal simulada**.

## Recupera un chat sin nombre

Escribe una línea a la vez en la terminal simulada. Presiona **Enter** después de cada una.

```text
pd
c
¿Por qué Saturno tiene anillos?
/new
/chats Saturno
```

Si acabas de abrir el simulador, verás **`/resume 1`**. Escribe ese comando y luego `/history` para leer la conversación. Bastó con recordar una palabra de tu pregunta.

| Si quieres… | Escribe |
| --- | --- |
| Buscar entre tus conversaciones guardadas | `/chats Saturno` |
| Leer los mensajes del chat abierto | `/history` |
| Ponerle nombre al chat abierto | `/rename Astronomía` |
| Volver a ese chat después | `/resume Astronomía` |

Desde la 10.2.0, la aplicación instalada también tiene `/favorite` para marcar el chat abierto, `/archive` para ocultarlo sin borrarlo y `/fork` para seguir en una copia. Repite `/favorite` o `/archive` para deshacer.

## Si olvidaste el comando

En PatchDawn 10.1.0 o posterior, escribe `/help buscar chat de Saturno`. En pantalla completa, el primer **Enter** coloca `/chats Saturno` en la línea para que lo revises. El segundo **Enter** busca. Elige un chat con las flechas y ábrelo con **Enter**. Si no tiene nombre, verás una pista para usar `/rename`.

La ayuda reconoce frases en español e inglés sin llamar al modelo. Prueba también `/help cambiar el fondo`. En modo de línea, escribe tú el comando sugerido.

## Si no aparece tu chat

En la aplicación, revisa el perfil y el proyecto que aparecen encima de la lista. Si usas Companion, solo verás el perfil. La búsqueda revisa títulos y tus mensajes. Si «Saturno» solo aparece en una respuesta del modelo, prueba una palabra que hayas escrito tú.

- Elige **Clear the search** o pulsa **Ctrl+U** para borrar el filtro. Tus chats se conservan.
- Elige **Choose another profile to look in** y selecciona un perfil para repetir la búsqueda allí. Los resultados de cada perfil se mantienen separados.
- Si estabas en otro proyecto, vuelve a abrir su carpeta con `/project`.
- Un chat archivado sale de la lista y de la búsqueda. Pulsa **Tab** en `/chats` hasta ver los archivados.

## Prueba la primera misión

Entra en **Academia → Abre PatchDawn**. Con `pwd` ves en qué carpeta estás, con `pd` abres el asistente y con `c` puedes conversar sin abrir un proyecto. Hay 18 misiones. En una de ellas corriges el cálculo de una tienda y pruebas el cambio antes de aplicarlo.

## Conecta tu modelo

Necesitas dos cosas: Python 3.12 a 3.15, y LM Studio u Ollama con un modelo descargado. Git, Node, Chrome, SearXNG y otros programas son opcionales. Mira [qué necesita cada función](https://perrodevs.github.io/patchdawn/#/es/start/needs).

1. En macOS o Linux, [descarga el instalador y sigue los comandos del README](../README.md#start-a-conversation).
2. Carga un modelo en Ollama o activa el servidor local de LM Studio con un modelo cargado.
3. En la Terminal de tu computadora escribe `patchdawn`, presiona **C** y **Enter**. Con `/setup` elige servidor y modelo. Comprueba la conexión con `/status`.

Si te atoras, abre **Solución de problemas** en la guía interactiva y pega el mensaje de error. Para explorar los fondos, escribe `/theme` en PatchDawn y prueba `/theme Saturn`.
