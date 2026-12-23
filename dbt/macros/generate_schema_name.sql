{#- generate_schema_name.sql - override dbt's default schema naming.
    By default dbt names a custom schema "<profile schema>_<custom schema>", for example "public_marts".
    This override uses the custom schema name alone ("marts", "staging", "seeds"), which is cleaner in DBeaver and
    Power BI. Models without a custom schema fall back to the profile schema ("public"). -#}

{#- dbt calls this macro for every model and seed, with the +schema value (or none) and the model node. -#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {#- No +schema configured for this model: use the schema from profiles.yml. -#}
    {%- if custom_schema_name is none -%}
        {#- target.schema is the profile's schema, "public". -#}
        {{ target.schema }}
    {#- A +schema is configured: use exactly that name, without a prefix. -#}
    {%- else -%}
        {#- trim removes any surrounding whitespace from the configured name. -#}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
