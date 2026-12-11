# Recherche et décisions

Cette note consigne les décisions de conception tirées du projet existant et de l’inspection locale des CSV. Aucun CSV n’a été modifié.

## Décisions

### D1 — Conserver Olist comme source de validation initiale
**Décision** : utiliser les neuf fichiers CSV Olist existants et le modèle PostgreSQL déjà décrit dans docs/schema.md.  
**Raison** : le modèle contient commandes, lignes d’articles, paiements, produits, clients, vendeurs, avis, géolocalisation et traductions, donc des relations réalistes pour l’analyse multi-tables.  
**Alternative** : ajouter un dataset synthétique; reporté jusqu’à ce que des cas contrôlés soient nécessaires.

### D2 — Séparer prix produit, fret et paiements
**Décision proposée** : prendre order_items.price comme montant produit; suivre freight_value séparément et utiliser payments.payment_value pour rapprochement seulement.  
**Raison** : les paiements sont des versements et ne sont pas identiques au montant des lignes; l’inspection trouve 1 076 commandes où la somme prix + fret et la somme des paiements diffèrent de plus de 0,01.  
**Statut** : approuvée le 2026-12-09; référence `docs/metrics/revenue.md`.

### D3 — Inclure les produits sans traduction de catégorie
**Décision** : conserver la catégorie source même quand la traduction anglaise manque.  
**Raison** : la source produit comprend pc_gamer et portateis_cozinha_e_preparadores_de_alimentos, absents des 71 traductions. L’ETL actuel ne remplit la table catégorie qu’à partir du fichier de traduction alors que la colonne produit porte une FK; l’import peut donc échouer.  
**Traitement prévu** : charger l’union des catégories de traduction et des catégories produits, traduction anglaise nullable.

### D4 — Agréger au grain avant toute jointure de faits
**Décision** : ramener paiements, lignes de commande et avis à un grain compatible avant de les joindre pour produire une analyse.  
**Raison** : une commande peut avoir plusieurs lignes, paiements et avis; joindre les tables brutes simultanément peut gonfler les sommes.

### D5 — Adopter un parcours agent minimal
**Décision** : commencer par une connexion PostgreSQL en lecture seule, génération et validation SQL, exécution bornée et réponse sourcée.  
**Raison** : cette tranche valide le cœur du projet; L’orchestration et l’observabilité sont maison, sans LangGraph ni LangSmith (ADR-011). L’interface, elle, est décidée : Next.js + React + TypeScript, Tailwind + shadcn/ui, API FastAPI (`docs/ui.md`).

## Contrôles locaux en lecture seule

- Neuf CSV; 1 550 922 enregistrements au total, hors en-têtes.
- Volumes confirmés : commandes 99 441; lignes d’articles 112 650; paiements 103 886; avis 99 224; produits 32 951; clients 99 441; vendeurs 3 095; géolocalisation 1 000 163; traductions 71.
- Les identifiants de commandes, clients, produits et vendeurs utilisés dans les relations inspectées ne présentent pas de clés étrangères orphelines.
- Les catégories source sans traduction sont pc_gamer et portateis_cozinha_e_preparadores_de_alimentos.
- 1 076 commandes dépassent un écart de 0,01 entre le total des lignes (prix + fret) et les paiements. Ce contrôle ne doit pas être traité comme un critère d’échec de chaque commande.
- Les montants proposés sont supposés exprimés en BRL; confirmer cette devise dans la définition métier.

## Non-décisions

- Version précise de Python, modèle de langage et fournisseur LLM.
- Version de Next.js, de React et de FastAPI, et bibliothèque de graphiques (Recharts, ECharts ou visx).
- Déploiement, authentification multi-utilisateur, quotas de production et stratégie de rafraîchissement.
- Revenu brut, revenu net, remboursements, marge ou reconnaissance comptable : ces notions ne sont pas déductibles des seuls CSV.
