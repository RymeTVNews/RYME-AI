# 🍌 RYME AI — Version complète (carte graphique)

Version complète de **RYME AI** avec **génération vidéo par IA** (AnimateDiff /
Stable Diffusion) optimisée pour la **carte graphique NVIDIA** (CUDA).

## 🖥 Configuration cible

- **Carte graphique** : NVIDIA RTX 3080 Ti 12 Go (ou équivalent)
- **OS** : Windows 10 64 bits
- **RAM** : 16 Go recommandés
- **Connexion internet** : pour le téléchargement des modèles au 1er lancement (~1-2 Go)

## 📦 Contenu du package

| Fichier | Rôle |
|---------|------|
| `setup_gpu.bat` | **Installe/vérifie le pilote NVIDIA + CUDA** (GPU) |
| `install.bat` | **Installateur principal** — Python + PyTorch + AnimateDiff + lancement |
| `start.bat` | **Lanceur** — diagnostic + auto-réparation + relance RYME AI + navigateur |
| `fix_cuda.bat` | **Installe PyTorch avec CUDA** (si PyTorch tourne sur le processeur au lieu de la carte) |
| `check_env.py` | **Vérification de l'environnement** (dépendances, GPU) |
| `create_shortcut.bat` | **Crée l'icône de bureau « RYME AI »** |
| `ryme_ai/` | Code source complet |
| `requirements.txt` | Dépendances (torch, diffusers, etc.) |

## 🚀 Installation (RTX 3080 Ti, Windows 10 64 bits)

### Étape 1 — Configurer le GPU / CUDA
1. **Décompressez** le zip dans un dossier (ex: `C:\RYME AI`).
2. **Double-cliquez** sur **`setup_gpu.bat`**
   - Le script vérifie votre GPU via `nvidia-smi`.
   - Si le pilote NVIDIA est absent ou ancien, il l'installe via `winget`.
   - Si l'installation automatique échoue, il vous donne le lien direct pour
     télécharger le pilote **Game Ready Driver** pour RTX 3080 Ti.
   - À la fin, il affiche : `GPU: NVIDIA GeForce RTX 3080 Ti · VRAM: 12288 MiB · Driver: X.XX`

> 💡 **À savoir sur CUDA** : sur Windows, vous **n'avez pas besoin d'installer
> le CUDA Toolkit** séparément. Le **pilote NVIDIA** fournit le composant
> « CUDA driver », et le package **PyTorch** (installé par `install.bat`)
> intègre le runtime CUDA. `torch.cuda.is_available()` renvoie donc `True`
> dès que le pilote est installé et PyTorch est installé.

### Étape 2 — Installer RYME AI
3. **Double-cliquez** sur **`install.bat`**
   - Le script lance automatiquement `setup_gpu.bat` (étape GPU déjà faite si besoin).
   - Installe Python (via winget si absent).
   - Crée le venv.
   - Installe **PyTorch + diffusers** (~2-4 Go, 10-20 min). Ne fermez pas la fenêtre.
   - Vérifie la disponibilité CUDA.
   - Lance RYME AI.
4. Ouvrez votre navigateur sur : **http://127.0.0.1:7860**

> ⚠️ Le **1er lancement télécharge les modèles** (Stable Diffusion + Motion Adapter, ~1-2 Go).

## 🔧 Créer le raccourci de bureau

Après installation, **double-cliquez** sur **`create_shortcut.bat`** :
une icône **« RYME AI »** apparaît sur le bureau. Un simple double-clic ouvre
RYME AI **et le navigateur automatiquement**.

## ✨ Fonctionnalités

- 🎬 **Génération de vidéos par texte** (AnimateDiff) — GPU CUDA
- 🖼 **Génération d'images** (Stable Diffusion)
- 📖 **Histoires multi-clips** + transitions avancées
- 🎵 Musique + 🔊 Bruitages + mixeur audio
- 🎙️ **Synthèse vocale / narration**
- 🎯 17 styles Nano Banana · 8 préréglages
- 📄 Storyboard PDF · 🚀 Publication sociale · ⏱️ Planificateur
- 💬 Conversation locale via Ollama (optionnel)

## 🖥️ Réglages pour votre PC (16 Go de RAM, RTX 3080 Ti 12 Go, disque SATA, Windows 10 64 bits)

- Le moteur détecte la machine (`ryme_ai/hardware.py`) : avec 12 Go de VRAM, le modèle reste **entièrement sur la carte graphique** (2 à 3 fois plus rapide que le mode économe). Limites automatiques : 24 images et 512×768 par clip.
- La VRAM prise par le modèle de chat (Ollama) est libérée avant chaque image ou vidéo, et le modèle se décharge seul après 3 minutes.
- Si la mémoire de la carte sature, le moteur passe tout seul en mode économe et réessaie une fois.
- Les modèles sont stockés dans `data\models` (disque SATA : le premier chargement prend 1 à 2 minutes, ensuite c'est rapide).

## 🧹 Anciennes versions de RYME AI

À chaque lancement (`start.bat`), RYME AI cherche les anciennes versions (LITE, Compact, CPU, ComfyUI, ancien installateur) sur les disques, **vous montre la liste et demande confirmation**. Si vous acceptez :
- les programmes de ces versions encore ouverts sont arrêtés, les dossiers vont dans la **Corbeille** de Windows (récupérables), les anciens raccourcis sont retirés ;
- vos images, vidéos et sons déjà créés sont déplacés dans `data\outputs\anciennes_versions` ;
- sont **conservés** : Python, Git, FFmpeg, Ollama et ses modèles, pilote NVIDIA, Visual C++, 7-Zip, caches de modèles.
- Cette version (le dossier en cours) n'est jamais touchée. Un refus est mémorisé ; `nettoyer_anciennes_versions.bat` relance la recherche. `set RYME_NO_CLEANUP=1` désactive la recherche.

## ✅ Corrections de cette version

- **PyTorch CUDA** : `install.bat` installe PyTorch depuis l'index CUDA 12.6 de PyTorch (le PyTorch de PyPI sur Windows est la version sans CUDA, donc sans carte graphique). `start.bat` le détecte et répare tout seul (`fix_cuda.bat`).
- **Pilote NVIDIA** : `setup_gpu.bat` télécharge directement le pilote Studio Windows 10 64 bits depuis NVIDIA (puis winget, puis page manuelle en dernier recours). Redémarrez le PC après l'installation du pilote.
- **Vidéo** : lecture de la sortie AnimateDiff compatible avec toutes les versions de `diffusers` (images PIL, rappel de progression), modèles fp16 (téléchargement plus léger).
- **Musique** : correction d'un plantage de la musique de fond sur les clips courts.
- Tests automatiques : `python tests/test_banana.py` et `python tests/ui_banana.py`.

## 🔧 Dépannage — « RYME AI ne se lance plus »

1. **Lancez `start.bat`** — il vérifie l'environnement **et répare automatiquement**
   les dépendances manquantes avant de démarrer.
2. Si le problème persiste, ouvrez une fenêtre de commande dans le dossier RYME AI et
   tapez :
   ```
   .venv\Scripts\python.exe check_env.py
   ```
   - Cela affiche l'état de **chaque dépendance** (OK / MANQUANT) et le statut GPU.
   - Si des éléments **requis** sont manquants, relancez `install.bat`.
3. **Port déjà utilisé** : si le port 7860 est occupé (autre instance en cours),
   `start.bat` vous le signale. Fermez l'autre instance ou utilisez un autre port :
   ```
   set RYME_PORT=7861
   ```
4. **Erreur au démarrage du serveur** : le message d'erreur exact est maintenant
   affiché dans la fenêtre — lisez-le et suivez les suggestions.

## 🎮 GPU et mémoire (RTX 3080 Ti 12 Go)

- Le moteur **détecte automatiquement** la carte CUDA à l'ouverture.
- **CPU offload activé** : les poids restent sur le disque et sont chargés
  au fur et à mesure sur le GPU — idéal pour économiser la VRAM.
- La RTX 3080 Ti (12 Go VRAM) permet de générer des vidéos **512×768, 16 frames,
  20 étapes** sans problème.
- En cas de **dépassement de mémoire**, réduisez les **frames**, **étapes**
  ou **résolution** dans l'interface.
- L'écran d'accueil affiche le statut du GPU : `CUDA · NVIDIA GeForce RTX 3080 Ti · 11.9 Go VRAM`.

## 📁 Dossiers créés

- `.venv\` — environnement Python
- `data\models\` — modèles ML téléchargés (cache HF)
- `data\outputs\` — vidéos générées
