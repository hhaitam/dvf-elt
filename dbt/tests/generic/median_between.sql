-- Catches a wrong unit or a broken surface, which row-level tests cannot see.
{% test median_between(model, column_name, low, high) %}
select median
from (
    select percentile_cont(0.5) within group (order by {{ column_name }}) as median
    from {{ model }}
) as stats
where median is null or median not between {{ low }} and {{ high }}
{% endtest %}
