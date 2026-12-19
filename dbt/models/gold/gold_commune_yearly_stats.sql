{{ config(indexes=[{'columns': ['code_commune', 'year'], 'unique': true}]) }}

select
    code_commune,
    nom_commune,
    extract(year from date_mutation)::int as year,
    count(*)::int as nb_transactions,
    round(avg(prix_m2), 2) as avg_prix_m2,
    round((percentile_cont(0.5) within group (order by prix_m2))::numeric, 2) as median_prix_m2,
    min(prix_m2) as min_prix_m2,
    max(prix_m2) as max_prix_m2
from {{ ref('silver_dvf') }}
where prix_m2 is not null
group by code_commune, nom_commune, extract(year from date_mutation)
