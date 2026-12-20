# Sigma keeps only English and French Qt translations in the frozen exe.
from PyInstaller.utils.hooks.qt import add_qt6_dependencies

hiddenimports, binaries, datas = add_qt6_dependencies(__file__)


def _keep(source):
    name = str(source).lower().replace('\\', '/').rsplit('/', 1)[-1]
    return not name.endswith('.qm') or name.endswith(('_en.qm', '_fr.qm'))


datas = [entry for entry in datas if _keep(entry[0])]
