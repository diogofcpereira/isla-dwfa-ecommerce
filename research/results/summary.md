| Cenário | Variante | N | Bytes/ecrã | p50 (ms) | p95 (ms) ± dp | Ecrãs/s |
|---|---|---|---|---|---|---|
| lista-10 | A · REST por recursos | 20 | 12805 | 2231.5 | 2441.4 ± 109.2 | 4.41 |
| lista-10 | B · REST dedicada | 20 | 1750 | 207.2 | 280.9 ± 4.4 | 45.93 |
| lista-10 | C · GraphQL | 20 | 1695 | 205.7 | 274.9 ± 6.1 | 46.62 |
| lista-10 | C0 · GraphQL sem optimizer | 20 | 1698 | 395.8 | 508.3 ± 18.6 | 24.41 |
| lista-50 | A · REST por recursos | 20 | 12805 | 11171.9 | 13791.5 ± 387.3 | 4.27 |
| lista-50 | B · REST dedicada | 20 | 1750 | 1081.2 | 1194.4 ± 31.5 | 45.34 |
| lista-50 | C · GraphQL | 20 | 1695 | 1051.6 | 1181.9 ± 51.3 | 46.19 |
| lista-50 | C0 · GraphQL sem optimizer | 20 | 1698 | 1994.8 | 2284.0 ± 133.5 | 23.93 |
| detalhe-10 | A · REST por recursos | 20 | 1996 | 317.3 | 395.0 ± 3.3 | 29.83 |
| detalhe-10 | B · REST dedicada | 20 | 727 | 121.4 | 180.2 ± 3.6 | 73.8 |
| detalhe-10 | C · GraphQL | 20 | 731 | 127.4 | 180.5 ± 3.0 | 71.92 |
| lista-1 | A · REST por recursos | 20 | 12805 | 205.6 | 266.2 ± 5.1 | 4.62 |
| lista-1 | B · REST dedicada | 20 | 1750 | 25.8 | 30.5 ± 0.5 | 37.13 |
| lista-1 | C · GraphQL | 20 | 1695 | 28.8 | 33.6 ± 0.5 | 33.39 |
| lista-1 | C0 · GraphQL sem optimizer | 20 | 1697 | 85.5 | 97.5 ± 2.4 | 11.3 |

| Cenário | Comparação | Bytes | Δ p95 | IC a 95% da Δ p95 |
|---|---|---|---|---|
| lista-10 | B contra A | -86.3% | -88.5% | [-88.8%; -88.3%] |
| lista-10 | C contra A | -86.8% | -88.7% | [-89.0%; -88.5%] |
| lista-10 | C contra B | -3.1% | -2.1% | [-3.2%; -0.9%] |
| lista-10 | C0 contra C | +0.2% | +84.9% | [+81.8%; +88.6%] |
| lista-50 | B contra A | -86.3% | -91.3% | [-91.5%; -91.2%] |
| lista-50 | C contra A | -86.8% | -91.4% | [-91.6%; -91.2%] |
| lista-50 | C contra B | -3.1% | -1.0% | [-3.0%; +1.3%] |
| lista-50 | C0 contra C | +0.2% | +93.2% | [+87.2%; +99.3%] |
| detalhe-10 | B contra A | -63.6% | -54.4% | [-54.8%; -53.9%] |
| detalhe-10 | C contra A | -63.4% | -54.3% | [-54.6%; -53.9%] |
| detalhe-10 | C contra B | +0.6% | +0.2% | [-1.0%; +1.3%] |
| lista-1 | B contra A | -86.3% | -88.5% | [-88.7%; -88.4%] |
| lista-1 | C contra A | -86.8% | -87.4% | [-87.5%; -87.2%] |
| lista-1 | C contra B | -3.1% | +10.3% | [+9.3%; +11.4%] |
| lista-1 | C0 contra C | +0.1% | +190.0% | [+186.4%; +193.8%] |

| Cenário | H1 | Bytes C ≈ B | H2 | H3 |
|---|---|---|---|---|
| lista-10 | sim | sim | sim | não |
| lista-50 | sim | sim | sim | não |
| detalhe-10 | sim | sim | sim | não |
| lista-1 | sim | sim | sim | sim |
