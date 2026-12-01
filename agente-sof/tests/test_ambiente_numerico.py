"""
Regressão: ambiente numérico casando sala errada (bug de produção, 30/11).

"ligar a sala 8" extraía ambiente "8", que virava LIKE %8% e casava a sala 18
(INF.S18-ESFRIAR). Salas numeradas agora casam por igualdade (tolerando zeros
à esquerda, porque lojas gravam "0070").
"""
import re
import pytest
from unittest.mock import AsyncMock, MagicMock

from app.crud.tuya import get_scene_by_ambiente


def _pg_re(pattern: str) -> str:
    """Postgres usa \\y como fronteira de palavra; o re do Python usa \\b."""
    return pattern.replace("\\y", "\\b")


def _like_to_re(pattern: str) -> str:
    corpo = "".join(".*" if c == "%" else "." if c == "_" else re.escape(c) for c in pattern)
    return "^" + corpo + "$"


class FakeDB:
    """Avalia as queries de get_scene_by_ambiente sobre linhas em memória."""

    def __init__(self, rows):
        self.rows = rows

    async def execute(self, query, params):
        sql = str(query)
        exato = "TRIM(ambiente) ~ :amb_exato_re" in sql
        usa_ambiente = "LOWER(ambiente) LIKE ANY" in sql
        casa_acao_por_ambiente = "ambiente ~* ANY(:patterns_acao)" in sql

        achado = None
        for r in self.rows:
            if r["home_id"] != params["home_id"]:
                continue
            if exato:
                if not re.match(params["amb_exato_re"], r["ambiente"].strip()):
                    continue
            elif usa_ambiente:
                pats = [_like_to_re(p) for p in params["amb_patterns"]]
                alvo = [r["ambiente"].lower(), r["nome_cena"].lower()]
                if not any(re.match(p, a) for p in pats for a in alvo):
                    continue

            campos = [r["nome_cena"]] + ([r["ambiente"]] if casa_acao_por_ambiente else [])
            acao_ok = r["acao"].lower() in params["sinonimos_acao"] or any(
                re.search(_pg_re(p), c, re.IGNORECASE) for p in params["patterns_acao"] for c in campos
            )
            if acao_ok:
                achado = r
                break

        res = MagicMock()
        res.fetchone.return_value = achado
        return res


HOME = "309558125"

def _cena(amb, acao, sufixo):
    return {
        "id": f"{amb}-{acao}", "sigla_cliente": "pe", "home_id": HOME,
        "ambiente": amb, "scene_id": f"SC{amb}{sufixo}",
        "nome_cena": f"INF.S{amb}-{sufixo}", "acao": acao,
    }

# Ordem proposital: as salas de 2 dígitos vêm antes, como no bug real.
CENAS_ESCOLA = [
    _cena("18", "medio", "LIGAR"), _cena("18", "freezer", "ESFRIAR"),
    _cena("11", "medio", "LIGAR"), _cena("21", "medio", "LIGAR"),
    _cena("31", "medio", "LIGAR"),
    _cena("8", "medio", "LIGAR"), _cena("8", "freezer", "ESFRIAR"),
    _cena("1", "medio", "LIGAR"),
]


@pytest.mark.asyncio
async def test_sala_8_nao_casa_sala_18():
    r = await get_scene_by_ambiente(FakeDB(CENAS_ESCOLA), HOME, "8", "ligar")
    assert r is not None
    assert r["ambiente"] == "8"
    assert r["nome_cena"] == "INF.S8-LIGAR"


@pytest.mark.asyncio
async def test_sala_8_esfriar_nao_casa_s18():
    r = await get_scene_by_ambiente(FakeDB(CENAS_ESCOLA), HOME, "8", "freezer")
    assert r["nome_cena"] == "INF.S8-ESFRIAR"


@pytest.mark.asyncio
async def test_sala_1_nao_cai_no_ramo_primeiro_andar():
    r = await get_scene_by_ambiente(FakeDB(CENAS_ESCOLA), HOME, "1", "ligar")
    assert r["ambiente"] == "1"


@pytest.mark.asyncio
async def test_sala_18_continua_funcionando():
    r = await get_scene_by_ambiente(FakeDB(CENAS_ESCOLA), HOME, "18", "ligar")
    assert r["ambiente"] == "18"


@pytest.mark.asyncio
async def test_sala_numerada_inexistente_nao_faz_fallback():
    r = await get_scene_by_ambiente(FakeDB(CENAS_ESCOLA), HOME, "99", "ligar")
    assert r is None


@pytest.mark.asyncio
async def test_ambiente_zero_padded_continua_casando():
    """Lojas gravam '0070'; pedir a sala 70 deve continuar achando."""
    rows = [{
        "id": 1, "sigla_cliente": "am", "home_id": "274109681", "ambiente": "0070",
        "scene_id": "A6WmOyBZ4PtZecuY", "nome_cena": "0070.T-MEDIUM", "acao": "medio",
    }]
    r = await get_scene_by_ambiente(FakeDB(rows), "274109681", "70", "ligar")
    assert r["scene_id"] == "A6WmOyBZ4PtZecuY"


@pytest.mark.asyncio
async def test_ambiente_nomeado_continua_por_like():
    rows = [{
        "id": 2, "sigla_cliente": "ba", "home_id": "H1", "ambiente": "Showroom",
        "scene_id": "SHW1", "nome_cena": "Showroom T-MEDIUM", "acao": "medio",
    }]
    r = await get_scene_by_ambiente(FakeDB(rows), "H1", "showroom", "ligar")
    assert r["scene_id"] == "SHW1"


@pytest.mark.asyncio
async def test_primeiro_andar_continua_no_ramo_de_sinonimos():
    rows = [{
        "id": 3, "sigla_cliente": "ba", "home_id": "H1", "ambiente": "Primeiro Andar",
        "scene_id": "P1", "nome_cena": "[1] T-MEDIUM", "acao": "medio",
    }]
    r = await get_scene_by_ambiente(FakeDB(rows), "H1", "primeiro andar", "ligar")
    assert r["scene_id"] == "P1"
