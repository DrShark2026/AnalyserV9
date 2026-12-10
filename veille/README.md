# Veille RSS

Récupère chaque jour les articles de presse française et américaine qui parlent d'immigration, de religion, de mouvements sociaux, d'intelligence artificielle ou qui recourent à des analogies historiques (Pétain, Vichy, Munich, Weimar…) (presse, sites tech et blogs d'entreprises d'IA), et les range au format de l'analyseur.

## Lancer

```bash
cd veille
python3 collect_rss.py --test      # vérifie que chaque fil répond
python3 collect_rss.py --jours 3   # collecte les articles des 3 derniers jours
```

Le résultat arrive dans `corpus/veille_AAAA-MM-JJ.json`, prêt à coller dans l'analyseur. Un article déjà vu n'est jamais repris deux fois (voir `registre.json`) : les liens y sont comparés normalisés, comme dans `dossier.py` (https, sans « www. », sans fragment, sans / final ni paramètres de suivi `utm_…`, `xtor`, `fbclid`…).

Un fil dont le certificat HTTPS est refusé (« self-signed certificate in certificate chain » : le réseau du moment intercepte la connexion, par exemple un portail Wi-Fi, un filtre ou un antivirus) est retenté une fois, 5 minutes après la fin des autres fils (`ATTENTE_CERTIFICAT` dans `collect_rss.py`) ; s'il échoue encore, il figure dans « Fils en échec » avec la mention « encore au nouvel essai ». `--test` ne retente pas. La vérification du certificat n'est jamais levée.

Deux requêtes au même site sont espacées d'au moins 20 secondes (`ESPACEMENT_MEME_SITE` dans `collect_rss.py`) : les fils Google News se suivent dans `feeds.json` et Google répondait « HTTP Error 429: Too Many Requests » (Riner le 8 décembre, Glucksmann le 9). Un fil qui reçoit quand même un 429 est retenté une fois, avec les certificats refusés, 5 minutes après la fin des autres fils.

Chaque article indique pourquoi il a été retenu : `mots_reperes` (les mots-clés trouvés), `score` (nombre de passages repérés, ceux du titre comptent double) et `dans_titre` (vrai si un mot-clé figure dans le titre). Rien n'est exclu sur ces critères : un score de 1 sans mot dans le titre signale en général une simple mention en passant.

Un article dont le titre ou le début du chapô (300 premiers caractères) contient « Sponsored », « Partner content », « Contenu sponsorisé » ou « [Sponso] » (Numerama ; sans tenir compte des majuscules ni des accents) porte `categorie: "sponsorise"` au lieu de la catégorie du fil. Il reste dans le corpus, mais n'entre dans aucun lot et `complet.py` ne cherche pas son texte.

Le champ `mnemoniques_collecte` relève les verbes et noms qui prêtent à l'IA une activité mentale (`pense`, `comprend`, `hallucine`, `thinks`, `reasoning`…), d'après la liste `mnemoniques` de `mots_cles.json`. Il n'influe pas sur la sélection.

## Régler

- `feeds.json` : la liste des fils. Ajouter une ligne pour un nouveau fil, ou mettre `"actif": false` pour en couper un. Le champ `orientation` (`gauche`, `centre gauche`, `centre`, `droite`) et le champ `degre` (`modere` ou `radical`) situent chaque fil ; ils restent vides pour les fils tech, les blogs d'entreprise et ceux qu'on n'a pas classés. Le champ `pays` (code ISO du siège : `FR`, `US`, `GB`, `CA`, `BE`, `CH`) est recopié dans chaque article. Le champ `themes`, s'il est présent, limite la recherche à ces thèmes : les fils francophones hors de France (Le Devoir, Radio-Canada, La Presse, RTBF, RTS, Le Temps, RFI, Jeune Afrique) cherchent `mouvements_sociaux`, `ia`, `immigration` et `religion`, sans `analogies_historiques`, et leur `orientation` reste vide, l'axe gauche-droite français ne s'y appliquant pas. Comme toute source, chacun garde au plus 3 articles dans le lot politique. Le champ `posture_ia` situe les fils qui parlent d'IA : `promoteur`, `securite`, `critique`, `neutre` ou `labo` ; il reste vide pour les fils politiques et généralistes. Ces trois champs sont recopiés dans chaque article. `theme_defaut` (ici `ia`, sur les fils IA) donne ce thème à un article du fil qui ne contient aucun mot repère : il est gardé avec un score de 0 et `theme_par_defaut: true`. `exclure_auteurs` écarte à la collecte les articles d'un fil signés d'un de ces auteurs (pour MIT Technology Review, le contenu sponsorisé de « MIT Technology Review Insights »). `exclure_rubriques` marque `hors_lots` les articles classés dans une de ces rubriques du fil (balises `<category>`) : pour Numerama, `Jeux Vidéo` et `Pop culture` (rubrique parente des récaps, séries, films et mangas). Ils restent dans le corpus, mais n'entrent dans aucun lot et `complet.py` ne cherche pas leur texte. Les rubriques ne sont pas gardées dans le corpus : la règle ne vaut que pour les articles collectés après son ajout. `texte_complet: false` (ici OpenAI, dont le site refuse le texte complet par un 403, les trois fils du Monde, dont chaque article ouvert donne une page anti-robot depuis octobre, et les deux fils du New York Times, dont la protection DataDome répond 403 à chaque article depuis début novembre) fait garder le résumé du fil : les articles portent `statut_texte: "resume"` dès la collecte et `complet.py` ne les ouvre jamais, même avec `--refaire`. Un résumé identique au titre (fil d'Anthropic, qui n'est pas officiel : il vient du dépôt GitHub Olshansk/rss-feeds) est vidé pour ne pas compter deux fois. Un article à thème par défaut n'entre pas dans le lot IA : l'exemption de seuil des fils à `posture_ia` renseignée ne vaut que pour les articles qui contiennent au moins un mot repère.
- `mots_cles.json` : les mots qui font retenir un article, par thème et par langue. Thèmes : `immigration`, `religion`, `mouvements_sociaux`, `ia`, `analogies_historiques`. Les mots sont cherchés entiers, au pluriel ou au féminin près (pour les mots de plus de 3 lettres) : `réfugié` prend `réfugiés` et `réfugiée`, pas « se réfugier » ; `collabo` ne prend plus `collaboration`. Dans une expression, chaque mot peut s'accorder (`titre de séjour` prend `titres de séjour`). `Munich` prend toujours le Bayern. `_exclusions` liste, par thème, les expressions où un mot ne compte pas : « catholique » est ignoré dans « Université catholique » et « Institut catholique ». `_exclure_pres_de` fait comme `exclure_pres_de` de `feeds.json`, pour tous les fils : `expulsé` et `expulsion` ne comptent pas à 8 mots ou moins de `journaliste`, `militant`, `banderole`, `salle` ou `meeting` (des militants expulsés du congrès du RN ne font pas un article sur l'immigration). `_pas_seuls` donne, par thème, des mots qui ne comptent que si l'article a déjà le thème par un autre mot, ou si le fil a ce thème pour `theme_defaut` : `Claude` pour `ia`, pour que Claude Monet, Marie-Claude ou Claude Askolovitch ne fassent pas un article sur l'IA ; chez ActuIA ou Numerama, « Claude » seul compte toujours. `_sous_themes` donne, par thème, des familles de mots qui ne font pas retenir un article : pour `ia`, `confinement` (confiner, bac à sable, sandbox, évasion, air gap, containment…) et `bulle` (bulle, krach, crash, subprime, dot-com, tulipe, spéculation…). Elles ne sont cherchées que dans un article qui a déjà le thème par un de ses mots, pas par `theme_defaut` : « crash » seul ne fait pas un article sur l'IA, même chez Numerama. Leurs mots comptent alors dans `mots_reperes` et le score, et le nom de la famille va dans le champ `sous_theme` (liste, vide sinon). Ces listes valent pour toutes les langues ; les verbes ne sont pris qu'à la forme donnée (`s'échapper` ne prend pas « s'échappe »). Dans `_pas_seuls`, `Starlink` et `Beidou` ne comptent pour `chine_ia` qu'à côté d'un autre mot du thème. `_suivis` donne des thèmes de suivi, avec le `sous_theme` qu'ils posent : `chine_ia` → `geopolitique_puces` (feuilleton puces et souveraineté : Nvidia, Jensen Huang, Megaspeed, H200, Beidou, Starlink, puces IA, contrôle à l'export, cloud souverain, chip export controls, chip smuggling…). Un thème de suivi fait retenir un article, est cherché dans tous les fils (même ceux qui ont une liste `themes`), mais ne compte ni dans le score ni dans `dans_titre`, n'empêche pas `theme_defaut` et n'entre dans aucun lot : les lots ia et politique restent les mêmes. À la fin de chaque collecte, `collecte.log` donne une ligne « Suivi chine_ia / geopolitique_puces : N nouvel(s) article(s) ».

## Limites

Les fils RSS ne donnent que le titre et un court résumé, pas l'article entier. C'est suffisant pour suivre la circulation des expressions dans les titres et les chapôs ; pour une analyse complète, il faut récupérer l'article à part.

## Texte complet

```bash
cd veille
python3 -m venv .venv && .venv/bin/pip install trafilatura   # une seule fois
.venv/bin/python complet.py          # dernier corpus, articles qui peuvent entrer dans un lot
```

Ouvre le lien de chaque article retenu et ajoute `texte_complet` et `statut_texte` (`complet`, `partiel` ou `echec`). Le script respecte robots.txt, espace ses requêtes d'au moins 3 secondes et ne contourne ni paywall ni protection anti-robot : un article réservé aux abonnés donne `partiel` (seul le début public est gardé), une page anti-robot donne `echec`. Si plusieurs articles d'une même source donnent le même texte, c'est un bandeau et non l'article : ils passent aussi en `echec`. Un billet de direct (L'Humanité : chaque billet a son lien dans le fil, mais tous mènent à la page du direct) est pris dans le JSON-LD `LiveBlogPosting` de la page : le billet dont le titre est celui de l'article ; retrouvé, il est `complet` dès 30 mots, car il est court par nature et non tronqué. Un article dont le texte complet commence par une mention de contenu sponsorisé (même règle qu'à la collecte : MIT Technology Review ne la met que dans la page) passe en `categorie: "sponsorise"` et sort des lots ; ce contrôle porte à chaque passage sur tous les articles qui ont un texte complet, déjà traités compris. Seules les erreurs passagères (réseau, délai dépassé, HTTP 5xx) sont retentées, dans le même passage, 3 essais au plus ; un 403, une page anti-robot ou un paywall ne le sont jamais. Un article déjà traité n'est pas repris aux passages suivants, sauf avec `--refaire` lancé à la main. Un échec porte `echec_passager` (vrai si les 3 essais ont buté sur une erreur passagère).

## Concordance

```bash
python3 concordance.py 'frontier|fronti[eè]re' -i
python3 concordance.py '(?i:superintelligen|super intelligence)|\bSI\b' --avant-apres 2026-09-01 -o corpus/concordance_si.csv
```

Cherche une expression régulière dans tout le corpus (`corpus/veille_*.json`) et écrit un CSV de concordance (KWIC), une ligne par occurrence : date, source, catégorie, langue, champ (`titre`, `chapô` ou `texte_complet`), guillemets, 60 caractères de contexte de chaque côté, lien. `guillemets` vaut `autour` si le terme est dans un passage entre guillemets de 5 mots au plus, `citation` si le passage est plus long (discours rapporté), `non` sinon. Dans `texte_complet`, les paragraphes qui répètent le titre ou le chapô sont sautés.

La recherche tient compte des majuscules (sinon `\bSI\b` prendrait « si ») : `-i` l'en dispense, `(?i:…)` le fait pour une partie du motif. `--avant-apres AAAA-MM-JJ` ajoute une colonne `periode` (`avant` ou `apres`, selon la date de l'article) et sépare le bilan affiché. Par défaut, le CSV va dans `corpus/concordance.csv`.

## Lots pour l'analyseur

```bash
python3 lots.py                      # dernier corpus
```

Écrit `corpus/lots/lot_ia_AAAA-MM-JJ.json` (thème `ia`) et `corpus/lots/lot_politique_AAAA-MM-JJ.json` (thèmes `immigration`, `religion` et `mouvements_sociaux` ; le thème `analogies_historiques` n'entre dans aucun lot), à coller dans l'analyseur. `texte` reste le titre + chapô ; quand le fil n'a pas de chapô, il est pris dans le premier paragraphe du texte complet (`chapo_du_texte_complet: true`). `texte_complet` n'est gardé que pour les articles `complet` ; `n_mots` compte les mots de `texte`, `n_mots_complet` ceux de `texte_complet` quand il est gardé. Un article en `echec` (page anti-robot, robots.txt, 403, extraction vide, bandeau) reste dans le lot avec son résumé RSS et `statut_texte: "resume"` ; il garde `echec_passager`, ce qui le distingue d'un article d'un fil à `texte_complet: false`. Les doublons (même lien ou même titre) sont écartés, ainsi que les articles de score inférieur à 2 dans le lot IA et inférieur à 1 dans le lot politique ; les articles des fils à `posture_ia` renseignée sont exemptés du seuil du lot IA (quatrième valeur de `LOTS`), sauf ceux qui n'ont le thème que par défaut (`theme_par_defaut: true`). Cette règle est dans `candidat()`, que `complet.py` reprend : il récupère le texte de tout article qui peut entrer dans un lot. Chaque source garde au plus 6 articles dans le lot IA et 3 dans le lot politique, qui sert de groupe témoin (troisième valeur de `LOTS` dans `lots.py`) : d'abord le meilleur article de chaque thème du lot (`plafonner()`), pour qu'un jour de manifestations n'efface pas l'immigration et la religion, puis les suivants par score ; à score égal, le texte complet le plus long (`n_mots_complet`) passe devant, puis l'ordre du corpus décide. Le script affiche le nombre d'articles par lot et par source, et ceux écartés par ce plafond.

## Résultats de l'analyseur

```bash
python3 ranger_resultats.py          # depuis ~/Téléchargements
python3 ranger_resultats.py ~/Bureau # autre dossier
```

Copie les `resultats_batch_*.json` téléchargés depuis l'analyseur dans `corpus/resultats/` (hors git, comme tout `corpus/`), sous le nom `AAAA-MM-JJ_ia.json` ou `AAAA-MM-JJ_politique.json`. Le jour est celui du lot, lu dans l'id des articles (`AAAA-MM-JJ-…`, jour de la collecte, et non la date de publication, qui varie d'un article à l'autre) ; le thème est `ia` si tous les articles ont le thème `ia`, `politique` si tous ont `immigration`, `religion` ou `mouvements_sociaux`. Les résultats d'un dossier (thème `orelien`, par exemple) et les fichiers illisibles sont laissés de côté et signalés. S'il y a déjà un fichier pour ce jour et ce thème, le plus récent (date de modification, que la copie conserve) est gardé et le doublon est signalé, à chaque passage tant que l'ancien téléchargement reste dans le dossier. Un fichier déjà rangé à l'identique est passé sans rien dire. Les téléchargements ne sont jamais modifiés.

## Dossiers

```bash
python3 dossier.py orelien "Thélyson Orélien" "Thelyson Orelien"     # étape 1 : liste et décompte par semaine
.venv/bin/python dossier.py orelien --textes                          # étape 2 : textes complets
python3 dossier.py orelien "Thélyson Orélien" "Thelyson Orelien" --jusqu-au 2026-10-22 --remplacer --garder
```

Collecte rétrospective sur un sujet, à part de la veille quotidienne : rien n'entre dans `corpus/veille_*.json` ni dans `registre.json`. Chaque requête est cherchée entre guillemets dans Google Actualités (`news.google.com/rss/search`) ; une requête qui contient déjà des guillemets (`'"sentience" IA'`) part telle quelle, et compte comme présente dans le titre quand tous ses termes y sont. Éditions France, Canada, Belgique (en français) et États-Unis (en anglais), ou celles de `--editions` (`fr`, `fr-CA`, `fr-BE`, `en`), par tranches de 7 jours sur les 60 derniers jours (`--jours`, `--jusqu-au` pour fixer le dernier jour) ; une tranche qui atteint le plafond de 100 résultats de Google est refaite jour par jour. Les liens Google sont résolus vers l'adresse de l'éditeur et gardés dans `liens.json`, pour qu'une nouvelle collecte ne les redemande pas ; les doublons (même adresse, ou même titre dans la même source) sont écartés. Une source déjà dans `feeds.json` (même domaine, ou même nom) donne `pays`, `categorie`, `orientation`, `degre` et `posture_ia` ; les autres gardent ces champs vides. `dans_titre` dit si la requête figure dans le titre : Google renvoie aussi des articles qui ne citent le nom que dans le corps, voire pas du tout.

L'étape 1 s'arrête après le décompte, pour le regarder avant d'ouvrir les articles. L'étape 2 reprend l'extracteur et les règles de politesse de `complet.py` ; un échec ou une page réservée aux abonnés donne `statut_texte: "resume"`, et le chapô vient du texte complet comme dans `lots.py`, Google Actualités n'en donnant pas. Les textes bruts sont gardés dans `textes.json` : une interruption ne fait rien perdre, et un article déjà ouvert ne l'est plus. Google ne rend pas toujours les mêmes résultats d'une collecte à l'autre : `--garder` laisse dans le lot les articles de la liste précédente que la nouvelle ne retrouve pas, avec `absent_depuis` (première collecte où ils ont manqué) ; sans lui, `--remplacer` repart de zéro.

Tout est écrit dans `corpus/dossiers/<nom>/` : `lot_<nom>.json` (même format que les lots), `comptage.csv` (date, source, pays) et `meta.json` (date et heure de collecte, requêtes exactes, tranches, nombre de résultats par requête, plafonds atteints). Même jour par jour, une recherche peut atteindre le plafond de 100 : `meta.json` le note, et le décompte de ces jours est un minimum. Le flux de Google Actualités est réservé par ses conditions à un usage personnel et non commercial dans un lecteur de flux.

### Dénouement de l'affaire Orélien

```bash
python3 dossier.py orelien_denouement "Thélyson Orélien" "Samuel Fitoussi" … --jusqu-au 2026-11-07 --jours 19 --garder
python3 denouement.py --amorcer                              # avant l'étape 2
.venv/bin/python dossier.py orelien_denouement --textes      # étape 2
python3 denouement.py                                        # tri et codage OR-DEN
```

`denouement.py` prolonge `dossier.py` pour le dossier `orelien_denouement`, d'après sa fiche `corpus/dossiers/orelien_denouement/meta_orelien_denouement.json` (que `dossier.py` ne lit pas : les requêtes se donnent toujours en ligne de commande). Le corpus Orélien déjà collecté (lots `orelien` et `orelien_maj_1026`, pièces `OR-ADD-xx`) n'est pas repris : `--amorcer` recopie dans `textes.json` le texte déjà récupéré pour ces articles, que l'étape 2 ne rouvre donc pas, et le tri les écarte (même URL normalisée ou même titre dans la même source, comme `dossier.py` ; même titre seul pour les pièces `OR-ADD`), en les listant dans `doublons_du_coeur_ecartes`.

Chaque article reçoit `mnemoniques_fiche` (les `mnemoniques_collecte` de la fiche trouvées dans le titre, le texte ou le texte complet, sans tenir compte des majuscules ni des accents ; elles n'influent pas sur la sélection), `actes` et `actes_indices` (I soupçon : Orélien, *C'était ça ou mourir*, Nothomb, Beigbeder ; II Jaenada : Jaenada, Goncourt, *L'Inconnue du quai de Javel* ; III Fitoussi : Fitoussi, Pangram, « balance ton Claude » ; indices lexicaux automatiques, à relire) `mentionne_detecteur` (Pangram ou un autre détecteur cité : le verdict est décrit, jamais validé) et `mentionne_ia` (l'article cite l'IA : IA, AI, intelligence artificielle, ChatGPT, Claude, « généré par »…). Les cibles connues de la fiche reçoivent les codes `OR-DEN-01` à `OR-DEN-07` (règles dans `CIBLES` : source, date à un jour près, mots du titre ou du texte ; une cible qui n'est que dans le corpus Orélien y est signalée, `trouve: "dans_coeur"` et `doublon_de`, sans VO à fournir), les autres articles `OR-DEN-08` et suivants, par date ; le code devient l'`id`, l'ancien est gardé dans `id_dossier`. Les pièces réservées aux abonnés (chronique Fitoussi du 07/11, phrase d'IA de Jaenada du 04/11) ont un `texte` vide et `texte_a_fournir: "VO à fournir manuellement"`, même quand Google Actualités les trouve ; une cible introuvable a une entrée du même type, avec les seules métadonnées de la fiche (`titre_fiche`, `trouve: false`). Aucun texte n'est traduit ni reconstitué.

Sortie dans `corpus/dossiers/orelien_denouement/` : `resultats_orelien_denouement_AAAA-MM-JJ.json` (méta : fiche, collecte, garde-fous, doublons écartés, cibles trouvées ou non, décomptes par acte et par source ; puis toutes les entrées) `lot_17-11_orelien_denouement_AAAA-MM-JJ.json` (les seules entrées qui ont un texte, à coller dans l'analyseur) et `lot_17-11_orelien_denouement_ia_AAAA-MM-JJ.json` (les mêmes sans celles qui ne citent jamais l'IA, pour la plupart des articles sur le Goncourt sans rapport avec l'affaire, qu'amènent les requêtes sur Jaenada et le prix).

## Automatisation

Un minuteur systemd utilisateur lance la collecte (`--jours 2`), puis `complet.py`, puis `lots.py` chaque jour à 19h ; avec `Persistent=true`, une exécution manquée (machine éteinte) est rattrapée au démarrage suivant ; lancée avant 19 h alors que la veille n'a pas de corpus, elle écrit `veille_<veille>.json` (et les lots de ce jour-là) plutôt que le fichier du jour. Avant de lancer quoi que ce soit, le service attend jusqu'à 2 minutes que la résolution DNS fonctionne (le réseau n'est souvent pas prêt au démarrage) ; passé ce délai, la collecte est lancée quand même. Si `complet.py` échoue, `lots.py` tourne quand même (préfixe `-` sur sa ligne du service). La sortie s'ajoute à `collecte.log` ; au premier lancement d'un nouveau mois, `tourner_log.sh` range le log du mois précédent dans `archives/collecte_AAAA-MM.log`.

```bash
systemctl --user list-timers veille.timer       # prochaine exécution
systemctl --user start veille.service           # lancer tout de suite
```

Les fichiers sont dans `~/.config/systemd/user/veille.{service,timer}`.

