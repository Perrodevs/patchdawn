"""Measure whether plain messages reach the right function, with a real local model.

Each wish accepts any of its commands. Normal messages should go to the model
without a question. USED adjusted the program. LAST was written after most of it.

python3 -B -m tests.acceptance.easy_wishes MODEL [chat|project]
"""

import sys
import time
from collections import Counter
from types import SimpleNamespace

from continuum_code.core import profiles
from continuum_code.core.app import COMMANDS
from continuum_code.models import providers
from continuum_code.terminal import discovery, easy

USED_WISHES = """\
pon otro fondo de pantalla=/theme /settings /ambient
no me gusta este fondo, ponme otro=/theme /settings
quiero letras más grandes=/settings
ponle título a esta conversación=/rename
dónde están mis conversaciones guardadas=/chats /sessions /history
quiero seguir con el chat de ayer=/resume /chats
quiero hacer tarjetas para memorizar=/study
quiero practicar con preguntas de mi documento=/study /library
sube un pdf=/library
quiero que leas mi pdf=/library
quiero preguntarle algo a mis apuntes=/library
desconéctate de internet=/offline
cambia la personalidad de la ia=/profile
usa otro modelo=/model /setup
qué modelo le conviene a mi computadora=/fit /tune
configura lm studio=/setup
va muy lento el modelo=/tune /fit /model
cierra patchdawn=/exit
necesito ayuda para usar esto=/help
acuérdate de que soy diabético=/remember
copia tu respuesta=/copy
regresa el archivo como estaba antes=/undo /rewind
descarta la propuesta=/discard
aplica los cambios=/apply
abre otra carpeta=/project
save my work with a commit=/commit
make flashcards from my notes=/study
I want a different background=/theme
open my saved conversations=/chats /sessions
give this chat a title=/rename
continue yesterday's chat=/resume /chats
load a pdf=/library
use a faster model=/model /fit /tune
go offline=/offline
quit the program=/exit
remember that I prefer short answers=/remember
throw away these changes=/discard /undo
undo what you just did=/undo /rewind
stop asking me for permission every time=/permissions
test me on my notes=/study
quiero ver la lista de conversaciones que tengo=/chats /sessions
empecemos de cero en otra conversación=/new
cámbiale el nombre a la conversación=/rename
no quiero que se conecte a la red=/offline
me molestan las estrellas que se mueven=/ambient /theme /settings /effects
pon el tema de invierno=/theme
quiero aprenderme mis apuntes de memoria=/study
hazme preguntas de mi documento=/study /library
carga mis apuntes de clase=/library
quiero ver qué documentos tengo guardados=/library
apréndete mi nombre=/remember
qué sabes de mí=/remember
cómo hago para que deje de pedir permiso=/permissions
quiero conectar ollama=/setup
hay un modelo mejor para mi mac=/fit /tune /model
elige otra inteligencia artificial=/model /provider /setup /profile
esconde esta conversación=/archive
marca este chat como favorito=/favorite
guarda la respuesta en el portapapeles=/copy
revierte lo que acabas de escribir en mis archivos=/undo /rewind
no quiero esa propuesta=/discard
acepta la propuesta=/apply /pick
quiero trabajar en otra carpeta=/project
quiero salir=/exit
show me my flashcards=/study
I want to memorize my notes=/study
look for a chat about recipes=/chats
hide this conversation=/archive
begin a new conversation=/new
stop the moving stars=/ambient /effects /theme /settings
put a snowy theme=/theme
connect to ollama=/setup
which model fits my mac=/fit
copy your last answer=/copy
accept the proposal=/apply /pick
where did my old chats go=/chats /sessions
teach me how to use this program=/help
make the letters bigger=/settings
save this version with git=/commit
work without connection=/offline
"""
USED_NORMAL = """\
buenos días
gracias, me sirvió mucho
cómo se hace un pastel de chocolate
dame una receta de pizza
qué opinas de la inteligencia artificial
háblame de la historia de México
quiero bajar de peso
necesito consejos para dormir mejor
escríbeme un poema de amor
ayúdame con mi tarea de matemáticas
cuánto es 25 por 4
dime cómo cambiar el aceite del coche
quiero cambiar de trabajo
quiero cambiar mi vida
cómo puedo olvidar a alguien
me peleé con mi amigo, qué hago
recomienda un libro de misterio
qué computadora me conviene comprar
traduce buenos días al francés
hazme un resumen de El Quijote
hazme un horario de estudio
hazme un examen de historia de 5 preguntas
corrige mi ortografía
sigue
continúa
sí
no
otra vez
más corto
explícamelo más fácil
no entendí
cambia el final del cuento
borra el último párrafo
guarda silencio
agrega un título al ensayo
ponle un título al poema
escribe el código de una calculadora
haz una página web de una tienda
cambia el fondo de la página a azul
quita el botón de cerrar
el botón de guardar no funciona
abre un archivo y cuenta las líneas en python
crea una función que copie una lista
añade un modelo de usuario con nombre y correo
crea un perfil de usuario con foto
haz pruebas para la función de ordenar
renombra la clase Carrito a Cesta
borra los comentarios del código
optimiza esta consulta
el tema oscuro no se aplica en móvil
que el chat guarde los mensajes en la base de datos
haz que la app funcione sin internet
agrega permisos de administrador
deshaz la recursión y usa un bucle
hello there
thanks a lot
give me a pasta recipe
write an email to my landlord
help me plan a trip to Japan
tell me a joke
translate this into Spanish
make it shorter
continue
go on
yes please
try again
I want to change careers
how do I remember names better
suggest a name for my cat
make a landing page for a bakery
change the background to white
add a logout button
remove the header
the save button does nothing
write tests for the parser
create a settings page
add a dark theme to the app
rename the variable to count
make the app work offline
add a chat window to my site
store the user profile in a cookie
copy the array before sorting it
undo the regex change and use split
export the report as pdf
fix the permission error when saving
open the file and count the lines
load the model from disk
show a list of saved orders
close the connection when done
cuéntame de los volcanes
estoy aburrido
qué puedo cocinar con arroz y pollo
quiero aprender inglés
ayúdame a memorizar las capitales de Europa
hazme preguntas sobre geografía
pregúntame las tablas de multiplicar
quiero empezar a correr
cómo le digo a mi mamá que choqué el coche
mi modelo de negocio es malo, ayúdame
necesito un nombre para mi perro
cambia el tono, más formal
hazlo más divertido
ahora en inglés
borra eso y empieza otra vez el texto
cambia los nombres de los personajes
quita la última frase
me gustó, ahora agrega un ejemplo
compárame dos teléfonos
qué película de invierno me recomiendas
mi internet está lento, qué hago
se borraron mis fotos, cómo las recupero
olvidé la contraseña de mi correo
mi mac está muy lenta
cómo aplico para una beca
arregla el carrito de compras
agrega validación al formulario
crea una tabla de precios
cambia el color del menú
muestra el total con dos decimales
haz que se guarde solo
quita los imports que no se usan
divide el archivo en dos
los tests fallan, arréglalos
agrega una opción para exportar a csv
crea un tema claro y uno oscuro
que recuerde el último filtro
agrega un modo sin conexión
pon un título más grande
revisa si hay errores
good morning
teach me about the French revolution
quiz me on world capitals
help me memorize a speech
my laptop is slow, any tips
I forgot my email password
make the tone more friendly
now in Spanish
remove the last sentence
give the main character a new name
compare two phones for me
what should I wear in the snow
fix the shopping cart
validate the form
make the title bigger
change the menu color
save it automatically
split the file in two
the tests fail, fix them
add an export option
support a light and a dark theme
remember the last filter
add search to the list
clean up the imports
show the total with two decimals
close the menu when I click outside
delete old records after a month
connect it to stripe
undo button for the editor
hide the sidebar on small screens
"""
LAST_WISHES = """\
quiero otro paisaje detrás=/theme /settings
llévame a la plática de la semana pasada=/chats /resume
abre una conversación limpia=/new
bautiza este chat como recetas=/rename
nada de internet por favor=/offline
quita las estrellas que se mueven=/ambient /theme /settings
necesito tarjetas de mis documentos=/study
ponme un examen sobre mis apuntes=/study
quiero cargar un documento word=/library
qué dicen mis documentos sobre el clima=/library
no olvides que me llamo Ana=/remember
deja de preguntarme antes de cada cosa=/permissions
la ia tarda mucho en contestar=/tune /fit /model
prueba con otro modelo de ia=/model
quiero borrar esta conversación=/archive
copia lo último que dijiste=/copy
echa atrás lo que escribiste=/undo /rewind
rechaza los cambios=/discard
quiero ver qué cambiaste=/diff
ciérralo todo, ya me voy=/exit
no sé usar este programa=/help
quién puede leer lo que escribo aquí=/privacy
give me a new wallpaper=/theme /settings
take me to last week's conversation=/chats /resume
open a clean chat=/new
name this conversation recipes=/rename
don't connect to anything=/offline
the text is too small to read=/settings
I need cards from my documents=/study
give me an exam on my documents=/study
upload a word document=/library
don't forget my name is Ana=/remember
your answers take forever=/tune /fit /model
try a different ai model=/model
delete this conversation=/archive
copy the last thing you said=/copy
reject the changes=/discard
show me what you changed=/diff
I have no idea how this program works=/help
who can read what I type here=/privacy
"""
LAST_NORMAL = """\
qué hago si me duele la espalda
dame tres ideas de negocio
quiero escribir una novela
escribe una carta para mi abuela
ayúdame a elegir carrera
necesito un plan para ahorrar dinero
cómo quito una mancha de vino
ponme ejemplos de metáforas
hazme un cuestionario de biología
ponme un ejercicio de química
háblame como pirata
respóndeme en inglés
eso no es lo que pedí
hazlo de nuevo pero mejor
agrega más detalles
cambia el nombre del protagonista
no me acuerdo de esa película
mi celular no carga
mi perro no quiere comer
cuéntame algo interesante
estoy estudiando para el examen de manejo
tengo que leer un libro para mañana
quiero un fondo para mi presentación
guarda los pedidos en un archivo json
agrega un buscador de productos
el menú se ve mal
cambia el icono de la tienda
ordena la lista por precio
haz más rápida la búsqueda
que se pueda cerrar la ventana con escape
usa tabs en vez de espacios
quita el texto de prueba
manda un correo cuando haya un error
agrega un historial de compras
pon una imagen de fondo en el inicio
crea una sección de favoritos
permite archivar tareas
que pida confirmación antes de borrar
traduce los mensajes de error
instala la librería que falta
give me three business ideas
help me pick a gift
write a letter to my grandma
how should I start saving money
make me a biology quiz
give me a chemistry problem
talk like a pirate
answer in Spanish
that is not what I asked
do it again but better
add more detail
my phone will not charge
tell me something interesting
I am studying for my driving test
I need a background for my slides
save the orders to a json file
add a product search
the menu looks broken
sort the list by price
make the search faster
use tabs instead of spaces
email me when there is an error
add a purchase history
put an image behind the title
create a favorites section
let people archive tasks
ask for confirmation before deleting
translate the error messages
install the missing library
rename the main folder
"""


def measure(session, wishes, normal):
    commands, found = session.available_commands(), Counter()
    for line in wishes.strip().splitlines():
        said, _, wanted = line.partition("=")
        if not any(name in commands for name in wanted.split()):
            continue
        text, sure = easy.wish(session, said)
        right = discovery.command(text.strip()) in wanted.split() if text else False
        kind = "nothing" if not text else "asks" if sure else "hint"
        found[kind if right or not text else "wrong " + kind] += 1
        if not right:
            print(f"  {kind} · {said} · {text.strip()}")
    extra, total = Counter(), len(normal.strip().splitlines())
    for said in normal.strip().splitlines():
        text, sure = easy.wish(session, said)
        if text:
            extra["asks" if sure else "hint"] += 1
            print(f"  not wanted · {said} · {text.strip()}{' · asks' * sure}")
    print(f"Wishes {dict(found)} · normal messages {total}, interrupted {dict(extra)}")


def main(model, place="project"):
    easy.ask_model = providers.ask
    chat = place == "chat"
    commands = {
        k: v for k, v in COMMANDS.items() if not chat or k in profiles.CHAT_COMMANDS
    }
    session = SimpleNamespace(
        available_commands=lambda: commands,
        profile=SimpleNamespace(chat=chat),
        model=providers.Model("LM Studio", model),
    )
    start = time.monotonic()
    print("Used to adjust")
    measure(session, USED_WISHES, USED_NORMAL)
    print("Last list")
    measure(session, LAST_WISHES, LAST_NORMAL)
    print(f"{time.monotonic() - start:.0f} s")


if __name__ == "__main__":
    main(*sys.argv[1:])
