"""Tout ce qui touche a un envoi vers NVIDIA."""

import datetime
import re

import apercu
import apps_controle
import filtre_sensible
import memoire_obsidian
import pseudonymisation
import reseau
import routeur_gemini
import langue
import routeur_nim
from config import (
    NIVEAU_DEFAUT,
    NIVEAUX,
    SYSTEM,
    SYSTEM_EN,
    systeme_en_ligne,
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
        if not (
            self.notes_en_ligne
            and niveau["notes"]
            and not self._prive
            and not getattr(self, "_donnees_perso", False)
        ):
            return ""
        lignes = []
        for note in self._extraits:
            texte = f"{note['titre']} {note['extrait']}"
            if (
                note["titre"].startswith(memoire_obsidian.MARQUE_PRIVE)
                or filtre_sensible.detecter(texte)[0]
            ):
                continue
            lignes.append(f"- [{note['titre']}] {note['extrait']}")
            if len(lignes) >= niveau["notes"]:
                break
        if not lignes:
            return ""
        return "\n".join([memoire_obsidian.ENTETE_NOTES_EN_LIGNE + " :"] + lignes)[
            : niveau["notes_car"]
        ]

    def _messages_en_ligne(self, systeme, contenu, avec_historique):
        """Ce qu'un grand modele recoit, selon le niveau Small / Medium / High.

        Historique : les derniers echanges non prives. Notes : seulement si l'option
        est active, jamais celles d'un echange prive. Le filtre retire en plus, a
        l'envoi, tout echange contenant une donnee personnelle ou un mot prive.
        """
        niveau = self._niveau()
        base = systeme_en_ligne() if systeme in (SYSTEM, SYSTEM_EN) else systeme
        jour = "\nDate du jour : " if langue.est_fr() else "\nToday's date: "
        base += jour + datetime.date.today().strftime("%d/%m/%Y") + "."
        messages = [{"role": "system", "content": base}]
        if avec_historique:
            fil = [dict(m) for m in self.historique if not m.get("prive")]
            if (
                len(fil) >= 2
                and fil[-2]["role"] == "user"
                and re.sub(r"(?i)^/(web|local)\s+", "", fil[-2]["content"]).strip()
                == contenu.strip()
            ):
                del fil[-2:]  # la demande en cours est deja dans le fil (reprise)
            messages += [
                {"role": m["role"], "content": m["content"][: niveau["caracteres"]]}
                for m in fil[-2 * niveau["echanges"] :]
            ]
            notes = self._notes_en_ligne(niveau)
            if notes:
                messages.append({"role": "system", "content": notes})
        messages.append({"role": "user", "content": contenu})
        return messages

    # Table jeton -> valeur de l'envoi en cours : en memoire vive seulement, purgee a la fin.
    _table_pseudo = None
    _donnees_perso = False

    def _purger_table(self, table=None):
        """Vide la table de correspondance (celle donnee, et celle de l'envoi en cours)."""
        if table is not None:
            table.purger()
        if self._table_pseudo is not None:
            self._table_pseudo.purger()
        self._table_pseudo = None

    def _pseudonymiser(self, attente):
        """Remplace les donnees sensibles de ce qui part. Renvoie la raison de rester en
        local (taux > 30 %, donnee restante), ou « » si l'envoi peut partir tel quel."""
        if attente.get("pseudo"):
            return ""
        if attente.get("type") == "vision" or routeur_nim._a_image(attente["messages"]):
            return ""  # une image demande toujours l'accord et n'est jamais pseudonymisee
        table = pseudonymisation.Table()
        prep = pseudonymisation.preparer(memoire_obsidian.sans_notes(attente["messages"]), table)
        if prep.raison_locale:
            table.purger()
            return prep.raison_locale
        self._purger_table(attente.get("table"))
        attente.update(messages=prep.messages, pseudo=True, table=table, taux=prep.taux)
        return ""

    def _mettre_en_file_attente(self, contenu=None, messages=None, raison=""):
        """Ajoute une demande a la file locale persistante (une fois par tour)."""
        if getattr(self, "_file_attente_ajoutee", False):
            return None
        question = contenu
        if question is None and self.demande:
            question = self.demande[1]
        question = re.sub(r"(?i)^/(web|local)\s+", "", str(question or "")).strip()
        if not question:
            return None
        self._file_attente_ajoutee = True
        try:
            return reseau.FILE_ATTENTE.ajouter(
                question,
                messages if messages is not None else (self._locaux or self._messages),
                raison=raison,
                avec_historique=bool(self.demande and len(self.demande) > 2 and self.demande[2]),
            )
        except Exception:
            return None

    def _repli_local(self, attente, note, prive=False):
        """Repli propre vers le modèle local (Gemma 3 1B) : la table est vidée, rien n'est envoyé."""
        self._purger_table(attente.get("table"))
        if prive:
            self._prive = True
        self._note_routage = note[:90]
        self.demande_en_attente = None
        if attente.get("type") == "reprise":  # on garde simplement la reponse locale
            self.afficher(self.recu.strip(), statut=self._note_routage)
            return
        if attente.get("type") == "vision":
            self.afficher("Image non envoyée.", DOUX, statut="Annulé")
            return
        self._demarrer_execution(
            attente.get("locaux") or attente["messages"],
            attente["contenu"],
            attente["avec_historique"],
            utiliser_cloud=False,
        )

    def _proposer_cloud(
        self,
        genre,
        motif,
        etat,
        messages,
        contenu,
        avec_historique,
        locaux=None,
        avis=False,
        extra=None,
    ):
        """Demande l'accord avant d'envoyer quoi que ce soit chez NVIDIA."""
        attente = {
            "type": genre,
            "messages": messages,
            "locaux": locaux,
            "avis": avis,
            "contenu": contenu,
            "avec_historique": avec_historique,
            **(extra or {}),
        }
        raison = self._pseudonymiser(attente)
        if raison:
            self._locaux = locaux or messages
            self._repli_local(attente, f"Local · repli : {raison}", prive=True)
            return
        self.demande_en_attente = attente
        messages = attente["messages"]
        table = attente.get("table")
        pseudo = table is not None and len(table) > 0
        if table is not None:  # le motif montre les valeurs masquees, jamais les vraies
            motif = motif.replace(
                "§NOM§", pseudonymisation.appliquer(attente.get("document_nom", ""), table)
            ).replace(
                "§DEBUT§", pseudonymisation.appliquer(attente.get("document_debut", ""), table)
            )
        else:
            motif = motif.replace("§NOM§", attente.get("document_nom", "")).replace(
                "§DEBUT§", attente.get("document_debut", "")
            )
        if pseudo and not attente.get("document_texte"):
            dernier = next(
                (
                    m["content"]
                    for m in reversed(messages)
                    if m.get("role") == "user" and isinstance(m.get("content"), str)
                ),
                "",
            )
            motif += (
                "\n\nTexte exact envoyé (les données sensibles sont remplacées "
                "ici, sur ta machine) :\n\n> " + dernier[:600].replace("\n", "\n> ")
            )
        libre = self.sans_cle()
        nom = "NVIDIA"
        if libre:
            nom = "OVHcloud ou Kilo" if self.cloud_kilo() else "OVHcloud"
        avertissement = (
            "OVHcloud (Europe) indique ne pas conserver les échanges ; évite quand même "
            "les données sensibles"
            if libre
            else routeur_nim.AVERTISSEMENT
        )
        if libre and self.cloud_kilo():
            avertissement += " ; les fournisseurs derrière Kilo peuvent enregistrer les messages"
        question = (
            f"### Utiliser un modèle en ligne ({nom}) ?\n\n{motif}\n\n"
            f"Quota : **{routeur_nim.texte_quota(etat)}**.\n\n"
            + (
                f"Ta demande sera envoyée à {nom} avec les données sensibles remplacées par "
                "des jetons ; les vraies valeurs restent ici.\n\n"
                if pseudo
                else f"Ta demande sera envoyée à {nom} ; tes notes de mémoire restent ici.\n\n"
            )
            + f"> **Confidentialité :** {avertissement}."
        )
        if genre == "reprise":  # la reponse locale reste affichee au-dessus
            question = f"{self.recu}\n\n---\n\n{question}"
        envoi = self._preparer_envoi(messages)
        attente.update(
            texte=question, deplie=False, apercu=apercu.rediger(envoi, len(messages) - len(envoi))
        )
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
        vision = attente.get("type") == "vision"
        if self.en_ligne_interdit():  # fichier entreprise.json : aucun envoi en ligne
            self._purger_table(attente.get("table"))
            if vision:
                self.afficher(
                    "L'envoi en ligne est interdit par ton entreprise.", statut="Envoi interdit"
                )
                return
            self._note_routage = "Local · envoi en ligne interdit par l'entreprise"
            self._demarrer_execution(
                locaux, attente["contenu"], attente["avec_historique"], utiliser_cloud=False
            )
            return
        if reseau.coupe() or reseau.circuit_ouvert():
            raison = "réseau coupé" if reseau.coupe() else "timeouts API (circuit ouvert)"
            self._purger_table(attente.get("table"))
            if vision:
                self.afficher(
                    f"Mode dégradé ({raison}) : l'image ne peut pas être envoyée. "
                    "Réessaie quand l'API revient.",
                    statut="Mode dégradé",
                )
                return
            self._mettre_en_file_attente(attente.get("contenu"), locaux, raison)
            self._repli_local(
                attente,
                f"Local · mode dégradé ({raison}) · reprise en local (serveur_local)",
                prive=True,
            )
            return
        if vision:
            # une image n'est jamais pseudonymisee : le texte qui l'accompagne reste filtre
            sensible, pourquoi = filtre_sensible.detecter(attente.get("contenu") or "")
            if sensible:
                self._note_routage = f"Données personnelles ({pourquoi}) · reste en local"[:90]
                self._demarrer_execution(
                    locaux, attente["contenu"], attente["avec_historique"], utiliser_cloud=False
                )
                return
        else:  # avant le quota : un repli local ne consomme aucun appel
            raison = self._pseudonymiser(attente)
            if raison:
                self._repli_local(attente, f"Local · repli : {raison}", prive=True)
                return
        ok, etat = self.quota_nim.reserver_appel()
        if not ok and vision:
            self.afficher(etat.raison_blocage or "Quota atteint.", statut="Vision : quota")
            return
        if not ok:
            self._repli_local(attente, f"{etat.raison_blocage or 'Quota atteint'} · mode standard")
            return
        niveau = self._niveau()["libelle"]
        table = attente.get("table")
        if self.sans_cle():
            niveau += " · gratuit"
        self._note_routage = niveau + (
            " · pseudonymisé" if table is not None and len(table) else ""
        )
        self._table_pseudo = table
        self._demarrer_execution(
            attente["messages"],
            attente["contenu"],
            attente["avec_historique"],
            utiliser_cloud=True,
        )

    def _proposer_consentement_colab(self):
        """Affiche l'apercu (pseudonymise) et demande l'accord apres une panne Colab."""
        if not (self.demande and self._locaux and self._colab_consentement_propose):
            return
        if not (self.cle_nim() and self.mode_en_ligne != "jamais" and not self.en_ligne_interdit()):
            return
        self._proposer_cloud(
            "relais",
            "Session Colab arrêtée. Envoyer cette demande à NVIDIA (pseudonymisée si besoin) ?",
            self.quota_nim.etat(),
            self._messages_en_ligne(*self.demande),
            self.demande[1],
            self.demande[2],
            locaux=self._locaux,
        )

    def refuser_cloud(self):
        attente = self.demande_en_attente
        if not attente or self.busy or attente.get("type") == "app_fermeture":
            return
        self.demande_en_attente = None
        self._purger_table(attente.get("table"))  # refus : la table disparait aussitot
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
        if (
            arrete
            or self._outil_exact
            or self._cloud_utilise
            or self._reessai_cloud
            or self._reessai_local
            or self._cle_nim_invalide
            or self.mode_en_ligne != "demander"  # jamais de demande en mode auto
            or not (self.demande and self.demande[2])
            or not routeur_gemini.reponse_locale_faible(self.recu.strip())
            or not self.cle_nim()
        ):
            return
        if filtre_sensible.detecter(self.demande[1])[0]:
            return
        etat = self.quota_nim.etat()
        if etat.disponible:
            self._reessai_cloud = True
            self._proposer_cloud(
                "reprise",
                "La réponse de Sigma semble faible.",
                etat,
                self._messages_en_ligne(*self.demande),
                self.demande[1],
                False,
                locaux=self._messages,
            )
