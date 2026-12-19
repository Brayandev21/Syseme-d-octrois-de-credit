# Aide à la décision de crédit : guide

## 1. Une seule base de connaissances : l'ontologie

Le programme ne contient aucune donnée métier. Tout est lu dans
`ontologie_et_graphe/octroi_credit_complet_faits.owl` :

| Ce qui est lu | Dans l'ontologie |
|---|---|
| Établissements, produits, durée maximale, taux | `EtablissementFinancier`, `ProduitCredit` (`duree_max_mois`, `taux_annuel`) |
| Documents exigés par produit et par profil | `DocumentExige` (`exige_pour`) |
| Employeurs agréés | `Agrement` |
| Règles R1 à R7 | `Regle` : `critere`, `operateur`, `seuil`, `type_client_cible`, `consequence`, `message_explication` |
| Barème du décret n° 94/197/PM (R4) | les six tranches `Regle_R4_T1` à `T6` de chaque établissement |

Pour changer un seuil, ajouter une banque ou un produit, on modifie l'ontologie
(par exemple dans Protégé) ; le code ne change pas. Le fichier est lu une seule fois.

## 2. Organisation

```
implementation/
├── app.py                interface (Streamlit)
├── moteur/
│   ├── ontologie.py      lecture du fichier OWL
│   ├── regles.py         évaluation d'une règle (critère, opérateur, seuil) et barème R4
│   ├── moteur.py         application des règles et décision proposée
│   └── enregistrement.py écriture dans l'OWL : nouvelle demande et décision de l'agent
└── tests/test_moteur.py  tests
```

Le dossier `implementation/` doit rester dans le dossier du projet, à côté de
`ontologie_et_graphe/`.

**Ordre de décision** : une règle de refus (R1 à R5) non respectée donne **refus** ;
sinon une règle de complétude (R6, R7) non respectée donne **attente d'un document** ;
sinon **accord**. Une condition que l'établissement ne publie pas (par exemple la durée
maximale chez Express Union) est signalée « à vérifier par l'agent » sans changer la décision.

Deux seuils ne sont pas un simple nombre ; le moteur les lit dans `condition_application` :
- **R4** : la somme des mensualités (nouveau crédit + crédits en cours) est comparée à la
  quotité cessible, calculée avec les tranches du barème ;
- **R5** : « Le seuil est la duree_max_mois du produit » : le seuil est lu sur le produit.

## 3. Installation et lancement

Python 3.9 ou plus. Dans un terminal ouvert dans `implementation/` :

```bash
pip install -r requirements.txt
streamlit run app.py
```

Le navigateur s'ouvre sur `http://localhost:8501` (`Ctrl + C` pour arrêter).

## 4. Utilisation

L'interface reprend la page d'origine : **1. La demande**, **2. Le client**, **3. Le dossier**,
puis *Évaluer la demande* et le **Résultat**. Trois ajouts seulement :

- le champ *Mensualités des crédits en cours*, utilisé par R4 ;
- **4. Décision de l'agent** : le moteur ne fait qu'une **proposition**. L'agent choisit son nom
  et la décision finale ; il peut suivre la proposition ou la corriger (il écrit alors son avis).
  *Enregistrer dans l'ontologie* ajoute au fichier OWL le client, la demande, les documents
  fournis, les garanties et la décision de l'agent : la demande devient `Demande_13`,
  `Demande_14`, etc. ;
- l'onglet **Demandes enregistrées** : rejoue une demande du graphe, montre l'historique de
  ses décisions (QC17) et permet à l'agent de valider la sienne.

Chaque décision enregistrée contient la date, l'agent, la décision proposée, la décision
finale et les règles non respectées ; l'étape de la demande passe à acceptée, refusée ou incomplète.

**Documents** : l'ontologie (comme la collecte de données) ne publie pas la liste des documents
de certains crédits (crédits automobile, immobilier et scolaire d'Afriland, prêt personnel CCA,
plusieurs crédits des microfinances). Pour eux, la page affiche « La liste des documents de ce
crédit n'est pas publiée » et R6 est à vérifier par l'agent.

**Mode sombre** par défaut ; l'interrupteur *Mode clair* de la barre latérale passe en mode clair.

Gardez une copie de `octroi_credit_complet_faits.owl` avant une démonstration : les
enregistrements le modifient.

## 5. Vérifications (sans interface)

Depuis `implementation/` :

```bash
python -m moteur.moteur   # décision pour les 12 demandes de l'ontologie
python -m unittest        # 10 tests : les 12 décisions attendues, barème R4, crédits en cours, R5,
                          # domiciliation, et l'enregistrement (sur une copie du fichier OWL)
```

## 6. Limites

- *Évaluer la demande* n'écrit rien : seul le bouton d'enregistrement modifie le fichier OWL.
- La date de dépôt d'une nouvelle demande est la date du jour.
- Les documents cochés sont considérés comme conformes.
