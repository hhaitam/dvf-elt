-- Every priced sale in silver is counted exactly once in gold.
select silver.nb as silver_sales, gold.nb as gold_sales
from (select count(prix_m2) as nb from {{ ref('silver_dvf') }}) as silver
cross join (
    select coalesce(sum(nb_transactions), 0) as nb from {{ ref('gold_commune_yearly_stats') }}
) as gold
where silver.nb <> gold.nb
