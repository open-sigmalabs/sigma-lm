"""Pieces jointes, skills, capture et envoi : mixin de barre_envoi."""

import base64
import capture
import documents
import skills
from PySide6.QtCore import (
    QTimer,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
)
from config import (
    systeme as systeme_config,
)
from interface import (
    DOUX,
)
from pathlib import (
    Path,
)


class Pieces:
    """Pieces jointes, skills, capture et envoi."""

    def importer_fichier(self):
        """Un seul bouton : importe une image (png, jpg, webp, gif) ou un document."""
        if self.busy:
            return False
        chemin, _ = QFileDialog.getOpenFileName(
            self,
            "Importer une image ou un document",
            "",
            "Images et documents (*.png *.jpg *.jpeg *.webp *.gif *.txt *.md *.pdf *.docx);;"
            "Images (*.png *.jpg *.jpeg *.webp *.gif);;"
            "Documents (*.txt *.md *.pdf *.docx)",
        )
        if not chemin:
            return False
        return self.importer_chemin(chemin)

    def importer_chemin(self, chemin):
        """Dirige le fichier importe vers l'image ou le document selon son extension."""
        extension = Path(chemin).suffix.lower()
        if extension in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
            return self.attacher_image(chemin)
        if extension in (".txt", ".md", ".pdf", ".docx"):
            return self.attacher_document(chemin)
        self.afficher("Document refusé : format non pris en charge.", statut="Document refusé")
        return False

    def joindre_image(self):
        """Joint une image : seul le modele vision de NVIDIA peut la lire."""
        if self.busy:
            return
        chemin, _ = QFileDialog.getOpenFileName(
            self, "Joindre une image", "", "Images (*.png *.jpg *.jpeg *.webp *.gif)"
        )
        if chemin:
            self.attacher_image(chemin)

    def attacher_image(self, chemin):
        try:
            octets = Path(chemin).read_bytes()
        except OSError as exc:
            self.afficher(f"Image illisible : {exc}", statut="Image refusée")
            return False
        if len(octets) > 8 * 1024 * 1024:
            self.afficher("Image trop lourde (8 Mo maximum).", statut="Image refusée")
            return False
        extension = Path(chemin).suffix.lower().lstrip(".") or "png"
        type_mime = "jpeg" if extension in ("jpg", "jpeg") else extension
        self.image = f"data:image/{type_mime};base64," + base64.b64encode(octets).decode("ascii")
        self.image_nom = Path(chemin).name
        self.document = None  # une seule piece jointe a la fois
        self.etat_bouton()
        self.afficher(
            f"Image jointe : **{self.image_nom}**", DOUX, statut="Image prête · appuie sur Entrée"
        )
        return True

    def joindre_document(self):
        """Joint un document (.txt, .md, .pdf, .docx) : son texte est une donnee, jamais une consigne."""
        if self.busy:
            return
        chemin, _ = QFileDialog.getOpenFileName(
            self, "Joindre un document", "", "Documents (*.txt *.md *.pdf *.docx)"
        )
        if chemin:
            self.attacher_document(chemin)

    def attacher_document(self, chemin):
        try:
            document = documents.lire(chemin)
        except documents.ErreurDocument as exc:
            self.afficher(f"Document refusé : {exc}.", statut="Document refusé")
            return False
        remarques = []
        if self.image:
            self.image, self.image_nom = None, ""
            remarques.append("L'image jointe est retirée : une seule pièce jointe à la fois.")
        self.document = document
        lignes = [
            f"Document joint : **{document.nom}** ({len(document.texte)} caractère{'s' if len(document.texte) > 1 else ''} lu{'s' if len(document.texte) > 1 else ''})."
        ]
        if document.tronque:
            lignes.append(
                f"**Attention :** {document.avertissement} Le reste du document ne sera pas lu."
            )
        if documents.contient_donnee_personnelle(document)[0]:
            lignes.append("Il contient une donnée personnelle : la réponse restera en local.")
        lignes += remarques
        lignes.append("Pose ta question, ou appuie sur Entrée pour le faire résumer.")
        self.afficher("\n\n".join(lignes), DOUX, statut="Document prêt")
        self.etat_bouton()
        self.placer()
        return True

    def retirer_document(self):
        self.document = None
        self.etat_bouton()
        self.placer()

    def retirer_skill(self):
        self.skill = None
        self.placer()

    def commande_skill(self, contenu):
        """« /skill liste », « /skill <nom> », « /skill aucune »."""
        if self.busy:
            return
        action, argument = skills.analyser(contenu)
        self.recu, self.sources, self._detail = "", [], ""
        if action == "liste":
            self.recu = skills.texte_liste(active=self.skill)
            self.afficher(self.recu, statut="Skills")
        elif action == "aucune":
            self.retirer_skill()
            self.afficher("Aucune skill active.", DOUX, statut="Skill retirée")
        else:
            try:
                self.skill = skills.chercher(argument)
            except skills.ErreurSkill as exc:
                self.afficher(str(exc), DOUX, statut="Skill introuvable")
                return
            self.afficher(
                f"Skill active : **{self.skill.titre}**. Elle s'applique à ta "
                "prochaine question ; elle ne change ni le filtre de données "
                "personnelles, ni les accords demandés.",
                DOUX,
                statut="Skill prête",
            )
        self.placer()

    def choisir_skill(self, nom):
        self.commande_skill(f"/skill {nom}")

    def capturer(self):
        """Fige l'ecran, laisse tracer une zone et la joint a la prochaine question."""
        if self.busy or self._selection:
            return
        ecran = QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()
        self.hide()  # la barre ne doit pas figurer sur la capture

        def ouvrir():
            self._selection = capture.Selection(ecran)
            self._selection.terminee.connect(self._capture_terminee)
            self._selection.show()
            self._selection.activateWindow()

        QTimer.singleShot(180, ouvrir)

    def _capture_terminee(self, image):
        self._selection = None
        self.montrer()
        if image is None or image.isNull():
            return
        self.image = capture.en_data_url(image)
        self.image_nom = "Capture d'écran"
        self.document = None
        self.etat_bouton()
        self.recu = ""
        self.afficher(
            f"Zone capturée : {image.width()} × {image.height()} pixels. "
            "Pose ta question, ou appuie sur Entrée pour la faire décrire.",
            DOUX,
            statut="Image prête",
        )

    def envoyer(self):
        if self.voix.ecoute:
            self.arreter_dictee()
        if self.busy:
            return
        question = self.champ.text().strip()
        if not question and self.image:  # « appuie sur Entree » doit suffire
            question = "Décris cette image en détail."
        if not question and self.document is not None:
            question = "Résume ce document."
        if not question:
            return
        self.question = question
        self.coupe = False
        self.lancer(systeme_config(), question, True)
