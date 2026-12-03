{{
    config(
        materialized='view',
        tags=['staging', 'crm', 'contacts']
    )
}}

with source as (
    select * from {{ source('crm', 'contacts') }}
),

cleaned as (
    select
        contact_id,
        trim(first_name) as first_name,
        trim(last_name) as last_name,
        lower(trim(email)) as email,
        regexp_replace(phone, '[^\d]', '', 'g') as phone_digits,
        case
            when length(regexp_replace(phone, '[^\d]', '', 'g')) = 10
            then '+1-' || substr(regexp_replace(phone, '[^\d]', '', 'g'), 1, 3) || '-' ||
                 substr(regexp_replace(phone, '[^\d]', '', 'g'), 4, 3) || '-' ||
                 substr(regexp_replace(phone, '[^\d]', '', 'g'), 7, 4)
            when length(regexp_replace(phone, '[^\d]', '', 'g')) = 11
                 and substr(regexp_replace(phone, '[^\d]', '', 'g'), 1, 1) = '1'
            then '+1-' || substr(regexp_replace(phone, '[^\d]', '', 'g'), 2, 3) || '-' ||
                 substr(regexp_replace(phone, '[^\d]', '', 'g'), 5, 3) || '-' ||
                 substr(regexp_replace(phone, '[^\d]', '', 'g'), 8, 4)
            else phone
        end as phone,
        trim(title) as title,
        account_id,
        trim(mailing_city) as mailing_city,
        trim(mailing_state) as mailing_state,
        upper(trim(mailing_country)) as mailing_country,
        is_primary_contact,
        created_at,
        updated_at,
        _loaded_at,
        _source_system,
        _batch_id
    from source
)

select * from cleaned