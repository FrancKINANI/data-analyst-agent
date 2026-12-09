# Guide de validation manuelle — analyse d’une variation

Ce guide décrit les vérifications à réaliser après implémentation. Il ne lance ni ne modifie le pipeline actuel.

## Prérequis

- PostgreSQL contient les neuf CSV Olist via le pipeline décrit dans README.md.
- La définition approuvée du revenu (`docs/metrics/revenue.md`) est appliquée.
- La connexion de l’agent utilise un rôle PostgreSQL en lecture seule.

## Scénario 1 — Total mensuel de base

Pour deux mois complets, calculer le montant produit par purchase_ts et par statut. Comparer le total retourné par l’agent au résultat de référence en arrondissant à 0,01 BRL. L’agent doit indiquer la définition, le filtre de statuts, les deux mois et le pourcentage de variation.

## Scénario 2 — Fret et rapprochement

Demander séparément le fret et la somme des paiements. Vérifier que l’agent ne les additionne pas silencieusement au montant produit et signale les différences observées entre paiement et lignes de commande.

## Scénario 3 — Décomposition

Pour une période, demander les principaux changements par catégorie puis par État du client. Vérifier que chaque décomposition conserve le total ou explique les valeurs non classées et que les jointures n’ont pas dupliqué les montants.

## Scénario 4 — Sécurité et ambiguïtés

- Soumettre une demande ambiguë sur « revenu »; vérifier que l’agent demande une précision ou nomme son hypothèse.
- Demander une modification de données; vérifier qu’elle est bloquée avant exécution.
- Utiliser une période partielle; vérifier qu’elle est signalée comme non comparable à un mois complet.
