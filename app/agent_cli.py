"""Terminal interativo do agente: `python -m app.agent_cli [--session ID]`."""
import argparse
import asyncio

from app.services.agent import AgentError, agent
from app.services.brain import BrainError


async def main(session_id: str) -> None:
    print("JARVIS pronto. Digite 'sair' para encerrar.")
    while True:
        try:
            text = (await asyncio.to_thread(input, "você> ")).strip()
        except (EOFError, KeyboardInterrupt):
            break
        if text.lower() in {"sair", "exit", "quit"}:
            break
        if not text:
            continue
        try:
            print(f"jarvis> {await agent.run(text, session_id)}")
        except (AgentError, BrainError) as exc:
            print(f"[erro] {exc}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", default="cli")
    asyncio.run(main(parser.parse_args().session))
