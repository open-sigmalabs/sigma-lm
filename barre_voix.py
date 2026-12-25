"""Packs optionnels, dictee et lecture a voix haute."""

import filtre_sensible
import langue
import packs
import reseau
import routeur_gemini
import securite
import serveur_local
import threading
import sys
import voix
from PySide6.QtCore import QTimer
from barre_texte import texte_a_copier
from chemins import DOSSIER_APP
from interface import (
    ROUGE,
)


class Voix:
    """Mixin de Sigma."""

    # ---------- packs optionnels ----------
    def lancer_pack(self, nom, suite=None, modele="gemma-3-1b-it"):
        """Installe un pack optionnel dans un fil, avec la progression dans la barre."""
        if nom in self._packs_en_cours:
            return
        if not packs.est_installe(nom):
            self._packs_en_cours.add(nom)
            if suite is not None:
                self._packs_suites[nom] = suite
            titre = packs.TITRES.get(nom, nom)
            self.statut = f"Téléchargement {titre}…"
            self.update()

            def progres(recu, total):
                if total and total > 0:
                    pourcentage = max(0, min(100, int(100 * recu / total)))
                    self.file.put(("statut", f"{titre} : {pourcentage} %"))

            def travail():
                ok, message = True, ""
                try:
                    ok = bool(
                        packs.installer(
                            nom, progres=progres, journal=lambda _m: None, modele_cle=modele
                        )
                    )
                    if not ok:
                        message = "Téléchargement incomplet ou vérification impossible."
                except Exception as exc:
                    ok, message = False, str(exc) or "Téléchargement impossible."
                self.file.put(("pack_fini", (nom, ok, message)))

            threading.Thread(target=travail, name=f"sigma-pack-{nom}", daemon=True).start()
            return
        if suite is not None:
            suite(True, "")

    def _pack_termine(self, valeur):
        nom, ok, message = valeur
        self._packs_en_cours.discard(nom)
        self.statut = (
            f"{packs.TITRES.get(nom, nom)} installé." if ok else f"Pack non installé : {message}"
        )
        self.update()
        suite = self._packs_suites.pop(nom, None)
        if nom == "hors_ligne" and ok:
            serveur_local.demarrer_en_fond()
        if suite is not None:
            suite(ok, message)
        elif not ok:
            self.afficher(
                f"**Téléchargement impossible.**\n\n{message}", ROUGE, statut="Pack indisponible"
            )

    def cle_voix(self):
        """Cle Gemini de la voix : reglage chiffre, sinon variable d'environnement ou .env."""
        cle = securite.reveler(str(self.reglages.value("gemini_api_key", "") or ""))
        return routeur_gemini.lire_cle_gemini(cle, DOSSIER_APP)

    def _refus_voix(self):
        """Raison qui interdit tout envoi vocal, ou « » si l'envoi est permis."""
        if self.en_ligne_interdit():
            return "L'envoi en ligne est interdit par ton entreprise."
        if reseau.coupe():
            return "Le réseau est coupé : la voix a besoin du cloud."
        return ""

    def _dicter_avec_windows(self):
        """Sans cle : la saisie vocale de Windows ecrit directement dans le champ."""
        refus = self._refus_voix()
        if not refus and sys.platform != "win32":
            refus = "La saisie vocale a besoin de Windows."
        if refus:
            self.afficher(refus, statut="Dictée indisponible")
            return
        self.activateWindow()
        self.champ.setFocus()
        # laisser le temps au focus et au raccourci clavier de se relacher
        QTimer.singleShot(300, voix.dictee_windows)

    # ---------- voix ----------
    def maj_voix(self):
        """Reglages -> Voix : le bouton micro suit le reglage, la dictee s'arrete si coupee."""
        self.dictee_active = str(self.reglages.value("voix_dictee", True)).lower() in ("true", "1")
        if not self.dictee_active and self.voix.ecoute:
            self.arreter_dictee()
        self.b_micro.setVisible(bool(self.dictee_active))
        self.placer()

    def basculer_pause(self):
        if not self.voix.ecoute:
            return
        if self.voix.en_pause:
            self.voix.reprendre()
        else:
            self.voix.mettre_en_pause()
            self._volume = 0.0
        self._maj_pause()

    def _maj_pause(self):
        pause = self.voix.en_pause
        self.b_pause.icone = "reprendre" if pause else "pause"
        self.b_pause.setToolTip(langue.t("Reprendre" if pause else "Pause"))
        self.b_pause.update()
        self.update()

    def basculer_dictee(self):
        if self.voix.ecoute:
            self.arreter_dictee()
            return
        if not self.dictee_active:
            return
        if self.voix._source is None and not self.cle_voix():
            self._dicter_avec_windows()
            return
        refus = self._refus_voix() if self.voix._source is None else ""
        if refus:
            self.afficher(refus, statut="Dictée indisponible")
            return
        ok, raison = self.voix.disponible()
        if not ok:
            self.afficher(raison, statut="Dictée indisponible")
            return
        self._dictee_base = self._dictee_vue = self.champ.text()
        self.voix.definir_langue(langue.langue())
        if not self.voix.demarrer():
            return
        self._volume = 0.0
        self._maj_pause()
        self.anim_ecoute.start()
        self.champ.setPlaceholderText("Écoute… parle maintenant")
        self.b_micro.icone = "stop"
        self.b_micro.setToolTip("Arrêter la dictée  (Ctrl+Maj+Espace)")
        self.b_micro.update()
        self.etat_bouton()
        self.placer()
        self.setFocus()

    def arreter_dictee(self):
        if getattr(self, "voix", None) is None:
            return
        etait = self.voix.ecoute
        if etait:
            self.voix.arreter()
            self.anim_ecoute.stop()
        self.champ.regler_discret(False)
        self.champ.setPlaceholderText("Transcription…" if self.voix.attente else "Demande à Sigma")
        self.b_micro.icone = "micro"
        self.b_micro.setToolTip("Dicter  (Ctrl+Maj+Espace)")
        self.b_micro.update()
        self.etat_bouton()
        if etait:
            self.placer()
            self.champ.setFocus()

    def _dictee_provisoire(self, texte):
        self._ecrire_dictee(texte, discret=True)

    def _dictee_confirme(self, texte):
        self._ecrire_dictee(texte, discret=False)

    def _ecrire_dictee(self, texte, discret):
        # la transcription peut arriver apres l'arret : ne pas ecraser un champ deja modifie
        if not self.voix.ecoute:
            if self.champ.text() != self._dictee_vue:
                return
            if not self.voix.attente:
                self.champ.setPlaceholderText("Demande à Sigma")
        self._dictee_vue = self._dictee_base + texte
        self.champ.setText(self._dictee_vue)
        self.champ.regler_discret(discret and self.voix.ecoute)
        self.etat_bouton()

    def _dictee_erreur(self, message):
        if self.voix.ecoute:
            self.arreter_dictee()
        self.afficher(message, statut="Dictée indisponible")

    def basculer_lecture(self):
        if self.lecture_active:
            self.arreter_lecture()
            return
        texte = texte_a_copier(self.recu.strip())
        if not texte or self.busy:
            return
        ok, raison = voix.lecture_disponible()
        if not ok:
            self.afficher(raison, statut="Lecture indisponible")
            return
        cle = self.cle_voix()
        # voix naturelle si une cle existe et que l'envoi est permis, sinon voix Windows
        naturelle = bool(cle) and not self._refus_voix() and not filtre_sensible.detecter(texte)[0]
        if naturelle:
            lancee = voix.lire(texte, cle, str(self.reglages.value("voix_nom", voix.VOIX[0])))
        else:
            lancee = voix.lire_windows(texte)
        if not lancee:
            self.afficher(
                "La lecture à voix haute est indisponible ici.", statut="Lecture indisponible"
            )
            return
        self.lecture_active = True
        self.minuteur_lecture.start()
        self._maj_lecture()

    def arreter_lecture(self):
        if not getattr(self, "lecture_active", False):
            return
        voix.arreter_lecture()
        self.lecture_active = False
        self.minuteur_lecture.stop()
        self._maj_lecture()

    def _verifier_lecture(self):
        if self.lecture_active and not voix.lecture_en_cours():
            self.lecture_active = False
            self.minuteur_lecture.stop()
            self._maj_lecture()
            if voix.derniere_erreur:
                self.statut = voix.derniere_erreur
                self.update()

    def _maj_lecture(self):
        if self.lecture_active:
            self.b_lire.icone = "stop"
            self.b_lire.setToolTip("Arrêter la lecture")
        else:
            self.b_lire.icone = "lire"
            self.b_lire.setToolTip("Lire la réponse à voix haute")
        self.b_lire.update()
        self.placer()
