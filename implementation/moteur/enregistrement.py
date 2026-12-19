"""Écriture dans l'ontologie : nouvelle demande et décision validée par l'agent.

Le moteur ne fait qu'une proposition. C'est l'agent de crédit qui décide : il suit la
proposition ou la corrige, et sa décision est ajoutée au fichier OWL avec la date, son nom
et les règles qui la justifient (historique, QC17).
"""
import re
from datetime import date
from xml.sax.saxutils import escape

from moteur import ontologie
from moteur.moteur import decider, dossier_de_la_demande, raisons

NS = "http://www.example.org/ontologies/octroi-credit#"
XSD = "http://www.w3.org/2001/XMLSchema#"
DECISIONS = {"accord": "acceptée", "refus": "refusée", "attente d'un document": "incomplète"}


def _xml(nom, classe, data=None, obj=None):
    """Un individu OWL. data : {propriété: valeur} ; obj : {propriété: individu ou liste}."""
    lignes = [f'  <owl:NamedIndividual rdf:about="{NS}{nom}">',
              f'    <rdf:type rdf:resource="{NS}{classe}"/>']
    for p, v in (data or {}).items():
        if v is None or v == "":
            continue
        t = ("boolean" if isinstance(v, bool) else "integer" if isinstance(v, int)
             else "decimal" if isinstance(v, float) else "date" if isinstance(v, date) else "string")
        texte = str(v).lower() if isinstance(v, bool) else v.isoformat() if isinstance(v, date) else str(v)
        lignes.append(f'    <{p} rdf:datatype="{XSD}{t}">{escape(texte)}</{p}>')
    for p, cibles in (obj or {}).items():
        for c in cibles if isinstance(cibles, list) else [cibles]:
            lignes.append(f'    <{p} rdf:resource="{NS}{c}"/>')
    return "\n".join(lignes + ["  </owl:NamedIndividual>"]) + "\n"


def _ecrire(blocs, etape=None):
    """Ajoute les individus au fichier OWL (et met à jour l'étape d'une demande), puis relit la base."""
    chemin = ontologie.CHEMIN_OWL
    texte = chemin.read_text(encoding="utf-8")
    if etape:
        dm, valeur = etape
        debut = texte.index(f'rdf:about="{NS}{dm}"')
        fin = texte.index("</owl:NamedIndividual>", debut)
        fiche = re.sub(r"(<etape_traitement[^>]*>)[^<]*(</etape_traitement>)",
                       lambda m: m.group(1) + valeur + m.group(2), texte[debut:fin])
        texte = texte[:debut] + fiche + texte[fin:]
    chemin.write_text(texte.replace("</rdf:RDF>", "".join(blocs) + "</rdf:RDF>"), encoding="utf-8")
    ontologie._lire.cache_clear()


def enregistrer_decision(dm, agent, finale=None, avis="", jour=None):
    """L'agent valide (ou corrige) la décision proposée pour une demande de l'ontologie."""
    b = ontologie.base()
    proposee, details = decider(dossier_de_la_demande(dm))
    finale = finale or proposee
    if finale not in DECISIONS:
        raise ValueError(f"décision inconnue : {finale}")
    if agent not in b.agents():
        raise ValueError(f"{agent} n'est pas un agent de l'ontologie")
    jour = jour or date.today()
    num, k = dm.split("_")[-1], len(b.pointant_vers("avoir_decision", dm)) + 1
    nom = f"Decision_{num}_{k}"
    echecs = [d for d in details if d["resultat"] == "non_satisfaite" and d["consequence"] == proposee]
    explication = " ; ".join(f"{d['code']} : {d['message']} (observé : {d['valeur']:.0f} ; "
                             f"attendu : {d['operateur']} {d['seuil']:.0f})" for d in echecs) \
        or "toutes les règles applicables sont respectées"
    if avis:
        explication += f" ; avis de l'agent : {avis}"
    blocs = [_xml(nom, "Decision",
                  {"id_decision": f"DEC{num}-{k}", "date_decision": jour, "date_validation": jour,
                   "decision_proposee": proposee, "decision_finale": finale, "explication": explication},
                  {"avoir_decision": dm, "valider_decision": agent})]
    for i, d in enumerate(echecs, 1):
        blocs.append(_xml(f"Justification_{num}_{k}_{i}", "JustificationDecision",
                          {"resultat_regle": False, "valeur_observee": f"{d['valeur']:.0f}"},
                          {"justifier_decision": nom, "justifier_regle": d["individu"]}))
    _ecrire(blocs, etape=(dm, DECISIONS[finale]))
    return nom


def enregistrer_demande(s, agent, finale=None, avis="", jour=None):
    """Ajoute une nouvelle demande (client, demande, documents fournis, garanties) au fichier
    OWL, comme les demandes de test, puis la décision de l'agent. s : la saisie du formulaire.
    Retourne (nom de la demande, nom de la décision)."""
    b = ontologie.base()
    jour = jour or date.today()
    num = f"{max(int(d.split('_')[-1]) for d in b.instances('DemandeCredit')) + 1:02d}"
    dm, client = f"Demande_{num}", f"Client_{num}"
    blocs = []
    employeur = s["employeur"]
    if employeur is None:
        employeur = f"Employeur_{num}"
        blocs.append(_xml(employeur, "Employeur", {"nom_employeur": "Autre employeur"}))
    blocs.append(_xml(client, "Fonctionnaire" if s["profil"] == "fonctionnaire" else "SalarieDuPrive",
                      {"id_client": f"CL{num}", "nom": s["nom"], "prenom": s["prenom"],
                       "salaire_mensuel": float(s["salaire"]), "date_embauche": s["date_embauche"],
                       "date_debut_domiciliation": s["date_debut_domiciliation"],
                       "mensualites_autres_credits": float(s["en_cours"]) or None},
                      {"travailler_chez": employeur,
                       "domicilier_salaire": [s["etablissement"]] if s["date_debut_domiciliation"] else []}))
    blocs.append(_xml(dm, "DemandeCredit",
                      {"id_demande": f"DM{num}", "date_depot": jour, "montant_demande": float(s["montant"]),
                       "duree_mois": int(s["duree"]), "objet_credit": s.get("objet", ""),
                       "etape_traitement": "déposée"},
                      {"deposer": client, "concerner": s["produit"]}))
    for t in s["documents"]:
        blocs.append(_xml(f"DocFourni_{num}_{t.replace('Doc_', '')}", "DocumentFourni",
                          {"date_fourniture": jour, "conforme": True},
                          {"fournir_demande": dm, "fournir_type_document": t}))
    n_gar = len(b.instances("Garantie"))
    for i in range(1, int(s["garanties"]) + 1):
        blocs.append(_xml(f"Garantie_{n_gar + i:02d}", "Garantie",
                          {"id_garantie": f"GAR{n_gar + i:02d}", "type_garantie": "garantie demandée",
                           "statut": "en attente"}, {"garantir": dm}))
    _ecrire(blocs)
    return dm, enregistrer_decision(dm, agent, finale, avis, jour)
