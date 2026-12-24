"""Measure how a loaded local model compares statements with quotes.

The quotes are short invented or common facts. Nothing is searched on the web.
"""

import os
import sys
import tempfile

# yes supports, no contradicts, part limits it to a date or condition, other neither.
TUNED = [
    (
        "La Gran Muralla se ve a simple vista desde la Luna",
        "No es posible verla desde la distancia de la Luna",
        "no",
    ),
    (
        "El café causa deshidratación",
        "Moderate coffee consumption does not cause dehydration in habitual drinkers.",
        "part",
    ),
    (
        "El Everest mide 8849 metros",
        "The mountain is 8,611 metres high: K2, second after Everest.",
        "other",
    ),
    (
        "El Everest mide 8849 metros",
        "Everest's height was given as 8,848 m in 1955.",
        "time",
    ),
    (
        "El Everest mide 8849 metros",
        "Mount Everest is 8,849 m tall according to the 2020 survey.",
        "yes",
    ),
    (
        "Borrar el archivo WAL es posible, pero se pierden las transacciones confirmadas sin checkpoint",
        "However, if there is a crash (power loss or hard reboot) you will lose any transactions since the last checkpoint",
        "other",
    ),
    (
        "Borrar el archivo WAL es posible, pero se pierden las transacciones confirmadas sin checkpoint",
        "You can certainly delete the WAL file. You will lose any committed transactions that haven't been checkpointed",
        "yes",
    ),
    (
        "Python 3.13 permite desactivar el GIL",
        "CPython 3.13 has experimental support for running with the global interpreter lock disabled.",
        "yes",
    ),
    (
        "Python permite desactivar el GIL",
        "Python 3.12 always runs with the GIL enabled.",
        "time",
    ),
    (
        "El incendio de 1932 lo causó un rayo",
        "El incendio de 1932 empezó por una vela olvidada en la cocina.",
        "no",
    ),
    (
        "El faro se inauguró en 1880",
        "El faro se encendió por primera vez en 1874.",
        "no",
    ),
    (
        "La miel tiene propiedades antibacterianas",
        "Honey is a natural product with recognized antibacterial and antioxidant properties",
        "yes",
    ),
    (
        "La miel tiene propiedades antibacterianas",
        "Bacteria were cultured on agar plates with honey samples from Peru.",
        "other",
    ),
    (
        "La vitamina C previene el resfriado",
        "Regular vitamin C supplementation did not reduce the incidence of colds in the general population.",
        "no",
    ),
    (
        "La vitamina C previene el resfriado",
        "Vitamin C shortened the duration of colds by 8% in adults.",
        "other",
    ),
]
NEW = [
    (
        "El agua hierve a 100 grados al nivel del mar",
        "At sea level water boils at 100 °C.",
        "yes",
    ),
    (
        "El agua hierve a 100 grados al nivel del mar",
        "En La Paz, a 3600 metros, el agua hierve cerca de 88 grados.",
        "part",
    ),
    (
        "Los murciélagos son ciegos",
        "Contrary to popular belief, bats are not blind and many see well at night.",
        "no",
    ),
    (
        "Los murciélagos son ciegos",
        "Bats are the only mammals capable of true flight.",
        "other",
    ),
    (
        "Git guarda diferencias entre versiones",
        "Git stores snapshots of the whole project, not a list of file differences.",
        "no",
    ),
    (
        "Los pulpos tienen tres corazones",
        "An octopus has three hearts and blue blood.",
        "yes",
    ),
    (
        "Los pulpos tienen tres corazones",
        "Squid have three hearts that pump blood through the gills.",
        "other",
    ),
    (
        "El Titanic se hundió en 1912",
        "The Titanic set sail from Southampton in April 1912.",
        "other",
    ),
    (
        "El Titanic se hundió en 1912",
        "RMS Titanic sank in the early hours of 15 April 1912.",
        "yes",
    ),
    (
        "Redis guarda los datos en disco por defecto",
        "Redis keeps the dataset in memory.",
        "other",
    ),
    (
        "El azúcar provoca hiperactividad en los niños",
        "A meta-analysis found that sugar does not affect the behavior of children.",
        "no",
    ),
    (
        "El azúcar provoca hiperactividad en los niños",
        "Children in the study ate 40 grams of sugar each day.",
        "other",
    ),
    (
        "JavaScript tiene un solo hilo",
        "JavaScript runs on a single thread, using an event loop for concurrency.",
        "yes",
    ),
    (
        "El incendio destruyó la torre",
        "El incendio destruyó la casa del farero. La torre no sufrió daños.",
        "no",
    ),
]
NAMES = {"supports": "yes", "contradicts": "no", "limits": "part"}


def main(model):
    with tempfile.TemporaryDirectory() as home:
        os.environ["CONTINUUM_HOME"] = home
        from continuum_code.core import app, profiles
        from continuum_code.knowledge import evidence
        from continuum_code.models.providers import Model

        session = app.Session(None, profile=profiles.Profile("Companion", "Companion"))
        session.model = Model("LM Studio", model)
        for label, cases in (("Used to adjust", TUNED), ("New", NEW)):
            right = wrong = 0
            for statement, quote, want in cases:
                want = "part" if want == "time" else want
                found = evidence.judge(
                    session, statement, [("Source", quote)], "Spanish"
                )
                got = NAMES[found[0][1]] if found else "other"
                right += got == want
                wrong += got == "yes" and want != "yes"
                if got != want:
                    print(f"  expected {want}, got {got} · {statement} · {quote}")
            print(f"{label} · {right} of {len(cases)} · {wrong} false supports")
        session.store.db.close()


if __name__ == "__main__":
    main(sys.argv[1])
