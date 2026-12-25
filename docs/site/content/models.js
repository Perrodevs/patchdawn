/* Local models. Sizes and formulas match continuum_code/models/model_fit.py. */
(function () {
  "use strict";
  var A = PD.article;
  PD.catalog = [
    /* name, 4-bit size in GB, share of weights read per token */
    ["Qwen3 Coder Next", 44.84, 0.1], ["Qwen4 35B A3B", 32.14, 0.15], ["Qwen3.8 27B", 16.05, 1], ["Qwen3 Coder 30B A3B", 17.17, 0.15],
    ["Gemma 4 26B A4B", 15.61, 0.2], ["gpt-oss 20B", 12.11, 0.25], ["Gemma 4 12B", 6.74, 1], ["Qwen3.5 9B", 5.95, 1], ["Granite 4.2 8B", 4.95, 1], ["Qwen3.5 4B", 3.03, 1]
  ];
  PD.catalogDate = "2026-12-23";

  A("models", "what", ["Qué es un modelo local", "What a local model is"],
    ["Un archivo que predice texto, corriendo en tu memoria.", "A file that predicts text, running in your memory."],
    [`
Un modelo de lenguaje es un archivo con miles de millones de números, llamados **parámetros**. Con ellos calcula qué palabra es más probable después de las anteriores. Repite ese cálculo y sale una respuesta.

**Local** quiere decir que el cálculo ocurre en tu computadora y no en la de una empresa.

| | Local | En la nube |
|---|---|---|
| Tus mensajes | Se quedan en tu computadora | Viajan a un servidor |
| Costo | Electricidad y espacio en disco | Suele cobrarse por uso |
| Sin internet | Funciona | No funciona |
| Calidad en tareas difíciles | Menor en modelos que caben en una laptop | Mayor en los modelos más grandes |
| Velocidad | Depende de tu equipo | Depende del servicio y de tu conexión |

## Tres palabras que verás siempre {#words}

- **Token.** Un pedazo de palabra. «Terminal» puede ser uno o dos. Los modelos cuentan en tokens, no en letras.
- **7B, 9B, 30B.** Miles de millones de parámetros. Más parámetros suele significar mejores respuestas y más memoria.
- **Instruct** o **chat.** Está ajustado para seguir instrucciones. Es el que necesitas.

## Qué puedes esperar {#expect}

Los modelos de 7 a 14 mil millones de parámetros explican, resumen, corrigen textos y resuelven funciones pequeñas con buena frecuencia. Tropiezan con proyectos grandes, cálculos largos y datos poco comunes.

Trátalo como a un estudiante muy leído y demasiado seguro de sí mismo. Útil, rápido, y siempre hay que revisar su trabajo.
`, `
A language model is a file with billions of numbers called **parameters**. It uses them to work out which word is most likely to come next. It repeats that calculation and an answer appears.

**Local** means the calculation happens on your computer and not on a company’s.

| | Local | Cloud |
|---|---|---|
| Your messages | Stay on your computer | Travel to a server |
| Cost | Electricity and disk space | Usually charged by use |
| Without internet | Works | Does not work |
| Quality on hard tasks | Lower in models that fit on a laptop | Higher in the largest models |
| Speed | Depends on your machine | Depends on the service and your connection |

## Three words you will keep seeing {#words}

- **Token.** A piece of a word. “Terminal” may be one or two. Models count tokens, not letters.
- **7B, 9B, 30B.** Billions of parameters. More parameters usually means better answers and more memory.
- **Instruct** or **chat.** Tuned to follow instructions. That is the one you need.

## What to expect {#expect}

Models with 7 to 14 billion parameters explain, summarize, correct text and solve small functions fairly often. They stumble on large projects, long calculations and uncommon facts.

Treat it like a well-read student who is too sure of themselves. Useful, fast, and their work always needs checking.
`]);

  A("models", "choose", ["Cuál cabe en tu computadora", "Which one fits your computer"],
    ["Mueve el control hasta tu memoria y mira qué modelos entran.", "Move the slider to your memory and see which models fit."],
    [`
{{fit}}

## Cómo leer el resultado {#read}

El modelo debe caber en la **memoria** (RAM), no solo en el disco. En una Mac con chip de Apple, el sistema comparte esa memoria con la parte gráfica y le presta alrededor de dos tercios. El resto es para macOS y tus apps.

- **Cabe** deja margen para trabajar.
- **Justo** funciona si cierras otras apps.
- **No cabe** obligaría a usar el disco y sería desesperantemente lento, si es que carga.

La cuenta suma el tamaño del archivo, un 10 % extra y 1.5 GB para la conversación y el servidor. Es la misma fórmula que usa \`/fit\`, que además lee tu equipo real.

LM Studio recomienda 16 GB o más en Mac y sugiere modelos pequeños con contextos cortos en equipos de 8 GB ([requisitos](https://lmstudio.ai/docs/app/system-requirements)).

## Qué significa A3B {#moe}

Algunos modelos dicen \`30B A3B\`. Son **mezclas de expertos**. Ocupan memoria como uno de 30, pero usan unos 3 mil millones de parámetros por palabra, así que responden rápido.

## Después, mide {#measure}

Caber no significa servir para lo tuyo. Prueba dos candidatos con el mismo mensaje que usas a diario. Para programar, compara con un examen repetible.

\`\`\`pd
/eval run --repeat 3
/eval compare 1 2
\`\`\`
`, `
{{fit}}

## How to read the result {#read}

The model must fit in **memory** (RAM), not only on disk. On a Mac with an Apple chip the system shares that memory with the graphics side and lends it about two thirds. The rest is for macOS and your apps.

- **Fits** leaves room to work.
- **Tight** works if you close other apps.
- **Too large** would have to use the disk and be painfully slow, if it loads at all.

The estimate adds the file size, 10% extra and 1.5 GB for the conversation and server. It is the same formula as \`/fit\`, which also reads your real machine.

LM Studio recommends 16 GB or more on a Mac and suggests small models with short contexts on 8 GB machines ([requirements](https://lmstudio.ai/docs/app/system-requirements)).

## What A3B means {#moe}

Some models say \`30B A3B\`. They are **mixtures of experts**. They take memory like a 30, but use about 3 billion parameters per word, so they answer quickly.

## Then measure {#measure}

Fitting is not the same as being useful to you. Try two candidates with the same message you use every day. For coding, compare with a repeatable exam.

\`\`\`pd
/eval run --repeat 3
/eval compare 1 2
\`\`\`
`]);

  A("models", "quantization", ["Cuantización", "Quantization"],
    ["Por qué el mismo modelo pesa 5 GB o 15 GB.", "Why the same model weighs 5 GB or 15 GB."],
    [`
Cada parámetro es un número. Guardarlo con mucha precisión ocupa más. **Cuantizar** es redondear esos números para que el archivo sea más pequeño, como pasar una foto a JPG.

{{quant}}

Las cifras de bits por parámetro son las que publica llama.cpp y varían un poco según el modelo.

## Cuál elegir {#which}

- **4 bits** es el punto de partida más usado. En archivos GGUF busca \`Q4_K_M\`. En MLX, \`4bit\`.
- **5 o 6 bits** si te sobra memoria y notas respuestas torpes.
- **8 bits** se parece mucho al original y pesa casi el doble que en 4.
- **3 bits o menos** conviene evitarlo. La pérdida se nota.

Suele rendir más un modelo **más grande en 4 bits** que uno pequeño en 8, si ambos caben. Compruébalo con tus tareas.

## GGUF y MLX {#formats}

Son dos formatos de archivo. GGUF funciona en Mac, Linux y Windows. MLX está hecho por Apple para sus chips. LM Studio abre ambos en Mac.
`, `
Each parameter is a number. Storing it with high precision takes more space. **Quantizing** rounds those numbers so the file is smaller, like turning a photo into a JPG.

{{quant}}

The bits per parameter are the figures published by llama.cpp and vary slightly between models.

## Which to choose {#which}

- **4 bits** is the most common starting point. In GGUF files look for \`Q4_K_M\`. In MLX, \`4bit\`.
- **5 or 6 bits** if you have memory to spare and notice clumsy answers.
- **8 bits** is very close to the original and weighs almost twice as much as 4.
- **3 bits or less** is best avoided. The loss shows.

A **larger model at 4 bits** usually beats a small one at 8, if both fit. Check with your own tasks.

## GGUF and MLX {#formats}

They are two file formats. GGUF works on Mac, Linux and Windows. MLX is made by Apple for its chips. LM Studio opens both on a Mac.
`]);

  A("models", "context", ["La ventana de contexto", "The context window"],
    ["Por qué el modelo olvida, y qué hacer cuando pasa.", "Why the model forgets, and what to do about it."],
    [`
Un modelo no recuerda. En cada turno vuelve a leer lo que PatchDawn le envía. Todo eso debe caber en su **ventana de contexto**, que se mide en tokens.

{{context}}

PatchDawn reserva espacio para la respuesta. Con una ventana de 8,192 tokens, aparta 3,000 para contestar y un pequeño margen. Quedan unos 4,800 para instrucciones, archivos y charla.

## Señales de que se llenó {#signs}

- Ignora algo que dijiste al principio.
- Repite una pregunta que ya contestaste.
- \`/context\` muestra poco espacio libre.

## Qué hacer {#what}

1. Cambia de tema con \`/new\`. Es lo más efectivo.
2. Resume con \`/compact\`. El original sigue en \`/history\`.
3. Fija lo importante con \`/memory pin 3\`, donde 3 es el número de un mensaje tuyo.
4. Aumenta la ventana en LM Studio al cargar el modelo, en *Context Length*. Usa más memoria.

\`/doctor details\` te dice cuánto está cargado y cuánto permite el modelo.

\`\`\`real
  Context · 8192 tokens loaded · the model allows 262144
  Long chats will be summarized early. In LM Studio, reload the model with Context Length 16384 if memory allows.
\`\`\`

## Más no siempre es mejor {#more}

Una ventana enorme ocupa memoria y tarda más en leerse. Además, los modelos suelen atender peor a lo que queda en medio de un texto muy largo. Empieza con 8,192 y sube si lo necesitas.
`, `
A model does not remember. On every turn it reads again what PatchDawn sends. All of it must fit in its **context window**, measured in tokens.

{{context}}

PatchDawn reserves room for the reply. With a window of 8,192 tokens it sets aside 3,000 to answer and a small margin. About 4,800 remain for instructions, files and chat.

## Signs that it is full {#signs}

- It ignores something you said at the start.
- It repeats a question you already answered.
- \`/context\` shows little free space.

## What to do {#what}

1. Change topic with \`/new\`. This works best.
2. Summarize with \`/compact\`. The original stays in \`/history\`.
3. Pin what matters with \`/memory pin 3\`, where 3 is the number of one of your messages.
4. Increase the window in LM Studio when loading the model, under *Context Length*. It uses more memory.

\`/doctor details\` tells you how much is loaded and how much the model allows.

\`\`\`real
  Context · 8192 tokens loaded · the model allows 262144
  Long chats will be summarized early. In LM Studio, reload the model with Context Length 16384 if memory allows.
\`\`\`

## More is not always better {#more}

A huge window takes memory and longer to read. Models also tend to pay less attention to what sits in the middle of a very long text. Start with 8,192 and go up if you need to.
`]);

  A("models", "mistakes", ["Por qué se equivoca", "Why it gets things wrong"],
    ["Alucinaciones, límites y cómo detectarlos a tiempo.", "Hallucinations, limits and how to catch them in time."],
    [`
Un modelo escribe lo que suena probable. A veces lo probable es cierto. Otras veces inventa un dato, una función o una cita, con el mismo tono seguro. A eso se le llama **alucinación**.

Una causa estudiada es que los modelos se entrenan y evalúan con pruebas que premian adivinar más que decir «no sé» ([artículo de OpenAI](https://arxiv.org/abs/2509.04664)). Los modelos pequeños lo hacen más con datos poco comunes.

## Un caso real {#case}

Le pedimos a un modelo local que revisara la tienda de práctica, donde \`total\` suma en lugar de multiplicar. La primera respuesta encontró el error. La segunda, del mismo modelo y sobre el mismo archivo, sugirió esta prueba:

\`\`\`real
1. Input: price=10, quantity=5; Expected: 15; Rationale: The function adds price and quantity…
\`\`\`

Cinco artículos de 10 cuestan 50, no 15. El modelo describió lo que el código hace y lo presentó como lo correcto. Si hubieras aceptado esa prueba, el error quedaría protegido.

## Cómo defenderte {#defend}

| Riesgo | Hábito |
|---|---|
| Datos inventados | Pega la fuente y pide «usa solo este texto» |
| Código que parece correcto | \`/test\` y un ejemplo cuyo resultado tú sepas |
| Cálculos | Usa una calculadora o pide código que calcule |
| Cambios de más | \`/diff\` y \`/pick\` |
| Seguridad excesiva | Pregunta «¿qué parte no sabes con certeza?» |

## Qué hace PatchDawn {#help}

No puede volver infalible a un modelo. Sí puede poner barreras.

- Rechaza código o JSON con errores de sintaxis y se lo devuelve al modelo con la razón.
- Ejecuta las pruebas sobre la propuesta exacta, no sobre otra versión.
- Te dice si las líneas nuevas llegaron a ejecutarse en las pruebas.
- Impide que el modelo edite los archivos de prueba.

Aun así, unas pruebas que pasan solo demuestran lo que esas pruebas revisan.
`, `
A model writes what sounds likely. Sometimes the likely thing is true. Other times it invents a fact, a function or a quote in the same confident tone. That is called a **hallucination**.

One studied cause is that models are trained and scored with tests that reward guessing over saying “I do not know” ([OpenAI paper](https://arxiv.org/abs/2509.04664)). Small models do it more with uncommon facts.

## A real case {#case}

We asked a local model to review the practice store, where \`total\` adds instead of multiplying. The first answer found the bug. The second, from the same model about the same file, suggested this test:

\`\`\`real
1. Input: price=10, quantity=5; Expected: 15; Rationale: The function adds price and quantity…
\`\`\`

Five items at 10 cost 50, not 15. The model described what the code does and presented it as correct. Had you accepted that test, the bug would now be protected.

## How to defend yourself {#defend}

| Risk | Habit |
|---|---|
| Invented facts | Paste the source and ask to “use only this text” |
| Code that looks right | \`/test\` and an example whose result you know |
| Arithmetic | Use a calculator or ask for code that computes it |
| Extra changes | \`/diff\` and \`/pick\` |
| Overconfidence | Ask “which part are you not sure about?” |

## What PatchDawn does {#help}

It cannot make a model infallible. It can put up barriers.

- It rejects code or JSON with syntax errors and returns it to the model with the reason.
- It runs the tests on the exact proposal, not on another version.
- It tells you whether the new lines actually ran in the tests.
- It prevents the model from editing test files.

Even so, passing tests only prove what those tests check.
`]);
})();
