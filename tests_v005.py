"""Tests de la version 0.0.5 (finitions du design, tests d'attaque, voix locale).

Les classes vivent dans le paquet `tests/` ; ce fichier garde le point d'entree
historique (`tests_assistant.py` le charge).
"""

from __future__ import annotations

from tests.v005_commun import *  # noqa: E402,F401,F403
from tests.v005_commun import _ICI, _sous_processus  # noqa: E402,F401

from tests.test_design_v005 import *  # noqa: E402,F401,F403
from tests.test_voix import *  # noqa: E402,F401,F403
from tests.test_maj_v005 import *  # noqa: E402,F401,F403
from tests.test_colab import *  # noqa: E402,F401,F403


if __name__ == "__main__":
    unittest.main(verbosity=2)
