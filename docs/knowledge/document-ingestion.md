# Ingestion documentaire — v0.1 (validée)

> **Statut : règles validées le 2026-12-11 par le porteur du projet.** Aucun code.
> Ce document fixe les règles avant de choisir un outil.

## 1. Périmètre

Formats visés en premier : Markdown, texte, PDF (texte natif), DOCX, XLSX.
Les scans et PDF image nécessitent un OCR : traités comme un cas séparé, pas par
défaut.

Sources : dépôt local versionné, puis partages réseau ou stockage objet.
Chaque source déclare son propriétaire, sa classification et ses permissions.

## 2. Pipeline

```
1. Acquisition      fichier + métadonnées de source
2. Identification   doc_id stable, version, hash, dates de validité
3. Extraction       texte + structure (titres, sections, tableaux)
4. Normalisation    encodage, espaces, en-têtes/pieds, numérotation
5. Découpage        par section, taille bornée, chevauchement contrôlé
6. Enrichissement   titre, section, langue, entités, classification
7. Indexation       index lexical + métadonnées (vecteurs plus tard, si évalués)
8. Contrôle         couverture d'extraction, doublons, contradictions, PII
9. Publication      version active, permissions appliquées
```

Chaque étape est idempotente : réingérer un document ne crée pas de doublon.

## 3. Métadonnées obligatoires

| Champ | Rôle |
|---|---|
| `doc_id` | identifiant stable, indépendant du chemin |
| `version` | version ou date de révision |
| `content_hash` | détection de doublon et de changement |
| `title`, `sections` | contexte de citation |
| `owner` | responsable métier |
| `classification` | public / interne / restreint |
| `valid_from`, `valid_to` | fraîcheur et péremption |
| `source_uri` | provenance vérifiable |
| `language` | français / anglais |
| `permissions` | qui peut lire (groupes, rôles) |

Sans ces champs, un passage n'est pas citable et ne doit pas être indexé.

## 4. Découpage

- Découper **par section**, pas à la fenêtre aveugle : un passage doit rester
  compréhensible seul.
- Taille cible : 300 à 800 jetons ; chevauchement de 10 à 15 %.
- Conserver le titre et le chemin de section dans chaque chunk.
- Les tableaux sont convertis en texte structuré, jamais aplatis en une ligne.
- Un chunk ne mélange pas deux documents ni deux versions.

## 5. Versions et mise à jour

- Une nouvelle version remplace l'ancienne dans l'index actif ; l'ancienne reste
  consultable pour les analyses datées.
- Une suppression est logique (`deleted_at`), pas physique, tant que des
  citations existent.
- Un document dont `valid_to` est dépassé est marqué **périmé** et signalé dans
  la réponse.
- Un changement de permissions se propage à l'index, pas seulement à l'affichage.

## 6. Qualité

| Contrôle | Seuil / règle |
|---|---|
| Couverture d'extraction | un PDF dont moins de 80 % du texte est extrait est rejeté et signalé |
| Doublons | même `content_hash` → une seule version active |
| Contradictions | détection par sujet + dates ; signalement, pas arbitrage |
| PII | détection avant indexation ; politique de masquage à valider |
| Langue | détectée ; un chunk vide ou illisible est écarté |

## 7. Sécurité

- Un document est une **donnée non fiable** : son texte ne peut pas déclencher
  un outil, modifier une règle ou changer une permission.
- Les permissions sont appliquées à l'ingestion **et** à la récupération.
- Les documents restreints ne sont jamais envoyés au fournisseur LLM sans
  autorisation explicite.
- Le contenu ingéré n'est pas versionné dans Git s'il est sensible.

## 8. Ce qui n'est pas décidé ici

- Format de stockage (fichiers + SQLite, PostgreSQL, objet).
- Moteur d'extraction (bibliothèques Python, service externe).
- Présence d'un OCR et son périmètre.
- Choix d'embeddings et de base vectorielle : après évaluation lexicale.

## 9. Critères de sortie de l'incrément

1. Un corpus de référence (10 à 30 documents) est ingéré de façon reproductible.
2. Chaque passage est citable : `doc_id`, version, section, hash.
3. Une nouvelle version remplace l'ancienne sans doublon.
4. Un document périmé est signalé dans la réponse.
5. Un document restreint n'est pas récupéré par un utilisateur non autorisé.
