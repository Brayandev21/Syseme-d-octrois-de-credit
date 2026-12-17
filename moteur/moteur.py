import json
from pathlib import Path

from moteur.regles import evaluer_regle

FICHIER = Path(__file__).parent.parent / "donnees" / "regles.json"


def charger_regles():
    return json.loads(FICHIER.read_text(encoding="utf-8"))


def decider(dossier):
    details = []
    for r in charger_regles():
        # On garde seulement les règles qui concernent ce dossier
        if r["etablissement"] != dossier["etablissement"]:
            continue
        if r["cible"] not in ("tous", dossier["profil"]):
            continue
        if r["produits"] and dossier["produit"] not in r["produits"]:
            continue

        # R5 : le seuil est la durée maximale du produit
        seuil = r["seuil"]
        if r["code"] == "R5":
            seuil = dossier.get("duree_max")

        resultat, valeur = evaluer_regle(r["critere"], r["operateur"], seuil, dossier["faits"])
        details.append({"regle": r["id"], "resultat": resultat, "valeur": valeur,
                        "seuil": seuil, "consequence": r["consequence"]})

    echecs = [d["consequence"] for d in details if d["resultat"] == "non_satisfaite"]
    if "refus" in echecs:
        decision = "refusé"
    elif "attente" in echecs:
        decision = "en attente"
    elif not details or any(d["resultat"] == "non_evaluable" for d in details):
        decision = "à vérifier"
    else:
        decision = "accepté"
    return decision, details


if __name__ == "__main__":
    fotso = {
        "etablissement": "ETAB01", "produit": "AFB-CONSO",
        "profil": "salarie_du_prive", "duree_max": 24,
        "faits": {"anciennete_employeur": 3, "anciennete_domiciliation": 9,
                  "employeur_agree": 1, "duree_demandee": 12,
                  "part_salaire_mensualites": 0.29,
                  "documents_manquants": 8, "garanties_non_apportees": 0},
    }
    decision, details = decider(fotso)
    print("Décision :", decision)
    for d in details:
        print(d["regle"], d["resultat"], d["valeur"], d["seuil"])