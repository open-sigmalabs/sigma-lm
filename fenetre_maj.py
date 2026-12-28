"""Mise a jour depuis GitHub : verification, bouton, installation."""

import time
import webbrowser

import en_fond
import mise_a_jour
import securite
from chemins import est_fige
from config import DEPOT_GITHUB, VERSION
from dialogue_maj import DialogueMaj
from interface import DOSSIER, DOUX


class MiseAJour:
    """Propose la mise a jour dans la barre ; rien ne s'installe sans clic."""

    def verifier_maj_auto(self):
        """A chaque demarrage : toujours active, rien ne s'installe sans clic."""
        self.verifier_maj(manuel=False)

    def _maj_visible(self):
        dialogue = getattr(self, "_dialogue_maj", None)
        return dialogue if dialogue is not None and dialogue.isVisible() else None

    def verifier_maj(self, manuel=True):
        if manuel:
            dialogue = getattr(self, "_dialogue_maj", None)
            if dialogue is None or dialogue.etat != "installation":
                self._dialogue_maj = dialogue = DialogueMaj(self)
            dialogue.show()
            if dialogue.etat == "installation":
                return
            if est_fige():
                page = f"https://github.com/{DEPOT_GITHUB}/releases/latest"
                dialogue.manuelle(lambda: webbrowser.open(page))
                return
        self.reglages.setValue("maj_derniere", time.time())
        en_fond.lancer(
            lambda: mise_a_jour.verifier(DEPOT_GITHUB, VERSION),
            lambda info, erreur: self._maj_trouvee(info, erreur, manuel),
            self,
        )

    def _maj_trouvee(self, info, erreur, manuel):
        dialogue = self._maj_visible() if manuel else None
        if erreur is not None or info is None:
            if dialogue:
                if erreur:
                    dialogue.echec(f"Impossible de vérifier : {erreur}", self.verifier_maj)
                else:
                    dialogue.a_jour()
            return
        self._maj_info = info
        ignoree = str(self.reglages.value("maj_ignoree", ""))
        if not manuel and ignoree == info["version"]:
            return
        if not manuel and est_fige():  # la .exe ne s'installe pas seule : on previent
            self._dialogue_maj = DialogueMaj(self)
            self._dialogue_maj.show()
            page = f"https://github.com/{DEPOT_GITHUB}/releases/latest"
            self._dialogue_maj.manuelle(lambda: webbrowser.open(page), info["version"])
            return
        if dialogue:
            refus = self._motif_refus(info)
            if refus:
                dialogue.refusee(info["version"], refus[1])
                return
            lignes = securite.neutraliser_blocs(info.get("notes") or "").splitlines()
            utiles = [x for x in lignes if not x.startswith(("SHA256:", "SIGNATURE:"))]
            dialogue.disponible(info, "\n".join(utiles).strip())
            return
        self._proposer_maj(manuel)

    @staticmethod
    def _motif_refus(info):
        """(statut, explication) si la release ne doit pas etre installee, sinon None."""
        if not info.get("sha256"):
            return (
                "Mise à jour sans empreinte",
                "Cette release n'annonce pas d'empreinte `SHA256: …`."
                " Sigma refuse de l'installer : demande à l'auteur de publier "
                "l'empreinte de l'archive dans le texte de la release.",
            )
        if not info.get("signature"):
            return (
                "Mise à jour sans signature",
                "Cette release n'annonce pas de signature `SIGNATURE: …`."
                " Sigma refuse de l'installer : demande à l'auteur de signer "
                "l'archive dans le texte de la release.",
            )
        try:  # cle revoquee, inconnue ou expiree : on ne propose meme pas l'installation
            mise_a_jour.controler_signature(
                info["signature"], info.get("version"), info.get("revoquees") or ()
            )
        except mise_a_jour.ErreurMiseAJour as err:
            return "Mise à jour refusée", f"Sigma refuse de l'installer : {err}."
        return None

    def installer_maj(self, info):
        """Installation lancee depuis la fenetre ; le resultat revient ou l'on regarde."""

        def fini(resultat, erreur):
            dialogue = getattr(self, "_dialogue_maj", None)
            if erreur is None:
                self._maj_info = None
            if dialogue is not None:
                if erreur is None:
                    dialogue.installee(resultat)
                else:
                    dialogue.echec(str(erreur), dialogue._installer)
            if self._maj_visible() is None and not self.busy:
                self._maj_terminee(resultat, erreur)

        en_fond.lancer(lambda: mise_a_jour.installer(info, DOSSIER), fini, self)

    def _proposer_maj(self, manuel=True):
        info = self._maj_info
        if not info:
            return
        if self.busy or self.demande_en_attente is not None or (self.ouvert and not manuel):
            # on ne remplace pas une reponse que tu lis : on reessaie dans une minute
            from PySide6.QtCore import QTimer

            QTimer.singleShot(60000, lambda: self._proposer_maj(False))
            return
        refus = self._motif_refus(info)
        if refus:
            statut, motif = refus
            texte = f"### Mise à jour disponible : {info['version']}\n\n{motif}"
            self.demande_en_attente = None
            self.recu = texte
            self.afficher(texte, DOUX, statut=statut)
            return
        notes = f"\n\n{securite.neutraliser_blocs(info['notes'])}" if info.get("notes") else ""
        texte = (
            f"### Mise à jour disponible : {info['version']}\n\n"
            f"Tu as la version {VERSION}. Le programme sera remplacé ; "
            "tes notes, ta clé et tes réglages ne sont pas touchés, et "
            "l'ancienne version est gardée dans `.sauvegarde`."
            f"{notes}"
        )
        self.demande_en_attente = {"type": "maj", "info": info, "texte": texte}
        self.afficher(texte, statut="Mise à jour disponible")

    def accepter_maj(self, attente):
        self.demande_en_attente = None
        info = attente["info"]
        self.recu, self.sources, self._detail = "", [], ""
        self.afficher(
            f"### Mise à jour\n\nTéléchargement de {info['version']}…", DOUX, statut="Mise à jour"
        )
        en_fond.lancer(
            lambda: mise_a_jour.installer(info, DOSSIER),
            lambda res, err: self._maj_terminee(res, err),
            self,
        )

    def _maj_terminee(self, res, erreur):
        if erreur is not None:
            texte = (
                f"### Mise à jour échouée\n\n{erreur}\n\n"
                "Rien n'a été remplacé à moitié : tu peux réessayer plus tard."
            )
            statut = "Mise à jour échouée"
        else:
            self._maj_info = None
            texte = (
                f"### Sigma {res['version']} installée\n\n"
                f"{res['fichiers']} fichier(s) remplacé(s). **Relance Sigma** pour "
                "l'utiliser (la barre actuelle tourne encore sur l'ancien code)."
            )
            if res["sauvegarde"]:
                texte += f"\n\nAncienne version : `{res['sauvegarde']}`."
            if res["dependances"]:
                texte += (
                    "\n\nLes dépendances ont changé : relance `installer.ps1` "
                    "avant de rouvrir Sigma."
                )
            statut = "Mise à jour installée"
        self.recu = texte
        self.afficher(texte, DOUX, statut=statut)

    def refuser_maj(self, attente):
        self.demande_en_attente = None
        self.reglages.setValue("maj_ignoree", attente["info"]["version"])
        self.afficher(
            "Mise à jour reportée. Elle reste disponible dans le menu.", DOUX, statut="Reporté"
        )
