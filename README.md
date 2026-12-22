# Continuum Code

**2.0.0 · Estable · macOS · Python 3.12+ · [MIT](LICENSE)**

Un agente de programación para Terminal. Puedes pedirle que corrija un error o cree archivos, revisar el cambio línea por línea y ejecutar las pruebas en una copia temporal antes de aplicar la propuesta. Funciona con modelos locales de LM Studio y Ollama. Los proveedores externos son opcionales.

```text
  ∞  Continuum Code  (2.0.0)
     ~/tienda
     qwen/qwen3.5-9b
  Permisos · aislado

  › Corrige el cálculo de importe en tienda.py y verifica el resultado.

  ✦ Análisis · 3 s · Esc para interrumpir
  › Escribe un mensaje o / para comandos
  qwen/qwen3.5-9b · tienda · aislado                   ~30% contexto
```

[Plan de versiones](ROADMAP.md) · [Cambios](CHANGELOG.md) · [Permisos y límites](SECURITY.md)

## Instala y configura

Necesitas una Mac con Python 3.12 o posterior y un servidor local con un modelo de chat que genere respuestas JSON. Para empezar recomendamos LM Studio con Qwen3.5-9B. Puedes explorar la interfaz y ejecutar las pruebas del ejemplo sin un modelo. El instalador no descarga dependencias ni modelos.

1. Descomprime el ZIP de macOS o clona este repositorio. Abre Terminal en la carpeta que contiene `install.py`.
2. Comprueba la versión de Python e instala el comando para tu usuario.

   ```sh
   python3 --version
   python3 -I install.py
   export PATH="$HOME/.local/bin:$PATH"
   continuum
   ```

   Si ya tienes otra versión de Python en el sistema, puedes usar por ejemplo `python3.14 -I install.py`. El comando recuerda el intérprete que lo instaló. Si cambias de Python o borras su entorno, vuelve a instalar. Para conservar la ruta entre ventanas de zsh, añade la línea de `export` a `~/.zshrc` una sola vez.

3. Elige una carpeta en Finder con **F**. Si ya estás en una carpeta de proyecto, **2** la abre directamente. Pulsa **Enter** en el selector de modo para empezar en Aislado.
4. Inicia el servidor de LM Studio en `127.0.0.1`, puerto `1234`, o de Ollama en el puerto `11434`. Usa `/setup`, elige el servidor y selecciona un modelo. Solo se recuerda el proveedor local y el identificador. Comprueba el resultado con `/doctor`.

## Tu primera corrección

Abre [examples/tienda](examples/tienda) como proyecto. Es un ejercicio con un error intencional. Trabaja en **Aislado** y sigue estos pasos.

| Acción | Qué deberías observar |
|---|---|
| Escribe `/test` y confirma | Dos pruebas fallan porque el cálculo suma en vez de multiplicar. |
| Pide «Corrige el cálculo de importe en tienda.py y verifica el resultado» | Verás un resumen y una solicitud para probar la propuesta. Usa /diff para ver el detalle. |
| Confirma las pruebas | Si la propuesta es correcta, pasan las tres. La carpeta original sigue intacta. |
| Responde `n` a la integración y usa `/diff` | Puedes revisar el cambio completo. |
| Usa `/apply` y confirma | El archivo del proyecto se actualiza. |
| Usa `/undo tienda.py` y confirma | Se recupera el ejercicio original. También funciona tras reiniciar. |

Para probar creación de archivos pide «Crea demo/index.html con un botón que cambie el fondo. Usa CSS y JavaScript en archivos separados». El mensaje **✓ Creado** indica que el archivo llegó al disco. En Aislado primero debes integrar la propuesta. Si el navegador está configurado, el cliente pide permiso para probar la página en una copia.

## Dónde se escribe

| Modo | Comportamiento |
|---|---|
| **1 · Aislado** | Opción inicial. Guarda la propuesta en memoria y SQLite hasta que confirmes la integración. |
| **2 · Local** | Tras confirmar la carpeta, el chat integra cambios que pasan las pruebas autorizadas. Sin pruebas compatibles crea archivos nuevos tras las validaciones básicas. Para modificar archivos existentes solicita permiso por el lote entero. |
| **3 · Plan** | Permite analizar y planear sin aplicar ediciones. |

El modo de edición y el proveedor del modelo son decisiones separadas. En los tres modos, revisa los permisos al ejecutar pruebas. Usa proyectos de confianza y conserva respaldos independientes. La copia temporal tiene restricciones experimentales. Lee [Seguridad y privacidad](SECURITY.md) antes de trabajar con repositorios compartidos.

Si la verificación falla, se interrumpe o se rechaza, quedan propuestas pendientes. Revisa `/diff`, repite `/test` o descarta con `/discard`. Para una excepción manual, `/apply` requiere confirmación explícita. Una ruta bloqueada o un conflicto de edición siguen impidiendo la escritura. Equipos, plugins y cambios paralelos requieren integración manual en ambos modos.

## Verificación web opcional

Necesitas Google Chrome en Aplicaciones y Playwright en un entorno independiente de Python. Si decides habilitar esta función, instala la biblioteca con un intérprete compatible. El cliente usa el Chrome que ya tienes.

```sh
python3.14 -m venv "$HOME/.local/share/continuum-code/browser-venv"
"$HOME/.local/share/continuum-code/browser-venv/bin/python" -m pip install 'playwright>=1.51,<2'
```

1. Abre la carpeta de una página estática de confianza. Comprueba que se detecten Chrome y el entorno con `/doctor`.
2. Escribe `/web index.html` y revisa las pruebas detectadas. Con permiso se ejecutan hasta tres rondas, con una ventana de autorización de cinco minutos para iniciarlas. En una subcarpeta nueva que solo contiene la página propuesta y sus scripts y estilos, si las únicas pruebas del proyecto son de Python, el aviso indica que se comprobará solo el sitio. Usa `/test` para incluir las pruebas de Python. En los demás casos se ejecutan también las suites detectadas. Si cambian los scripts de pruebas o el modelo, vuelve a autorizar.
3. El navegador usa un perfil temporal y carga HTML, CSS, JS y JSON de la copia. Comprueba recursos y errores de ejecución. Cuando Chrome identifica una línea del proyecto, la reparación recibe ese fragmento. En páginas sin canvas prueba Tab y hasta tres botones visibles y habilitados, recargando entre clics. Si quedan botones por probar, indica cuántos. Para contadores sencillos con un control de incremento comprueba que el cero inicial pase a uno. En canvas prueba clic y espacio. En juegos con estado compatible hay pruebas específicas de obstáculos y puntuación o de espera inicial, movimiento con flecha derecha y reinicio con R. Si el canvas carece de una comprobación compatible y no hay errores concretos, se conserva la propuesta sin integrarla automáticamente. Revisa la interacción y el diff antes de decidir si usas la excepción manual de `/apply`. Una aplicación con backend, recursos remotos, imágenes externas o varias páginas puede necesitar pruebas adicionales.
4. Si hay visión local compatible se contrasta una captura con el contenido y la posición de controles. La valoración puede equivocarse. Si falta visión, las pruebas funcionales continúan. Con un modelo local, si autorizas la reparación, Continuum intenta corregir la copia y repetir la prueba. Si ya hay una propuesta, todas sus rutas deben pertenecer a la página y solo se pueden corregir esas rutas pendientes. Para recuperar una creación fallida usa `/resume` con el número de sesión y luego `/web ruta/index.html`. Tras una reparación exitosa de la propuesta recuperada se pide confirmación antes de integrar. Puedes rechazarla y revisar `/diff`. En Plan solo verifica. Sin Chrome o si la prueba queda incompleta, revisa los requisitos y vuelve a intentar.
5. En Aislado, revisa la propuesta y decide si aplicarla. Ya en disco puedes usar `/finder index.html` para mostrar el archivo sin ejecutarlo.

## Comandos

Escribe `/` para ver el menú, filtra con letras, mueve la selección con ↑ y ↓ y completa con Tab. Enter ejecuta la selección y Esc cierra el menú. Durante una consulta, Esc o Ctrl+C interrumpen. Puedes escribir un borrador mientras esperas. En diffs largos usa Espacio para avanzar o Esc para cancelar.

Al salir con `/exit` o Ctrl+D con la entrada vacía, se restaura la pantalla anterior y se muestra el comando para reanudar dentro del mismo proyecto. El total suma tokens de entrada y salida reportados por el proveedor. Una consulta interrumpida sin respuesta puede faltar. La ocupación estimada del contexto corresponde al siguiente mensaje. Si la terminal falla usa `CONTINUUM_SIMPLE=1 continuum` o `NO_COLOR=1 continuum` para el modo por líneas. Para omitir la animación usa `CONTINUUM_REDUCE_MOTION=1 continuum`.

La aplicación acepta tareas solo dentro del chat interactivo.

| Objetivo | Comandos |
|---|---|
| Configurar | `/setup` guarda el modelo local. `/model` y `/provider` cambian la sesión. `/doctor` revisa la conexión y las herramientas. |
| Explorar | `/finder [ruta]`, `/web [ruta.html]`, `/project`, `/status`, `/files`, `/read ruta [línea]`, `/git` |
| Controlar permisos | `/workspace`, `/permissions`, `/plan` |
| Revisar propuestas | `/test`, `/diff`, `/apply`, `/discard`. Los tres últimos admiten una ruta relativa. |
| Revertir | `/batch`, `/batch undo`, `/backups`, `/undo [ruta]`. Para un archivo creado por el agente, solo se retira si permanece intacto. |
| Continuar | `/chats [texto]`, `/new`, `/pause [nombre]`, `/rename nombre`, `/sessions`, `/resume [número o nombre]`, `/history [número]`, `/exit` |
| Coordinar una corrección | `/team` para un archivo, `/team pair` para dos y `/team last` para recuperar el informe. |
| Editar en paralelo | `/parallel` abre una guía para dos tareas locales. |
| Segunda opinión | `/review`, `/review archivo` |
| Subagentes de lectura | `/agents`, `/agents run archivo`, `/agents pending archivo`, `/agents last` |
| Plugins del proyecto | `/plugins`, `/plugin demo`, `/plugin install`, `/plugin run` |
| Herramientas locales | `/mcp`, `/mcp demo`, `/mcp connect`, `/mcp disconnect` |
| Consultar contexto | `/context`, `/compact`, `/help` |

Al reanudar una sesión con propuestas pendientes, estas se mantienen aisladas. Los permisos de escritura directa y los proveedores externos no se reactivan automáticamente.

## Pausar una conversación y volver a ella

Abre `/chats` para elegir entre las conversaciones de la carpeta, de la más reciente a la más antigua. Escribe para filtrar por nombre o solicitud, o entra con `/chats carrito`. Usa ↑ y ↓ para moverte, Av Pág y Re Pág para saltar páginas, Tab para alternar los pendientes, Ctrl+U para limpiar la búsqueda, Enter para volver y Esc para salir sin cambiar nada. En modo simple se muestra una lista con el comando para retomar cada chat.

Al terminar un turno, escribe `/pause Carrito`. Continuum guarda el historial y las propuestas pendientes en esta Mac, deja los originales como están y abre una conversación aislada en la misma carpeta. Puedes usar `/pause` sin nombre. Para interrumpir una consulta en curso, cancela primero con Esc o Ctrl+C y revisa `/diff`.

| Acción | Comando |
|---|---|
| Cambiar el nombre del chat actual | `/rename Descuentos` |
| Ver las 20 conversaciones más recientes o la página siguiente | `/sessions` o `/sessions 2` |
| Localizar propuestas que aún no integraste | `/sessions pendientes` |
| Buscar en los nombres y solicitudes del proyecto | `/sessions buscar carrito` |
| Volver por nombre o número | `/resume Carrito` o `/resume 3` |

Los nombres son locales, únicos dentro de cada proyecto y admiten hasta 80 caracteres. Los números se reservan para los identificadores. La búsqueda ignora mayúsculas y conserva los acentos. El título se guarda separado de los mensajes que recibe el modelo. Evita incluir secretos en nombres o solicitudes.

Al volver, empiezas en modo aislado con el modelo local preferido. Revisa `/status` y `/diff`. Las pruebas requieren autorización nueva. Si alguien editó el mismo archivo, la integración queda bloqueada. Pausar no revierte los cambios que ya llegaron al disco. Para eso están `/undo` y `/batch undo`.

## Retomar una integración interrumpida

Si se cierra Terminal durante `/apply`, vuelve a abrir el mismo proyecto. Continuum compara el archivo con el respaldo y la propuesta, sin volver a escribirlo. El registro se guarda por archivo. Un lote de dos archivos puede quedar aplicado solo en parte.

1. Busca tu sesión con `/sessions` y escribe `/resume número`. Usa `/status` para ver las rutas pendientes y los conflictos.
2. Consulta `/backups` para ubicar los cambios reversibles. Si ya se escribió un archivo del lote, la sesión recuperada conserva los demás pendientes. Una reanudación no vuelve a consultar al modelo ni ejecuta herramientas.
3. Revisa `/diff`. Si los archivos cambiaron fuera del cliente, conserva tus ediciones manuales y usa `/discard ruta` para retirar una propuesta obsoleta. Puedes pedir un cambio nuevo cuando resuelvas los pendientes.
4. Usa `/test` antes de confirmar los cambios restantes con `/apply`. Para volver atrás, revisa `/batch` y confirma `/batch undo`. Conserva los pendientes y detiene la reversión si encuentra ediciones posteriores. Para cambios anteriores usa `/undo ruta`.

La recuperación conserva las propuestas guardadas y el historial local. Una consulta interrumpida antes de generar una propuesta debe solicitarse de nuevo. Los informes de `/agents` duran solo durante la sesión abierta.

## Comprobar pruebas en subcarpetas

Antes de autorizar la ejecución, revisa cuántos archivos `test*.py` detectó Continuum en la copia. El número de archivos puede ser distinto al de pruebas. `/test` y `/team` buscan casos de `unittest` también en carpetas sin `__init__.py`. Si reanudas una propuesta de equipo de rc.4 o anterior, usa `/test` antes de integrarla.

La búsqueda solo recorre automáticamente paquetes de Python que conducen a un archivo candidato. Si tu proyecto define pruebas solo en `__init__.py` fuera de esas rutas, crea un módulo `test*.py` para exponerlas. Las pruebas pueden importar otras dependencias.

Si aparece «Descubrimiento incompleto», revisa las rutas indicadas. Evita nombres de módulo repetidos entre carpetas sin paquete. Los archivos vacíos o con solo funciones de pytest no aportan casos de `unittest`. Si falta un archivo previsto, alguno no aporta casos o se omiten todas las pruebas, la comprobación no se da por buena. Los archivos excluidos del análisis quedan fuera de la copia.

## Skills · Habilidades reutilizables

Escribe `/skills` para ver el catálogo. Con `/skill show revisar` puedes inspeccionar las instrucciones antes de enviarlas. Tab completa los nombres.

| Ejemplo | Uso |
|---|---|
| `/skill revisar tienda.py` | Detectar errores y posibles regresiones. También puedes pedir una revisión de una propuesta pendiente. |
| `/skill pruebas tienda.py` | Diseñar casos de prueba con resultado esperado. Para ejecutar la suite real usa `/test`. |
| `/skill explicar tienda.py` | Entender el flujo con un ejemplo de entrada y salida. |
| `/skill corregir El importe suma en vez de multiplicar` | Pedir un cambio respetando el modo de edición y la autorización de pruebas. |

Para guardar una instrucción propia escribe `/skill add bordes`. Cuando te lo pida, escribe «Busca casos límite para la función indicada y muestra tres ejemplos con resultado esperado». Pulsa Enter en el permiso de edición para mantenerla en solo lectura. Usa `/skill bordes tienda.py` aquí o en otra carpeta. Para retirarla utiliza `/skill remove bordes` y confirma.

Las habilidades personales son instrucciones de texto de hasta 1200 caracteres, almacenadas en SQLite para los proyectos de tu usuario. Una habilidad de lectura no aplica cambios, ni siquiera en Local. Las de edición requieren que el modo actual lo permita. Plan siempre impide editar. No se cargan instrucciones ejecutables desde el proyecto ni se guardan permisos de una sesión en otra. Si seleccionas un proveedor externo, revisa la instrucción y los fragmentos antes de enviarlos.

## Un equipo local para una corrección

Para un cambio pequeño puedes seguir pidiéndolo en el chat. Usa `/team` cuando te sirva comparar el comportamiento anterior y el propuesto, conservar una revisión y ver qué casos faltaría probar. En una copia del ejemplo de tienda, antes de corregirlo, escribe lo siguiente.

```text
/team tienda.py | Multiplica precio por cantidad en importe. Conserva la validación de negativos. Para 8 y 3 se espera 24.
```

1. Comprueba la ruta, el objetivo y el modelo. Enter cancela el envío. Si prefieres la guía, escribe solo `/team` y responde las dos preguntas.
2. Al aceptar, el mismo modelo local responde a cuatro consultas separadas. Arquitectura sugiere un plan. Implementación propone un reemplazo y muestra el diff. Diseño de pruebas recibe solo la ruta y el objetivo. Sugiere casos límite sin ver el código. Revisión recibe fragmentos de la propuesta y cita una línea con un ejemplo. Los roles comparten el objetivo. Sus comentarios no se reenvían entre sí.
3. Revisa la propuesta antes de permitir la ejecución de las pruebas del proyecto. Continuum compara dos copias temporales, primero la original y luego la modificada. Los casos sugeridos por el modelo son texto. La ejecución usa solo las suites de unittest o Node que se detectaron en el proyecto. En la tienda deberían fallar dos pruebas al principio y pasar las tres con el cambio.
4. Consulta `/team last` y `/diff`. Confirma `/apply` para integrar o `/discard` para descartar. Si las pruebas de la propuesta fallaron o quedaron pendientes, el cliente te avisa antes de confirmar. Si cierras la terminal, abre el mismo proyecto y usa `/resume` y `/team last`. El informe registra el último paso guardado. No se repiten consultas ni pruebas al recuperarlo. Puedes volver a verificar con `/test`.

Por cada archivo se admite un único reemplazo en texto existente de hasta 8000 bytes por versión y un objetivo de hasta 500 caracteres. Escribe los requisitos en el objetivo porque este flujo no adjunta el resto del proyecto, incluido AGENTS.md. Requiere Aislado o Local sin propuestas pendientes. La integración se confirma aparte en ambos modos. El informe es histórico y puede quedar desactualizado si editas el proyecto después.

**Cuándo usarlo.** En una corrida local de la candidata 2 con Qwen3.5-9B, tanto el chat como el equipo resolvieron los tres ejercicios de comparación descritos en [la guía de contribución](CONTRIBUTING.md). El chat tardó entre 2.8 y 4.1 segundos y el equipo entre 6.4 y 7.9 segundos. Son ejemplos pequeños en una sola Mac. Elige el chat si priorizas rapidez o necesitas crear archivos.

**Incluye casos límite.** Si pides aplicar un descuento del 10 %, aclara qué se redondea. Con 1001 pesos, redondear el descuento y restarlo da 901. Redondear hacia abajo el importe final da 900. Una prueba que use solo 1000 pesos acepta ambas fórmulas. Incluye el caso que las distingue en las pruebas de tu proyecto. El plan y los casos sugeridos por el modelo pueden equivocarse.

En el informe, cada ejemplo sugerido muestra sus argumentos y el resultado esperado. Son propuestas del modelo que pueden contener errores. Continuum descarta grupos con formato inválido o entradas repetidas. Solo las pruebas existentes que autorices cuentan para la verificación.

Cuando la propuesta cambia una sola función de Python de nivel superior con argumentos posicionales fijos, Continuum compara la cantidad de argumentos de los ejemplos con la definición propuesta. Omite grupos incompatibles y marca como incompleta una revisión con un ejemplo inválido. Hay casos sin esta comprobación, como funciones decoradas, argumentos opcionales, métodos y otros lenguajes. Los tipos y resultados siguen requiriendo revisión.

### Dos archivos con pruebas conjuntas

Escribe `/team pair` para elegir dos archivos distintos y dar un objetivo para cada uno. También puedes escribir todo en una línea. Por ejemplo, para un proyecto que ya tenga las funciones de subtotal y envío en estos archivos, usa lo siguiente.

```text
/team pair subtotal.py | Multiplica precio por cantidad. Para 8 y 3 se espera 24. | envio.py | Cobra 5 si el importe es menor que 25 y 0 en otro caso. Para 24 se espera 5.
```

Cada rol ve solo la tarea del archivo que le corresponde. Especifica en ambos objetivos cualquier regla compartida. Las ocho consultas son consecutivas y comparten 90 segundos. Se guardan las dos ediciones juntas cuando ambas son válidas. Si la segunda falla, queda el informe parcial sin cambios pendientes. Si se interrumpe una revisión posterior, recupera la propuesta completa con `/resume` y `/diff`.

Con tu permiso, se ejecutan las pruebas existentes una vez sobre la copia inicial y otra sobre los dos cambios juntos. En este ejemplo conviene comprobar el total de 29 y el costo de envío para importes de 24, 25 y 26. Los planes y los ejemplos sugeridos pueden contener errores. Revisa el diff y los resultados reales.

- `/apply` pide confirmación para integrar todo. Si eliges un solo archivo, verás un aviso porque las pruebas evaluaron la combinación.
- Si cambiaste el proyecto o descartaste parte de la propuesta, repite `/test`. El cliente vuelve a leer el proyecto y superpone las ediciones pendientes, siempre que sus originales sigan intactos.
- La escritura y el deshacer son por archivo. Tras una interrupción consulta `/status` y `/backups`. Resuelve los pendientes antes de usar `/undo envio.py` y `/undo subtotal.py`.

## Dos ediciones en paralelo

Con un modelo local, abre `/parallel` y escribe un archivo y un objetivo para cada agente. Usa rutas relativas de `/files`. Puedes repetir el archivo para cambiar dos zonas distintas. También puedes escribir las dos tareas en una sola línea. Prueba esta en una copia de la tienda de ejemplo antes de corregirla.

```text
/parallel tienda.py | Multiplica precio por cantidad en el return. | tienda.py | Cambia el mensaje de error a "Precio y cantidad deben ser no negativos".
```

1. Revisa los dos objetivos, las rutas y el modelo. Enter cancela. Si confirmas, cada agente recibe una copia independiente de su archivo y su objetivo. Ambos usan el modelo local del chat, con dos solicitudes concurrentes. El servidor puede procesarlas en serie.
2. Comprueba la vista previa conjunta y usa `/test`. Si dos reemplazos distintos tocan la misma línea, se muestran las dos alternativas y se descarta el lote completo. Ajusta los objetivos y repite la solicitud. Dos resultados idénticos se cuentan una vez.
3. Usa `/apply` y confirma, incluso en Local. Para integrar o descartar solo un archivo, usa `/apply ruta` o `/discard ruta`. Puedes salir con `/exit` y recuperar la propuesta con `/resume`. Tras resolver todos los pendientes, usa `/undo ruta` por cada archivo que quieras revertir.

Cada agente propone un reemplazo exacto sobre un archivo existente de hasta 8000 bytes. El objetivo admite 500 caracteres. El modelo debe tener espacio para la tarea. Plan y las propuestas pendientes impiden iniciar el lote. Ctrl+C interrumpe ambas consultas. Ante un HTTP 400 local, el cliente busca indicios de falta de contexto, formato incompatible o modelo sin cargar. Muestra una sugerencia sin reproducir el cuerpo del error. Si el servidor devuelve HTTP 500, revisa `/doctor` y comprueba que el modelo esté cargado antes de reintentar. Para crear archivos o hacer una tarea de varios pasos, usa el chat normal.

## Segunda opinión con otro modelo

En **Aislado**, pide una corrección al modelo de tu chat. Responde **n** cuando te pregunte si quieres integrarla. Para revisar el ejemplo de tienda antes de aplicar, escribe lo siguiente.

```text
/review tienda.py | ¿Qué importe devuelve para 3 piezas de 8 pesos?
```

1. Elige el servidor del revisor y un modelo distinto. En LM Studio probamos Qwen3.5-9B para preparar el cambio y Qwen2.5-Coder-7B-Instruct para revisarlo.
2. Lee la vista previa. El revisor recibe fragmentos numerados de la propuesta, la ruta relativa, el objetivo y las instrucciones de revisión. Pulsa Enter para cancelar o **s** para enviar una vez. La opción **E** permite seleccionar un proveedor externo y requiere confirmar el envío a ese destino.
3. Compara la línea citada, la entrada del ejemplo y el resultado previsto con `/diff`. El cliente comprueba que la línea exista en la vista previa. La interpretación del modelo puede ser incorrecta. Comprueba el comportamiento con `/test` y decide entre `/apply` y `/discard`. El modelo del chat se conserva.

Si solo hay un archivo pendiente, basta con `/review`. Si hay varios, el comando los lista para que elijas uno. Puedes usarlo también tras `/resume`. La respuesta queda en `/agents last` hasta que otro análisis la sustituya o la retires con `/agents clear`. Cada versión del archivo admite hasta 8000 bytes. El objetivo opcional tiene un límite de 500 caracteres. La revisión hace una consulta de hasta 90 segundos y solicita hasta 700 tokens de respuesta.

Para pedir una revisión antes de escribir elige Aislado desde el inicio. En Local el chat puede integrar automáticamente tras verificar. Para revisar un archivo que ya está en disco usa `/agents review archivo` con el modelo local activo.

## Subagentes de lectura

Abre `examples/tienda` y prueba este comando en Plan.

```text
/agents run tienda.py | El importe debe multiplicar el precio por la cantidad. Usa el caso de 3 piezas de 8 pesos.
```

Revisa el archivo, el modelo y el orden que aparecen antes de confirmar. **Revisión** busca errores y **Diseño de pruebas** propone casos con sus resultados esperados. Ambos consultan por turnos el mismo modelo local. Cada uno recibe únicamente su instrucción, el objetivo opcional y el archivo seleccionado con su ruta relativa. Para ejecutar las pruebas reales usa `/test` por separado.

| Comando | Qué analiza |
|---|---|
| `/agents run tienda.py` | Los dos roles analizan la versión en disco. |
| `/agents pending tienda.py` | Ambos leen la propuesta sin aplicarla. Puedes verificar la diferencia con `/diff`. |
| `/agents review tienda.py` o `/agents tests tienda.py` | Un solo rol sobre el archivo en disco. |
| `/agents last` y `/agents clear` | Consulta o retira el último informe en memoria, incluso si quedó parcial. |

Admite rutas con espacios, un archivo de hasta 8000 bytes que quepa en el contexto y un objetivo de hasta 500 caracteres después de ` | `. Las consultas comparten 90 segundos y solicitan hasta 700 tokens de salida cada una. Pulsa Ctrl+C para detener la tarea. Si cambia el archivo, la propuesta o la disponibilidad del modelo entre pasos, se interrumpe el análisis. El informe describe la versión revisada y puede quedar desactualizado. Al iniciar o recuperar otra conversación, cambiar de proyecto o salir se descarta.

## Plugins locales · API 1

Un plugin agrupa comandos para el proyecto actual. Cada comando opera sobre **un solo archivo en disco** elegido por ti. Puedes buscar texto y preparar reemplazos sin iniciar un modelo. Las revisiones requieren un modelo local.

### Prueba el plugin incluido

Abre el proyecto de práctica `examples/tienda` en Aislado. Escribe los comandos de uno en uno dentro de Continuum.

| Comando | Resultado |
|---|---|
| `/plugin demo` | Muestra el contenido de **calidad** y pide permiso para instalar una copia desactivada. |
| `/plugin enable calidad` | Revisa los permisos y confirma la activación en este proyecto. |
| `/plugin run calidad revisar tienda.py` | Con tu autorización, envía el archivo y la instrucción al modelo local para identificar un caso límite. |
| `/plugin run calidad buscar tienda.py` | Localiza TODO, FIXME y HACK. Cero coincidencias también es un resultado válido. |
| `/plugin disable calidad` | Bloquea nuevas ejecuciones. La instalación permanece disponible. |
| `/plugin remove calidad` | Tras confirmar, retira la copia del proyecto. Conserva el archivo original, las propuestas y los respaldos. |

`/plugins` muestra los plugins instalados en la carpeta. `/plugin show calidad` detalla origen, versión, acciones y permisos. Tab completa los nombres. La activación se recuerda por proyecto. Cada ejecución requiere una confirmación nueva. El modelo no puede invocar plugins.

### Instala un JSON y revisa un cambio

1. Escribe `/plugin install` y selecciona [examples/plugins/notas.json](examples/plugins/notas.json) en Finder. También puedes escribir la ruta absoluta después de `install`, sin comillas aunque tenga espacios. Revisa y confirma.
2. Usa `/plugin enable notas`. En un archivo de prueba `tareas.md` que contenga `- [X] Hecho`, ejecuta `/plugin run notas normalizar tareas.md`.
3. Verás el reemplazo de `[X]` por `[x]` antes de escribir. En Aislado y Local puedes usar `/diff`, `/apply`, `/discard` y después de aplicar, `/undo tareas.md`. Plan impide preparar cambios. El reemplazo es literal y afecta todas las coincidencias, incluso dentro de comentarios o cadenas.

Puedes compartir el JSON. Continuum guarda una copia local en SQLite. Editar el JSON original no actualiza instalaciones existentes. Para reemplazar una versión, retira la anterior y revisa la nueva antes de activarla. Consulta el [formato de plugins](CONTRIBUTING.md#formato-de-plugins) y los [límites de privacidad](SECURITY.md).

## MCP · Herramientas de lectura locales (experimental)

Se probaron los permisos con un transporte simulado. La compatibilidad con servidores reales sigue pendiente.

Una herramienta MCP es un programa aparte al que puedes enviar datos concretos. Para probar el lector de Python, abre el proyecto de práctica `examples/tienda`. Estas operaciones funcionan incluso en Plan. Solo el paso 4 necesita un modelo.

1. Ejecuta `/mcp demo`. Comprueba el origen y confirma el inicio del servidor. `/mcp` muestra las herramientas y sus permisos. Tab completa acciones y nombres.
2. Usa `/mcp show simbolos` para ver los parámetros. Prueba `/mcp call simbolos {"text":"def saludo(): pass"}`. Al confirmar verás la función y su línea. Se analiza la sintaxis sin ejecutar la función.
3. Usa `/mcp file simbolos tienda.py` para consultar el archivo completo **en disco**, incluso si hay una propuesta sin aplicar. Comprueba el nombre y el tamaño antes de aceptar. El servidor recibe el contenido en el campo `text`. Si prefieres cancelar, pulsa Enter.
4. Con LM Studio u Ollama, escribe `/mcp ask ¿Qué funciones aparecen y en qué líneas?`. Confirma para enviar al modelo local tu pregunta y el último resultado. Esta consulta queda separada de la conversación y no permite ediciones.
5. Prueba `/mcp call guardar {}`. Continuum bloquea la operación antes de enviarla en cualquier modo. Finaliza con `/mcp disconnect`. También se desconecta al cambiar de proyecto, iniciar o recuperar una conversación o salir.

Para conectar tu propio servidor de confianza, usa `/mcp connect` y elige el archivo en Finder o indica su ruta absoluta después del comando. Revisa el código antes de aprobar. Se admite un programa Python en un solo archivo de hasta 256 KiB que use la biblioteca estándar. El servidor incluido en [mcp_demo.py](mcp_demo.py) sirve de ejemplo. No se instalan paquetes ni se cargan configuraciones del repositorio.

**Compatibilidad experimental.** Un servidor local a la vez, transporte stdio con JSON-RPC por línea, inicialización MCP 2025-11-25 y negociación con 2025-06-18 o 2025-03-26. Descubrimiento de hasta 64 herramientas en una página, parámetros JSON y respuestas de texto. Máximo de 256 KiB por mensaje y 8 segundos por solicitud. Se muestran hasta 3000 caracteres de resultado. No admite HTTP, servidores con dependencias externas, recursos, escritura ni invocaciones autónomas. Lee los [límites de seguridad](SECURITY.md).

## Contexto y archivos

El porcentaje aproxima la entrada útil para el siguiente turno. Incluye instrucciones, fragmentos previstos e historial activo. Se reserva espacio para la respuesta. `/context` muestra el desglose y, si el proveedor lo indica, el consumo de la última solicitud. Al alcanzar el 100 % de entrada, el cliente extrae un resumen local y mantiene los mensajes originales en `/history`. Puede omitir detalles. Si no caben las restricciones detectadas, se detiene el envío.

Para retomar una conversación larga, usa `/resume` y revisa lo que se conservó.

| Comando | Qué muestra |
| --- | --- |
| `/context resumen` | El último resumen, el intervalo de entradas que abarca y cuántas llegaron después. |
| `/history buscar descuento` | Hasta diez coincidencias recientes en los originales de esta sesión. Busca texto literal sin distinguir mayúsculas y omite resúmenes y metadatos. |
| `/history 7` | El contenido local de la entrada 7. También puedes abrir resúmenes anteriores por número. |

Estas consultas no mandan resultados al modelo ni agregan mensajes al chat. Un resumen es parcial. Prioriza las restricciones detectadas y el objetivo reciente, que puede quedar recortado. Si falta un detalle importante, repítelo al formular la siguiente tarea. El estado de pruebas del resumen es histórico. Repite `/test` para verificar la copia actual.

En LM Studio se intenta detectar la ventana de contexto cargada. En Ollama se consulta el límite del modelo y se solicitan como máximo 16 384 tokens. Si se desconoce se suponen 8192 tokens. El contador usa las reglas del tokenizador de Qwen3.5-9B si están instaladas en la ruta compatible. En otros casos estima de forma conservadora por bytes. Consulta la [comparación de clientes](INVESTIGACION.md).

Admite archivos de texto UTF-8 de extensiones seleccionadas, hasta 100 KB cada uno, 1500 archivos y ocho millones de caracteres por proyecto. Cada propuesta tiene hasta ocho operaciones. Se omiten enlaces, rutas ocultas, dependencias y posibles secretos. Las pruebas y AGENTS.md están protegidos contra edición. El modelo no puede ejecutar órdenes arbitrarias de shell.

Puedes crear un archivo `.continuumignore` en el proyecto o en una subcarpeta.

```text
datos-reales/
*.local.json
informes/**/clientes.txt
```

El cliente también lee patrones comunes de `.gitignore`. La comparación no distingue mayúsculas y puede excluir más rutas que Git. Las líneas con `!` no vuelven a incluir archivos. Es un subconjunto conservador, sin reglas globales de Git. Revisa `/files` antes de empezar. Los cambios de reglas no limpian conversaciones anteriores.

## Compatibilidad y límites

- **LM Studio** es el proveedor principal. Se probó localmente con Qwen3.5-9B y una ventana de 8192 tokens. Los resultados del modelo pueden variar.
- **Ollama** se probó con Qwen2.5-Coder-7B-Instruct. Necesita un modelo local capaz de generar JSON estructurado. Los modelos pequeños pueden omitir ediciones.
- **Proveedores externos** se eligen con `/provider`. Se admite `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY` u `OPENROUTER_API_KEY` según el proveedor. Para un servidor compatible se usan `CONTINUUM_API_URL` con la URL HTTPS completa y `CONTINUUM_API_KEY`. Revisa el destino y el contenido antes de cada envío. Estos adaptadores se verificaron con respuestas simuladas. Nunca escribas credenciales en el chat.
- **Pruebas** de Python con `unittest discover` y JavaScript con `node --test`, para archivos reconocidos y sin instalación de dependencias. Node debe admitir `--test-isolation=none`. Cada suite tiene 20 segundos. Si una verificación falla, el agente puede intentar corregirla hasta completar tres intentos autorizados.
- **Entorno probado** en una Mac con Apple Silicon, Python 3.12 a 3.15 y Node 26. No se han validado otras máquinas ni todas las versiones admitidas.

## Solución de problemas

| Síntoma | Qué hacer |
|---|---|
| La terminal no encuentra el comando | Prueba `"$HOME/.local/bin/continuum"` y revisa la línea de PATH. |
| No hay modelo o el servidor no responde | Ejecuta `/doctor`, inicia el servidor local y vuelve a seleccionar el modelo con `/setup`. |
| No aparece el archivo | Revisa `/diff`, el modo y la carpeta de `/status`. Si no hay propuesta, pide explícitamente la ruta y el contenido. |
| Plugin ausente o inactivo | Comprueba la carpeta con `/status` y el estado con `/plugins`. Revisa `/plugin show nombre` y activa con `/plugin enable nombre`. |
| Revisión de plugin bloqueada | Selecciona un modelo local con `/setup`. Elige un archivo de hasta 8000 bytes que quepa en el contexto y revisa las exclusiones. |
| MCP desconectado o sin respuesta | Usa `/doctor` para revisar el entorno y `/mcp demo` para probar el cliente. El servidor debe escribir solo JSON-RPC en stdout y vaciar el búfer después de cada respuesta. Si tarda, cancela con Ctrl+C y conecta de nuevo. |
| Herramienta bloqueada | Revisa `/mcp show nombre`. Las herramientas sin una declaración explícita de lectura o que indiquen acciones destructivas quedan bloqueadas. Cambiar a Local no habilita escritura MCP. |
| Conflicto externo | Guarda tus cambios manuales. Revisa `/diff` y descarta la propuesta obsoleta antes de pedir otra. |
| Falta espacio de contexto | Prueba `/compact`, divide la petición o inicia `/new`. El original permanece en la sesión anterior. |

## Actualizar, desinstalar y colaborar

Para actualizar, vuelve a ejecutar `python3 -I install.py` desde la versión nueva. Para quitar el comando, usa `python3 -I install.py --remove`. Ambas operaciones conservan los datos de usuario en `~/.local/share/continuum-code/`.

Consulta el [historial de cambios](CHANGELOG.md) y la [guía para colaborar](CONTRIBUTING.md). El repositorio incluye `verify.py` para comprobar las pruebas, el paquete y el instalador desde un entorno limpio.
