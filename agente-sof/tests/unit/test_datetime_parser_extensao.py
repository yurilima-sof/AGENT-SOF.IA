import pytest
from datetime import datetime, time
from zoneinfo import ZoneInfo
from app.domain.policy.datetime_parser import extrair_janela_evento, EscopoTemporal

TZ = ZoneInfo("America/Recife")
AGORA = datetime(2026, 12, 3, 9, 0, tzinfo=TZ)


@pytest.mark.parametrize("msg,hora", [
    ("coloca até 23h", time(23, 0)),
    ("estendido até 23h", time(23, 0)),
    ("deixa ligado até as 22h", time(22, 0)),
    ("possivelmente até 22", time(22, 0)),
    ("vamos ficar até mais tarde, até 21h", time(21, 0)),
    ("plantão até ás 20hrs", time(20, 0)),
    ("fica até 19:30", time(19, 30)),
])
def test_extensao_sem_hoje_vira_hoje(msg, hora):
    """Sem a palavra 'hoje', uma extensão com horário futuro hoje -> escopo HOJE."""
    j = extrair_janela_evento(msg, agora=AGORA)
    assert j.escopo == EscopoTemporal.HOJE
    assert j.hora_fim == hora


def test_com_hoje_continua_hoje():
    j = extrair_janela_evento("hoje é até as 23h", agora=AGORA)
    assert j.escopo == EscopoTemporal.HOJE
    assert j.hora_fim == time(23, 0)


def test_data_futura_continua_futuro():
    j = extrair_janela_evento("evento dia 20/12 até 18h", agora=AGORA)
    assert j.escopo == EscopoTemporal.FUTURO


def test_sala_nao_vira_horario():
    j = extrair_janela_evento("desligar na sala 3", agora=AGORA)
    assert j.escopo == EscopoTemporal.INDEFINIDO


def test_horario_no_passado_fica_indefinido():
    """20h já passou às 21h: não assume hoje, pede esclarecimento."""
    agora = datetime(2026, 12, 3, 21, 0, tzinfo=TZ)
    j = extrair_janela_evento("até 20h", agora=agora)
    assert j.escopo == EscopoTemporal.INDEFINIDO


def test_sem_horario_fica_indefinido():
    j = extrair_janela_evento("vamos ficar de plantão mais tarde", agora=AGORA)
    assert j.escopo == EscopoTemporal.INDEFINIDO
