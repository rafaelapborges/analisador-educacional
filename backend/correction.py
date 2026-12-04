"""Sugestões locais para conversões comprováveis de textos inteiros."""
import re

INTEGER_TEXT = re.compile(r"""(["'])([+-]?[0-9]{1,12})\1""")


def is_integer_text(node):
    return (node['tipo'] == 'Literal' and node['categoria'] == 'LITERAL_STRING'
            and INTEGER_TEXT.fullmatch(node['valor']) is not None)


def find_operand(ast, diagnostic):
    integer_text_names = set()
    for statement in ast['corpo']:
        if statement['tipo'] != 'Atribuicao':
            # Fora de atribuições consecutivas, a origem do valor pode variar.
            return None
        value = statement['valor']
        if value.get('inicio') == diagnostic.get('inicio') and value.get('fim') == diagnostic.get('fim'):
            if value['tipo'] != 'Binario' or value['operador'] != '+':
                return None
            matches = [operand for operand in (value['esquerda'], value['direita'])
                       if is_integer_text(operand) or (operand['tipo'] == 'Identificador'
                                                      and operand['nome'] in integer_text_names)]
            return matches[0] if len(matches) == 1 else None
        name = statement['alvo']['nome']
        if is_integer_text(value):
            integer_text_names.add(name)
        else:
            integer_text_names.discard(name)
    return None


def propose_correction(code, ast, errors, index, analyze):
    if type(index) is not int or not 0 <= index < len(errors):
        return {'mensagem': 'Selecione um diagnóstico semântico válido.'}, 400
    diagnostic = errors[index]
    operand = find_operand(ast, diagnostic) if diagnostic['regra'] == 'OPERANDOS_INCOMPATIVEIS' else None
    if operand is not None:
        start, end = operand['inicio'], operand['fim']
        original = code[start:end]
        replacement = f'int({original})'
        _, status = analyze({'codigo': code[:start] + replacement + code[end:]})
        if status == 200:
            return {'correcao': {
                'inicio': start, 'fim': end, 'antes': original, 'depois': replacement,
                'explicacao': f'{original} contém um inteiro escrito como texto. '
                              'Use int para convertê-lo antes da soma.',
            }}, 200
    return {'mensagem': 'Este erro exige uma correção manual. Confira a regra e a explicação acima.'}, 422
