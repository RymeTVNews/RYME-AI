# RYME AI — édition carte graphique

> **Nouveau : ComfyUI est remplacé.** Le moteur d'images et de vidéos est maintenant intégré à RYME AI (PyTorch + diffusers : SDXL 1.0 et SDXL-Turbo pour les images, Wan 2.1 pour les vidéos IA, Real-ESRGAN pour l'agrandissement, finition cinéma ffmpeg), et l'Atelier a une interface colorée avec 17 styles, des préréglages de films, 9 transitions et de la musique générée. Plus de fenêtre ComfyUI, plus de port 8188 : l'installation est plus légère (environ 15 Go). Les passages ci-dessous qui parlent de ComfyUI sont dépassés ; `INSTALLER_REPARER.bat`, `DIAGNOSTIC.bat` et le bouton « Tester le moteur » restent les outils de dépannage.


**RYME AI** est une IA 100 % locale pour Windows, conçue pour **créer et monter des images et des vidéos à partir de texte**, sur votre propre carte graphique NVIDIA. Rien n'est envoyé sur internet pour créer (seule la recherche web de l'assistant utilise le réseau).

## Ce que fait RYME AI

| Fonction | Modèle (open source) | Détail |
|---|---|---|
| Texte → image | Z-Image-Turbo | rapide (8 étapes), formats 1:1, 16:9, 9:16…, jusqu'à 4 images d'un coup |
| Retouche d'image | Flux.2 Klein 4B | « mets un ciel de coucher de soleil », « enlève le chapeau » |
| Agrandissement x2 | RealESRGAN x4 | plus net qu'un simple zoom |
| Texte → vidéo / image → vidéo | Wan 2.2 5B (standard) · Wan 2.2 14B + LoRA 4 étapes (Pro, GPU ≥ 20 Go) | 2 à 10 s, format paysage ou portrait |
| **Film complet** | Les modèles ci-dessus + Ollama + ffmpeg | scénario écrit par l'IA → image puis vidéo de chaque plan → **voix off**, **sous-titres**, **fondus enchaînés** → un seul MP4 |
| Assistant | qwen3:14b (Ollama) | discussion en français, recherche web, agent de fichiers/code (comme Claude Code), et il lance lui-même les créations |

Autres points : file d'attente (une création à la fois sur la carte, annulation possible), bibliothèque avec téléchargement, descriptions enrichies automatiquement par l'IA, mémoire de la carte libérée entre le texte et l'image, repli automatique NVENC → CPU pour l'encodage.

## Configuration

* Windows 10/11, carte **NVIDIA 12 Go de VRAM minimum** (RTX 3080 Ti, 4070, 4080, 4090, 5080, 5090…). Qualité vidéo **Pro** automatique à partir de 20 Go.
* 32 Go de RAM recommandés, **70 Go d'espace disque libre** (standard) ou **135 Go** (avec le pack Pro), SSD conseillé.
* Une connexion internet pour l'installation (téléchargements : environ 50 Go, +62 Go pour le pack Pro).

## Édition Compact (30 Go maximum)

Pour un disque limité : `INSTALLER_RYME_AI_COMPACT.bat` (ou `install.ps1 -Compact`). Estimation de la place occupée une fois installé : **environ 25 Go** (ComfyUI ≈ 7 Go, Ollama et ses bibliothèques ≈ 4 Go, modèle de texte qwen3:4b ≈ 2,5 Go, modèles d'images ≈ 10 Go, plus ffmpeg et Python). Pendant l'extraction de ComfyUI il faut 3 Go de plus, temporairement.

| | Complet | Compact |
|---|---|---|
| Images | Z-Image-Turbo (8 étapes) | Flux.2 Klein 4B distillé (4 étapes) |
| Retouche, agrandissement ×2 | oui | oui |
| Vidéo | générée par IA (Wan 2.2) | **image créée par l'IA puis animée** (zoom, panoramique) |
| Film (scénario, voix, sous-titres, fondus) | oui | oui, avec des images animées |
| Assistant | qwen3:14b | qwen3:4b |

En une ligne : `$env:RYME_COMPACT = "1"` puis la commande `irm … | iex` de la section Installation.

La vidéo par IA (Wan 2.2) ne tient pas en 30 Go avec les images : le modèle vidéo et son encodeur de texte pèsent à eux seuls plus de 15 Go.

## Édition Processeur (sans carte graphique)

`INSTALLER_RYME_AI_CPU.bat` (ou `install.ps1 -Cpu`) : pour un PC **sans carte NVIDIA**. Tout est calculé par le processeur et la mémoire vive ; environ **17 Go** sur le disque.

* Images : Stable Diffusion 1.5 + LCM-LoRA (4 à 6 étapes, format 512 px), retouche par « refonte » de l'image d'origine (ressemblance partielle), agrandissement ×2.
* Vidéos et films : images animées (zoom, panoramique) avec voix off, sous-titres et fondus. Pas de génération vidéo par IA.
* Assistant : qwen3:4b (qwen3:1.7b si moins de 6 Go de RAM).
* **Mémoire virtuelle** : un fichier d'échange alloué sur un disque (par exemple D:) évite les plantages « mémoire insuffisante », mais ce n'est **pas** de la RAM : il est lu à la vitesse du disque, beaucoup plus lente. Il ne remplace pas une carte graphique ; un SSD est fortement conseillé. Les modèles de cette édition sont choisis assez petits (≈ 2 Go) pour tenir dans la RAM.

## Installation

**Méthode 1 (la plus simple)** — dans PowerShell :

```powershell
irm https://raw.githubusercontent.com/RymeTVNews/RYME-AI/main/install-online.ps1 | iex
```

**Méthode 2** — téléchargez le dépôt en ZIP, décompressez-le, double-cliquez sur `INSTALLER_RYME_AI.bat`.

L'installateur vérifie la carte et l'espace disque, installe Python, Ollama, 7-Zip, ffmpeg, ComfyUI, puis télécharge les modèles. **Si le téléchargement s'interrompt, relancez simplement l'installateur : il reprend où il s'est arrêté.** `INSTALLER_RYME_AI.bat -Verifier` liste ce qui manque ; `-Pro` / `-SansPro` forcent ou évitent le pack Pro.

## Pilote NVIDIA, CUDA et outils (Windows 10 64 bits)

L'installeur vérifie le pilote NVIDIA (CUDA est inclus dans le pilote ; ComfyUI embarque son propre moteur CUDA) :
- pilote 580 ou plus : ComfyUI standard (CUDA 13) ;
- pilote plus ancien : l'installeur tente d'installer le pilote Studio Windows 10 64 bits (téléchargé depuis NVIDIA), puis redémarrage du PC si demandé ; à défaut il installe la version ComfyUI CUDA 12.6, compatible avec les pilotes 528 et plus.
- Il installe aussi Visual C++ (indispensable à PyTorch), Git, 7-Zip, FFmpeg et, avec `-Cuda`, le CUDA Toolkit (facultatif).
- `INSTALLER_REPARER.bat` : met ComfyUI à jour, remplace le moteur si le pilote ne convient pas (les modèles sont conservés), retélécharge les modèles incomplets.
- `DIAGNOSTIC.bat` et le bouton « Tester ComfyUI » de l'Atelier : indiquent la cause d'un échec. Journal : `logs\comfyui.log`.

## Utilisation

Double-cliquez sur le raccourci **RYME AI** du bureau (ou `LANCER_RYME_AI.bat`). Deux fenêtres noires s'ouvrent (à laisser ouvertes), puis la page s'affiche : <http://127.0.0.1:8000>. Le premier démarrage de ComfyUI prend 1 à 2 minutes.

* **Atelier** (page d'accueil) : onglets Image, Vidéo, Film, Retouche, Bibliothèque ; les créations en cours s'affichent à droite.
* **Assistant (discussion)** : dites simplement « génère une image d'un renard dans la neige » ou « fais une vidéo d'une fusée » : la création part dans l'Atelier. Ajoutez « en 2D » pour le Studio 2D vectoriel (dessins SVG et animations avec voix).

Durées indicatives (RTX 3080 Ti 12 Go, à titre d'ordre de grandeur, non mesurées ici) : image quelques secondes à une minute ; vidéo de 5 s plusieurs minutes ; film de 4 plans de 5 s : de l'ordre d'une heure.

## Voix clonée (narration avec une voix précise, facultatif)

1. Double-cliquez sur `INSTALLER_VOIX.bat` (environ 5 Go ; demande d'accepter la licence **non commerciale** de XTTS-v2).
2. Déposez un enregistrement de 10 à 30 secondes (une seule voix, sans musique, avec l'accord de la personne) dans `voix\references`.
3. `NARRER_FILM.bat` crée `voix\narration_film.wav` à partir de `voix\texte_film.txt`. Dans l'Atelier (onglet Film), la voix clonée apparaît aussi dans la liste des voix.

Le clone reprend surtout le timbre de la voix de référence ; l'accent est repris en partie seulement et dépend de la qualité de l'enregistrement.

## Pour les développeurs

```
ryme/media/    models.json (catalogue + URL), workflows.py (graphes ComfyUI), comfy_client.py, jobs.py, pipeline.py,
               storyboard.py, enhance.py, montage.py (ffmpeg), service.py (API)
ryme/static/   atelier.html (interface), index.html (assistant)
tests/         validation des workflows, moteur avec faux ComfyUI, interface Playwright, régression
legacy-v1/     ancienne version (interface Tk, exe/msi) conservée telle quelle
```

Tests : `python tests/test_workflows.py`, `python tests/test_media.py`, `python tests/ui_atelier.py` (Playwright).

## Licences des modèles

Z-Image-Turbo, Wan 2.2 et Flux.2 Klein 4B sont publiés sous licence Apache 2.0 ; RealESRGAN sous BSD-3 ; qwen3 sous Apache 2.0. Vérifiez les conditions sur leurs pages Hugging Face avant tout usage commercial.
