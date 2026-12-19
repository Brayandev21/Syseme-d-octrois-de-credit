"""Lecture de la base de connaissances : le fichier OWL du projet.

C'est la seule source de données du programme : établissements, produits,
documents exigés, employeurs agréés et règles R1 à R7 (critère, opérateur,
seuil, conséquence) sont lus ici. Le fichier n'est lu qu'une fois.
"""
import re
import xml.etree.ElementTree as ET
from datetime import date
from functools import lru_cache
from pathlib import Path

CHEMIN_OWL = (Path(__file__).resolve().parents[2]
              / "ontologie_et_graphe" / "octroi_credit_complet_faits.owl")

RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
OWL = "{http://www.w3.org/2002/07/owl#}"
SOUS_CLASSES = {
    "ProduitCredit": {"CreditScolaire", "CreditConsommation", "CreditAutomobile", "CreditImmobilier"},
    "Client": {"Fonctionnaire", "SalarieDuPrive"},
}
PROFILS = {"Fonctionnaire": "fonctionnaire", "SalarieDuPrive": "salarie_du_prive"}


def _valeur(texte, type_xsd):
    if type_xsd.endswith(("integer", "int")):
        return int(texte)
    if type_xsd.endswith(("decimal", "double", "float")):
        return float(texte)
    if type_xsd.endswith("boolean"):
        return texte.strip().lower() == "true"
    if type_xsd.endswith("date"):
        return date.fromisoformat(texte.strip())
    return texte


class Base:
    """Les individus de l'ontologie : {nom: {"classe", "data", "obj"}}."""

    def __init__(self, chemin=CHEMIN_OWL):
        self.ind = {}
        for el in ET.parse(chemin).getroot().iter(OWL + "NamedIndividual"):
            fiche = {"classe": None, "data": {}, "obj": {}}
            for ch in el:
                prop = ch.tag.split("}")[-1]
                cible = ch.get(RDF + "resource")
                if ch.tag == RDF + "type":
                    fiche["classe"] = cible.split("#")[-1]
                elif cible:
                    fiche["obj"].setdefault(prop, []).append(cible.split("#")[-1])
                else:
                    fiche["data"].setdefault(prop, []).append(
                        _valeur(ch.text or "", ch.get(RDF + "datatype", "")))
            self.ind[el.get(RDF + "about").split("#")[-1]] = fiche

    # ---- accès de base
    def instances(self, classe):
        classes = {classe} | SOUS_CLASSES.get(classe, set())
        return sorted(n for n, f in self.ind.items() if f["classe"] in classes)

    def val(self, x, prop, defaut=None):
        v = self.ind[x]["data"].get(prop)
        return v[0] if v else defaut

    def lien(self, x, prop):
        v = self.ind[x]["obj"].get(prop)
        return v[0] if v else None

    def pointant_vers(self, prop, cible):
        return sorted(n for n, f in self.ind.items() if cible in f["obj"].get(prop, []))

    # ---- connaissances utilisées par l'interface et le moteur
    def etablissements(self):
        return {e: self.val(e, "nom_etablissement", e) for e in self.instances("EtablissementFinancier")}

    def employeurs(self):
        return {e: self.val(e, "nom_employeur", e) for e in self.instances("Employeur")}

    def produits(self, etab):
        return {p: self.val(p, "libelle_produit", p) for p in self.instances("ProduitCredit")
                if self.lien(p, "proposer") == etab}

    def employeurs_agrees(self, etab):
        return {self.lien(a, "agreer_employeur") for a in self.pointant_vers("agreer_etablissement", etab)}

    def documents_exiges(self, produit, profil):
        """Documents exigés {type de document: libellé} ; vide si l'ontologie n'en publie aucun."""
        types = [self.lien(d, "exiger_type_document") for d in self.pointant_vers("exiger_produit", produit)
                 if self.val(d, "exige_pour", "tous") in ("tous", profil)]
        return {t: self.val(t, "libelle_document", t) for t in types}

    def agents(self):
        return {a: f"{self.val(a, 'prenom_agent', '')} {self.val(a, 'nom_agent', a)}".strip()
                for a in self.instances("Agent")}

    def regles(self, etab, profil):
        """Règles de l'établissement qui s'appliquent au profil, dans l'ordre R1 à R7.

        Deux formes de seuil sont lues dans condition_application :
        - « tranche de A à B » / « tranche au-delà de A » : les tranches R4 du barème
          sont regroupées en une seule règle dont le seuil est un barème ;
        - « Le seuil est la <propriété> du produit » : le seuil est lu sur le produit (R5).
        """
        regles, bareme, tranches = [], [], []
        for r in self.instances("Regle"):
            if self.lien(r, "definir_regle") != etab:
                continue
            if self.val(r, "type_client_cible", "tous") not in ("tous", profil):
                continue
            cond = self.val(r, "condition_application", "") or ""
            regle = {"id": r, "individu": r, "code": self.val(r, "code"), "ordre": self.val(r, "ordre", 99),
                     "critere": self.val(r, "critere"), "operateur": self.val(r, "operateur"),
                     "seuil": self.val(r, "seuil"), "consequence": self.val(r, "consequence"),
                     "message": self.val(r, "message_explication", ""),
                     "seuil_produit": None, "bareme": None}
            tranche = re.search(r"tranche (?:de (\d+) à (\d+)|au-delà de (\d+))", cond)
            if tranche:
                bas = int(tranche.group(1) or tranche.group(3))
                haut = int(tranche.group(2)) if tranche.group(2) else None
                bareme.append((bas, haut, regle["seuil"]))
                tranches.append(r)
                if len(bareme) == 1:
                    regles.append(dict(regle, seuil=None, bareme=bareme, individu=r))
                continue
            produit = re.search(r"seuil est la (\w+) du produit", cond)
            if produit:
                regle["seuil_produit"] = produit.group(1)
            regles.append(regle)
        bareme.sort()
        for regle in regles:
            if regle["bareme"]:  # une seule règle R4 : ses tranches sont nommées ensemble
                regle["id"] = f"{tranches[0]} à {tranches[-1]}" if len(tranches) > 1 else tranches[0]
        return sorted(regles, key=lambda x: (x["ordre"], x["id"]))


@lru_cache(maxsize=None)
def _lire(chemin):
    return Base(chemin)


def base():
    """La base de connaissances, lue une seule fois (relue après un enregistrement)."""
    return _lire(CHEMIN_OWL)
