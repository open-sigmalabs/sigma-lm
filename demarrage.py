"""Animation de demarrage et tests automatiques d'integrite, quota et acces NVIDIA."""
from __future__ import annotations

import math
import queue
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import apps_controle
import cartes
import maths_numworks
import outils
import problemes_texte
import routeur_gemini
import routeur_nim
import securite
import verificateur
from theme import c


FOND = c("#ffffff")
BORD = c("#e3e6ea")
TEXTE = c("#1f1f1f")
DOUX = c("#686b6e")
GRIS = c("#f0f2f5")
GRIS_SURVOL = c("#e2e6ec")
BLEU = c("#3a6fd8")
VERT = c("#137333")
ROUGE = c("#b3261e")

MARGE = 18
RAYON = 36
from chemins import DOSSIER_RESSOURCES

DOSSIER = DOSSIER_RESSOURCES
POLICE = "Google Sans"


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


class _BarreProgression(QWidget):
    """Ligne de progression fine et fluide dans l'esprit Sigma."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.valeur = 0.0
        self.cible = 0.0
        self.erreur = False
        self.setFixedHeight(3)

    def definir_cible(self, v: float, erreur: bool = False):
        self.cible = max(0.0, min(1.0, v))
        self.erreur = erreur

    def avancer(self):
        self.valeur += (self.cible - self.valeur) * 0.22
        if abs(self.cible - self.valeur) < 0.004:
            self.valeur = self.cible
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(GRIS))
        p.drawRoundedRect(r, 1.5, 1.5)
        if self.valeur > 0.005:
            w = max(4.0, r.width() * self.valeur)
            p.setBrush(QColor(ROUGE if self.erreur else BLEU))
            p.drawRoundedRect(QRectF(0, 0, w, r.height()), 1.5, 1.5)


class _PastilleEtape(QWidget):
    """Ligne epuree : indicateur minimaliste + nom a gauche + etat a droite."""

    def __init__(self, titre: str, parent=None):
        super().__init__(parent)
        self.titre = titre
        self.statut = "attente"
        self.detail = "En attente"
        self.phase = 0.0
        self.setFixedHeight(28)

    def maj(self, statut: str, detail: str):
        self.statut = statut
        self.detail = detail
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        cx, cy = 10.0, r.center().y()

        if self.statut == "attente":
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(DOUX))
            p.setOpacity(0.35)
            p.drawEllipse(QPointF(cx, cy), 3.5, 3.5)
            p.setOpacity(1.0)
        elif self.statut == "en_cours":
            p.setPen(Qt.NoPen)
            rayon = 4.5 + 1.3 * math.sin(self.phase * 2.2)
            p.setBrush(QColor(BLEU))
            p.drawEllipse(QPointF(cx, cy), rayon, rayon)
        elif self.statut == "ok":
            p.setPen(QPen(QColor(VERT), 2.1, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            path = QPainterPath(QPointF(cx - 4.5, cy + 0.5))
            path.lineTo(cx - 1.2, cy + 3.8)
            path.lineTo(cx + 5.0, cy - 3.5)
            p.drawPath(path)
        else:
            p.setPen(QPen(QColor(ROUGE), 2.1, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(cx - 3.8, cy - 3.8), QPointF(cx + 3.8, cy + 3.8))
            p.drawLine(QPointF(cx + 3.8, cy - 3.8), QPointF(cx - 3.8, cy + 3.8))

        f_titre = QFont(POLICE)
        f_titre.setPixelSize(13)
        p.setFont(f_titre)
        p.setPen(QColor(TEXTE))
        p.drawText(QRectF(26, 0, 175, r.height()), Qt.AlignVCenter | Qt.AlignLeft, self.titre)

        f_det = QFont(POLICE)
        f_det.setPixelSize(12)
        p.setFont(f_det)
        p.setPen(QColor(ROUGE if self.statut == "echec" else DOUX))
        p.drawText(
            QRectF(204, 0, r.width() - 208, r.height()),
            Qt.AlignVCenter | Qt.AlignRight,
            self.detail,
        )


class EcranDemarrage(QWidget):
    """Ecran anime au lancement, fidele au design carte/pilule de Sigma."""

    termine = Signal(list)

    def __init__(self, quota: routeur_gemini.QuotaGemini | None = None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("Sigma")

        self.quota = quota or routeur_nim.quota_defaut()
        self.reglages = QSettings("Sigma", "barre")
        self.logo = QPixmap(str(DOSSIER / "logo.png"))
        self._logo_lisse = None
        self._logo_cote = 0
        self.phase = 0.0
        self.file: queue.Queue = queue.Queue()
        self.resultats: list[ResultatEtape] = []
        self.widgets_etapes: list[_PastilleEtape] = []
        self._lignes_etapes: list[tuple[str, str, Callable[[], tuple[bool, str]], bool]] = []
        self._en_cours = False

        self.setFixedSize(470, 290)
        ecran = QApplication.primaryScreen().availableGeometry()
        self.move(
            ecran.center().x() - self.width() // 2,
            ecran.center().y() - self.height() // 2,
        )

        racine = QVBoxLayout(self)
        racine.setContentsMargins(MARGE + 26, MARGE + 20, MARGE + 26, MARGE + 20)
        racine.setSpacing(10)

        racine.addSpacing(50)

        self.barre = _BarreProgression(self)
        racine.addWidget(self.barre)

        self.conteneur_etapes = QVBoxLayout()
        self.conteneur_etapes.setSpacing(4)
        racine.addLayout(self.conteneur_etapes)

        self.msg_etat = QLabel("", self)
        self.msg_etat.setWordWrap(True)
        self.msg_etat.setStyleSheet(f"color: {DOUX}; font-size: 12px; background: transparent;")
        racine.addWidget(self.msg_etat)

        racine.addStretch(1)

        boutons = QHBoxLayout()
        boutons.setSpacing(8)
        self.b_reessayer = QPushButton("Réessayer", self)
        self.b_cle = QPushButton("Clé NVIDIA…", self)
        self.b_continuer = QPushButton("Mode local", self)

        # bouton a contour (secondaire) et bouton plein (principal), focus clavier visible
        style_btn = c(
            "QPushButton { background: #ffffff; color: #1f1f1f; border: 1px solid #d5d9de; "
            "border-radius: 18px; padding: 8px 16px; font-size: 13px; font-weight: 600; }"
            "QPushButton:hover { background: #f1f4f9; }"
            "QPushButton:focus { border: 2px solid #3a6fd8; padding: 7px 15px; }"
        )
        style_pri = c(
            "QPushButton { background: #3a6fd8; color: #ffffff; border: 1px solid #3a6fd8; "
            "border-radius: 18px; padding: 8px 16px; font-size: 13px; font-weight: 600; }"
            "QPushButton:hover { background: #2f5fc0; border-color: #2f5fc0; }"
            "QPushButton:focus { border: 2px solid #1f4fb4; padding: 7px 15px; }"
        )
        self.b_reessayer.setStyleSheet(style_btn)
        self.b_cle.setStyleSheet(style_btn)
        self.b_continuer.setStyleSheet(style_pri)
        for b in (self.b_reessayer, self.b_cle, self.b_continuer):
            b.setCursor(Qt.PointingHandCursor)
            b.hide()
            boutons.addWidget(b)
        boutons.addStretch(1)
        racine.addLayout(boutons)

        self.b_reessayer.clicked.connect(self.lancer_tests)
        self.b_cle.clicked.connect(self.configurer_cle)
        self.b_continuer.clicked.connect(self._valider_sortie)

        self.timer_anim = QTimer(self, interval=24, timeout=self._animer)
        self.timer_file = QTimer(self, interval=40, timeout=self._lire_file)
        self.timer_anim.start()

    def _construire_widgets(self):
        while self.widgets_etapes:
            w = self.widgets_etapes.pop()
            self.conteneur_etapes.removeWidget(w)
            w.deleteLater()

        cle_reglage = securite.reveler(str(self.reglages.value("nim_api_key", "") or ""))
        self._lignes_etapes = construire_etapes(cle_reglage, self.quota)
        self.resultats = [
            ResultatEtape(eid, titre) for eid, titre, _, _ in self._lignes_etapes
        ]
        for _, titre, _, _ in self._lignes_etapes:
            pastille = _PastilleEtape(titre, self)
            self.widgets_etapes.append(pastille)
            self.conteneur_etapes.addWidget(pastille)

    def lancer_tests(self):
        if self._en_cours:
            return
        self._en_cours = True
        self.b_reessayer.hide()
        self.b_cle.hide()
        self.b_continuer.hide()
        self.msg_etat.setText("")
        self.setFixedSize(470, 290)
        self.barre.definir_cible(0.08, erreur=False)
        self._construire_widgets()
        self.file = queue.Queue()
        self.timer_file.start()

        etapes = list(self._lignes_etapes)

        def _worker():
            import time

            total = len(etapes)
            for idx, (_eid, _titre, fn, _crit) in enumerate(etapes):
                self.file.put(("etat", idx, "en_cours", "Vérification…", (idx + 0.35) / total))
                time.sleep(0.14)
                try:
                    ok, detail = fn()
                except Exception as exc:
                    ok, detail = False, f"Erreur : {exc}"
                self.file.put(
                    ("etat", idx, "ok" if ok else "echec", detail, (idx + 1) / total)
                )
            self.file.put(("fini",))

        threading.Thread(target=_worker, daemon=True).start()

    def _lire_file(self):
        while not self.file.empty():
            item = self.file.get()
            if item[0] == "etat":
                _, idx, statut, detail, prog = item
                if 0 <= idx < len(self.widgets_etapes):
                    self.resultats[idx].statut = statut
                    self.resultats[idx].detail = detail
                    self.widgets_etapes[idx].maj(statut, detail)
                    a_echec = any(r.statut == "echec" for r in self.resultats)
                    self.barre.definir_cible(prog, erreur=a_echec)
            elif item[0] == "fini":
                self._en_cours = False
                self.timer_file.stop()
                self._fin_diagnostics()

    def _fin_diagnostics(self):
        echecs = [r for r in self.resultats if r.statut != "ok"]
        if not echecs:
            QTimer.singleShot(450, self._valider_sortie)
            return

        self.setFixedSize(470, 340)
        self.msg_etat.setText("Certains contrôles ont échoué. Tu peux réessayer ou continuer en mode local.")
        self.b_reessayer.show()
        self.b_cle.show()
        self.b_continuer.show()

    def configurer_cle(self):
        from fenetre_dialogue import DialogueCle
        self._dialogue_cle = DialogueCle(self, apres=self.lancer_tests)
        self._dialogue_cle.show()
        self._dialogue_cle.raise_()
        self._dialogue_cle.activateWindow()

    def _valider_sortie(self):
        self.timer_anim.stop()
        self.termine.emit(self.resultats)
        self.close()

    def _animer(self):
        self.phase += 0.1
        self.barre.avancer()
        for w in self.widgets_etapes:
            if w.statut == "en_cours":
                w.phase = self.phase
                w.update()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(MARGE, MARGE, -MARGE, -MARGE)
        p.setPen(Qt.NoPen)
        for i in range(12, 0, -1):
            p.setBrush(QColor(20, 30, 60, 3))
            p.drawRoundedRect(r.adjusted(-i, -i + 4, i, i + 4), RAYON + i, RAYON + i)
        p.setBrush(QColor(FOND))
        p.setPen(QPen(QColor(BORD), 1))
        p.drawRoundedRect(r, RAYON, RAYON)

        t = 36.0 * (0.9 + 0.1 * math.cos(self.phase))
        cx, cy = r.left() + 40, r.top() + 36
        if not self.logo.isNull():
            cote = int(math.ceil(38 * (self.devicePixelRatioF() or 1.0)))
            if self._logo_lisse is None or self._logo_cote != cote:
                self._logo_lisse = self.logo.scaled(
                    cote, cote, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self._logo_cote = cote
            p.drawPixmap(QRectF(cx - t / 2, cy - t / 2, t, t),
                         self._logo_lisse, QRectF(self._logo_lisse.rect()))

        f1 = QFont(POLICE)
        f1.setPixelSize(17)
        f1.setBold(True)
        p.setFont(f1)
        p.setPen(QColor(TEXTE))
        p.drawText(QRectF(r.left() + 68, r.top() + 20, r.width() - 90, 32), Qt.AlignVCenter, "Sigma")
