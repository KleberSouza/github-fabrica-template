---
applyTo: "**/*.test.ts,**/*.spec.ts,**/test/**,**/tests/**,**/*_test.py,**/test_*.py"
---

# Instruções para arquivos de teste

Estas regras se aplicam a todos os arquivos de teste do repositório (TypeScript e Python), em conjunto com `.github/copilot-instructions.md` e `.specify/memory/constitution.md`.

## Regras gerais
- Cada Success criterion do contrato da issue deve ter pelo menos um teste automatizado verificável.
- Represente todos os valores monetários em **centavos inteiros** nas entradas e asserções (ex.: `14960` para R$ 149,60, nunca `149.60`).
- Escreva testes **determinísticos**: não dependa de relógio, aleatoriedade sem seed fixa, rede externa ou ordem de cadastro dos dados.
- Cubra caminhos felizes, casos de borda e falhas explícitas (fail-fast com mensagens claras).
- Mantenha a cobertura mínima de **90%** em `packages/split-core` e **70%** no restante do código.

## Casos obrigatórios do exemplo do bar (`packages/split-core`)
- **Exemplo completo (soma R$ 149,60 / `14960` centavos)**:
  - Pessoas: Ana, Bruno e Carla; couvert obrigatório de R$ 15,00 (`1500`) por pessoa; taxa de 10% ligada.
  - Itens: Pizza R$ 60,00 (`6000`) dividida entre os três; 2 cervejas R$ 24,00 (`2400`) entre Ana e Bruno; Refrigerante R$ 7,00 (`700`) só para Carla.
  - Subtotais esperados: itens `9100`, couvert `4500`, base da taxa `13600`, taxa 10% `1360`, total `14960`.
  - Totais individuais esperados: Ana `5170` (R$ 51,70), Bruno `5170` (R$ 51,70), Carla `4620` (R$ 46,20).
- **Taxa de serviço sobre o couvert**:
  - Verificar que os 10% incidem sobre `itens + couvert`, inclusive quando uma pessoa não consome nenhum item (paga couvert + 10% sobre o couvert).
  - Verificar que, com a taxa desligada, ninguém paga os 10%, mas o couvert continua obrigatório para todos.
- **Arredondamento em ordem alfabética (R$ 50,00 / 3)**:
  - `5000` centavos divididos igualmente entre Ana, Bruno e Carla resultam em parte inteira `1666` e sobra `2`: Ana recebe `1667`, Bruno `1667` e Carla `1666` (soma exata = `5000`).
  - Repetir o teste com os nomes cadastrados fora de ordem (ex.: Carla, Ana, Bruno) e confirmar que os centavos extras continuam indo para Ana e Bruno.
- **Invariante de soma exata**:
  - Conferir que a soma das partes individuais é exatamente igual ao total da conta e que a soma das taxas individuais é igual a 10% da base total (usando a mesma regra determinística de resto).
- **Validações fail-fast**:
  - Rejeitar item sem consumidor, preço zero ou negativo, quantidade zero ou negativa, mesa sem pessoas, mesa sem itens e qualquer tentativa de isentar uma pessoa do couvert.

## Testes em Python (`.factory/scripts/`)
- Teste cada regra de política e geração de trace de forma isolada, sem modificar arquivos reais do repositório.
- Use fixtures temporárias (`tmp_path`) e dados explícitos para garantir reprodutibilidade no CI.
