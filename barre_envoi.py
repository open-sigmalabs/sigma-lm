"""Pieces jointes et aiguillage d'une demande (outils, local, en ligne)."""

import calcul
import audit_reseau
import choix_modele
import colab_sigma
import devises
import documents
import en_fond
import filtre_sensible
import image_web
import journal
import json
import langue
import mcp
import memoire_obsidian
import messages_erreur
import queue
import re
import reseau
import routage
import skills
import threading
import time
from PySide6.QtWidgets import (
    QApplication,
)
from config import (
    MEMOIRE,
    modele_sigma_valide,
)
from interface import (
    DOUX,
    ROUGE,
)
from pathlib import (
    Path,
)


from barre_envoi_pieces import Pieces


class Envoi(Pieces):
    """Mixin de Sigma."""

    def consolider_memoire(self):
        """Au repos : range la memoire (vecteurs, doublons, dechets) en tache de fond."""
        if self.busy:
            self.minuteur_memoire.start()
            return

        def _travail():
            try:
                self.rapport_memoire = memoire_obsidian.consolider()
            except Exception as exc:
                journal.exception("barre_envoi_memoire", exc)
            finally:
                self._note_memoire = ""

        threading.Thread(target=_travail, daemon=True).start()

    def _patienter(self, statut):
        """Affiche l'attente seulement si la reponse tarde."""

        def montrer():
            self.busy = True
            self.etat_bouton()
            self.afficher("", DOUX, f"{statut} · Échap pour arrêter")

        return montrer

    def _liberer(self):
        if self.busy:
            self.busy = False
            self.etat_bouton()

    def _calculer(self, question):
        """Solveur mathematique dans son processus : la barre reste utilisable."""
        etat, reponse = self.calcul.calculer(question, self._patienter("Calcul…"))
        self._liberer()
        if etat == "panne":  # processus indisponible : calcul direct, comme avant
            import maths_numworks  # charge SymPy : au premier calcul seulement

            return "ok", maths_numworks.repondre(question)
        return etat, reponse

    def _taux(self, de, vers):
        """Taux de change reel ; None si le web est coupe ou injoignable."""
        if self.mode_web == "jamais":
            return None
        _etat, taux = self.attente.attendre(
            lambda: devises.lire_taux(de, vers), 8, self._patienter("Taux de change…")
        )
        self._liberer()
        return taux

    def commande_mcp(self, contenu, avec_historique=True):
        """« /mcp » : liste les outils locaux/distants ou prépare un appel (accord obligatoire)."""
        reste = re.sub(r"(?is)^/mcp\s*", "", contenu).strip()
        if not reste:
            self.ouvrir_mcp()
            return
        if reste.lower() in ("liste", "list", "outils"):
            self.recu, self.sources, self._detail = "", [], ""
            self.afficher("### Outils MCP\n\nLecture des serveurs configurés…", DOUX, statut="MCP")

            def rediger(resultat, erreur):
                if erreur is not None:
                    self.recu = "### Outils MCP\n\nÉchec : " + messages_erreur.lisible(erreur)
                    self.afficher(self.recu, ROUGE, statut="MCP")
                    return
                lignes = ["### Outils MCP", ""]
                if not resultat:
                    lignes.append(
                        "Aucun serveur configuré (`mcp.json`, modèle `mcp.exemple.json`)."
                    )
                for nom, info in resultat.items():
                    marque = " (distant)" if info.get("distant") else ""
                    if info["erreur"]:
                        lignes.append(f"- **{nom}**{marque} : échec — {info['erreur']}")
                        continue
                    outils = ", ".join(f"`{o['nom']}`" for o in info["outils"]) or "aucun"
                    lignes.append(f"- **{nom}**{marque} : {outils}")
                self.recu = "\n".join(lignes)
                self.afficher(self.recu, statut="MCP")

            en_fond.lancer(lambda: mcp.lister_tous(), rediger, self)
            return
        m = re.match(r"^(\S+)\s+(\S+)(?:\s+(.+))?$", reste, re.S)
        if not m:
            self.afficher(
                'Usage : `/mcp`, `/mcp liste`, ou `/mcp serveur outil {"argument": "valeur"}`.',
                DOUX,
                statut="MCP",
            )
            return
        serveur, outil, brut = m.group(1), m.group(2), (m.group(3) or "{}").strip()
        try:
            arguments = json.loads(brut)
        except ValueError:
            arguments = None
        if not isinstance(arguments, dict):
            self.afficher(
                "Arguments MCP invalides : écris un objet JSON, par exemple `{}`.",
                DOUX,
                statut="MCP",
            )
            return
        self.proposer_appel_mcp(serveur, outil, arguments)

    def lancer(self, systeme, contenu, avec_historique, texte_analyse=None):
        contenu = routage.canonique(contenu)  # « /Leçon » = « /lecon », comme l'aiguilleur
        self.demande_en_attente = None
        self._reessai_cloud = False
        self._cloud_utilise = False
        try:
            self.minuteur_memoire.stop()
        except Exception as exc:
            journal.exception("barre_envoi_minuteur", exc)
        if not texte_analyse:
            self._etiquette_source = ""
        self._note_routage = ""
        self._note_reprise = ""
        self._note_verif = ""
        self._moteur_reponse = ""
        self._outil_exact = False
        self._outil = ""
        self._reessai_local = False
        self._file_attente_ajoutee = False
        self._colab_consentement_propose = False
        self._colab_a_demarrer = False
        self._tour_document = None
        self._skill_utilisee = ""
        self._sans_colab = False
        self._categorie_nim = None
        self.demande = (systeme, contenu, avec_historique)
        self._locaux = None
        self._extraits = []
        self._prive = False
        self._donnees_perso = False
        self._purger_table()  # une nouvelle demande repart toujours d'une table vide
        if re.match(r"(?is)^/r[ée]seau\s*$", contenu):
            self.recu, self.sources, self._detail = "", [], ""
            self.afficher(audit_reseau.resume(langue.t), statut="Confidentialité")
            return
        if re.match(r"(?is)^/mcp(?:\s|$)", contenu):
            self.commande_mcp(contenu, avec_historique)
            return
        if re.match(r"(?is)^/skills?(?:\s|$)", contenu):
            self.commande_skill(contenu)
            return
        if re.match(r"(?is)^/mode(?:\s|$)", contenu):
            self.commande_mode(contenu)
            return
        if re.match(r"(?is)^/lecons(?:\s|$)", contenu):
            self.commande_lecons(contenu)
            return
        if re.match(r"(?is)^/lecon(?:\s|$)", contenu):
            self.commande_lecon(contenu)
            return
        if re.match(r"(?is)^/(?:fichiers|lire|ecrire|écrire)(?:\s|$)", contenu):
            self.commande_coding(contenu)
            return
        if re.match(r"(?is)^/image(?:\s|$)", contenu):
            self._lancer_image(re.sub(r"(?is)^/image\s*", "", contenu).strip())
            return
        if self.document is not None:
            document, self.document = self.document, None
            self._lancer_document(systeme, contenu, document)
            return
        forcer_local = bool(getattr(self, "mode_hors_ligne", False))
        trouve = re.match(r"(?is)/local\s+(.+)", contenu)
        if trouve:  # « /local ... » : cette question ne quitte pas la machine
            forcer_local = True
            contenu = trouve.group(1).strip()
            self.demande = (systeme, "/local " + contenu, avec_historique)
            self._prive = True
        elif filtre_sensible.detecter(contenu)[0]:
            # 5.8 : l'envoi en ligne reste possible, mais seulement pseudonymise
            self._donnees_perso = True
        self.recu = ""
        self._detail = ""
        self.sources = []
        self.hors_ligne = False
        self._image_utilisee = False
        image, self.image = self.image, None

        # 0. Image jointe : le modele local ne voit pas les images
        if image:
            messages = [
                {"role": "system", "content": systeme},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": contenu or "Décris cette image en détail."},
                        {"type": "image_url", "image_url": {"url": image}},
                    ],
                },
            ]
            self._image_utilisee = True
            self._note_routage = "Image · NVIDIA Nemotron VL"
            sensible, pourquoi = filtre_sensible.detecter(contenu)
            if sensible:
                self.afficher(
                    f"Ta demande contient des données personnelles ({pourquoi}) : "
                    "l'image n'est pas envoyée. Reformule sans elles et joins-la à nouveau.",
                    statut="Image non envoyée",
                )
                return
            if not self.cle_nim():
                self.afficher(
                    "Une image demande le modèle vision : configure la clé "
                    "NVIDIA (menu → Configurer la clé API NVIDIA…).",
                    statut="Vision : clé requise",
                )
                return
            etat_image = self.quota_nim.etat()
            if not etat_image.disponible:
                self.afficher(
                    f"{etat_image.raison_blocage or 'Quota atteint'} : réessaie dans un instant.",
                    statut="Vision : quota",
                )
                return
            self._proposer_cloud(
                "vision",
                "Cette demande contient une image : le modèle local ne la voit pas.",
                etat_image,
                messages,
                contenu,
                False,
            )
            return

        # 0. Question courte (« et pour x^5 ? ») : on reprend le fil de la memoire
        if avec_historique and not contenu.startswith("/"):
            try:
                suite, sujet = memoire_obsidian.reformuler(contenu)
            except Exception as exc:
                journal.exception("memoire_reformulation", exc)
                suite, sujet = contenu, ""
            if sujet and suite != contenu:
                self._note_reprise = f"Reprise : {sujet}"[:70]
                contenu = suite
                self.demande = (systeme, contenu, avec_historique)

        # 1. Outils locaux deterministes : un seul aiguillage, teste par le corpus
        route = routage.Aiguillage("modele")
        if avec_historique:
            self._interrompu = False
            route = routage.aiguiller(contenu, self._calculer, self._taux)
            if self._interrompu or route.etat == "annule":
                return
            if route.etat == "trop_long":
                self.afficher(
                    f"Ce calcul dépasse {calcul.DELAI:.0f} secondes : je l'ai arrêté.",
                    statut="Calcul arrêté",
                )
                return
            if route.outil == "refus":
                self.afficher(
                    "Ce calcul produit un nombre beaucoup trop grand : je ne le lance pas.",
                    statut="Calcul refusé",
                )
                return
            if route.application is not None and route.application.requiert_confirmation:
                self.demande_en_attente = {
                    "type": "app_fermeture",
                    "cible": route.application.cible,
                }
                self.afficher(route.reponse, statut="Confirmation requise")
                return
            if route.outil != "modele":
                self.busy = True
                self._outil_exact = True
                self._outil = route.outil
                self.recu = route.reponse
                self.fini()
                return

        if (
            self.mode == "agent"
            and avec_historique
            and self.document is None
            and not self.image
            and not re.match(r"(?is)^/(?:local|web)\b", contenu)
        ):
            self.lancer_agent(systeme, contenu)
            return

        messages = [{"role": "system", "content": systeme}]
        self._note_memoire = ""
        if avec_historique:
            if MEMOIRE > 0:
                # un petit modele suit mieux avec un historique court
                messages += [
                    {"role": m["role"], "content": m["content"][:800]}
                    for m in self.historique[-2 * MEMOIRE :]
                ]
            niveau = self._niveau()
            voulues = niveau["notes"] if self.notes_en_ligne else 0
            try:
                extraits = memoire_obsidian.chercher(
                    contenu, max(memoire_obsidian.MAX_CARTES, voulues)
                )
            except Exception as exc:
                journal.exception("memoire_recherche", exc)
                extraits = []
            self._extraits = extraits  # le local n'en lit que les 3 premiers
            locales = extraits[: memoire_obsidian.MAX_CARTES]
            if locales:
                messages.append(
                    {
                        "role": "system",
                        "content": memoire_obsidian.texte_contexte(locales),
                    }
                )
                self._note_memoire = f"Mémoire : {len(locales)} note(s)"
        messages.append({"role": "user", "content": contenu})
        skill, self.skill = self.skill, None  # utilisee une fois : le menu la repropose
        self._skill_utilisee = skill.nom if skill else ""
        if skill and filtre_sensible.detecter(skill.consigne)[0]:
            self._donnees_perso = True
        messages = self.avec_mode(self.avec_lecons(self._avec_skill(messages, skill), False))

        self._locaux = messages

        # 2. Cascade N0 -> N1 (score local) -> N2 (local modeles_locaux ou cloud NVIDIA)
        resultat = routage.cascade(
            contenu,
            self._calculer,
            self._taux,
            n0=route,
            mode=self.mode_en_ligne,
            cle=bool(self.cle_nim()) or self.cloud_libre(),
            cle_refusee=self._cle_nim_invalide,
            quota=self.quota_nim.etat(),
            forcer_local=forcer_local,
            externe=texte_analyse is not None,
            texte_supplementaire=(texte_analyse or "") + ("\n" + skill.consigne if skill else ""),
            pseudo=True,  # les donnees sensibles sont pseudonymisees, pas interdites
            entreprise_interdit=self.en_ligne_interdit(),
        )
        action = "en_ligne" if resultat.decision == "cloud" else resultat.decision
        motif = resultat.motif
        # Choix explicite d'un modele Sigma dans la barre : Auto garde le routage ci-dessus.
        decision = choix_modele.resoudre(
            modele_sigma_valide(getattr(self, "modele_sigma", "auto")),
            action_auto=action,
            motif_auto=motif,
            colab_pret=not (reseau.coupe() or self._hors_ligne_force()) and colab_sigma.actif(),
            en_ligne_interdit=self.en_ligne_interdit(),
            reseau_coupe=reseau.coupe(),
            cle_presente=bool(self.cle_nim()),
            cle_refusee=self._cle_nim_invalide,
        )
        if decision.action == "refus":
            message = langue.t(decision.message)
            if decision.statut == "Colab non démarré" and self.colab_demarrable():
                self._colab_a_demarrer = True
                message = langue.t(
                    "La session Colab n'est pas démarrée. Démarre-la, puis clique sur Réessayer."
                )
            self.afficher(message, DOUX, statut=decision.statut)
            return
        action, motif = decision.action, decision.motif
        self._sans_colab, self._categorie_nim = decision.sans_colab, decision.categorie_nim
        journal.evenement(
            "routage",
            action=action,
            sans_colab=self._sans_colab,
            niveau=resultat.etage,
            cible=resultat.cible,
            latence_ms=round(resultat.latence_ms, 2),
            latence_n0_ms=round(resultat.latence_n0_ms, 2),
            score_n1=round(resultat.score_n1, 3),
        )
        if action == "local":
            if self._donnees_perso:
                self._prive = True  # reponse locale : l'echange ne rejoint pas les envois
            if (
                not forcer_local
                and not self.en_ligne_interdit()
                and self.mode_en_ligne != "jamais"
                and not self._donnees_perso
                and (reseau.circuit_ouvert() or reseau.coupe())
            ):
                self._mettre_en_file_attente(contenu, messages, motif[:120])
            self._note_routage = motif[:90]
            self._demarrer_execution(messages, contenu, avec_historique, utiliser_cloud=False)
            return
        en_ligne_msgs = self.avec_mode(
            self.avec_lecons(
                self._avec_skill(self._messages_en_ligne(systeme, contenu, avec_historique), skill),
                True,
            )
        )
        if action == "demander":  # mode « Demander à chaque fois » seulement
            self._proposer_cloud(
                "relais",
                motif,
                self.quota_nim.etat(),
                en_ligne_msgs,
                contenu,
                avec_historique,
                locaux=messages,
                avis=False,
            )
            return
        self._lancer_en_ligne(
            {
                "type": "relais",
                "messages": en_ligne_msgs,
                "locaux": messages,
                "contenu": contenu,
                "avec_historique": avec_historique,
            }
        )

    @staticmethod
    def _avec_skill(messages, skill):
        """La consigne de la skill passe juste apres la consigne systeme, jamais avant."""
        if skill is None:
            return messages
        copie = list(messages)
        place = 1 if copie and copie[0].get("role") == "system" else 0
        copie.insert(place, {"role": "system", "content": skills.message_systeme(skill)})
        return copie

    def _lancer_document(self, systeme, contenu, document):
        """Question sur un document joint.

        Le texte du document est une donnee isolee dans le prompt : ni outil, ni
        commande, ni recherche web ne partent de ce qu'il contient. Rien de brut
        n'entre dans l'historique ni dans Memoire/ (nom du fichier + question).
        Un envoi en ligne demande toujours l'accord, meme en mode Automatique.
        """
        forcer_local = bool(getattr(self, "mode_hors_ligne", False))
        trouve = re.match(r"(?is)/local\s+(.+)", contenu)
        if trouve:
            forcer_local, contenu = True, trouve.group(1).strip()
        question = re.sub(r"(?i)^/web\s+", "", contenu).strip() or "Résume ce document."
        skill, self.skill = self.skill, None
        self._skill_utilisee = skill.nom if skill else ""
        self._tour_document = (document, question, forcer_local)
        # historique et regeneration : jamais le contenu brut, seulement le nom et la question
        self.demande = (systeme, f"{documents.etiquette(document)} {question}", False)
        self._file_attente_ajoutee = False
        self.recu, self._detail, self.sources = "", "", []
        self.hors_ligne = False
        self._image_utilisee = False
        self._extraits = []
        base = [{"role": "system", "content": systeme}]
        if MEMOIRE > 0:
            base += [
                {"role": m["role"], "content": m["content"][:800]}
                for m in self.historique[-2 * MEMOIRE :]
            ]
        base.append({"role": "user", "content": question})
        locaux = self._avec_skill(documents.messages_document(question, document, base), skill)
        self._locaux = locaux

        # 5.8 : une donnee personnelle n'interdit plus l'envoi, elle est pseudonymisee
        self._purger_table()
        self._donnees_perso = False
        self._prive = forcer_local
        suffixe = " · texte tronqué" if document.tronque else ""
        resultat = routage.cascade(
            question,
            self._calculer,
            self._taux,
            n0=routage.Aiguillage("modele"),
            mode=self.mode_en_ligne,
            cle=bool(self.cle_nim()) or self.cloud_libre(),
            cle_refusee=self._cle_nim_invalide,
            quota=self.quota_nim.etat(),
            forcer_local=forcer_local,
            externe=True,
            texte_supplementaire=document.texte,
            pseudo=True,
            entreprise_interdit=self.en_ligne_interdit(),
        )
        action = "en_ligne" if resultat.decision == "cloud" else resultat.decision
        motif = resultat.motif
        if action == "local":
            self._note_routage = ("Document · " + motif)[:90] + suffixe
            self._demarrer_execution(locaux, question, False, utiliser_cloud=False)
            return
        en_ligne_msgs = self._avec_skill(
            documents.messages_document(
                question, document, self._messages_en_ligne(systeme, question, True), masquer=False
            ),
            skill,
        )  # la pseudonymisation masque, a la place de l'ancien filtre
        debut = documents.debut_envoi(document).replace("```", "'" * 3).replace("\n", "\n> ")
        motif = (
            "Un document joint ne part jamais sans ton accord, même en mode Automatique.\n\n"
            "Document : **§NOM§**"
            + (f" ({document.avertissement})" if document.tronque else "")
            + "\n\nDébut du texte envoyé :\n\n> §DEBUT§"
        )
        self._proposer_cloud(
            "relais",
            motif,
            self.quota_nim.etat(),
            en_ligne_msgs,
            question,
            False,
            locaux=locaux,
            extra={
                "document_texte": document.texte,
                "document_nom": document.nom,
                "document_debut": debut,
            },
        )

    def _lancer_image(self, description):
        """Cree une image gratuitement par le web ; le resultat s'affiche dans la reponse."""
        if not description:
            self.recu = ""
            self.afficher(
                langue.t(
                    "Écris une description de l'image dans la barre, puis choisis "
                    "« Créer une image » (clic droit)."
                ),
                DOUX,
                statut="Créer une image",
            )
            return
        if self.en_ligne_interdit():
            self.recu = ""
            self.afficher(
                langue.t("L'envoi en ligne est interdit par ton entreprise."),
                DOUX,
                statut="Image non créée",
            )
            return
        if filtre_sensible.detecter(description)[0]:
            self.recu = ""
            self.afficher(
                langue.t(
                    "Ta demande contient des données personnelles : l'image n'est "
                    "pas créée. Reformule sans elles."
                ),
                DOUX,
                statut="Image non créée",
            )
            return
        if reseau.coupe():
            self.recu = ""
            self.afficher(
                langue.t("Le réseau est coupé : impossible de créer une image."),
                DOUX,
                statut="Image non créée",
            )
            return
        self.recu = ""
        self._detail = ""
        self.sources = []
        self.hors_ligne = False
        self._image_utilisee = False
        self._outil_exact = True
        self._image_en_cours = True
        self._image_debut = time.monotonic()
        self._file_attente_ajoutee = False
        self._image_creee = ""
        self._erreur_image = None
        self.busy = True
        self.stop = threading.Event()
        self.file = queue.Queue()
        self.etat_bouton()
        self.pulsation.start()
        self.afficher("", DOUX, statut="Création de l'image… · Échap pour arrêter")
        self.placer()

        def travail():
            resultat, erreur = "", None
            try:
                octets, type_mime = image_web.generer(description, stop=self.stop)
                if not self.stop.is_set():
                    resultat = str(image_web.enregistrer(octets, type_mime))
            except image_web.ErreurImage as exc:
                if not self.stop.is_set():
                    erreur = ("simple", str(exc))
            except Exception as exc:
                if not self.stop.is_set():
                    erreur = ("message", str(exc))
            if self.stop.is_set():
                return
            if resultat:
                self.file.put(("image", resultat))
            if erreur:
                self.file.put(("erreur_image", erreur))
            self.file.put(("fin_image", None))

        threading.Thread(target=travail, daemon=True).start()
        self.lecteur.start()

    def _fini_image(self):
        if not self._image_en_cours:
            return
        self._image_en_cours = False
        self.busy = False
        self.lecteur.stop()
        self.pulsation.stop()
        self.etat_bouton()
        chemin, erreur = self._image_creee, self._erreur_image
        self._image_creee, self._erreur_image = "", None
        if erreur:
            genre, texte = erreur if isinstance(erreur, tuple) else ("message", str(erreur))
            corps = texte if genre == "simple" else messages_erreur.lisible(texte)
            self.afficher(
                "**" + langue.t("Création impossible.") + "**\n\n" + corps,
                ROUGE,
                statut="Image non créée",
            )
        elif chemin:
            self.recu = f"![Image créée]({Path(chemin).as_uri()})"
            self.afficher(self.recu, statut="Image créée", suivre=True)
        else:
            self.afficher("Arrêté.", DOUX, statut="Arrêté")
        self.champ.selectAll()
        self.champ.setFocus()
        QApplication.beep()
