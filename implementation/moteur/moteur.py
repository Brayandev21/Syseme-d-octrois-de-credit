"""Moteur d'inférence : applique les règles de l'ontologie aux faits d'un dossier."""
from datetime import date

from moteur.ontologie import PROFILS, base
from moteur.regles import evaluer_regle, quotite

ETAPES_EN_COURS = ("acceptée", "versée")  # étapes où un crédit est en remboursement


def mensualite(montant, duree, taux_annuel):
    """Mensualité constante ; sans intérêts si le taux n'est pas publié."""
    if not taux_annuel:
        return montant / duree
    t = taux_annuel / 100 / 12
    return montant * t / (1 - (1 + t) ** -duree)


def mois_entre(debut, fin):
    """Nombre de mois entiers écoulés entre deux dates."""
    return (fin.year - debut.year) * 12 + fin.month - debut.month - (fin.day < debut.day)


def mois_depuis(debut):
    """Mois entiers écoulés depuis une date jusqu'à aujourd'hui."""
    return mois_entre(debut, date.today())


def decider(dossier):
    """Évalue toutes les règles de l'établissement et propose une décision.

    Ordre de décision : une règle de refus non respectée donne « refus » ; sinon une
    règle de complétude non respectée donne « attente d'un document » ; sinon « accord ».
    Une règle non évaluable (valeur non publiée) ne change pas la décision : elle est
    signalée à l'agent, qui la vérifie.
    """
    b = base()
    faits = dict(dossier["faits"])
    # R4 compare la somme des mensualités (nouvelle + crédits en cours) à la quotité cessible
    faits["quotite_cessible"] = faits["mensualite_demandee"] + faits.get("mensualites_en_cours", 0)

    details = []
    for r in b.regles(dossier["etablissement"], dossier["profil"]):
        seuil = r["seuil"]
        if r["bareme"]:
            seuil = quotite(faits["salaire"], r["bareme"])
        if r["seuil_produit"]:
            seuil = b.val(dossier["produit"], r["seuil_produit"])
        resultat, valeur = evaluer_regle(r["critere"], r["operateur"], seuil, faits)
        details.append({"regle": r["id"], "individu": r["individu"], "critere": r["critere"], "code": r["code"], "resultat": resultat,
                        "valeur": valeur, "operateur": r["operateur"], "seuil": seuil, "consequence": r["consequence"],
                        "message": r["message"]})

    echecs = [d["consequence"] for d in details if d["resultat"] == "non_satisfaite"]
    if "refus" in echecs:
        decision = "refus"
    elif echecs:
        decision = echecs[0]
    else:
        decision = "accord"
    return decision, details


def raisons(decision, details):
    """Codes des règles non respectées qui entraînent la décision."""
    return [d["code"] for d in details
            if d["resultat"] == "non_satisfaite" and d["consequence"] == decision]


def dossier_de_la_demande(dm):
    """Construit le dossier d'une demande enregistrée dans l'ontologie (Demande_01, ...)."""
    b = base()
    depot = b.val(dm, "date_depot")
    client, produit = b.lien(dm, "deposer"), b.lien(dm, "concerner")
    etab = b.lien(produit, "proposer")
    profil = PROFILS[b.ind[client]["classe"]]

    domicilie = b.lien(client, "domicilier_salaire") == etab
    exiges = b.documents_exiges(produit, profil)
    fournis = {b.lien(f, "fournir_type_document")
               for f in b.pointant_vers("fournir_demande", dm) if b.val(f, "conforme", False)}
    manquants = [libelle for t, libelle in exiges.items() if t not in fournis]
    garanties = [g for g in b.pointant_vers("garantir", dm) if not b.val(g, "date_apport")]

    en_cours = b.val(client, "mensualites_autres_credits", 0)  # crédits dans d'autres établissements
    for autre in b.pointant_vers("deposer", client):
        if autre != dm and b.val(autre, "etape_traitement") in ETAPES_EN_COURS \
                and mois_entre(b.val(autre, "date_depot"), depot) < b.val(autre, "duree_mois"):
            en_cours += mensualite(b.val(autre, "montant_demande"), b.val(autre, "duree_mois"),
                                   b.val(b.lien(autre, "concerner"), "taux_annuel"))

    faits = {
        "anciennete_employeur": mois_entre(b.val(client, "date_embauche"), depot),
        "anciennete_domiciliation": mois_entre(b.val(client, "date_debut_domiciliation"), depot) if domicilie else 0,
        "salaire_verse_dans_etablissement": int(domicilie),
        "employeur_agree": int(b.lien(client, "travailler_chez") in b.employeurs_agrees(etab)),
        "duree_demandee": b.val(dm, "duree_mois"),
        "salaire": b.val(client, "salaire_mensuel"),
        "mensualite_demandee": mensualite(b.val(dm, "montant_demande"), b.val(dm, "duree_mois"),
                                          b.val(produit, "taux_annuel")),
        "mensualites_en_cours": en_cours,
        "documents_manquants": len(manquants) if exiges else None,
        "garanties_non_apportees": len(garanties),
    }
    return {"etablissement": etab, "produit": produit, "profil": profil,
            "faits": faits, "documents_a_apporter": manquants}


if __name__ == "__main__":
    for dm in base().instances("DemandeCredit"):
        decision, details = decider(dossier_de_la_demande(dm))
        print(f"{dm} : {decision}", " ".join(raisons(decision, details)))
