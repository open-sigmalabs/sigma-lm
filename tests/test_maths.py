"""Tests de maths, calcul, devises et verification des enonces."""

from __future__ import annotations

from tests.commun import *  # noqa: F401,F403
from tests.commun import _Isole, _pomper, charger_sigma_module  # noqa: F401


class TestMathsNumWorks(unittest.TestCase):
    def test_equations_et_systemes(self):
        rep = maths_numworks.repondre("résous l'équation x^2 - 5x + 6 = 0")
        self.assertIsNotNone(rep)
        self.assertNotIn("NumWorks", rep)
        self.assertIn("On calcule le discriminant", rep)
        self.assertIn("2", rep)
        self.assertIn("3", rep)
        self.assertIn("```sigma-graph", rep)
        rendu_txt = markdown_vue.formater_latex(rep)
        self.assertNotIn(r"\frac", rendu_txt)
        self.assertIn("Δ", rendu_txt)
        self.assertIn("√", rendu_txt)

        sys_rep = maths_numworks.repondre("résous le système x + y = 5; x - y = 1")
        self.assertIsNotNone(sys_rep)
        self.assertIn("3", sys_rep)
        self.assertIn("2", sys_rep)
        self.assertIn("```sigma-graph", sys_rep)

    def test_derivees_et_tangente(self):
        rep = maths_numworks.repondre("dérivée de x^3 - 3x + 1")
        self.assertIsNotNone(rep)
        self.assertIn("3 x^{2} - 3", rep)
        self.assertIn("```sigma-graph", rep)

        tan = maths_numworks.repondre("tangente à x^2 en x = 2")
        self.assertIsNotNone(tan)
        self.assertIn("y = 4 x - 4", tan)

    def test_racines_mal_ecrites(self):
        # une faute d'orthographe ne doit pas transformer le mot en variables
        for question, attendu in (
            ("racine carée de 25", "5"),
            ("racine carre de 25", "5"),
            ("racine caré de 16", "4"),
        ):
            rep = maths_numworks.repondre(question)
            self.assertIsNotNone(rep, question)
            self.assertNotIn("exp(", rep, question)
            self.assertIn("\\sqrt", rep, question)
            self.assertIn(attendu, rep, question)
        self.assertIn("\\sqrt{25}", maths_numworks.repondre("racine carée de 25"))
        self.assertIn("\\sqrt[3]{27}", maths_numworks.repondre("racine cubik de 27"))
        self.assertIn("\\sqrt[4]{16}", maths_numworks.repondre("racine quatrième de 16"))

    def test_integrales_et_limites(self):
        integ = maths_numworks.repondre("intégrale de x^2 de 0 à 3")
        self.assertIsNotNone(integ)
        self.assertIn("9", integ)
        self.assertIn("```sigma-graph", integ)

        prim = maths_numworks.repondre("primitive de cos(x)")
        self.assertIsNotNone(prim)
        self.assertIn("sin(x)", prim)

        lim = maths_numworks.repondre("limite de sin(x)/x quand x tend vers 0")
        self.assertIsNotNone(lim)
        self.assertIn("1", lim)
        self.assertIn("```sigma-graph", lim)

    def test_suites_matrices_stats_et_etude(self):
        suite_exp = maths_numworks.repondre("suite u_n = (2n + 1)/(n + 1)")
        self.assertIsNotNone(suite_exp)
        self.assertIn("2", suite_exp)
        self.assertIn("```sigma-graph", suite_exp)

        suite_rec = maths_numworks.repondre("u0 = 1, u_{n+1} = 0.5*u_n + 2")
        self.assertIsNotNone(suite_rec)
        self.assertIn("2,5", suite_rec)

        mat = maths_numworks.repondre("matrice [[1, 2], [3, 4]]")
        self.assertIsNotNone(mat)
        self.assertIn("-2", mat)
        self.assertIn("```sigma-graph", mat)

        mat_mul = maths_numworks.repondre("[[1, 2], [3, 4]] * [[2, 0], [0, 2]]")
        self.assertIsNotNone(mat_mul)
        self.assertIn("8", mat_mul)

        stats = maths_numworks.repondre("statistiques [10, 12, 14, 16, 18]")
        self.assertIsNotNone(stats)
        self.assertIn("14", stats)
        self.assertIn("```sigma-graph", stats)

        bino = maths_numworks.repondre("loi binomiale B(10, 0.5) P(X = 5)")
        self.assertIsNotNone(bino)
        self.assertIn("0,246094", bino)

        norm = maths_numworks.repondre("loi normale N(0, 1) P(X <= 0)")
        self.assertIsNotNone(norm)
        self.assertIn("0,5", norm)

        etude = maths_numworks.repondre("étude de f(x) = x^2 - 4")
        self.assertIsNotNone(etude)
        self.assertIn("paire", etude)
        self.assertIn("```sigma-graph", etude)


class TestArithmetique(unittest.TestCase):
    def test_pgcd_et_ppcm(self):
        cas = (
            ("PGCD de 48 et 36", "12"),
            ("pgcd(48, 36)", "12"),
            ("pgcd 48 36", "12"),
            ("plus grand commun diviseur de 48 et 36", "12"),
            ("PPCM de 4 et 6", "12"),
            ("ppcm(21, 6)", "42"),
            ("plus petit commun multiple de 8 et 12", "24"),
        )
        for question, attendu in cas:
            rep = maths_numworks.repondre(question)
            self.assertTrue(rep, question)
            self.assertIn(attendu, rep.replace(" ", ""), question)

        # l'algorithme d'Euclide est explicite, pas juste le resultat
        self.assertIn("Euclide", maths_numworks.repondre("PGCD de 48 et 36"))

    def test_premiers_et_diviseurs(self):
        rep = maths_numworks.repondre("97 est-il premier ?")
        self.assertIn("est un nombre premier", rep)

        rep = maths_numworks.repondre("91 est-il premier ?")
        self.assertIn("n'est pas premier", rep)
        self.assertIn("7", rep)

        rep = maths_numworks.repondre("décompose 360 en facteurs premiers")
        self.assertIn("2^3", rep)
        self.assertIn("3^2", rep)
        self.assertIn("5", rep)

        # un entier seul n'est pas confie au solveur algebrique
        self.assertIn("2^2 × 3 × 7", maths_numworks.repondre("factorise 84"))

        rep = maths_numworks.repondre("liste des diviseurs de 36")
        for diviseur in ("1", "6", "9", "18", "36", "9 diviseurs"):
            self.assertIn(diviseur, rep)

        rep = maths_numworks.repondre("nombres premiers jusqu'à 50")
        self.assertIn("47", rep)
        self.assertIn("15", rep)  # il y a 15 premiers jusqu'a 50

    def test_arithmetique_ne_deborde_pas(self):
        # une question sans arithmetique ne doit rien renvoyer
        self.assertIsNone(maths_numworks.repondre("explique la photosynthèse"))
        self.assertIsNone(maths_numworks.repondre("raconte la révolution de 1789"))


class TestFactorisationSymbolique(unittest.TestCase):
    def test_polynomes(self):
        rep = maths_numworks.repondre("décompose x^2 - 1 en facteurs")
        self.assertIn("x - 1", rep)
        self.assertIn("x + 1", rep)

        rep = maths_numworks.repondre("factorise x^2 - 4x + 4")
        self.assertIn("x - 2", rep)

        rep = maths_numworks.repondre("factorise x^3 - 8")
        self.assertIn("x - 2", rep)
        self.assertIn("x^2 + 2", rep)

        rep = maths_numworks.repondre("factorise 2x^2 + 4x")
        self.assertIn("x + 2", rep)

    def test_irreductible_et_non_regression(self):
        rep = maths_numworks.repondre("factorise x^2 + 1")
        self.assertIn("ne se factorise pas", rep)

        # factorisation reelle : racines irrationnelles
        rep = maths_numworks.repondre("factorise x^2 - 2")
        self.assertIn("√2", rep)
        self.assertIn("sur les réels", rep)

        # racines mixtes : un facteur reel de degre 1 et un de degre 2
        rep = maths_numworks.repondre("factorise x^3 - 2")
        self.assertIn("∛2", rep)
        self.assertIn("sur les réels", rep)

        # les entiers restent du ressort de l'arithmetique
        self.assertIn("2^2 × 3 × 7", maths_numworks.repondre("factorise 84"))

        # les autres solveurs ne sont pas court-circuites
        self.assertIn("dérivée", maths_numworks.repondre("dérivée de x^2"))
        self.assertIn("x = 2", maths_numworks.repondre("résous x^2 - 5x + 6 = 0"))


class TestCalculSepare(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_reponse(self):
        calculateur = calcul.Calculateur()
        try:
            etat, rep = calculateur.calculer("dérivée de x^3", delai=60)
            self.assertEqual(etat, "ok")
            self.assertIn("3 x^{2}", rep)
        finally:
            calculateur.arreter()

    def test_delai_et_annulation(self):
        lent = [sys.executable, "-c", "import time; time.sleep(30)"]
        calculateur = calcul.Calculateur(commande=lent)
        try:
            self.assertEqual(calculateur.calculer("x", delai=0.5)[0], "trop_long")
            QTimer.singleShot(400, calculateur.annuler)
            self.assertEqual(calculateur.calculer("x", delai=20)[0], "annule")
        finally:
            calculateur.arreter()


class TestDevises(unittest.TestCase):
    def test_conversion_et_panne(self):
        self.assertEqual(devises.analyser("1 000 euros en dollars"), (1000.0, "EUR", "USD"))
        self.assertIn("**110 $ US**", devises.rediger(100, "EUR", "USD", (1.1, "2026-12-11")))
        self.assertIn("11/12/2026", devises.rediger(100, "EUR", "USD", (1.1, "2026-12-11")))
        self.assertIn("ne pas l'inventer", devises.rediger(100, "EUR", "USD", None))


class TestEnoncesEtVerificateur(unittest.TestCase):
    def test_enonces_en_texte(self):
        ok, detail = problemes_texte.verifier_integrite()
        self.assertTrue(ok, detail)

        distance = problemes_texte.repondre(
            "Un train roule à 90 km/h pendant 2 h 30. Quelle distance parcourt-il ?"
        )
        self.assertIn("225", distance)

        partage = problemes_texte.repondre(
            "Partager 120 € entre trois personnes selon le ratio 2:3:5"
        )
        for montant in ("24,00", "36,00", "60,00"):
            self.assertIn(montant, partage)

        # Les enonces ne doivent pas etre captes par les autres outils
        self.assertIsNone(
            outils.repondre(
                "Un train roule à 90 km/h pendant 2 h 30. Quelle distance parcourt-il ?"
            )
        )

    def test_verificateur_de_calculs(self):
        self.assertEqual(verificateur.controler("17 × 4 = 68"), [])
        self.assertEqual(verificateur.controler("15 % de 240 = 36"), [])
        faux = verificateur.controler("Le total vaut 7 × 8 = 58.")
        self.assertEqual(len(faux), 1)
        self.assertIn("56", faux[0]["attendu"])
        self.assertIn("56", verificateur.bloc_alerte(faux))
        # Un calcul cite dans du code n'est pas juge
        self.assertEqual(verificateur.controler("`a = 2 + 2 = 5`"), [])

    def test_reprise_des_questions_courtes(self):
        import memoire_obsidian

        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp) / "Memoire"
            with (
                mock.patch.object(memoire_obsidian, "VAULT", vault),
                mock.patch.object(memoire_obsidian, "BASE", vault / ".memoire.db"),
            ):
                memoire_obsidian.enregistrer("dérivée de x^3", "La dérivée de x³ est 3 x².")
                suite, sujet = memoire_obsidian.reformuler("et pour x^5 ?")
                self.assertEqual(suite, "dérivée de x^5")
                self.assertIn("x^3", sujet)
                # Question longue : on n'y touche pas
                self.assertEqual(
                    memoire_obsidian.reformuler("explique-moi la photosynthèse en détail"),
                    ("explique-moi la photosynthèse en détail", ""),
                )


class TestDevisesEnLettres(unittest.TestCase):
    def test_nombres_en_lettres(self):
        cas = {
            "cent euros en dollars": 100,
            "Cent euros en dollars ?": 100,
            "un euro en dollars": 1,
            "vingt et un euros en dollars": 21,
            "quatre-vingts euros en dollars": 80,
            "quatre vingt un euros en dollars": 81,
            "quatre-vingt-dix euros en dollars": 90,
            "soixante-dix euros en dollars": 70,
            "dix sept euros en dollars": 17,
            "mille yens en euros": 1000,
            "deux mille cinq cents euros en dollars": 2500,
            "trois cent quarante-deux dollars en euros": 342,
            "un million de yens en euros": 1_000_000,
            "combien valent vingt dollars en euros": 20,
            "combien de dollars pour cent euros": 100,
        }
        for phrase, valeur in cas.items():
            analyse = devises.analyser(phrase)
            self.assertIsNotNone(analyse, phrase)
            self.assertEqual(analyse[0], valeur, phrase)

    def test_suites_absurdes_et_phrases_hors_sujet(self):
        for phrase in (
            "deux trois euros en dollars",
            "mille mille euros en dollars",
            "cent pour cent sûr",
            "mille mercis",
            "un euro c'est combien de centimes ?",
            "mille euros",
            "cent euros en euros",
        ):
            self.assertIsNone(devises.analyser(phrase), phrase)

    def test_chiffres_ne_touche_pas_le_reste(self):
        self.assertEqual(devises.chiffres("bonjour le monde"), "bonjour le monde")
        self.assertEqual(devises.chiffres("100 euros en dollars"), "100 euros en dollars")
        self.assertEqual(devises.chiffres("vingt-deux euros"), "22 euros")

    def test_aiguillage_et_reponse(self):
        route = routage.aiguiller(
            "cent euros en dollars",
            lambda q: ("ok", None),
            lambda d, v: (1.1, "2026-12-18"),
            simuler=True,
        )
        self.assertEqual(route.outil, "devise")
        self.assertIn("110", route.reponse)


class TestPhrasesOrdinaires(unittest.TestCase):
    def test_pas_de_maths_sur_du_francais(self):
        for q in (
            "Quelle est la suite logique de ce projet ?",
            "Quelle est l'intégrale des œuvres de Victor Hugo ?",
        ):
            self.assertIsNone(maths_numworks.repondre(q), q)
        self.assertIsNotNone(maths_numworks.repondre("dérivée de x^3"))

    def test_pas_de_carte_sans_lieu(self):
        for q in (
            "Comment aller mieux quand on est stressé ?",
            "Comment aller plus loin avec Python ?",
            "Trajet de vie : comment le raconter dans un CV ?",
        ):
            self.assertIsNone(cartes.analyser_demande(q), q)
        for q in ("comment aller à Clisson", "itinéraire vers Nantes", "itinéraire Cholet"):
            self.assertIsNotNone(cartes.analyser_demande(q), q)

    def test_phrase_qui_commence_par_quitte(self):
        self.assertIsNone(
            apps_controle.executer_demande("Quitte ou double, explique l'expression", dry_run=True)
        )

    def test_calcul_montre_la_question(self):
        rep = maths_numworks.repondre("Combien font 2+2*3 ?")
        self.assertIn("2+2 \\times 3", rep)
        self.assertIn("**$8$**", rep)
