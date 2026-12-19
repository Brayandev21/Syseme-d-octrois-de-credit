from datetime import date

import streamlit as st
from streamlit import config

from moteur.enregistrement import DECISIONS, enregistrer_decision, enregistrer_demande
from moteur.moteur import decider, dossier_de_la_demande, mensualite, mois_depuis
from moteur.ontologie import base

REF = base()  # la base de connaissances : le fichier OWL, lu une seule fois

EXPLICATIONS = {
    "anciennete_employeur": "Ancienneté chez l'employeur insuffisante (minimum : {s} mois).",
    "anciennete_domiciliation": "Domicilier le salaire depuis au moins {s} mois.",
    "salaire_verse_dans_etablissement": "Faire verser le salaire dans cette institution.",
    "employeur_agree": "L'employeur n'est pas agréé par cette institution.",
    "duree_demandee": "Réduire la durée à {s} mois au maximum.",
    "quotite_cessible": "Mensualités trop élevées : au plus {s} FCFA par mois, crédits en cours compris. "
                        "Réduire le montant ou allonger la durée.",
    "documents_manquants": "Apporter les documents manquants.",
    "garanties_non_apportees": "Apporter les garanties demandées.",
}


def afficher_resultat(dossier):
    """Affiche la décision proposée par le moteur et la retourne."""
    decision, details = decider(dossier)
    st.header("Résultat")
    bandeaux = {"accord": st.success, "refus": st.error}
    bandeaux.get(decision, st.warning)(f"Décision proposée : {decision.upper()}")
    taux = REF.val(dossier["produit"], "taux_annuel")
    note = "" if taux else " (sans intérêts, taux non publié)"
    st.write(f"Mensualité estimée : {dossier['faits']['mensualite_demandee']:,.0f} FCFA{note}")

    echecs = [d for d in details if d["resultat"] == "non_satisfaite"]
    if echecs:
        st.subheader("Ce qu'il faut faire")
        for d in echecs:
            st.write("- " + EXPLICATIONS[d["critere"]].format(s=f"{d['seuil']:,.0f}"))
        if dossier["documents_a_apporter"]:
            st.write("Documents à apporter : " + ", ".join(dossier["documents_a_apporter"]))
    inconnues = [d["regle"] for d in details if d["resultat"] == "non_evaluable"]
    if inconnues:
        st.info("À vérifier par l'agent (valeur non publiée) : " + ", ".join(inconnues))
    with st.expander("Détail des règles appliquées"):
        st.table([{k: d[k] for k in ("regle", "resultat", "valeur", "seuil", "consequence")}
                  for d in details])
    st.caption("Proposition à valider par l'agent ou le comité de crédit.")
    return decision


def decision_agent(proposee, cle):
    """L'agent de crédit garde la main : il suit la proposition du moteur ou la corrige."""
    agents = REF.agents()
    agent = st.selectbox("Agent de crédit", list(agents), format_func=agents.get, key=f"agent-{cle}")
    finale = st.radio("Décision finale", list(DECISIONS), index=list(DECISIONS).index(proposee),
                      horizontal=True, key=f"finale-{cle}")
    avis = st.text_input("Avis de l'agent", key=f"avis-{cle}")
    if finale != proposee and not avis:
        st.warning("Expliquez pourquoi vous ne suivez pas la proposition.")
        return None
    return agent, finale, avis


# Mode sombre par défaut ; l'interrupteur de la barre latérale passe en mode clair
theme = "light" if st.sidebar.toggle("Mode clair") else "dark"
if config.get_option("theme.base") != theme:
    config.set_option("theme.base", theme)
    st.rerun()

st.title("Aide à la décision de crédit")
page_demande, page_ontologie = st.tabs(["Nouvelle demande", "Demandes enregistrées"])

with page_demande:
    st.header("1. La demande")
    etabs = REF.etablissements()
    etab = st.selectbox("Institution financière", list(etabs), format_func=etabs.get)
    produits = REF.produits(etab)
    codes = list(produits)
    code = st.selectbox("Type de crédit", codes, format_func=produits.get,
                        index=next((i for i, c in enumerate(codes)
                                    if REF.documents_exiges(c, "tous")), 0))
    montant = st.number_input("Montant demandé (FCFA)", min_value=10000, value=800000, step=50000)
    duree = st.number_input("Durée demandée (mois)", min_value=1, value=10)

    st.header("2. Le client")
    profil = st.selectbox("Profil", ["salarie_du_prive", "fonctionnaire"],
                          format_func={"salarie_du_prive": "Salarié du privé",
                                       "fonctionnaire": "Fonctionnaire"}.get)
    employeurs = REF.employeurs()
    employeur = st.selectbox("Employeur", list(employeurs) + [None],
                             format_func=lambda e: employeurs.get(e, "Autre"))
    salaire = st.number_input("Salaire mensuel (FCFA)", min_value=1, value=250000, step=10000)
    en_cours = st.number_input("Mensualités des crédits en cours (FCFA)", min_value=0, value=0, step=5000)
    ancien = date(2000, 1, 1)
    embauche = st.date_input("Date d'embauche", value=date(2024, 1, 1), min_value=ancien, max_value=date.today())
    domicilie = st.checkbox("Le salaire est versé dans cette institution")
    debut_dom = None
    if domicilie:
        debut_dom = st.date_input("Domicilié depuis le", value=date(2025, 1, 1), min_value=ancien, max_value=date.today())

    st.header("3. Le dossier")
    requis = REF.documents_exiges(code, profil)
    if requis:
        st.write("Cochez les documents fournis et conformes :")
        fournis = [t for t, d in requis.items() if st.checkbox(d, key=f"{code}-{d}")]
        manquants = [d for t, d in requis.items() if t not in fournis]
    else:
        st.info("La liste des documents de ce crédit n'est pas publiée.")
        fournis, manquants = [], None
    autres = st.number_input("Autres garanties demandées mais non apportées", min_value=0, value=0)

    saisie = {"etablissement": etab, "produit": code, "profil": profil, "montant": montant,
              "duree": duree, "salaire": salaire, "employeur": employeur, "en_cours": en_cours,
              "date_embauche": embauche, "date_debut_domiciliation": debut_dom,
              "documents": fournis, "garanties": autres}
    if st.button("Évaluer la demande", type="primary"):
        st.session_state["evaluee"] = saisie
    if st.session_state.get("evaluee") == saisie:  # effacé dès qu'une donnée change
        faits = {
            "anciennete_employeur": mois_depuis(embauche),
            "anciennete_domiciliation": mois_depuis(debut_dom) if debut_dom else 0,
            "salaire_verse_dans_etablissement": int(domicilie),
            "employeur_agree": int(employeur in REF.employeurs_agrees(etab)),
            "duree_demandee": duree,
            "salaire": salaire,
            "mensualite_demandee": mensualite(montant, duree, REF.val(code, "taux_annuel")),
            "mensualites_en_cours": en_cours,
            "documents_manquants": None if manquants is None else len(manquants),
            "garanties_non_apportees": autres,
        }
        proposee = afficher_resultat({"etablissement": etab, "produit": code, "profil": profil,
                                      "faits": faits, "documents_a_apporter": manquants or []})

        st.header("4. Décision de l'agent")
        nom = st.text_input("Nom du client")
        prenom = st.text_input("Prénom du client")
        choix = decision_agent(proposee, "nouvelle")
        if choix and st.button("Enregistrer dans l'ontologie", disabled=not nom):
            dm, dec = enregistrer_demande(dict(saisie, nom=nom, prenom=prenom), *choix)
            del st.session_state["evaluee"]
            st.session_state["message"] = f"{dm} et {dec} enregistrées dans le fichier OWL."
            st.rerun()
    if "message" in st.session_state:
        st.success(st.session_state.pop("message"))

with page_ontologie:
    dm = st.selectbox("Demande", REF.instances("DemandeCredit"))
    client, produit = REF.lien(dm, "deposer"), REF.lien(dm, "concerner")
    st.write(f"{REF.val(client, 'prenom', '')} {REF.val(client, 'nom', '')} · "
             f"{REF.val(produit, 'libelle_produit')} ({etabs[REF.lien(produit, 'proposer')]}) · "
             f"{REF.val(dm, 'montant_demande'):,.0f} FCFA sur {REF.val(dm, 'duree_mois')} mois · "
             f"étape : {REF.val(dm, 'etape_traitement')}")
    proposee = afficher_resultat(dossier_de_la_demande(dm))

    st.header("Décision de l'agent")
    historique = [{"décision": x, "date": REF.val(x, "date_validation"),
                   "proposée": REF.val(x, "decision_proposee"), "finale": REF.val(x, "decision_finale"),
                   "agent": REF.agents().get(REF.lien(x, "valider_decision"))}
                  for x in REF.pointant_vers("avoir_decision", dm)]
    if historique:
        st.table(historique)
    choix = decision_agent(proposee, dm)
    if choix and st.button("Valider et enregistrer dans l'ontologie"):
        st.session_state["message_dm"] = f"{enregistrer_decision(dm, *choix)} enregistrée dans le fichier OWL."
        st.rerun()
    if "message_dm" in st.session_state:
        st.success(st.session_state.pop("message_dm"))
