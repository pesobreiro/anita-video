---
theme: default
layout: cover
title: Validação Temporal em Finanças Quantitativas
subtitle: TimeSeriesSplit e Prevenção de Lookahead Bias
class: text-center
themeConfig:
  primary: '#1e40af'
  secondary: '#0ea5e9'
---

# Validação Temporal em Finanças Quantitativas

## TimeSeriesSplit e Prevenção de Lookahead Bias

### Mestrado em Gestão e Métodos Quantitativos · Aula 04

<!-- GUIÃO (0–1 min): Bem-vindos à nossa aula sobre validação temporal em estratégias quantitativas. Hoje vamos analisar por que razão a validação cruzada tradicional falha nos mercados financeiros e como o método TimeSeriesSplit garante a integridade causal dos nossos testes out-of-sample. -->

---
layout: two-cols
---

## TimeSeriesSplit vs K-Fold Aleatório

No machine learning clássico, amostras independentes e identicamente distribuídas (i.i.d.) permitem K-Fold aleatório.

Em séries temporais financeiras:
- **Autocorrelação temporal**: Fugir de vazamento de informação do futuro para o passado.
- **Janela de expansão ou rolante**: Treino estritamente anterior ao teste.

::right::

```python
from sklearn.model_selection import TimeSeriesSplit

# 5 divisões temporais estritas sem sobreposição causal
tscv = TimeSeriesSplit(n_splits=5, max_train_size=None)

for fold, (train_idx, test_idx) in enumerate(tscv.split(X)):
    X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
    y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]
```

<!-- GUIÃO (1–2 min): Observem o código no painel da direita. A cada nova iteração do TimeSeriesSplit, o conjunto de teste situa-se estritamente à frente no tempo em relação aos dados de treino. Desta forma, eliminamos qualquer hipótese de lookahead bias. -->

---
layout: default
---

## Comparação de Desempenho: K-Fold vs Walk-Forward

A validação aleatória inflaciona artificialmente o rácio de Sharpe devido ao vazamento de informação.

| Abordagem | Sharpe In-Sample | Sharpe Out-of-Sample | Max Drawdown | Causalidade |
|:---|:---:|:---:|:---:|:---:|
| **K-Fold Aleatório** | 2.45 | 0.42 | -38.5% | Violada (Lookahead) |
| **TimeSeriesSplit (5 folds)** | 1.85 | 1.48 | -14.2% | **Garantida** |
| **Walk-Forward com Purga** | 1.62 | 1.51 | -12.8% | **Garantida** |

> **Nota Crítica**: Um modelo com Sharpe aparente de 2.5 em K-Fold clássico frequentemente colapsa quando colocado em produção real.

<!-- GUIÃO (2–3 min): [sem-avatar] Reparem atentamente nesta tabela de resultados out-of-sample. Ocultámos o orador neste slide específico para permitir a visualização integral de todas as métricas comparativas e do drawdown máximo. Notem como o K-Fold aleatório colapsa de dois vírgula quarenta e cinco para zero vírgula quarenta e dois. -->

---
layout: default
---

## Conclusões e Melhores Práticas

1. **Nunca misturar passado e futuro**: Em finanças, o tempo é unidirecional.
2. **Purgar observações adjacentes**: Evitar sobreposição de retornos cumulativos.
3. **Validar custos de transação**: Incluir comissões e slippage realista em cada fold.

<!-- GUIÃO (3–4 min): [avatar-esq] Para concluir esta sessão, reposicionámos o orador no canto inferior esquerdo para não cobrir a lista de melhores práticas. Lembrem-se que uma avaliação temporal honesta é a única garantia de sobrevivência das vossas estratégias em live trading. -->
