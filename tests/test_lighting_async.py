import asyncio
import time

from app.services.lighting import LightingService, State


def test_pedido_nao_espera_o_hardware_e_so_o_ultimo_ativo_volta_ao_repouso(monkeypatch):
    svc = LightingService()
    applied = []

    def slow_apply(state):
        time.sleep(0.2)  # OpenRGB lento (ida e volta de rede)
        applied.append(state)
        return True
    monkeypatch.setattr(svc, "_apply_state", slow_apply)

    async def go():
        t0 = time.monotonic()
        async with svc.activity(State.THINKING):
            assert time.monotonic() - t0 < 0.1          # entrar no bloco não espera o hardware
            async with svc.activity(State.THINKING):
                pass
            assert svc.state is State.THINKING           # o 2º terminou, mas o 1º ainda está ativo: sem repouso
        assert time.monotonic() - t0 < 0.1               # sair também não espera
        await svc.flush()
        assert svc.state is State.IDLE and applied[-1] is State.IDLE
        assert len(applied) <= 3                         # trocas seguidas viram poucas chamadas (coalescidas)
    asyncio.run(go())
