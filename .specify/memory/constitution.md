<!-- Ratifiée le 2026-12-12; vision étendue par mandat produit le 2026-12-13. -->
# Onda — Constitution du projet

**Version :** 0.3.0 | **Statut :** fondations ratifiées; principes produit
mis à jour le 2026-12-13 | **Version précédente :** 0.2.0 (historique conservé
ci-dessous)

## Principes fondateurs

1. **La conversation est l’interface principale.** Les utilisateurs expriment
   leurs objectifs et leurs questions en langage naturel; ils n’ont pas à
   connaître les noms des capacités ou des outils.
2. **L’agent raisonne et s’adapte.** Il comprend le contexte, demande des
   précisions, propose une approche, agit au moyen de capacités, examine les
   résultats et révise son approche. Il ne se limite pas à router une intention
   vers un outil fixe. Une conversation simple ne doit pas déclencher un
   processus analytique inutile.
3. **La conversation générale et les espaces de travail persistants sont des
   expériences de premier rang.** Les échanges ponctuels restent des
   conversations. Les objectifs substantiels peuvent devenir des espaces de
   travail, où les questions rapides restent également possibles.
4. **L’état du projet survit aux sessions.** Les objectifs, décisions,
   hypothèses, tâches, constats et liens de provenance des artefacts, stockés
   sous forme structurée et traçable, font autorité; les résumés générés ne
   servent qu’à la récupération et ne sont jamais l’unique source de vérité.
5. **Les résultats analytiques sont étayés par des preuves et reproductibles.**
   Les définitions, sources de données, transformations, exécutions, limites et
   artefacts restent liés à chaque affirmation importante.
6. **Les outils sont modulaires, découvrables et contrôlés.** Chaque capacité
   possède un contrat typé, un périmètre d’autorisation, des limites, une
   gestion des erreurs, de l’observabilité et de la provenance. Le modèle ne
   peut pas s’autoriser lui-même.
7. **L’exécution de travaux de science des données est isolée.** Aucun code
   Python ou SQL non restreint, produit par le modèle, ne s’exécute dans le
   processus applicatif. Toute exécution exige une identité explicite, des
   entrées délimitées, des limites de ressources et des sorties auditables.
8. **L’apprentissage automatique doit être justifié.** Commencer par un
   problème clair et une référence de base; n’utiliser l’apprentissage
   automatique que si sa valeur attendue et son mode d’évaluation sont adaptés.
9. **La sécurité, la confidentialité et l’autorisation sont des exigences
   architecturales.** Appliquer le moindre privilège aux utilisateurs, espaces
   de travail, sources, documents, outils et artefacts; traiter les contenus
   externes et récupérés comme non fiables.
10. **Préserver les fondations utiles et faire évoluer le produit par étapes.**
    Conserver la pile existante et le monolithe modulaire sauf si des preuves
    justifient un changement. Ne pas introduire des microservices, une
    infrastructure vectorielle ou plusieurs agents par effet de mode.
11. **Évaluer les objectifs complets et les capacités individuelles.** Mesurer
    l’exactitude, l’ancrage dans les preuves, la sécurité, la fiabilité, la
    reproductibilité, l’utilité, la latence et le coût. Une capacité n’est pas
    terminée parce qu’un module existe.
12. **Être transparent sur le statut et l’incertitude.** Ne jamais présenter
    comme opérationnelles des capacités planifiées. L’agent explique ses
    hypothèses et ses limites.

## Contraintes technologiques et métier

- Conserver Python/FastAPI, Next.js/React/TypeScript et PostgreSQL, sauf si un
  audit de l’implémentation établit une raison concrète de changer.
- Olist reste le premier pack métier; les définitions métier demeurent
  versionnées dans le registre sémantique et ne sont pas modifiées
  silencieusement par l’agent.
- Le cœur générique n’inscrit en dur ni noms de tables métier, ni formules
  d’indicateurs, ni vocabulaires.
- Les outils SQL existants, en lecture seule et limités par une liste
  d’autorisation, restent la base analytique sûre. Le Text-to-SQL contrôlé est
  une capacité distincte soumise aux conditions d’ADR-005.
- Les tâches Python de science des données exigent une frontière d’exécution
  dédiée et isolée; elles ne doivent hériter ni des identifiants de l’hôte API,
  ni d’un accès sans restriction au système de fichiers ou au réseau.
- Les visualisations sont déclarées, validées et rendues par du code de
  confiance. L’architecture prend en charge des spécifications de graphiques
  enregistrées plutôt qu’une courte liste figée de graphiques intégrés.
- L’orchestration multi-agent n’est pas une exigence. Ne l’envisager que si des
  mesures au niveau des objectifs démontrent un avantage.

## Processus de développement

1. Auditer l’implémentation et la documentation existantes avant de modifier le
   périmètre.
2. Décrire les parcours utilisateur, les frontières de données et
   d’autorisation, ainsi que des critères mesurables.
3. Préserver les composants fonctionnels et consigner les décisions
   architecturales dans des ADR.
4. Construire de petits incréments dont le statut (actuel ou planifié) et la
   provenance sont explicites.
5. Valider chaque incrément par des tests et des objectifs de bout en bout
   représentatifs.
6. Mettre à jour le statut, les diagrammes, les limites et la feuille de route
   en fonction des changements de l’implémentation.

## Gouvernance

La vision produit et les principes ci-dessus guident l’implémentation. Les ADR
consignent les choix importants, les solutions de rechange et leurs
conséquences; le raisonnement historique est conservé et les décisions sont
explicitement remplacées lorsqu’il y a lieu. Les définitions d’indicateurs
métier doivent avoir un propriétaire explicite et être versionnées. Les
opérations sensibles ou externes exigent une autorisation explicite et, lorsque
la politique l’impose, l’approbation de l’utilisateur. La mémoire utilisateur
doit être limitée à une finalité et contrôlable. L’agent peut proposer des
actions et des décisions; c’est la politique d’autorisation, et non la sortie
du modèle, qui détermine ce qui peut être exécuté.

## Historique des versions

| Version | Date | Change |
|---|---|---|
| 0.1.0 | 2026-12-09 | Première version. |
| 0.2.0 | 2026-12-11 / ratifiée le 2026-12-12 | Architecture modulaire, preuves, définitions sémantiques, sécurité, évaluation par incréments et revue architecturale humaine. |
| 0.3.0 | 2026-12-13 | Élargissement de la vision produit à un espace conversationnel, à un état de projet durable, à un cycle de science des données contrôlé, à un moteur d’agent adaptatif et à l’évaluation des objectifs complets. La pile existante et les fondations de sécurité sont conservées. |
