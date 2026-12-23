"""Packs optionnels, dictee et lecture a voix haute."""

import langue
import packs
import serveur_local
import threading
import voix
from barre_texte import texte_a_copier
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

    def _apres_pack_lire(self, ok, message):
        self._lecture_apres_pack = False
        if ok:
            self.basculer_lecture()
            return
        self.statut = "Pack Voix indisponible : voix Windows utilisée."
        self.update()
        self._lecture_sans_pack = True
        try:
            self.basculer_lecture()
        finally:
            self._lecture_sans_pack = False

    def _apres_pack_dictee(self, ok, message):
        self._dictee_apres_pack = False
        if ok:
            self.basculer_dictee()
        else:
            self.afficher(
                f"**Pack Voix indisponible.**\n\n{message}", ROUGE, statut="Dictée indisponible"
            )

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
        if self.voix._source is None and not self._dictee_apres_pack and not packs.voix_installe():
            self._dictee_apres_pack = True
            self.statut = "Téléchargement du pack Voix (~300 Mo)…"
            self.update()
            self.lancer_pack("voix", suite=self._apres_pack_dictee)
            return
        ok, raison = self.voix.disponible()
        if not ok:
            self.afficher(raison, statut="Dictée indisponible")
            return
        self._dictee_base = self.champ.text()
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
        self.champ.setPlaceholderText("Demande à Sigma")
        self.b_micro.icone = "micro"
        self.b_micro.setToolTip("Dicter  (Ctrl+Maj+Espace)")
        self.b_micro.update()
        self.etat_bouton()
        if etait:
            self.placer()
            self.champ.setFocus()

    def _dictee_provisoire(self, texte):
        self.champ.setText(self._dictee_base + texte)
        self.champ.regler_discret(True)
        self.etat_bouton()

    def _dictee_confirme(self, texte):
        self.champ.setText(self._dictee_base + texte)
        self.champ.regler_discret(False)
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
        if (
            not self._lecture_sans_pack
            and not self._lecture_apres_pack
            and not packs.voix_installe()
        ):
            self._lecture_apres_pack = True
            self.statut = "Téléchargement du pack Voix (~300 Mo)…"
            self.update()
            self.lancer_pack("voix", suite=self._apres_pack_lire)
            return
        ok, raison = voix.lecture_disponible()
        if not ok:
            self.afficher(raison, statut="Lecture indisponible")
            return
        if not voix.lire(texte):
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

    def _maj_lecture(self):
        if self.lecture_active:
            self.b_lire.icone = "stop"
            self.b_lire.setToolTip("Arrêter la lecture")
        else:
            self.b_lire.icone = "lire"
            self.b_lire.setToolTip("Lire la réponse à voix haute")
        self.b_lire.update()
        self.placer()
