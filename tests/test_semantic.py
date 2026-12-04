import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from service import process_source


@pytest.mark.parametrize(('source', 'rule'), [
    ('total = x + 1', 'IDENTIFICADOR_SEM_VALOR'),
    ('total = 1 + "texto"', 'OPERANDOS_INCOMPATIVEIS'),
    ('total = -"texto"', 'OPERANDOS_INCOMPATIVEIS'),
    ('total = 1 < "texto"', 'OPERANDOS_INCOMPATIVEIS'),
    ('len()', 'QUANTIDADE_ARGUMENTOS'),
    ('len(1)', 'TIPO_ARGUMENTO'),
    ('outra()', 'FUNCAO_NAO_SUPORTADA'),
    ('if True:\n    x = 1\nprint(x)', 'IDENTIFICADOR_SEM_VALOR'),
    ('while True:\n    x = 1\nprint(x)', 'IDENTIFICADOR_SEM_VALOR'),
])
def test_semantic_errors(source, rule):
    data, status = process_source({'codigo': source})
    assert status == 422 and data['ast'] and data['sintatico']['sucesso']
    error = data['semantico']['erros'][0]
    assert error['regra'] == rule
    assert error['linha'] >= 1 and error['coluna'] >= 1
    assert error['inicio'] < error['fim']
    assert error['sugestao']


def test_symbols_and_branch_assignment():
    data, status = process_source({
        'codigo': 'if True:\n    x = 1\nelse:\n    x = 2\ntotal = x + len("abc")'
    })
    assert status == 200
    x, total = data['semantico']['tabelaSimbolos']
    assert x == {'nome': 'x', 'tipo': 'int', 'escopo': 'global', 'linha': 2,
                 'coluna': 5, 'inicio': 13, 'fim': 14, 'inicializado': True}
    assert total['nome'] == 'total' and total['tipo'] == 'int'


@pytest.mark.parametrize('source', ['x = @', 'x = 1 +'])
def test_semantics_skipped_when_previous_stage_fails(source):
    data, status = process_source({'codigo': source})
    assert status == 422
    assert data['semantico'] == {'sucesso': None, 'tabelaSimbolos': [], 'erros': []}


@pytest.mark.parametrize(('literal', 'status'), [('"2"', 200), ('"texto"', 422)])
def test_rule_suggests_only_verified_integer_conversion(literal, status):
    source = f'preco = 10\nquantidade = {literal}\ntotal = preco + quantidade'
    result, actual = process_source({
        'codigo': source, 'acao': 'sugerir_correcao', 'diagnostico': 0,
    })
    assert actual == status
    if actual == 200:
        edit = result['correcao']
        assert source[edit['inicio']:edit['fim']] == 'quantidade'
        assert edit['depois'] == 'int(quantidade)'
        corrected = source[:edit['inicio']] + edit['depois'] + source[edit['fim']:]
        assert process_source({'codigo': corrected})[1] == 200
