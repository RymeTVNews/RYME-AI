"""État d'une conversation."""
from . import config


class Session:
    def __init__(self):
        self.root = config.WORKSPACE
        self.auto_edits = False      # True : écrire/modifier des fichiers sans demander
        self.studio_note = ""        # remarque à afficher avant une création (ex. image jointe non analysée)
        self.web = True              # recherche web automatique avant de répondre
        self.mode = "auto"           # auto | rapide | agent
        self.fast_note = False       # avertissement « modèle rapide absent » déjà donné
        self.pending = None          # appels d'outils en attente d'autorisation
        self.tasks = ""
        self.artifacts = []          # fichiers créés ou modifiés par l'IA
        self.history = []
        self.reset()

    def reset(self):
        self.pending = None
        self.history = [{"role": "system", "content": config.system_prompt(self.root)}]

    def refresh_system(self):
        self.history[0] = {"role": "system", "content": config.system_prompt(self.root)}
