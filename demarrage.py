"""Animation du logo au demarrage ; les controles tournent ensuite en arriere-plan."""

from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QObject, QPointF, QRectF, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QApplication, QWidget

import apps_controle
import cartes
import journal
import outils
import routeur_gemini
import routeur_nim
import securite
import verificateur
from design import RAYON_L, ombre_portee
from theme import c


FOND = c("#ffffff")
BORD = c("#e3e6ea")
TEXTE = c("#1f1f1f")
DOUX = c("#686b6e")

MARGE = 18
RAYON = RAYON_L
from chemins import DOSSIER_RESSOURCES

DOSSIER = DOSSIER_RESSOURCES
POLICE = "Segoe UI"


@dataclass
class ResultatEtape:
    id: str
    titre: str
    statut: str = "attente"  # "attente", "en_cours", "ok", "echec"
    detail: str = "En attente…"
    critique: bool = False


def construire_etapes(
    cle_nim: str = "",
    quota: routeur_gemini.QuotaGemini | None = None,
    tester_nim_fn: Callable[[str], tuple[bool, str]] | None = None,
) -> list[tuple[str, str, Callable[[], tuple[bool, str]], bool]]:
    """Definit la liste ordonnee des verifications de demarrage."""
    q_obj = quota or routeur_nim.quota_defaut()
    test_nim = tester_nim_fn or routeur_nim.tester_disponibilite_nim

    def _test_maths() -> tuple[bool, str]:
        import maths_numworks  # charge SymPy, hors du chemin de lancement
        import problemes_texte

        ok_m, msg_m = maths_numworks.verifier_integrite()
        if not ok_m:
            return False, msg_m
        if not outils.repondre("2 + 3 * 4"):
            return False, "Échec outil calcul de base"
        ok_p, msg_p = problemes_texte.verifier_integrite()
        if not ok_p:
            return False, msg_p
        if not verificateur.controler("7 × 8 = 58") or verificateur.controler("7 × 8 = 56"):
            return False, "Échec du vérificateur de calculs"
        return True, "Prêt"

    def _test_apps_maps() -> tuple[bool, str]:
        ok_a, msg_a = apps_controle.verifier_integrite()
        if not ok_a:
            return False, msg_a
        ok_c, msg_c = cartes.verifier_integrite()
        if not ok_c:
            return False, msg_c
        return True, "Prêt"

    def _test_quota() -> tuple[bool, str]:
        st = q_obj.etat()
        if not st.disponible:
            return False, st.raison_blocage
        return True, f"{st.rpm_restant}/{st.rpm_limite} min · plafond journalier illimité"

    def _test_nvidia() -> tuple[bool, str]:
        cle = routeur_nim.lire_cle_nim(cle_nim)
        return test_nim(cle)

    return [
        ("maths", "Maths & graphiques", _test_maths, False),
        ("apps_maps", "Apps & Google Maps", _test_apps_maps, False),
        ("quota", "Quota NVIDIA", _test_quota, False),
        ("nvidia", "Accès NVIDIA", _test_nvidia, False),
    ]


def executer_diagnostics(
    cle_nim: str = "",
    quota: routeur_gemini.QuotaGemini | None = None,
    tester_nim_fn: Callable[[str], tuple[bool, str]] | None = None,
) -> list[ResultatEtape]:
    """Execute tous les tests de maniere synchrone (pratique pour les tests unitaires)."""
    resultats: list[ResultatEtape] = []
    for eid, titre, fn, critique in construire_etapes(cle_nim, quota, tester_nim_fn):
        try:
            ok, detail = fn()
        except Exception as exc:
            ok, detail = False, f"Exception : {exc}"
        resultats.append(
            ResultatEtape(
                id=eid,
                titre=titre,
                statut="ok" if ok else "echec",
                detail=detail,
                critique=critique,
            )
        )
    return resultats


class Diagnostics(QObject):
    """Controles de demarrage dans un fil a part : la fenetre ne les attend pas."""

    termine = Signal(list)

    def __init__(self, quota: routeur_gemini.QuotaGemini | None = None, parent=None):
        super().__init__(parent)
        self.quota = quota or routeur_nim.quota_defaut()
        self.reglages = QSettings("Sigma", "barre")

    def lancer(self):
        cle = securite.reveler(str(self.reglages.value("nim_api_key", "") or ""))

        def travail():
            resultats = executer_diagnostics(cle, self.quota)
            try:
                self.termine.emit(resultats)
            except RuntimeError as exc:  # Sigma s'est ferme pendant les controles
                journal.exception("demarrage_controles", exc)

        threading.Thread(target=travail, daemon=True).start()


def _borne(x: float) -> float:
    return max(0.0, min(1.0, x))


def _sortie(x: float) -> float:
    """Arrivee tres amortie (ease-out quintique), sans rebond."""
    return 1 - (1 - _borne(x)) ** 5


def _fondu(x: float) -> float:
    """Depart et arrivee doux (smootherstep)."""
    x = _borne(x)
    return x * x * x * (x * (x * 6 - 15) + 10)


class EcranDemarrage(QWidget):
    """Le Sigma se trace d'un seul geste, l'etoile eclot, puis le nom apparait."""

    termine = Signal()

    DUREE = 1.8  # secondes, sortie comprise
    SORTIE = 0.26
    LARGEUR, HAUTEUR = 280, 280
    LOGO = 112
    # reperes dans logo.png (ramene a 1 x 1) : l'etoile, puis le trait du Sigma
    ETOILE = QRectF(0.645, 0.320, 0.325, 0.360)
    EPAISSEUR = 0.30  # du pinceau qui devoile : plus large que le trait du logo

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("Sigma")
        self.setAccessibleName("Sigma")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(self.LARGEUR, self.HAUTEUR)
        ecran = QApplication.primaryScreen().availableGeometry()
        self.move(ecran.center().x() - self.LARGEUR // 2, ecran.center().y() - self.HAUTEUR // 2)

        self.densite = self.devicePixelRatioF() or 1.0
        cote = int(math.ceil(self.LOGO * self.densite))
        self.logo = QPixmap(str(DOSSIER / "logo.png"))
        if not self.logo.isNull():
            self.logo = self.logo.scaled(cote, cote, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.trait = self._trait_du_sigma()
        self.t = 0.0
        self._debut = 0.0
        self._fini = False
        self.minuteur = QTimer(self, interval=8, timeout=self._animer)
        self.minuteur.setTimerType(Qt.PreciseTimer)

    @staticmethod
    def _trait_du_sigma() -> QPainterPath:
        """Ligne mediane du Sigma, du crochet du haut a celui du bas (repere 1 x 1)."""
        trait = QPainterPath(QPointF(0.795, 0.29))
        trait.lineTo(0.795, 0.19)
        trait.quadTo(0.795, 0.10, 0.69, 0.10)
        trait.lineTo(0.19, 0.10)
        trait.lineTo(0.53, 0.50)
        trait.lineTo(0.19, 0.90)
        trait.lineTo(0.69, 0.90)
        trait.quadTo(0.795, 0.90, 0.795, 0.71)
        return trait

    def lancer(self):
        self._debut = time.monotonic()
        self.show()
        self.minuteur.start()

    def _animer(self):
        self.t = time.monotonic() - self._debut
        self.setWindowOpacity(1 - self._depart())
        self.update()
        if self.t >= self.DUREE:
            self.terminer()

    def _depart(self) -> float:
        return _fondu((self.t - (self.DUREE - self.SORTIE)) / self.SORTIE)

    def terminer(self):
        if self._fini:
            return
        self._fini = True
        self.minuteur.stop()
        self.close()
        self.termine.emit()

    def mousePressEvent(self, _):
        self.terminer()  # un clic passe l'animation

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        entree = _sortie(self.t / 0.45)
        echelle = 0.94 + 0.06 * entree + 0.02 * self._depart()
        p.translate(self.width() / 2, self.height() / 2)
        p.scale(echelle, echelle)
        p.translate(-self.width() / 2, -self.height() / 2)
        r = QRectF(self.rect()).adjusted(MARGE, MARGE, -MARGE, -MARGE)
        p.setOpacity(entree)
        p.setPen(Qt.NoPen)
        ombre_portee(p, r, RAYON)
        p.setBrush(QColor(FOND))
        p.setPen(QPen(QColor(BORD), 1))
        p.drawRoundedRect(r, RAYON, RAYON)

        cadre = QRectF(0, 0, self.LOGO, self.LOGO)
        cadre.moveCenter(QPointF(r.center().x(), r.center().y() - 18))
        if not self.logo.isNull():
            self._sigma(p, cadre)
            self._etoile(p, cadre)
        self._nom(p, r)

    def _zone_etoile(self, cadre: QRectF) -> QRectF:
        e, c_ = self.ETOILE, cadre
        return QRectF(
            c_.x() + e.x() * c_.width(),
            c_.y() + e.y() * c_.height(),
            e.width() * c_.width(),
            e.height() * c_.height(),
        )

    def _sigma(self, p, cadre):
        """Devoile le logo le long du trait, sur un calque a part (bords nets)."""
        avance = _fondu((self.t - 0.12) / 0.92)
        if avance <= 0:
            return
        cote = int(math.ceil(self.LOGO * self.densite))
        calque = QImage(cote, cote, QImage.Format_ARGB32_Premultiplied)
        calque.fill(Qt.transparent)
        q = QPainter(calque)
        q.setRenderHint(QPainter.Antialiasing)
        q.setRenderHint(QPainter.SmoothPixmapTransform)
        if avance < 1:
            longueur = self.trait.length()
            trace = QPainterPath(self.trait.pointAtPercent(0))
            pas = 96
            for i in range(1, pas + 1):
                fraction = self.trait.percentAtLength(longueur * avance * i / pas)
                trace.lineTo(self.trait.pointAtPercent(fraction))
            q.save()
            q.scale(cote, cote)
            q.strokePath(
                trace, QPen(Qt.black, self.EPAISSEUR, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            )
            q.restore()
            q.setCompositionMode(QPainter.CompositionMode_SourceIn)
        q.drawPixmap(QRectF(0, 0, cote, cote), self.logo, QRectF(self.logo.rect()))
        q.setCompositionMode(QPainter.CompositionMode_Clear)
        q.fillRect(self._zone_etoile(QRectF(0, 0, cote, cote)), Qt.black)
        q.end()
        p.drawImage(cadre, calque)

    def _etoile(self, p, cadre):
        eclot = (self.t - 0.86) / 0.6
        if eclot <= 0:
            return
        zone = self._zone_etoile(cadre)
        # halo tres leger, une seule fois, pour accompagner l'eclosion
        onde = _borne(eclot * 1.15)
        halo = QColor(
            self.logo.toImage()
            .pixelColor(self._zone_etoile(QRectF(self.logo.rect())).center().toPoint())
            .rgb()
        )
        halo.setAlphaF(0.20 * math.sin(math.pi * onde))
        degrade = QRadialGradient(zone.center(), zone.width())
        degrade.setColorAt(0, halo)
        halo.setAlphaF(0)
        degrade.setColorAt(1, halo)
        p.setPen(Qt.NoPen)
        p.setBrush(degrade)
        p.drawEllipse(zone.center(), zone.width(), zone.width())

        taille = 0.5 + 0.5 * _sortie(eclot)
        p.save()
        p.setOpacity(_sortie(eclot * 1.6))
        p.translate(zone.center())
        p.rotate(-60 * (1 - _sortie(eclot)))
        p.scale(taille, taille)
        p.drawPixmap(
            QRectF(-zone.width() / 2, -zone.height() / 2, zone.width(), zone.height()),
            self.logo,
            self._zone_etoile(QRectF(self.logo.rect())),
        )
        p.restore()

    def _nom(self, p, r):
        apparition = _sortie((self.t - 0.82) / 0.55)
        if apparition <= 0:
            return
        police = QFont(POLICE)
        police.setPixelSize(19)
        police.setWeight(QFont.Medium)
        police.setLetterSpacing(QFont.AbsoluteSpacing, 0.5 + 3 * (1 - apparition))
        p.setFont(police)
        p.setPen(QColor(TEXTE))
        p.setOpacity(apparition)
        haut = r.bottom() - 56 + 6 * (1 - apparition)
        p.drawText(QRectF(r.left(), haut, r.width(), 32), Qt.AlignCenter, "Sigma")
