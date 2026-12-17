# Perspectives d'évolution du pipeline

Ce document détaille chacune des pistes d'évolution identifiées pour le projet, au-delà de ce qui a pu être présenté en une ligne dans le support de présentation. Chaque piste précise le problème motivant, la solution envisagée, et le bénéfice attendu.

---

## 1. Publication Instagram réelle

**Problème.** L'Agent 7 publie réellement sur Facebook (upload direct du fichier), mais Instagram reste simulé. L'API Graph d'Instagram ne propose pas d'endpoint acceptant un fichier envoyé directement : elle exige un `image_url` accessible publiquement, que ses serveurs vont eux-mêmes récupérer.

**Solution envisagée.** Mettre en place un hébergement public des visuels générés — un bucket de stockage cloud (S3, Google Cloud Storage) ou un CDN — avant de créer le conteneur média Instagram (`POST /{ig-user-id}/media` avec `image_url`, puis publication du conteneur). Cela suppose aussi une politique de nettoyage (les images n'ont besoin d'être publiques que le temps que Meta les récupère).

**Bénéfice attendu.** Couverture complète des deux réseaux sociaux ciblés par le projet, sans dépendre d'une publication manuelle pour Instagram.

---

## 2. Suivi de performance

**Problème.** Une fois une publication diffusée, le pipeline n'a aujourd'hui aucune visibilité sur ses résultats réels (likes, commentaires, portée).

**Solution envisagée.** Ajouter une extension de l'Agent 7 (ou un agent dédié) qui interroge périodiquement l'API Graph de Meta sur les statistiques d'engagement (`/insights`) de chaque post publié, et les stocke dans le `posts_store` existant, associées au `post_id`.

**Bénéfice attendu.** Historique exploitable pour mesurer l'efficacité du contenu généré, et donnée d'entrée indispensable pour la piste n°8 (apprentissage par retour) et n°10 (créneau de publication optimisé).

---

## 3. Robustesse réseau (retries)

**Problème.** Les appels aux API externes (Gemini, Hugging Face, Meta, Google) suivent aujourd'hui une logique de repli immédiat vers un modèle ou une méthode de secours en cas d'échec, sans nouvelle tentative sur l'appel initial. Une erreur temporaire (pic de charge, timeout ponctuel) déclenche donc un repli qui aurait parfois pu être évité.

**Solution envisagée.** Introduire une politique de tentatives successives avec délai progressif (*exponential backoff*), typiquement 2 à 3 tentatives avant de basculer réellement vers le service de secours, en distinguant les erreurs transitoires (timeout, 429/503) des erreurs définitives (401, 400) qui ne justifient pas de nouvelle tentative.

**Bénéfice attendu.** Moins de bascules inutiles vers des méthodes de secours (potentiellement de moindre qualité), pour un coût de développement faible.

---

## 4. Tests de bout en bout

**Problème.** Les tests actuels couvrent chaque agent isolément, avec toutes les dépendances mockées. Rien ne garantit aujourd'hui que l'enchaînement complet du graphe (y compris le branchement conditionnel et la boucle de révision) fonctionne correctement une fois tous les agents assemblés.

**Solution envisagée.** Ajouter une suite de tests d'intégration qui exécute le graphe LangGraph complet en `MOCK_MODE`, avec des scénarios couvrant : un cycle complet approuvé du premier coup, un cycle avec un rejet suivi d'une révision réussie, et un cycle où le déclenchement automatique s'arrête faute de contenu pertinent.

**Bénéfice attendu.** Détection des régressions d'intégration (par exemple un changement de format de `context_brief` qui casserait silencieusement l'Agent 3) qu'aucun test unitaire isolé ne peut voir.

---

## 5. Déploiement

**Problème.** L'application desktop est aujourd'hui utilisée en mode développement (`npm run dev` / `npm run electron`), ce qui n'est pas adapté à une remise au client final.

**Solution envisagée.** Utiliser `electron-builder` (ou équivalent) pour produire des exécutables installables (Windows/macOS), avec une configuration de mise à jour automatique si des évolutions futures sont prévues, et une documentation d'installation simple pour un client non technique.

**Bénéfice attendu.** Le client peut installer et utiliser l'application de façon autonome, sans dépendre d'un environnement de développement.

---

## 6. Sécurité des jetons d'accès

**Problème.** Les jetons d'accès (Facebook, Gemini, SendGrid) sont aujourd'hui stockés en clair — soit dans les variables d'environnement, soit dans les fichiers `brand_profiles/*.yaml`. Une fuite du dépôt de code ou du système de fichiers expose directement ces identifiants.

**Solution envisagée.** Migrer vers un gestionnaire de secrets dédié (par exemple HashiCorp Vault, AWS Secrets Manager, ou a minima un chiffrement au repos des fichiers YAML), avec une politique de rotation régulière des jetons longue durée, en particulier le Page Access Token de Meta.

**Bénéfice attendu.** Réduction significative du risque en cas de compromission du serveur ou du dépôt, condition nécessaire avant tout usage en production avec de vrais clients.

---

## 7. Agent interprète d'identité de marque

**Problème.** L'identité de marque d'un client (ton, valeurs, univers visuel) est aujourd'hui figée dans un fichier `brand_profiles/*.yaml` rempli une fois manuellement. Elle ne s'affine jamais au fil du temps, et les agents 2, 4 et 5 s'appuient sur cette description statique telle quelle.

**Solution envisagée.** Introduire un agent dédié qui analyse en continu le contenu déjà publié (et validé) par le client pour affiner progressivement sa compréhension de l'identité de marque — par exemple détecter que le client rejette systématiquement un certain registre de vocabulaire, ou valide toujours plus facilement les visuels avec certaines couleurs dominantes — et mettre à jour une représentation enrichie de cette identité, utilisée en complément du profil YAML statique.

**Bénéfice attendu.** Une identité de marque qui se précise avec l'usage plutôt que de rester figée à sa définition initiale, réduisant le nombre de rejets liés à un désalignement de ton ou de style.

---

## 8. Apprentissage par retour des publications

**Problème.** Chaque publication est aujourd'hui traitée indépendamment des précédentes : la sélection d'image (Agent 3) et la génération de texte (Agent 4) ne tiennent jamais compte de ce qui a bien ou mal fonctionné par le passé.

**Solution envisagée.** Une fois le suivi de performance (piste n°2) en place, exploiter les likes, commentaires et partages des publications passées comme signal d'entraînement ou de repondération : par exemple, ajuster la température du softmax de l'Agent 3 en fonction du type d'image qui a historiquement le mieux performé, ou enrichir le prompt de l'Agent 4 avec des exemples de légendes ayant obtenu un fort engagement.

**Bénéfice attendu.** Amélioration continue et automatique de la qualité du contenu généré, sans intervention humaine supplémentaire au-delà de la validation déjà en place.

---

## 9. Édition du profil client dans l'application

**Problème.** Modifier l'identité de marque d'un client (ton, palette, mission) nécessite aujourd'hui d'éditer directement le fichier YAML sur le serveur — une opération technique, hors de portée du client lui-même.

**Solution envisagée.** Ajouter un écran dans l'application desktop permettant au client de modifier lui-même les champs de son profil de marque (mission, ton de voix, couleurs, comptes sociaux), avec une route API dédiée (`PUT /brand-profile`) qui réécrit le fichier YAML correspondant après validation des champs.

**Bénéfice attendu.** Autonomie du client, réduction des allers-retours techniques pour un simple changement de ton ou de couleur de marque.

---

## 10. Raffinement des modèles et des prompts

**Problème.** Les gabarits de prompts utilisés par chaque agent (Agent 2 pour la synthèse de contexte, Agent 4 pour la légende, Agent 5 pour la génération d'image, Agent 6 pour l'e-mail et la révision) ont été écrits une fois durant le développement initial, sans processus d'itération formalisé depuis.

**Solution envisagée.** Revoir régulièrement le contenu des prompts (`prompts/*.md`) à la lumière des résultats observés en usage réel, et évaluer si des modèles plus récents ou mieux adaptés (nouvelles versions d'Ollama, de Gemini) amélioreraient la qualité ou la vitesse de génération à budget constant.

**Bénéfice attendu.** Amélioration progressive de la qualité de sortie de chaque agent, à coût d'infrastructure inchangé.

---

## 11. Calcul des tokens et estimation du coût en cas de passage à un modèle payant *(nouveau)*

**Problème.** Le pipeline fonctionne aujourd'hui presque entièrement avec des modèles locaux gratuits (Ollama) ou des niveaux gratuits d'API (Gemini). Cette gratuité est un choix de conception, mais elle n'a jamais été chiffrée : si le projet devait passer à l'échelle (plus de clients, plus de publications quotidiennes) ou migrer vers des modèles payants plus performants (GPT-4, Claude, Gemini Pro à plein tarif), le coût réel serait aujourd'hui inconnu.

**Solution envisagée.** Instrumenter chaque appel LLM du pipeline (Agents 2, 4, 5, 6) pour compter précisément les tokens d'entrée et de sortie consommés (la plupart des SDK, dont celui d'Ollama et de Gemini, exposent cette information dans la réponse). Journaliser ces compteurs par agent et par exécution complète du pipeline, puis construire une estimation de coût mensuel en appliquant la grille tarifaire d'un ou plusieurs fournisseurs payants (par exemple au token d'entrée/sortie pour GPT-4o ou Claude), rapportée au volume réel de publications traitées par client.

**Bénéfice attendu.** Donnée chiffrée et objective pour arbitrer, client par client, entre la gratuité (mais latence et qualité variables des modèles locaux) et un modèle payant plus rapide ou plus qualitatif — argument commercial direct si le projet doit un jour être facturé à l'usage.

---

## 12. Harnais de test de prompts (« prompt playground ») pour raffiner les agents *(nouveau)*

**Problème.** La piste n°10 propose d'itérer sur les prompts au fil de l'usage, mais sans méthode formalisée, cette itération reste artisanale : un changement de prompt est déployé directement, sans mesure objective de son effet avant de le généraliser à tous les clients.

**Solution envisagée.** Construire un harnais de test dédié qui exécute plusieurs variantes d'un même prompt (pour un agent donné) sur un même jeu de données de référence (un ensemble fixe de `context_brief` et d'images représentatives), puis compare les sorties selon des critères mesurables : temps de génération, longueur, score de similarité avec des exemples jugés de bonne qualité, ou note attribuée par un modèle évaluateur (technique dite de *LLM-as-judge*). Ce harnais permettrait de tester par exemple trois formulations différentes du prompt de l'Agent 4 sur cinquante contextes types et de ne déployer que la variante la mieux notée.

**Bénéfice attendu.** Passage d'une amélioration des prompts au jugé à une amélioration mesurée et reproductible, avec traçabilité de chaque changement et de son effet réel sur la qualité — une base solide avant d'envisager un futur passage à des modèles payants (piste n°11), pour s'assurer que la dépense supplémentaire se traduit réellement par un gain de qualité mesurable.

---

## 13. Faire évoluer des workflows en véritables agents (principe ReAct) *(nouveau)*

**Problème.** Le document `agent.md` établit un constat clair : sur les sept composants du pipeline, six sont des **workflows** — des séquences d'étapes figées, même lorsqu'un LLM y intervient pour générer du contenu — et un seul (l'Agent 6, dans son `plan_revision_node`) contient une véritable décision agentique. Concrètement, cela signifie que des agents comme l'Agent 4 (texte) ou l'Agent 5 (visuel) produisent un résultat en un seul passage et le transmettent tel quel à la suite du pipeline, sans jamais se demander eux-mêmes « est-ce que ce que je viens de produire répond réellement à l'objectif ? ». Seul le client, en bout de chaîne, peut détecter un texte hors-ton ou une image mal alignée — ce qui déclenche alors une boucle de révision coûteuse en temps (un nouvel e-mail, une nouvelle attente).

**Solution envisagée.** Introduire, pour les agents générateurs de contenu (Agent 4 et Agent 5 en priorité), une véritable boucle de type **ReAct** (*Reasoning + Acting*) : après avoir produit un résultat (Action), l'agent effectue une étape supplémentaire de **raisonnement réflexif sur son propre travail** (Observation) avant de le transmettre à la suite du pipeline — par exemple, un second appel LLM qui compare le texte généré au `content_plan` et au ton de marque, et répond explicitement à des questions telles que : « Ce texte respecte-t-il l'angle retenu ? Le ton correspond-il à la marque ? Y a-t-il une information incohérente avec l'image sélectionnée ? ». Si le raisonnement conclut que le résultat est insatisfaisant, l'agent reformule une instruction corrective et relance sa propre génération (Action suivante), dans une boucle bornée (par exemple deux ou trois passages maximum, pour éviter une boucle infinie ou un coût incontrôlé). Ce n'est qu'une fois cette auto-évaluation satisfaite que le résultat est transmis à l'Agent 6 pour validation humaine.

Sur le plan technique, cela se traduit dans LangGraph par une arête conditionnelle **interne** à chaque agent concerné : `generate → self_critique → (retour à generate si insatisfaisant | passage au nœud suivant si satisfaisant)`, exactement le même schéma de branchement conditionnel déjà utilisé au niveau global du graphe pour la boucle de révision post-validation client, mais appliqué localement et de façon autonome, sans attendre un rejet humain.

**Bénéfice attendu.** Deux gains distincts :
- **Moins de rejets côté client** : une partie des défauts qui provoquent aujourd'hui un rejet (ton, cohérence texte/image) seraient détectés et corrigés en amont, avant même d'atteindre l'Agent 6, réduisant le nombre de cycles de validation nécessaires.
- **Une architecture réellement plus agentique** : le pipeline se rapprocherait du principe ReAct non seulement dans son nom, mais dans son fonctionnement — chaque agent générateur justifierait son résultat par un raisonnement explicite, qui pourrait lui-même être conservé et affiché (au client ou à un superviseur technique) comme une trace de décision, apportant de la transparence sur *pourquoi* tel texte ou tel visuel a été retenu plutôt qu'un autre.
