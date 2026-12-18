{% macro surrogate_key(columns) -%}
    md5(
        {%- for col in columns -%}
            coalesce(cast({{ col }} as text), '__null__')
            {%- if not loop.last %} || '|' || {% endif -%}
        {%- endfor -%}
    )
{%- endmacro %}
