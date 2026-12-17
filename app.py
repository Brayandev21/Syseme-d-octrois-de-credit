import json
from datetime import date
from pathlib import Path

import streamlit as st

from moteur.moteur import decider

fichier = Path(__file__).parent / "donnees" / "referentiel.json"
REF = json.loads(fichier.read_text(encoding="utf-8"))
BANQUES = ["ETAB01", "ETAB02", "ETAB03"]


def mois_depuis(debut):
    auj = date.today()
    return (auj.year - debut.year) * 12 + auj.month - debut.month - (auj.day < debut.day)


st.title("Aide à la décision de crédit")

st.header("1. La demande")
etab = st.selectbox("Institution financière", list(REF["etablissements"]),
                    format_func=REF["etablissements"].get)
codes = [c for c, p in REF["produits"].items() if p["etablissement"] == etab]
code = st.selectbox("Type de crédit", codes,
                    format_func=lambda c: REF["produits"][c]["libelle"])
produit = REF["produits"][code]
montant = st.number_input("Montant demandé (FCFA)", min_value=10000, value=800000, step=50000)
duree = st.number_input("Durée demandée (mois)", min_value=1, value=10)

st.header("2. Le client")
profil = st.selectbox("Profil", ["salarie_du_prive", "fonctionnaire"],
                      format_func={"salarie_du_prive": "Salarié du privé",
                                   "fonctionnaire": "Fonctionnaire"}.get)
employeur = st.selectbox("Employeur", REF["employeurs"])
salaire = st.number_input("Salaire mensuel (FCFA)", min_value=1, value=250000, step=10000)
ancien = date(2000, 1, 1)
embauche = st.date_input("Date d'embauche", value=date(2024, 1, 1), min_value=ancien, max_value=date.today())
domicilie = st.checkbox("Le salaire est versé dans cette institution")
debut_dom = None
if domicilie:
    debut_dom = st.date_input("Domicilié depuis le", value=date(2025, 1, 1), min_value=ancien, max_value=date.today())

st.header("3. Le dossier")
requis = produit["documents"] + (produit["documents_prive"] if profil == "salarie_du_prive" else [])
if requis:
    st.write("Cochez les documents fournis et conformes :")
    manquants = [d for d in requis if not st.checkbox(d, key=f"{code}-{d}")]
else:
    st.info("La liste des documents de ce crédit n'est pas publiée.")
    manquants = None
autres = st.number_input("Autres garanties demandées mais non apportées", min_value=0, value=0)

if st.button("Évaluer la demande", type="primary"):
    if produit["taux"]:
        t = produit["taux"] / 100 / 12
        mensualite = montant * t / (1 - (1 + t) ** -duree)
    else:
        mensualite = montant / duree  # taux non publié

    sans_dom = 1 if etab in BANQUES and not domicilie else 0
    agrees = REF["agrements"].get(etab, [])
    faits = {
        "anciennete_employeur": mois_depuis(embauche),
        "anciennete_domiciliation": mois_depuis(debut_dom) if debut_dom else 0,
        "salaire_verse_dans_etablissement": int(domicilie),
        "employeur_agree": int(employeur in agrees),
        "duree_demandee": duree,
        "part_salaire_mensualites": mensualite / salaire,
        "documents_manquants": None if manquants is None else len(manquants),
        "garanties_non_apportees": autres + sans_dom,
    }
    decision, details = decider({"etablissement": etab, "produit": code, "profil": profil,
                                 "duree_max": produit["duree_max"], "faits": faits})

    st.header("Résultat")
    bandeaux = {"accepté": st.success, "refusé": st.error}
    bandeaux.get(decision, st.warning)(f"Décision proposée : {decision.upper()}")
    note = "" if produit["taux"] else " (sans intérêts, taux non publié)"
    st.write(f"Mensualité estimée : {mensualite:,.0f} FCFA{note}")

    explications = {
        "anciennete_employeur": "Ancienneté chez l'employeur insuffisante (minimum : {s} mois).",
        "anciennete_domiciliation": "Domicilier le salaire depuis au moins {s} mois.",
        "salaire_verse_dans_etablissement": "Faire verser le salaire dans cette institution.",
        "employeur_agree": "L'employeur n'est pas agréé par cette institution.",
        "duree_demandee": "Réduire la durée à {s} mois au maximum.",
        "part_salaire_mensualites": "Mensualité trop élevée : au plus {p:.0%} du salaire. Réduire le montant ou allonger la durée.",
        "documents_manquants": "Apporter les documents manquants.",
        "garanties_non_apportees": "Apporter les garanties demandées.",
    }
    criteres = {r["id"]: r["critere"] for r in json.loads(
        (fichier.parent / "regles.json").read_text(encoding="utf-8"))}
    echecs = [d for d in details if d["resultat"] == "non_satisfaite"]
    if echecs:
        st.subheader("Ce qu'il faut faire")
        for d in echecs:
            s = d["seuil"]
            st.write("- " + explications[criteres[d["regle"]]].format(s=s, p=s))
        if manquants:
            st.write("Documents à apporter : " + ", ".join(manquants))
    inconnues = [d["regle"] for d in details if d["resultat"] == "non_evaluable"]
    if inconnues:
        st.info("À vérifier par l'agent (valeur non publiée) : " + ", ".join(inconnues))
    with st.expander("Détail des règles appliquées"):
        st.table(details)
    st.caption("Proposition à valider par l'agent ou le comité de crédit.")