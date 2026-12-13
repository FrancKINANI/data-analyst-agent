<!-- BEGIN:nextjs-agent-rules -->

## Cette version de Next.js diffère de celles que vous connaissez

Cette version introduit des changements incompatibles : les API, conventions
et structures de fichiers peuvent différer de celles connues. Avant d’écrire du
code, consultez le guide pertinent dans `node_modules/next/dist/docs/` (chemin
résolu depuis le dossier de ce fichier; dans un monorepo, le paquet `next` peut
ne pas être visible depuis la racine du dépôt). Tenez compte des avis de
dépréciation.

Ce bloc est écrit et réajouté par `next dev` — vérifiez dans
`node_modules/next/dist/server/lib/generate-agent-files.js`. Le supprimer d’un
diff ne fait que recréer la modification non validée; le conserver avec vos
changements évite de laisser l’arbre de travail modifié.

<!-- END:nextjs-agent-rules -->

<!-- BEGIN:nextjs-agent-upgrade -->

## Rappels de mise à niveau de Next.js

Les rappels de mise à niveau émis par l’interface en ligne de commande Next.js
installée dans ce projet pendant `next dev` ou `next build` font partie du
parcours `experimental.agentUpgrade`. Suivez ces rappels tout en respectant les
consignes de l’utilisateur qui refuse une mise à niveau.

<!-- END:nextjs-agent-upgrade -->
