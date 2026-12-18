"""Tout ce qui touche a un envoi vers NVIDIA."""
import datetime
import re

import apercu
import apps_controle
import filtre_sensible
import memoire_obsidian
import routeur_gemini
import routeur_nim
from config import (
    NIVEAU_DEFAUT,
    NIVEAUX,
    SYSTEM,
    SYSTEM_EN_LIGNE,
)
from interface import (
    DOUX,
)


class Cloud:
    """Proposition, apercu et confirmation d'un envoi a NVIDIA."""

    def _niveau(self):
        return NIVEAUX.get(getattr(self, "niveau_contexte", NIVEAU_DEFAUT), NIVEAUX[NIVEAU_DEFAUT])

    def _notes_en_ligne(self, niveau):
        """Extraits de notes autorises pour l'envoi : jamais ceux d'un echange prive."""
        if not (self.notes_en_ligne and niveau["notes"] and not self._prive):
            return ""
        lignes = []
        for note in self._extraits:
            texte = f"{note['titre']} {note['extrait']}"
            if note["titre"].startswith(memoire_obsidian.MARQUE_PRIVE) \
                    or filtre_sensible.detecter(texte)[0]:
                continue
            lignes.append(f"- [{note['titre']}] {note['extrait']}")
            if len(lignes) >= niveau["notes"]:
                break
        if not lignes:
            return ""
        return "\n".join([memoire_obsidian.ENTETE_NOTES_EN_LIGNE + " :"] + lignes)[:niveau["notes_car"]]

    def _messages_en_ligne(self, systeme, contenu, avec_historique):
        """Ce qu'un grand modele recoit, selon le niveau Small / Medium / High.

        Historique : les derniers echanges non prives. Notes : seulement si l'option
        est active, jamais celles d'un echange prive. Le filtre retire en plus, a
        l'envoi, tout echange contenant une donnee personnelle ou un mot prive.
        """
        niveau = self._niveau()
        base = SYSTEM_EN_LIGNE if systeme == SYSTEM else systeme
        base += "\nDate du jour : " + datetime.date.today().strftime("%d/%m/%Y") + "."
        messages = [{"role": "system", "content": base}]
        if avec_historique:
            fil = [dict(m) for m in self.historique if not m.get("prive")]
            if (len(fil) >= 2 and fil[-2]["role"] == "user"
                    and re.sub(r"(?i)^/(web|local)\s+", "", fil[-2]["content"]).strip()
                    == contenu.strip()):
                del fil[-2:]  # la demande en cours est deja dans le fil (reprise)
            messages += [{"role": m["role"], "content": m["content"][:niveau["caracteres"]]}
                         for m in fil[-2 * niveau["echanges"]:]]
            notes = self._notes_en_ligne(niveau)
            if notes:
                messages.append({"role": "system", "content": notes})
        messages.append({"role": "user", "content": contenu})
        return messages

    def _proposer_cloud(self, genre, motif, etat, messages, contenu, avec_historique,
                        locaux=None, avis=False, extra=None):
        """Demande l'accord avant d'envoyer quoi que ce soit chez NVIDIA."""
        self.demande_en_attente = {
            "type": genre,
            "messages": messages,
            "locaux": locaux,
            "avis": avis,
            "contenu": contenu,
            "avec_historique": avec_historique,
            **(extra or {}),
        }
        question = (
            f"### Utiliser un modèle en ligne (NVIDIA) ?\n\n{motif}\n\n"
            f"Quota : **{routeur_nim.texte_quota(etat)}**.\n\n"
            "Ta demande sera envoyée à NVIDIA ; tes notes de mémoire restent ici.\n\n"
            f"> **Confidentialité :** {routeur_nim.AVERTISSEMENT}."
        )
        if genre == "reprise":  # la reponse locale reste affichee au-dessus
            question = f"{self.recu}\n\n---\n\n{question}"
        envoi = self._preparer_envoi(messages)
        self.demande_en_attente.update(
            texte=question, deplie=False,
            apercu=apercu.rediger(envoi, len(messages) - len(envoi)))
        self.afficher(question, statut="Confirmation requise")

    @staticmethod
    def _preparer_envoi(messages):
        """La liste exacte transmise au cloud : sert a l'envoi comme a l'apercu."""
        if routeur_nim._a_image(messages):
            return messages
        return filtre_sensible.epurer(memoire_obsidian.sans_notes(messages))

    def basculer_apercu(self):
        attente = self.demande_en_attente
        if not attente or "apercu" not in attente:
            return
        attente["deplie"] = not attente["deplie"]
        texte = attente["texte"]
        if attente["deplie"]:
            texte += "\n\n" + attente["apercu"]
        self.afficher(texte, statut="Confirmation requise")

    def accepter_confirmation(self):
        attente = self.demande_en_attente
        if not attente or self.busy:
            return
        if attente.get("type") == "maj":
            self.accepter_maj(attente)
            return
        if attente.get("type") == "app_fermeture":
            self.demande_en_attente = None
            res = apps_controle.fermer_application_detail(attente["cible"], force=True)
            self.busy = True
            self._outil_exact = True
            self.recu = res.message
            self.fini()
            return
        if attente.get("type") == "mcp":
            self.demande_en_attente = None
            self.executer_mcp_confirme(attente)
            return
        self.accepter_cloud()

    def refuser_confirmation(self):
        attente = self.demande_en_attente
        if not attente or self.busy:
            return
        if attente.get("type") == "maj":
            self.refuser_maj(attente)
            return
        if attente.get("type") == "app_fermeture":
            self.demande_en_attente = None
            self.afficher("Fermeture annulée.", DOUX, statut="Annulé")
            return
        if attente.get("type") == "mcp":
            self.demande_en_attente = None
            self.afficher("Appel MCP annulé.", DOUX, statut="Annulé")
            return
        self.refuser_cloud()

    def accepter_cloud(self):
        attente = self.demande_en_attente
        if not attente or self.busy or attente.get("type") in ("app_fermeture", "maj"):
            return
        self.demande_en_attente = None
        if attente.get("avis"):  # l'avis du mode automatique n'est montre qu'une fois
            self.avis_en_ligne = True
            self.reglages.setValue("avis_en_ligne", True)
        self._lancer_en_ligne(attente)

    def _lancer_en_ligne(self, attente):
        """Dernier controle puis envoi : sert au mode automatique comme a l'accord."""
        locaux = attente.get("locaux") or attente["messages"]
        self._locaux = locaux
        if self.en_ligne_interdit():  # fichier entreprise.json : aucun envoi en ligne
            if attente.get("type") == "vision":
                self.afficher("L'envoi en ligne est interdit par ton entreprise.",
                              statut="Envoi interdit")
                return
            self._note_routage = "Envoi en ligne interdit par l'entreprise · local"
            self._demarrer_execution(
                locaux, attente["contenu"], attente["avec_historique"], utiliser_cloud=False)
            return
        sensible, pourquoi = filtre_sensible.detecter(
            (attente.get("contenu") or "") + "\n" + (attente.get("document_texte") or ""))
        if sensible:  # ceinture et bretelles : rien de personnel ne part
            self._note_routage = (
                f"Données personnelles ({pourquoi}) · reste en local")[:90]
            self._demarrer_execution(
                locaux, attente["contenu"], attente["avec_historique"],
                utiliser_cloud=False)
            return
        ok, etat = self.quota_nim.reserver_appel()
        if not ok and attente.get("type") == "vision":
            self.afficher(etat.raison_blocage or "Quota atteint.", statut="Vision : quota")
            return
        if not ok:
            self._note_routage = f"{etat.raison_blocage or 'Quota atteint'} · mode standard"
            self._demarrer_execution(
                locaux, attente["contenu"], attente["avec_historique"],
                utiliser_cloud=False)
            return
        categorie = ("vision" if attente.get("type") == "vision"
                     else routeur_nim.classer(attente.get("contenu") or ""))
        if categorie == "rapide":  # le « simple » reste en local : ici on veut le gros modele
            categorie = "generaliste"
        modele = routeur_nim.NOMS_COURTS.get(categorie, "NVIDIA")
        niveau = self._niveau()["libelle"]
        self._note_routage = (
            f"{niveau} · {modele} · {etat.rpm_restant}/{etat.rpm_limite}")
        self._demarrer_execution(
            attente["messages"],
            attente["contenu"],
            attente["avec_historique"],
            utiliser_cloud=True,
        )

    def refuser_cloud(self):
        attente = self.demande_en_attente
        if not attente or self.busy or attente.get("type") == "app_fermeture":
            return
        self.demande_en_attente = None
        if attente.get("type") == "reprise":  # on garde simplement la reponse locale
            self.afficher(self.recu.strip(), statut="Réponse locale")
            return
        if attente.get("type") == "vision":
            self.afficher("Image non envoyée.", DOUX, statut="Annulé")
            return
        self._note_routage = "Mode standard choisi"
        self._demarrer_execution(
            attente.get("locaux") or attente["messages"],
            attente["contenu"],
            attente["avec_historique"],
            utiliser_cloud=False,
        )

    def _proposer_reprise(self, arrete):
        """Reponse locale evasive : on propose NVIDIA, sans l'appeler."""
        if (arrete or self._outil_exact or self._cloud_utilise or self._reessai_cloud
                or self._reessai_local or self._cle_nim_invalide
                or self.mode_en_ligne == "jamais"
                or not (self.demande and self.demande[2])
                or not routeur_gemini.reponse_locale_faible(self.recu.strip())
                or not self.cle_nim()):
            return
        if filtre_sensible.detecter(self.demande[1])[0]:
            return
        etat = self.quota_nim.etat()
        if etat.disponible:
            self._reessai_cloud = True
            self._proposer_cloud(
                "reprise", "La réponse de Gemma semble faible.", etat,
                self._messages_en_ligne(*self.demande), self.demande[1], False,
                locaux=self._messages)
