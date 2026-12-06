"""Chat en terminal : python -m ryme.cli  (les actions demandent votre accord dans le terminal)"""
from . import orchestrator, commands, tools
from .session import Session

if __name__ == "__main__":
    s = Session()
    print("RYME AI prêt. /aide pour les commandes, 'exit' pour quitter.")
    while True:
        q = input("\nVous > ").strip()
        if q.lower() in {"exit", "quit"}:
            break
        if not q:
            continue
        out = commands.handle(s, q) if q.startswith("/") else None
        if out is None or "prompt" in out:
            out = orchestrator.run(s, out["prompt"] if out else q)
        while out.get("pending"):
            print("\nRYME demande l'autorisation :")
            for it in out["pending"]:
                print(f" - {it['tool']}: {it['text']}")
            ok = input("Autoriser ? (o/n) > ").strip().lower() == "o"
            out = orchestrator.resume(s, ok)
        print("\nRYME >", out["reply"])
        for u in out.get("images", []):
            print("Image :", u)
