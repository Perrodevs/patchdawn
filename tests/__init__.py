"""Tests never talk to a real model unless they say so."""

import os

from continuum_code.terminal import easy

# The texts under test are the English ones, also on a computer in Spanish.
# The tests of a language choose their own.
os.environ.update(LANG="en_US.UTF-8", LC_ALL="", LC_MESSAGES="")


def _no_model(*args, **options):
    raise ValueError("Tests have no model to judge messages.")


easy.ask_model = _no_model
