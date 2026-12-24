"""Suite de tests automatises pour Sigma Assistant (headless / sans effet de bord).

Les tests vivent maintenant dans le paquet `tests/`. Ce fichier reste le point
d'entree historique : il recharge toutes les suites et les tests v004/v005.
"""

from __future__ import annotations
import journal

from tests.commun import *  # noqa: E402,F401,F403
from tests.commun import _Isole, _pomper, charger_sigma_module  # noqa: E402,F401

from tests.test_i18n import *  # noqa: E402,F401,F403
from tests.test_observabilite import *  # noqa: E402,F401,F403
from tests.test_typage import *  # noqa: E402,F401,F403
from tests.test_eval import *  # noqa: E402,F401,F403
from tests.test_cascade import *  # noqa: E402,F401,F403
from tests.test_memoire_hybride import *  # noqa: E402,F401,F403
from tests.test_permissions import *  # noqa: E402,F401,F403
from tests.test_resilience import *  # noqa: E402,F401,F403
from tests.test_release_pipeline import *  # noqa: E402,F401,F403
from tests.test_maths import *  # noqa: E402,F401,F403
from tests.test_securite import *  # noqa: E402,F401,F403
from tests.test_routage import *  # noqa: E402,F401,F403
from tests.test_outils import *  # noqa: E402,F401,F403
from tests.test_documents import *  # noqa: E402,F401,F403
from tests.test_modes import *  # noqa: E402,F401,F403
from tests.test_ui import *  # noqa: E402,F401,F403
from tests.test_divers import *  # noqa: E402,F401,F403


try:
    from tests_v004 import *  # noqa: E402,F401,F403
    import tests_v004  # noqa: E402,F401

    globals().update(
        {
            k: v
            for k, v in vars(tests_v004).items()
            if isinstance(v, type) and issubclass(v, unittest.TestCase)
        }
    )
except Exception as exc:  # pragma: no cover
    journal.exception("tests_assistant_v004", exc)
try:
    from tests_v005 import *  # noqa: E402,F401,F403
    import tests_v005  # noqa: E402,F401

    globals().update(
        {
            k: v
            for k, v in vars(tests_v005).items()
            if isinstance(v, type) and issubclass(v, unittest.TestCase)
        }
    )
except Exception as exc:  # pragma: no cover
    journal.exception("tests_assistant_v005", exc)


if __name__ == "__main__":
    unittest.main(verbosity=2)
