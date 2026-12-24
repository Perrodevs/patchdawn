# Tu primera conversación en PatchDawn

[English](guide.md) · [Instalar PatchDawn](#conecta-tu-modelo) · [Comandos en inglés](reference.md#command-guide)

Prueba cómo recuperar un chat al que nunca le pusiste nombre. Para practicar solo necesitas un navegador. El simulador usa respuestas de ejemplo y deja intactos tus archivos.

## Simulador

1. [Descarga el ZIP del proyecto](https://github.com/Perrodevs/patchdawn/archive/refs/heads/main.zip). El instalador de la versión 10.0.0 se descarga por separado y no incluye la guía.
2. Descomprime toda la carpeta. Dentro de ella, abre **docs → index.html** en tu navegador. Conserva los demás archivos en su lugar para que carguen las lecciones y las animaciones.
3. Elige **ES** arriba y entra en **Terminal simulada**. En el celular, abre primero el menú.

Si ya tienes el repositorio en tu Mac, entra a la carpeta del proyecto desde Terminal y ejecuta `open docs/index.html`.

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

En la aplicación instalada, elige un resultado con las flechas y presiona **Enter**. Si la lista está vacía, limpia la búsqueda con **Ctrl+U** y revisa que estés en el mismo perfil y proyecto.

## Prueba la primera misión

Entra en **Academia → Abre PatchDawn**. Con `pwd` ves en qué carpeta estás, con `pd` abres el asistente y con `c` puedes conversar sin abrir un proyecto. Hay 18 misiones. En una de ellas corriges el cálculo de una tienda y pruebas el cambio antes de aplicarlo.

## Conecta tu modelo

1. En macOS o Linux, con Python 3.12 a 3.15, [descarga el instalador y sigue los comandos del README](../README.md#start-a-conversation).
2. Carga un modelo en Ollama o activa el servidor local de LM Studio con un modelo cargado.
3. En la Terminal de tu computadora escribe `patchdawn`, presiona **C** y **Enter**. Con `/setup` elige servidor y modelo. Comprueba la conexión con `/status`.

Si te atoras, abre **Solución de problemas** en la guía interactiva y pega el mensaje de error. Para explorar los fondos, escribe `/theme` en PatchDawn y prueba `/theme Saturn`.
