{% macro get_lookback_window(days=7) %}
    {% if execute %}
        {{ return("'" ~ (modules.datetime.date.today() - modules.datetime.timedelta(days=days)).isoformat() ~ "'") }}
    {% else %}
        {{ return("'1900-01-01'") }}
    {% endif %}
{% endmacro %}

{% macro generate_surrogate_key(column_name, table_name) %}
    coalesce((select max({{ column_name }}) from {{ table_name }}), 0) + row_number() over (order by {{ column_name }})
{% endmacro %}

{% macro cents_to_dollars(cents_column) %}
    round({{ cents_column }} / 100.0, 2)
{% endmacro %}

{% macro safe_divide(numerator, denominator, default=0) %}
    case when {{ denominator }} != 0 then {{ numerator }} / {{ denominator }} else {{ default }} end
{% endmacro %}

{% macro hash_columns(columns) %}
    md5(concat_ws('|', {{ columns | map('quote') | join(', ') }}))
{% endmacro %}

{% macro star(from, except=[]) %}
    select
        {% for column in adapter.get_columns_in_relation(from) %}
            {% if column.name not in except %}
                {{ column.name }}{% if not loop.last %},{% endif %}
            {% endif %}
        {% endfor %}
    from {{ from }}
{% endmacro %}