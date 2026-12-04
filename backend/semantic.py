"""Verifica a AST do subconjunto Python-like sem executar código."""
NUMERICOS = {'int', 'float'}
FUNCOES = {'print': (0, None, 'None'), 'len': (1, 1, 'int'),
           'int': (0, 1, 'int'), 'float': (0, 1, 'float'),
           'str': (0, 1, 'str'), 'bool': (0, 1, 'bool')}
INDEFINIDO = '?'

class SemanticAnalyzer:
    def __init__(self):
        self.symbols = {}
        self.errors = []

    def error(self, node, rule, message, suggestion):
        self.errors.append({
            'tipo': 'ERRO_SEMANTICO', 'regra': rule, 'mensagem': message,
            'sugestao': suggestion,
            **{key: node[key] for key in ('linha', 'coluna', 'inicio', 'fim') if key in node},
        })
        return INDEFINIDO

    def expression(self, node, defined):
        kind = node['tipo']
        if kind == 'Literal':
            return {'LITERAL_INTEIRO': 'int', 'LITERAL_REAL': 'float',
                    'LITERAL_STRING': 'str'}.get(node['categoria'],
                                                  'None' if node['valor'] == 'None' else 'bool')
        if kind == 'Identificador':
            name = node['nome']
            if name in defined:
                return defined[name]
            if name in FUNCOES:
                return 'funcao'
            return self.error(node, 'IDENTIFICADOR_SEM_VALOR',
                              f"'{name}' pode ser lido antes de receber um valor.",
                              f"Atribua um valor a '{name}' antes deste uso em todos os caminhos.")
        if kind == 'Chamada':
            args = [self.expression(arg, defined) for arg in node['argumentos']]
            target = node['funcao']
            name = target.get('nome')
            if name in defined or name not in FUNCOES:
                return self.error(target, 'FUNCAO_NAO_SUPORTADA',
                                  'A chamada precisa usar uma função embutida suportada.',
                                  'Use print, len, int, float, str ou bool.')
            minimum, maximum, result = FUNCOES[name]
            if len(args) < minimum or (maximum is not None and len(args) > maximum):
                return self.error(target, 'QUANTIDADE_ARGUMENTOS',
                                  f"Quantidade de argumentos inválida em '{name}'.",
                                  'Confira o número de argumentos aceito pela função.')
            if name == 'len' and args[0] not in ('str', INDEFINIDO):
                return self.error(target, 'TIPO_ARGUMENTO',
                                  'Neste subconjunto, len recebe um texto.',
                                  'Passe um valor do tipo str.')
            return result
        op = node['operador']
        if kind == 'Unario':
            operand = self.expression(node['operando'], defined)
            if op == 'not':
                return 'bool'
            if operand in NUMERICOS or operand == INDEFINIDO:
                return operand
        else:
            left = self.expression(node['esquerda'], defined)
            right = self.expression(node['direita'], defined)
            if op in ('and', 'or'):
                return left if left == right else INDEFINIDO
            if op in ('==', '!='):
                return 'bool'
            if INDEFINIDO in (left, right):
                return INDEFINIDO
            both_numeric = left in NUMERICOS and right in NUMERICOS
            if op in ('<', '<=', '>', '>=') and (both_numeric or left == right == 'str'):
                return 'bool'
            if op == '+' and left == right == 'str':
                return 'str'
            if op == '*' and {left, right} == {'str', 'int'}:
                return 'str'
            if both_numeric and op in ('+', '-', '*', '/', '//', '%', '**'):
                if op == '**':
                    return INDEFINIDO
                return 'float' if op == '/' or 'float' in (left, right) else 'int'
        return self.error(node, 'OPERANDOS_INCOMPATIVEIS',
                          f"Os tipos dos operandos são incompatíveis com '{op}'.",
                          'Confira os valores ou use uma conversão explícita quando fizer sentido.')

    def block(self, body, defined):
        for node in body:
            kind = node['tipo']
            if kind == 'Atribuicao':
                value = self.expression(node['valor'], defined)
                target = node['alvo']
                name = target['nome']
                defined[name] = value
                if name not in self.symbols:
                    self.symbols[name] = {
                        'nome': name, 'escopo': 'global', 'tipos': set(),
                        **{key: target[key] for key in ('linha', 'coluna', 'inicio', 'fim')},
                    }
                self.symbols[name]['tipos'].add(value)
            elif kind == 'Expressao':
                self.expression(node['valor'], defined)
            elif kind == 'Enquanto':
                # Tipos de variáveis alteradas durante o laço podem variar entre iterações.
                assigned = self.assignments(node['corpo'])
                loop_types = {name: INDEFINIDO if name in assigned else value
                              for name, value in defined.items()}
                self.expression(node['condicao'], loop_types)
                self.block(node['corpo'], loop_types.copy())
                defined.update(loop_types)
            elif kind == 'Se':
                paths = []
                for branch in node['ramos']:
                    self.expression(branch['condicao'], defined)
                    paths.append(self.block(branch['corpo'], defined.copy()))
                paths.append(self.block(node['senao'], defined.copy()))
                for name in paths[0].keys() & set.intersection(*(set(path) for path in paths[1:])):
                    values = {path[name] for path in paths}
                    defined[name] = values.pop() if len(values) == 1 else INDEFINIDO
        return defined

    def assignments(self, body):
        names = set()
        for node in body:
            if node['tipo'] == 'Atribuicao':
                names.add(node['alvo']['nome'])
            elif node['tipo'] == 'Enquanto':
                names.update(self.assignments(node['corpo']))
            elif node['tipo'] == 'Se':
                for branch in node['ramos']:
                    names.update(self.assignments(branch['corpo']))
                names.update(self.assignments(node['senao']))
        return names


def analyze_semantics(ast):
    analyzer = SemanticAnalyzer()
    try:
        final = analyzer.block(ast['corpo'], {})
    except RecursionError:
        analyzer.error(ast['corpo'][0], 'LIMITE_ANALISE',
                       'A expressão é extensa demais para a análise semântica.',
                       'Divida a expressão em atribuições menores.')
        final = {}
    symbols = []
    for symbol in analyzer.symbols.values():
        types = symbol['tipos']
        entry = {key: value for key, value in symbol.items() if key != 'tipos'}
        symbols.append({**entry, 'tipo': ' / '.join(sorted(types)).replace('?', 'indeterminado'),
                        'inicializado': entry['nome'] in final})
    return {'sucesso': not analyzer.errors, 'tabelaSimbolos': symbols, 'erros': analyzer.errors}
