# Couche d'agrégation « ironie »

Post-traitement **par-dessus** l'analyseur-grize. Il relit une sortie batch
de l'analyseur (JSON) et calcule, par pièce, un **indice d'ironie motivé**,
sans modifier l'analyseur.

Motivation : le drapeau global `ironie_detectee` de l'analyseur ne se lève
quasiment jamais (0 sur 447 pièces d'une veille), alors que les indices
locaux de l'ironie sont bien calculés. Il manquait seulement de **les
sommer**.

## Principe

L'ironie est un **dédoublement énonciatif** (Ducrot, polyphonie ; Sperber &
Wilson, mention échoïque) : une voix mise en scène **et désavouée**, pas une
simple non-adhésion. La couche clé sur cette signature :
voix mise en scène et désavouée + réfutation + inflation.

## Usage

```bash
python3 -I irony_index.py resultats_batch.json
```

Sortie : un comptage (analyseur vs couche) et le top des présomptions, chacune
avec les raisons qui l'ont déclenchée. L'indice est un **soupçon gradué** qui
montre ses raisons, pas un verdict binaire.

Réglages (`SEUIL` et poids) en tête de `irony_index.py`, faits pour être
retouchés.

## Statut

**Prototype.** Poids et seuil provisoires, calés à la main sur une veille
factuelle.

- Leçon v1 → v2 : clé sur la simple non-adhésion → 81/447 faux positifs
  (reportage pris pour ironie). Clé sur la signature énonciative → 9/447.
- Limite connue : ironie et **polémique** partagent la voix mise en scène.
  Discriminant = à qui la voix est attribuée : doxa diffuse → ironie ;
  adversaire nommé → polémique. Gain réel à venir : ajouter **dans
  l'analyseur** un tag « voix de doxa diffuse ».
- Genre : une veille factuelle est pauvre en ironie, un petit nombre est
  presque la bonne réponse. Banc d'essai pertinent = chroniques, tribunes,
  éditos. Témoin positif recommandé : une chronique franchement ironique
  qui sortait 0 avec l'analyseur seul.

## À faire

1. Lancer sur un corpus d'opinion plutôt que factuel.
2. Étiqueter ~30 cas à la main pour caler le seuil.
3. En amont, tag « voix de doxa diffuse » dans l'analyseur.
