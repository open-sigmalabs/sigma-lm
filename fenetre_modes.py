"""Modes de Sigma dans la barre : changement, agent borne, coding, lecons, entreprise.

Chaque mode s'ajoute au comportement standard : filtre de donnees personnelles,
regle local / en ligne, confirmation d'envoi et consentement MCP restent obligatoires.
"""

from __future__ import annotations

import json
import queue
import re
import threading
from pathlib import Path

import agent
import coding
import documents
import entreprise
import filtre_sensible
import mcp
import memoire_obsidian
import modes
import pseudonymisation
import securite
import skills
import web
from interface import DOUX, ROUGE


class Modes:
    """Mixin de la fenetre Sigma."""

    # ------------------------------------------------------------ chargement
    def charger_modes(self):
        """Reglages des modes, lus une fois ; l'entreprise (lue une fois) prime."""
        self.entreprise = entreprise.lire()
        r = self.reglages
        self.mode = modes.valider(r.value("mode", modes.DEFAUT))
        self.dossier_coding = str(r.value("dossier_coding", "") or "")
        self.apprentissage_actif = str(r.value("apprentissage", False)).lower() in ("true", "1")
        self.etapes_agent = modes.etapes_valides(r.value("etapes_agent", modes.ETAPES_DEFAUT))
        self._avis_modes = []
        e = self.entreprise
        if e.actif:
            if e.mode:
                self.mode = e.mode
            if e.dossier_coding:
                self.dossier_coding = e.dossier_coding
            if e.apprentissage is not None:
                self.apprentissage_actif = e.apprentissage
            if e.en_ligne is False:
                self.mode_en_ligne = "jamais"
            self._avis_modes += e.avertissements
        elif self.mode == "entreprise" or e.etat in ("invalide", "droits"):
            if self.mode == "entreprise":
                self.mode = modes.DEFAUT  # pas de fichier valide : on ne garde pas ce mode
            if e.etat in ("invalide", "droits"):
                self._avis_modes.append(e.message)

    def verrou(self, option: str) -> bool:
        return self.entreprise.est_verrouille(option)

    def afficher_avis_modes(self):
        """Avertissements du fichier entreprise (clés inconnues, fichier refusé…)."""
        if self._avis_modes:
            self.afficher(
                "**Fichier entreprise**\n\n" + "\n".join(f"- {a}" for a in self._avis_modes),
                DOUX,
                statut="Entreprise",
            )
            self._avis_modes = []

    def verrouille_liste(self) -> list:
        return list(self.entreprise.verrouille) if self.entreprise.actif else []

    def en_ligne_interdit(self) -> bool:
        return self.entreprise.actif and self.entreprise.en_ligne is False

    def pastille_mode(self) -> str:
        return "" if self.mode == modes.DEFAUT else modes.pastille(self.mode)

    def mode_disponible(self, mode: str) -> bool:
        return mode != "entreprise" or self.entreprise.actif

    # --------------------------------------------------------------- dialogues
    def confirmer_action(self, titre: str, corps: str, oui: str = "Autoriser") -> bool:
        """Montre ce qui va se passer et attend un clic (remplace-le dans les tests)."""
        from fenetre_dialogue import DialogueConfirmer

        return DialogueConfirmer(self, titre, corps, oui).exec() == 1

    def valider_lecon(self, titre: str, contenu: str):
        """(ok, titre, contenu) : l'utilisateur relit et corrige avant l'ecriture."""
        from fenetre_dialogue import DialogueLecon

        d = DialogueLecon(self, titre, contenu)
        ok = d.exec() == 1
        t, c = d.resultat()
        return ok, t, c

    # ------------------------------------------------------------------- /mode
    def commande_mode(self, contenu):
        action, argument = modes.analyser(contenu)
        self.recu, self.sources, self._detail = "", [], ""
        if action == "voir":
            self.recu = modes.texte_liste(self.mode)
            self.afficher(self.recu, statut=f"Mode {modes.pastille(self.mode)}")
        elif action == "inconnu":
            self.afficher(
                f"Mode « {argument} » inconnu. Tape `/mode` pour la liste.",
                DOUX,
                statut="Mode inconnu",
            )
        else:
            self.changer_mode(argument)

    def changer_mode(self, mode: str, confirmer: bool = True) -> bool:
        mode = modes.valider(mode)
        if mode == self.mode:
            self.afficher(f"Mode {modes.LIBELLES[mode]} déjà actif.", DOUX, statut="Mode inchangé")
            return False
        if self.verrou("mode"):
            self.afficher(
                "Le mode est imposé par ton entreprise : changement refusé.",
                ROUGE,
                statut="Mode verrouillé",
            )
            return False
        if not self.mode_disponible(mode):
            self.afficher(
                "Le mode entreprise est indisponible : " + self.entreprise.message,
                ROUGE,
                statut="Mode indisponible",
            )
            return False
        if confirmer and not self.confirmer_action(
            "Changer de mode ?",
            f"Passer de « {modes.LIBELLES[self.mode]} » à « {modes.LIBELLES[mode]} ».\n\n"
            f"{modes.DESCRIPTIONS[mode]}\n\nLe filtre de données personnelles, la règle "
            "local / en ligne, la confirmation d'envoi et l'accord MCP restent obligatoires.",
            "Changer",
        ):
            self.afficher("Mode inchangé.", DOUX, statut="Annulé")
            return False
        ancien, self.mode = self.mode, mode
        self.reglages.setValue("mode", mode)
        modes.journaliser(ancien, mode)
        self._rafraichir_mode()
        self.afficher(
            f"Mode **{modes.LIBELLES[mode]}** actif. {modes.DESCRIPTIONS[mode]}",
            DOUX,
            statut=f"Mode {modes.pastille(mode)}",
        )
        return True

    def _rafraichir_mode(self):
        suite = f" · {self.pastille_mode()}" if self.pastille_mode() else ""
        self.champ.setPlaceholderText("Demande à Sigma" + suite)
        self.update()

    def choisir_dossier_coding(self, dossier: str) -> bool:
        if self.verrou("dossier_coding"):
            return False
        self.dossier_coding = str(dossier or "")
        self.reglages.setValue("dossier_coding", self.dossier_coding)
        return True

    def basculer_apprentissage(self, actif: bool) -> bool:
        if self.verrou("apprentissage"):
            return False
        self.apprentissage_actif = bool(actif)
        self.reglages.setValue("apprentissage", self.apprentissage_actif)
        return True

    def regler_etapes_agent(self, n) -> None:
        self.etapes_agent = modes.etapes_valides(n)
        self.reglages.setValue("etapes_agent", self.etapes_agent)

    # ----------------------------------------------------------------- lecons
    def dossier_lecons(self) -> Path:
        return memoire_obsidian.VAULT / "apprentissage"

    def _lecons_actives(self) -> bool:
        return self.mode == "apprentissage" and self.apprentissage_actif

    def commande_lecon(self, contenu):
        """« /lecon [texte] » : propose une lecon, rien n'est ecrit sans validation."""
        if self.busy:
            return
        if not self._lecons_actives():
            self.afficher(
                "Les leçons demandent le mode **Apprentissage** activé "
                "(`/mode apprentissage`, puis Réglages → Mode).",
                DOUX,
                statut="Apprentissage inactif",
            )
            return
        texte = re.sub(r"(?is)^/lecon\b", "", contenu).strip()
        if texte:
            titre, corps = skills.proposer_lecon(texte)
        else:
            titre, corps = skills.proposer_lecon(*(self._dernier_echange() or ("", "")))
        self._enregistrer_lecon_validee(titre, corps)

    def _dernier_echange(self):
        h = self.historique
        if len(h) >= 2 and h[-2]["role"] == "user" and h[-1]["role"] == "assistant":
            return h[-2]["content"], h[-1]["content"]
        return None

    def _enregistrer_lecon_validee(self, titre, corps, nom=None):
        ok, titre, corps = self.valider_lecon(titre, corps)
        if not ok:
            self.afficher("Leçon non enregistrée.", DOUX, statut="Annulé")
            return False
        try:
            chemin = skills.enregistrer_lecon(
                self.dossier_lecons(), titre, corps, valide=True, nom=nom
            )
        except skills.ErreurSkill as exc:
            self.afficher(str(exc), ROUGE, statut="Leçon refusée")
            return False
        self.afficher(f"Leçon enregistrée : `{chemin.stem}`.", DOUX, statut="Leçon enregistrée")
        return True

    def commande_lecons(self, contenu):
        """« /lecons liste | supprime <nom> | modifie <nom> »."""
        if self.busy:
            return
        action, nom = skills.analyser_lecons(contenu)
        self.recu, self.sources, self._detail = "", [], ""
        dossier = self.dossier_lecons()
        if action == "liste":
            self.recu = skills.texte_lecons(skills.lister_lecons(dossier))
            self.afficher(self.recu, statut="Leçons")
            return
        if action == "inconnu":
            self.afficher(
                "Usage : `/lecons liste`, `/lecons supprime <nom>`, `/lecons modifie <nom>`.",
                DOUX,
                statut="Leçons",
            )
            return
        try:
            fichier, titre, corps = skills.trouver_lecon(dossier, nom)
        except skills.ErreurSkill as exc:
            self.afficher(str(exc), DOUX, statut="Leçon introuvable")
            return
        if action == "supprimer":
            if self.confirmer_action("Supprimer cette leçon ?", f"{titre}\n\n{corps}", "Supprimer"):
                skills.supprimer_lecon(dossier, fichier)
                self.afficher(
                    f"Leçon supprimée : `{fichier.removesuffix('.md')}`.",
                    DOUX,
                    statut="Leçon supprimée",
                )
            else:
                self.afficher("Leçon conservée.", DOUX, statut="Annulé")
        else:
            self._enregistrer_lecon_validee(titre, corps, nom=fichier)

    def lecons_pour_prompt(self, en_ligne: bool):
        """Lecons a joindre : en ligne, seulement celles sans donnee personnelle et si le
        niveau de contexte et l'option « notes » l'autorisent (comme les notes)."""
        if not self._lecons_actives():
            return []
        lecons = skills.lister_lecons(self.dossier_lecons())[: skills.LECONS_PROMPT_MAX]
        if not en_ligne:
            return lecons
        if not self.notes_en_ligne or self._niveau()["notes"] <= 0:
            return []
        return [l for l in lecons if not filtre_sensible.detecter(l[1] + "\n" + l[2])[0]]

    def avec_lecons(self, messages, en_ligne: bool):
        texte = skills.message_lecons(self.lecons_pour_prompt(en_ligne))
        if not texte:
            return messages
        copie = list(messages)
        place = (
            2
            if len(copie) > 1
            and copie[0].get("role") == "system"
            and copie[1].get("role") == "system"
            else (1 if copie and copie[0].get("role") == "system" else 0)
        )
        copie.insert(place, {"role": "system", "content": texte})
        return copie

    def avec_mode(self, messages):
        """Consigne propre au mode coding, apres les regles systeme."""
        if self.mode != "coding":
            return messages
        copie = list(messages)
        copie.insert(
            1 if copie and copie[0].get("role") == "system" else 0,
            {
                "role": "system",
                "content": (
                    "Mode coding : propose le code dans des blocs ```. L'utilisateur "
                    "l'enregistre lui-même avec /ecrire <chemin> après avoir vu le diff. "
                    "Tu ne lances aucune commande."
                ),
            },
        )
        return copie

    # ------------------------------------------------------------------ coding
    def commande_coding(self, contenu):
        """/fichiers [dossier], /lire <chemin>, /ecrire <chemin> (dernier bloc de code)."""
        if self.busy:
            return
        self.recu, self.sources, self._detail = "", [], ""
        if self.mode != "coding":
            self.afficher(
                "Les fichiers demandent le mode **Coding** (`/mode coding`).",
                DOUX,
                statut="Mode coding requis",
            )
            return
        m = re.match(r"(?is)^/(fichiers|lire|ecrire|écrire)\b\s*(.*)$", contenu.strip())
        commande, argument = m.group(1).lower().replace("é", "e"), m.group(2).strip()
        try:
            racine = coding.racine_valide(self.dossier_coding)
            if commande == "fichiers":
                noms = coding.lister(racine, argument)
                self.recu = "### Fichiers\n\n" + ("\n".join(f"- `{n}`" for n in noms) or "(vide)")
                self.afficher(self.recu, statut="Coding")
            elif commande == "lire":
                texte, tronque = coding.lire(racine, argument)
                nom = documents.nom_sur(argument)
                # le fichier devient un document joint : donnee non fiable, filtre, isolation
                self.document = documents.Document(
                    nom,
                    texte[: documents.CARACTERES_MAX],
                    tronque or len(texte) > documents.CARACTERES_MAX,
                    "txt",
                )
                self.etat_bouton()
                self.placer()
                self.afficher(
                    f"Fichier **{nom}** lu ({len(texte)} caractères). Pose ta question "
                    "dessus : son contenu est traité comme une donnée non fiable.",
                    DOUX,
                    statut="Fichier prêt",
                )
            else:
                self._ecrire_fichier(racine, argument)
        except coding.ErreurCoding as exc:
            self.afficher(f"{exc}", ROUGE, statut="Coding refusé")

    def _dernier_bloc_code(self) -> str:
        blocs = re.findall(r"```[^\n]*\n(.*?)```", self.recu or "", re.S)
        if not blocs and self.historique and self.historique[-1]["role"] == "assistant":
            blocs = re.findall(r"```[^\n]*\n(.*?)```", self.historique[-1]["content"], re.S)
        return blocs[-1] if blocs else ""

    def _ecrire_fichier(self, racine, chemin):
        if not chemin:
            raise coding.ErreurCoding(
                "Usage : `/ecrire <chemin>` enregistre le dernier bloc de code."
            )
        contenu = self._dernier_bloc_code()
        if not contenu.strip():
            raise coding.ErreurCoding("Aucun bloc de code dans la dernière réponse.")
        fichier = coding.verifier_chemin(racine, chemin)
        ancien = ""
        if fichier.exists():
            ancien, _t = coding.lire(racine, chemin)
        apercu = coding.diff(ancien, contenu, documents.nom_sur(chemin))
        if not self.confirmer_action(
            "Écrire dans le dossier de coding ?",
            f"Fichier : {fichier.relative_to(racine)}\n"
            + (
                "(l'ancien contenu sera sauvegardé dans .sauvegarde_coding/)\n\n"
                if ancien
                else "\n"
            )
            + apercu,
            "Écrire",
        ):
            self.afficher("Écriture annulée : rien n'a été modifié.", DOUX, statut="Annulé")
            return
        res = coding.ecrire(racine, chemin, contenu)
        suite = (
            f" Ancien contenu gardé dans `{res['sauvegarde'].relative_to(racine)}`."
            if res["sauvegarde"]
            else ""
        )
        self.afficher(
            f"Fichier {'créé' if res['cree'] else 'modifié'} : `{fichier.relative_to(racine)}`."
            + suite,
            DOUX,
            statut="Fichier écrit",
        )

    # ------------------------------------------------------------------- agent
    def lancer_agent(self, systeme, contenu):
        """Boucle d'outils locaux bornee. Le modele reste LOCAL : rien ne part en ligne."""
        self.busy = True
        self.recu = ""
        self.sources = []
        self.hors_ligne = False
        self._prive = True  # un tour d'agent reste local (outils, fichiers, notes)
        self._cloud_utilise = False
        self._outil_exact = False
        self._note_routage = "Agent · local"
        self.demande = (systeme, contenu, False)  # pas de memoire Obsidian pour ce tour
        self.file = queue.Queue()
        self.stop = threading.Event()
        self.etat_bouton()
        self.afficher("", DOUX, "Agent · Échap pour arrêter")
        threading.Thread(
            target=self._travailler_agent,
            daemon=True,
            args=(
                systeme,
                contenu,
                self.file,
                self.stop,
                self.etapes_agent,
                self.dossier_coding,
                self.mode_web,
            ),
        ).start()
        self.lecteur.start()
        self.pulsation.start()

    def _travailler_agent(self, systeme, contenu, file, stop, etapes_max, dossier, mode_web):
        # ce fil ne touche jamais a Qt : tout passe par la file
        def appeler(messages):
            return "".join(self._flux_local(messages, stop))

        def executer(outil, argument):
            return self.executer_outil_agent(outil, argument, dossier, mode_web)

        def confirmer(etape, clic):
            file.put(
                ("texte", f"> Étape {etape.numero} · `{etape.outil}` : {etape.argument[:120]}\n\n")
            )
            file.put(("statut", f"Étape {etape.numero} · {etape.outil}"))
            if not clic:
                return True
            fait, reponse = threading.Event(), {"ok": False}
            file.put(("agent_confirme", (etape, fait, reponse)))
            while not fait.wait(0.2):
                if stop.is_set():
                    return False
            return reponse["ok"]

        try:
            res = agent.boucle(
                contenu,
                systeme,
                appeler_modele=appeler,
                executer=executer,
                confirmer=confirmer,
                arreter=stop.is_set,
                etapes_max=etapes_max,
            )
            if not stop.is_set():
                file.put(("texte", res.texte + agent.pied_de_reponse(res)))
                file.put(("fin", None))
        except Exception as exc:
            file.put(("erreur", str(exc)))

    def confirmer_etape_agent(self, valeur):
        """Appele par la file : montre l'outil et l'argument, attend le clic."""
        etape, fait, reponse = valeur
        corps = f"Outil : {etape.outil}\nArgument : {etape.argument[:400]}\n\n" + (
            "Cette étape envoie une requête hors de ta machine ou peut écrire quelque chose."
            if agent.OUTILS.get(etape.outil, ("", True))[1]
            else ""
        )
        reponse["ok"] = bool(
            self.confirmer_action(
                f"L'agent demande l'étape {etape.numero}", corps, "Autoriser cette étape"
            )
        )
        fait.set()

    def executer_outil_agent(self, outil, argument, dossier, mode_web):
        """Execute UN outil autorise (appele dans le fil de l'agent)."""
        argument = (argument or "").strip()
        if not argument:
            raise agent.ErreurAgent("Argument vide.")
        if outil == "calcul":
            if securite.calcul_demesure(argument):
                raise agent.ErreurAgent("Calcul trop grand : refusé.")
            import maths_numworks

            sortie = []

            def calculer():
                # « 2+2 » seul n'est pas une phrase pour le moteur de maths : on essaie les deux formes
                sortie.append(
                    maths_numworks.repondre(argument)
                    or maths_numworks.repondre("calcule " + argument)
                )

            t = threading.Thread(target=calculer, daemon=True)
            t.start()
            t.join(15)
            if t.is_alive():
                raise agent.ErreurAgent("Calcul trop long : abandonné.")
            return str(sortie[0]) if sortie and sortie[0] else "Aucun résultat de calcul."
        if outil == "web":
            if mode_web == "jamais":
                raise agent.ErreurAgent("La recherche web est désactivée dans les réglages.")
            if self.en_ligne_interdit():
                raise agent.ErreurAgent(
                    "Ton entreprise interdit les envois en ligne : recherche web refusée."
                )
            if filtre_sensible.detecter(argument)[0] or pseudonymisation.trouver(argument):
                raise agent.ErreurAgent("La recherche contient une donnée personnelle : refusée.")
            try:
                res = web.chercher(web.requete(argument, ""), web.LOCAL)
            except Exception:
                raise agent.ErreurAgent("Recherche web impossible (réseau).") from None
            return (
                "\n".join(f"- {r['titre']} : {r['extrait']}" for r in res[:5]) or "Aucun résultat."
            )
        if outil == "lire_fichier":
            try:
                texte, tronque = coding.lire(dossier, argument)
            except coding.ErreurCoding as exc:
                raise agent.ErreurAgent(str(exc)) from None
            return texte + ("\n… (fichier tronqué)" if tronque else "")
        if outil == "memoire":
            extraits = memoire_obsidian.chercher(argument, 3)
            return memoire_obsidian.texte_contexte(extraits) or "Aucune note trouvée."
        if outil == "mcp":
            return self._agent_mcp(argument)
        raise agent.ErreurAgent("Outil inconnu.")

    def _agent_mcp(self, argument):
        m = re.match(r"^(\S+)\s+(\S+)(?:\s+(.+))?$", argument, re.S)
        if not m:
            raise agent.ErreurAgent("Format MCP : serveur outil {json}.")
        serveur, outil, brut = m.group(1), m.group(2), (m.group(3) or "{}").strip()
        try:
            arguments = json.loads(brut)
        except ValueError:
            arguments = None
        if not isinstance(arguments, dict):
            raise agent.ErreurAgent("Arguments MCP invalides.")
        try:
            serveurs = mcp.lire_config()
            cfg = serveurs.get(serveur)
            if cfg is None:
                raise agent.ErreurAgent("Serveur MCP inconnu.")
            blanche = cfg.get("outils")
            if not isinstance(blanche, list) or not blanche or outil not in blanche:
                raise agent.ErreurAgent("Outil absent de la liste blanche du serveur : refusé.")
            hote = mcp.hote_serveur(cfg) if mcp.est_distant(cfg) else ""
            ok, raison = self.entreprise.mcp_autorise(serveur, outil, hote)
            if not ok:
                raise agent.ErreurAgent(raison)
            res = mcp.appeler_outil(serveur, outil, arguments, serveurs, consentement=True)
        except mcp.ErreurMcp as exc:
            raise agent.ErreurAgent(f"MCP : {exc}") from None
        return filtre_sensible.masquer(mcp.texte_resultat(res))
