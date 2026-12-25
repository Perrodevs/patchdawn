"""Tests never talk to a real model unless they say so."""

from continuum_code.terminal import easy


def _no_model(*args, **options):
    raise ValueError("Tests have no model to judge messages.")


easy.ask_model = _no_model
