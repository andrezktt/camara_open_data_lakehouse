-- Teste singular de governança LGPD:
-- Garante que nenhum fornecedor Pessoa Física possui CPF em texto claro (11 dígitos) na camada Gold.

select
    sk_fornecedor,
    documento_fornecedor_key,
    documento_fornecedor_mascarado,
    tipo_pessoa
from {{ ref('dim_fornecedor') }}
where tipo_pessoa = 'PF'
  and (
      documento_fornecedor_key ~ '^[0-9]{11}$'
      or documento_fornecedor_mascarado ~ '^[0-9]{11}$'
      or not (documento_fornecedor_key like 'PF_%')
  )
