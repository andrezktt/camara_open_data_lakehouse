-- Teste singular de consistência estatística:
-- Garante que índice HHI esteja no intervalo [0, 10000] e shares Top1/Top5 em [0, 100] com Top1 <= Top5.

select
    sk_concentracao,
    ano,
    id_deputado,
    share_top1_fornecedor_pct,
    share_top5_fornecedores_pct,
    indice_hhi
from {{ ref('mart_fornecedores_concentracao') }}
where indice_hhi < 0
   or indice_hhi > 10000.01
   or share_top1_fornecedor_pct < 0
   or share_top1_fornecedor_pct > 100.01
   or share_top5_fornecedores_pct < 0
   or share_top5_fornecedores_pct > 100.01
   or share_top1_fornecedor_pct > (share_top5_fornecedores_pct + 0.02)
