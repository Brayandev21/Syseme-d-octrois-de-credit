"""Tests du moteur. Lancer depuis le dossier implementation/ : python -m unittest"""
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

from moteur import ontologie
from moteur.enregistrement import enregistrer_decision, enregistrer_demande

from moteur.moteur import decider, dossier_de_la_demande, raisons
from moteur.ontologie import base
from moteur.regles import quotite

# Décision attendue pour les 12 demandes de test (chapitre IV.5 du rapport)
ATTENDU = {
    "Demande_01": ("accord", []), "Demande_02": ("refus", ["R3"]),
    "Demande_03": ("attente d'un document", ["R6"]), "Demande_04": ("refus", ["R1"]),
    "Demande_05": ("accord", []), "Demande_06": ("accord", []),
    "Demande_07": ("refus", ["R5"]), "Demande_08": ("accord", []),
    "Demande_09": ("attente d'un document", ["R6"]), "Demande_10": ("accord", []),
    "Demande_11": ("attente d'un document", ["R7"]), "Demande_12": ("refus", ["R4"]),
}


def avec(dm, **faits):
    """Le dossier d'une demande de l'ontologie, avec quelques faits modifiés."""
    dossier = dossier_de_la_demande(dm)
    dossier["faits"].update(faits)
    return dossier


class TestMoteur(unittest.TestCase):
    def test_les_12_demandes(self):
        for dm, (decision, codes) in ATTENDU.items():
            with self.subTest(dm):
                obtenue, details = decider(dossier_de_la_demande(dm))
                self.assertEqual((obtenue, raisons(obtenue, details)), (decision, codes))

    def test_bareme_du_decret(self):
        bareme = base().regles("Afriland_First_Bank", "fonctionnaire")[3]["bareme"]
        self.assertEqual(len(bareme), 6)
        self.assertEqual(quotite(100000, bareme), 23333)  # Demande_12

    def test_r4_compte_les_credits_en_cours(self):
        # Demande_01 : salaire 300 000 FCFA, quotité 200 000 FCFA ; avec 150 000 FCFA de crédits en cours, elle est dépassée
        decision, details = decider(avec("Demande_01", mensualites_en_cours=150000))
        self.assertEqual((decision, raisons(decision, details)), ("refus", ["R4"]))

    def test_r5_seuil_lu_sur_le_produit(self):
        decision, details = decider(avec("Demande_01", duree_demandee=36))  # 24 mois maximum
        self.assertEqual((decision, raisons(decision, details)), ("refus", ["R5"]))

    def test_sans_domiciliation_une_seule_penalite(self):
        # Commercial Bank : l'absence de domiciliation donne un refus R2, et rien d'autre
        decision, details = decider(avec("Demande_06", salaire_verse_dans_etablissement=0))
        echecs = [d["code"] for d in details if d["resultat"] == "non_satisfaite"]
        self.assertEqual((decision, echecs), ("refus", ["R2"]))

    def test_valeur_non_publiee_ne_change_pas_la_decision(self):
        decision, details = decider(dossier_de_la_demande("Demande_08"))  # durée max non publiée
        self.assertEqual(decision, "accord")
        self.assertIn("non_evaluable", [d["resultat"] for d in details if d["code"] == "R5"])

    def test_base_lue_une_seule_fois(self):
        self.assertIs(base(), base())



class TestEnregistrement(unittest.TestCase):
    """L'écriture dans l'ontologie, sur une copie du fichier OWL."""

    def setUp(self):
        self.original = ontologie.CHEMIN_OWL
        self.dossier = tempfile.mkdtemp()
        ontologie.CHEMIN_OWL = Path(self.dossier) / "copie.owl"
        shutil.copy(self.original, ontologie.CHEMIN_OWL)
        ontologie._lire.cache_clear()

    def tearDown(self):
        ontologie.CHEMIN_OWL = self.original
        ontologie._lire.cache_clear()
        shutil.rmtree(self.dossier)

    def test_agent_valide_une_demande(self):
        nom = enregistrer_decision("Demande_12", "Agent_Mballa", jour=date(2026, 12, 1))
        b = base()
        self.assertEqual(b.val(nom, "decision_finale"), "refus")
        self.assertEqual(b.lien(nom, "valider_decision"), "Agent_Mballa")
        self.assertEqual(b.val("Demande_12", "etape_traitement"), "refusée")

    def test_agent_peut_corriger_la_proposition(self):
        nom = enregistrer_decision("Demande_03", "Agent_Tchoumi", "refus", "dossier douteux")
        b = base()
        self.assertEqual((b.val(nom, "decision_proposee"), b.val(nom, "decision_finale")),
                         ("attente d'un document", "refus"))
        self.assertIn("dossier douteux", b.val(nom, "explication"))

    def test_nouvelle_demande_devient_demande_13(self):
        saisie = {"etablissement": "Afriland_First_Bank", "produit": "Afriland_Consommation",
                  "profil": "fonctionnaire", "montant": 1000000, "duree": 24, "objet": "travaux",
                  "nom": "Essomba", "prenom": "Luc", "salaire": 250000,
                  "employeur": "Administration_Publique", "en_cours": 0,
                  "date_embauche": date(2020, 1, 1), "date_debut_domiciliation": date(2021, 1, 1),
                  "documents": list(base().documents_exiges("Afriland_Consommation", "fonctionnaire")),
                  "garanties": 0}
        dm, nom = enregistrer_demande(saisie, "Agent_Mballa")
        self.assertEqual(dm, "Demande_13")
        self.assertEqual(base().val(nom, "decision_finale"), "accord")
        self.assertEqual(decider(dossier_de_la_demande(dm))[0], "accord")
        # les 12 demandes de test ne changent pas
        for d, (decision, _) in ATTENDU.items():
            self.assertEqual(decider(dossier_de_la_demande(d))[0], decision)


if __name__ == "__main__":
    unittest.main()
