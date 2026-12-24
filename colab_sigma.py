"""Modele Colab gratuit : session T4 pilotee par l'API Colab officielle.

Ce module est une facade : l'authentification OAuth et la configuration
Google Cloud vivent dans `colab_oauth.py`, le transport MCP dans
`colab_mcp.py`, et le moteur d'execution dans `colab_moteur.py`.

Sigma cree la session avec l'API Colab (colaboratory.googleapis.com) apres
l'accord de l'utilisateur (OAuth Google), installe llama.cpp et Gemma 4 26B
A4B sur la machine Colab, puis envoie chaque question par le point d'acces
MCP officiel (HTTPS, jeton OAuth). Aucun tunnel public n'est ouvert et aucun
modele n'est telecharge sur le PC.

Le jeton OAuth est range chiffre (DPAPI/ML-KEM comme la cle NVIDIA) dans
`.colab.json` a cote de Sigma. Le mode ne marche pas hors ligne, et la
session gratuite reste soumise aux limites Google (quota, duree, veille).
"""

from __future__ import annotations

import sys
import types

import colab_mcp
import colab_moteur
import colab_oauth

_MODULES = (colab_oauth, colab_mcp, colab_moteur)


# Copie les noms historiques dans le module facade (comme avant le decoupage).
for _module in _MODULES:
    for _name, _valeur in vars(_module).items():
        if not (_name.startswith("__") and _name.endswith("__")):
            globals().setdefault(_name, _valeur)


class _FacadeColab(types.ModuleType):
    """Rend les noms des sous-modules, et renvoie les ecritures vers eux.

    Les tests et le reste du code lisent et remplacent des attributs sur
    `colab_sigma`. Les ecritures doivent atteindre le module qui les utilise.
    """

    def __getattr__(self, name):
        for module in _MODULES:
            if hasattr(module, name):
                return getattr(module, name)
        raise AttributeError(f"module {self.__name__!r} has no attribute {name!r}")

    def __setattr__(self, name, value):
        types.ModuleType.__setattr__(self, name, value)
        if name.startswith("__") and name.endswith("__"):
            return
        for module in _MODULES:
            if hasattr(module, name):
                setattr(module, name, value)

    def __delattr__(self, name):
        types.ModuleType.__delattr__(self, name)
        for module in _MODULES:
            if hasattr(module, name):
                delattr(module, name)
                break


sys.modules[__name__].__class__ = _FacadeColab
