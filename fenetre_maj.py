"""Mise a jour depuis GitHub : verification, bouton, installation."""

import time

import en_fond
import mise_a_jour
import securite
from chemins import est_fige
from config import DEPOT_GITHUB, VERSION
from interface import DOSSIER, DOUX


class MiseAJour:
    """Propose la mise a jour dans la barre ; rien ne s'installe sans clic."""

    def verifier_maj_auto(self):
        """Au demarrage, au plus une fois par jour, si le reglage est actif."""
        actif = str(self.reglages.value("maj_auto", True)).lower() in ("true", "1")
        dernier = float(self.reglages.value("maj_derniere", 0) or 0)
        if actif and time.time() - dernier > 24 * 3600:
            self.verifier_maj(manuel=False)

    def verifier_maj(self, manuel=True):
        if est_fige():
            if manuel and not self.busy:
                self.afficher(
                    "### Mise à jour\n\nLa mise à jour ne s'installe pas toute seule "
                    "pour la version `.exe`. Télécharge la nouvelle version sur le "
                    "dépôt GitHub.",
                    DOUX,
                    statut="Mise à jour",
                )
            return
        if manuel and self.busy:
            return
        if manuel:
            self.recu, self.sources, self._detail = "", [], ""
            self.afficher("### Mise à jour\n\nVérification en cours…", DOUX, statut="Mise à jour")
        self.reglages.setValue("maj_derniere", time.time())
        en_fond.lancer(
            lambda: mise_a_jour.verifier(DEPOT_GITHUB, VERSION),
            lambda info, erreur: self._maj_trouvee(info, erreur, manuel),
            self,
        )

    def _maj_trouvee(self, info, erreur, manuel):
        if erreur is not None or info is None:
            if manuel and not self.busy:
                self.afficher(
                    f"### Mise à jour\n\nImpossible de vérifier : {erreur}"
                    if erreur
                    else f"### Mise à jour\n\nSigma {VERSION} est à jour "
                    f"(dépôt surveillé : `{DEPOT_GITHUB}`).",
                    DOUX,
                    statut="Mise à jour",
                )
            return
        self._maj_info = info
        ignoree = str(self.reglages.value("maj_ignoree", ""))
        if not manuel and ignoree == info["version"]:
            return
        self._proposer_maj(manuel)

    def _proposer_maj(self, manuel=True):
        info = self._maj_info
        if not info:
            return
        if self.busy or self.demande_en_attente is not None or (self.ouvert and not manuel):
            # on ne remplace pas une reponse que tu lis : on reessaie dans une minute
            from PySide6.QtCore import QTimer

            QTimer.singleShot(60000, lambda: self._proposer_maj(False))
            return
        if not info.get("sha256"):
            texte = (
                f"### Mise à jour disponible : {info['version']}\n\n"
                "Cette release n'annonce pas d'empreinte `SHA256: …`."
                " Sigma refuse de l'installer : demande à l'auteur de publier "
                "l'empreinte de l'archive dans le texte de la release."
            )
            self.demande_en_attente = None
            self.recu = texte
            self.afficher(texte, DOUX, statut="Mise à jour sans empreinte")
            return
        if not info.get("signature"):
            texte = (
                f"### Mise à jour disponible : {info['version']}\n\n"
                "Cette release n'annonce pas de signature `SIGNATURE: …`."
                " Sigma refuse de l'installer : demande à l'auteur de signer "
                "l'archive dans le texte de la release."
            )
            self.demande_en_attente = None
            self.recu = texte
            self.afficher(texte, DOUX, statut="Mise à jour sans signature")
            return
        try:  # cle revoquee, inconnue ou expiree : on ne propose meme pas l'installation
            mise_a_jour.controler_signature(
                info["signature"], info.get("version"), info.get("revoquees") or ()
            )
        except mise_a_jour.ErreurMiseAJour as err:
            texte = (
                f"### Mise à jour disponible : {info['version']}\n\n"
                f"Sigma refuse de l'installer : {err}."
            )
            self.demande_en_attente = None
            self.recu = texte
            self.afficher(texte, DOUX, statut="Mise à jour refusée")
            return
        notes = f"\n\n{securite.neutraliser_blocs(info['notes'])}" if info.get("notes") else ""
        texte = (
            f"### ✨ Nouvelle version disponible : {info['version']}\n\n"
            f"Une mise à jour importante est prête pour Sigma (version actuelle : {VERSION}).\n\n"
            "**Ce qui va changer :**\n"
            "• Le programme sera mis à jour avec les dernières fonctionnalités.\n"
            "• Tes notes, tes réglages et ta clé de sécurité resteront intacts.\n"
            "• Une copie de sauvegarde sera créée automatiquement.\n"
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
                f"### ❌ Échec de la mise à jour\n\n{erreur}\n\n"
                "Aucun changement n'a été appliqué. Tu peux réessayer plus tard ou vérifier ta connexion."
            )
            statut = "Mise à jour échouée"
        else:
            self._maj_info = None
            texte = (
                f"### 🎉 Sigma {res['version']} est installé !\n\n"
                f"La mise à jour s'est terminée avec succès ({res['fichiers']} fichiers mis à jour).\n\n"
                "**Action requise :**\n"
                "Relance Sigma pour activer la nouvelle version."
            )
            if res["sauvegarde"]:
                texte += f"\n\n📦 Sauvegarde créée dans : `{res['sauvegarde']}`"
            if res["dependances"]:
                texte += (
                    "\n\n⚠️ **Note importante :** Les dépendances système ont changé. "
                    "Veuillez relancer `installer.ps1` avant d'ouvrir Sigma."
                )
            statut = "Mise à jour terminée"
        self.recu = texte
        self.afficher(texte, DOUX, statut=statut)

    def refuser_maj(self, attente):
        self.demande_en_attente = None
        self.reglages.setValue("maj_ignoree", attente["info"]["version"])
        self.afficher(
            "Mise à jour reportée. Elle reste disponible dans le menu.", DOUX, statut="Reporté"
        )
