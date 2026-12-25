"""Rendu de la barre, de la carte de reponse et de l'ecran d'ecoute."""

import langue
import math
import time
from PySide6.QtCore import (
    QPointF,
    QRectF,
    Qt,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QPainter,
    QPen,
)
from design import (
    RAYON_BARRE,
    anneau_focus,
    ombre_portee,
)
from interface import (
    BLEU,
    DOUX,
    FOND,
    GRIS,
    H_BARRE,
    H_ECOUTE,
    LARGEUR,
    MARGE,
    POLICE,
    RAYON,
    RAYON_PUCE,
    aurore,
    contour,
    degrade_google,
    halo,
    trame_image,
    trois_points,
)
from pathlib import (
    Path,
)


class Peinture:
    """Mixin de Sigma."""

    def _peindre_ecoute(self, p):
        cadre = QRectF(MARGE, MARGE, LARGEUR, H_ECOUTE)
        self.carte(p, cadre, RAYON)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#08090b"))  # toujours sombre, meme en theme clair
        p.drawRoundedRect(cadre, RAYON, RAYON)
        aurore(p, cadre, RAYON, self.phase, self._volume * (0 if self.voix.en_pause else 1))
        if self.voix.en_pause:
            p.setBrush(QColor(8, 9, 11, 140))
            p.drawRoundedRect(cadre, RAYON, RAYON)
        police = QFont(POLICE)
        police.setPixelSize(18)
        police.setWeight(QFont.DemiBold)
        p.setFont(police)
        titre = QRectF(MARGE, MARGE + 18, LARGEUR, 28)
        large = p.fontMetrics().horizontalAdvance("Sigma")
        if not self.logo.isNull():
            p.drawPixmap(
                QRectF(titre.center().x() - large / 2 - 28, titre.top() + 4, 20, 20),
                self.logo,
                QRectF(self.logo.rect()),
            )
        p.setPen(QPen(degrade_google(QRectF(titre.center().x() - large / 2, 0, large * 2, 1)), 1))
        p.drawText(titre, Qt.AlignCenter, "Sigma")
        haut = MARGE + 60
        joint = (
            self.document.nom if self.document is not None else self.image_nom if self.image else ""
        )
        if joint:  # fichier joint, comme une carte
            police.setPixelSize(13)
            police.setWeight(QFont.Medium)
            p.setFont(police)
            nom = p.fontMetrics().elidedText(joint, Qt.ElideMiddle, 250)
            largeur = max(130, p.fontMetrics().horizontalAdvance(nom) + 32)
            puce = QRectF(MARGE + (LARGEUR - largeur) / 2, haut, largeur, 52)
            p.setPen(QPen(QColor(255, 255, 255, 30), 1))
            p.setBrush(QColor("#1e1f22"))
            p.drawRoundedRect(puce, 16, 16)
            p.setPen(QColor("#e3e3e3"))
            p.drawText(puce.adjusted(16, 7, -16, -25), Qt.AlignVCenter, nom)
            genre = Path(joint).suffix.lstrip(".").upper()[:4] or "?"
            police.setPixelSize(10)
            police.setWeight(QFont.Bold)
            p.setFont(police)
            badge = QRectF(
                puce.left() + 16,
                puce.bottom() - 22,
                p.fontMetrics().horizontalAdvance(genre) + 10,
                15,
            )
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#d93025" if genre == "PDF" else "#1a73e8"))
            p.drawRoundedRect(badge, 4, 4)
            p.setPen(QColor("#ffffff"))
            p.drawText(badge, Qt.AlignCenter, genre)
            haut += 62
        police.setPixelSize(19)
        police.setWeight(QFont.Normal)
        p.setFont(police)
        dicte = self.champ.text().strip()
        texte = dicte or langue.t("En pause" if self.voix.en_pause else "Écoute… parle maintenant")
        if len(texte) > 150:  # on montre la fin de la dictee
            texte = "…" + texte[-150:]
        p.setPen(QColor("#e8eaed" if dicte else "#aeb1b6"))
        p.drawText(
            QRectF(MARGE + 40, haut, LARGEUR - 80, 96),
            Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap,
            texte,
        )
        police.setPixelSize(12)
        p.setFont(police)
        p.setPen(QColor("#ffffff"))
        for bouton, libelle in (
            (self.b_pause, "Reprendre" if self.voix.en_pause else "Pause"),
            (self.b_fin, "Terminer"),
        ):
            g = bouton.geometry()
            p.drawText(
                QRectF(g.center().x() - 50, g.bottom() + 6, 100, 18),
                Qt.AlignCenter,
                langue.t(libelle),
            )

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if self.en_ecoute():
            p.setOpacity(self._apparition)
            self._peindre_ecoute(p)
            return
        yb = self.height() - MARGE - self.h_barre
        for pastille in (self.p_document, self.p_skill):
            if not pastille.isHidden():
                self.carte(p, QRectF(pastille.geometry()), RAYON_PUCE)
        if self.ouvert:
            p.setOpacity(self._apparition)
            cadre_reponse = QRectF(MARGE, MARGE, LARGEUR, self.h_reponse)
            self.carte(p, cadre_reponse, RAYON)
            if self.busy:  # trait de chargement aux couleurs Google
                p.setPen(Qt.NoPen)
                trait = QRectF(MARGE + 40, cadre_reponse.bottom() - 5, LARGEUR - 80, 3)
                p.setBrush(degrade_google(trait, self.phase))
                p.drawRoundedRect(trait, 1.5, 1.5)
            # le texte d'etat prend la place que laissent les boutons
            if self.statut and self.b_voir.isHidden():
                f = QFont(POLICE)
                f.setPixelSize(12)
                p.setFont(f)
                p.setPen(QColor(DOUX))
                # centré entre le dernier bouton à gauche (Réessayer / Étapes) et Lire
                a_gauche = [
                    b
                    for b in (self.b_copier, self.b_nouveau, self.b_refaire, self.b_etapes)
                    if not b.isHidden()
                ]
                gauche = max((b.geometry().right() for b in a_gauche), default=MARGE + 16) + 1
                droite = (
                    self.b_lire.geometry().left() - 1
                    if not self.b_lire.isHidden()
                    else MARGE + LARGEUR - 16
                )
                zone = QRectF(gauche, MARGE + self.h_reponse - 52, max(0, droite - gauche), 36)
                pastille = self.pastille_mode()
                if pastille and zone.width() >= 150:
                    larg = p.fontMetrics().horizontalAdvance(pastille) + 18
                    cadre = QRectF(zone.left(), zone.center().y() - 11, larg, 22)
                    p.save()
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(GRIS))
                    p.drawRoundedRect(cadre, 11, 11)
                    p.setPen(QColor(DOUX))
                    p.drawText(cadre, Qt.AlignCenter, pastille)
                    p.restore()
                    zone = QRectF(
                        zone.left() + larg + 8, zone.top(), zone.width() - larg - 8, zone.height()
                    )
                if zone.width() >= 60:
                    p.drawText(
                        zone,
                        Qt.AlignCenter | Qt.AlignVCenter,
                        p.fontMetrics().elidedText(
                            self.statut, Qt.ElideRight, int(zone.width()) - 8
                        ),
                    )
        if self.ouvert and self.busy and self._image_en_cours:
            cote = min(self.h_reponse - 84, LARGEUR - 40)
            cadre_image = QRectF(MARGE + (LARGEUR - cote) / 2, MARGE + 20, cote, cote)
            trame_image(p, cadre_image, self.phase, time.monotonic() - self._image_debut)
        elif self.ouvert and self.busy and not self.recu:
            trois_points(p, QPointF(MARGE + 34, MARGE + 36), self.phase)
        p.setOpacity(1.0)
        # barre de saisie
        ecoute = self.voix.ecoute
        force = 0.0  # halo anime reserve a l'activite (reponse, dictee)
        if ecoute or self.busy:
            force = 0.85 + 0.15 * math.sin(self.phase * 2)
        cadre_barre = QRectF(MARGE, yb, LARGEUR, self.h_barre)
        self.carte(p, cadre_barre, RAYON_BARRE, force)
        if not force and self.champ.hasFocus():
            anneau_focus(p, cadre_barre, RAYON_BARRE, BLEU)
        p.setPen(Qt.NoPen)  # poignee : la barre se deplace a la souris
        p.setBrush(QColor(128, 134, 139, 80))
        p.drawRoundedRect(QRectF(cadre_barre.center().x() - 18, yb + 7, 36, 4), 2, 2)
        t = 38.0
        if self.busy:
            t *= 0.88 + 0.12 * math.cos(self.phase)
        centre = QPointF(MARGE + 41, yb + self.h_barre - H_BARRE / 2)
        if not self.logo.isNull():
            cote = int(math.ceil(38 * (self.devicePixelRatioF() or 1.0)))
            if self._logo_lisse is None or self._logo_cote != cote:
                self._logo_lisse = self.logo.scaled(
                    cote, cote, Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
                self._logo_cote = cote
            p.drawPixmap(
                QRectF(centre.x() - t / 2, centre.y() - t / 2, t, t),
                self._logo_lisse,
                QRectF(self._logo_lisse.rect()),
            )

    def carte(self, p, r, rayon, force_halo=0.0):
        ombre_portee(p, r, rayon)
        if force_halo:
            halo(p, r, rayon, self.phase, force_halo)
        p.setBrush(QColor(FOND))
        p.setPen(QPen(contour(), 1))
        p.drawRoundedRect(r, rayon, rayon)

    def pulser(self):
        self.phase += 0.11
        self.update()

    def _animer_ecoute(self):
        if not self.voix.en_pause:
            self.phase += 0.07
            cible = min(1.0, self.voix.volume / 1200)
            self._volume += (cible - self._volume) * 0.25
        self.update()
