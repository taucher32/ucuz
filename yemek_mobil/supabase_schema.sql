-- Supabase PostgreSQL schema
-- Backward compatible schema for search history, popular prices,
-- and a normalized restaurant-product-price model.

create extension if not exists pgcrypto;

create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

create table if not exists public.platforms (
    id bigserial primary key,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    code text not null,
    name text not null,
    is_active boolean not null default true,
    website_url text,
    metadata jsonb not null default '{}'::jsonb,
    constraint uq_platforms_code unique (code)
);

create table if not exists public.restaurants (
    id bigserial primary key,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    platform_id bigint not null references public.platforms(id) on delete restrict,
    external_id text,
    name text not null,
    slug text,
    city text,
    district text,
    address text,
    cuisine text,
    rating numeric(3,2),
    min_order_amount numeric(10,2),
    delivery_fee numeric(10,2),
    currency_code text not null default 'TRY',
    is_active boolean not null default true,
    metadata jsonb not null default '{}'::jsonb,
    constraint uq_restaurants_platform_external unique (platform_id, external_id)
);

create table if not exists public.products (
    id bigserial primary key,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    canonical_name text not null,
    normalized_name text,
    category text,
    description text,
    image_url text,
    is_active boolean not null default true,
    metadata jsonb not null default '{}'::jsonb
);

create table if not exists public.product_offers (
    id bigserial primary key,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    restaurant_id bigint not null references public.restaurants(id) on delete cascade,
    product_id bigint references public.products(id) on delete set null,
    external_product_id text,
    product_name text not null,
    normalized_product_name text,
    category text,
    price numeric(10,2),
    discounted_price numeric(10,2),
    currency_code text not null default 'TRY',
    in_stock boolean,
    is_available boolean not null default true,
    observed_at timestamptz not null default now(),
    last_seen_at timestamptz not null default now(),
    source_type text,
    image_url text,
    metadata jsonb not null default '{}'::jsonb,
    constraint uq_product_offers_restaurant_product unique (restaurant_id, external_product_id, product_name)
);

create table if not exists public.search_history (
    id bigserial primary key,
    created_at timestamptz not null default now(),
    user_id text,
    request_id text,
    query text not null,
    city text not null,
    platform text not null,
    sort_by text,
    max_stores integer,
    only_priced boolean,
    migros_parallel boolean,
    total_results integer,
    counts jsonb,
    warn text
);

create table if not exists public.popular_prices (
    id bigserial primary key,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    platform text not null,
    city text not null,
    product_name text not null,
    store_key text not null,
    store_id text,
    store_title text,
    last_price numeric(10,2),
    last_discounted numeric(10,2),
    last_seen timestamptz not null default now(),
    in_stock boolean,
    category text,
    image_url text
);

alter table public.search_history add column if not exists created_at timestamptz not null default now();
alter table public.search_history add column if not exists user_id text;
alter table public.search_history add column if not exists request_id text;
alter table public.search_history add column if not exists query text;
alter table public.search_history add column if not exists city text;
alter table public.search_history add column if not exists platform text;
alter table public.search_history add column if not exists sort_by text;
alter table public.search_history add column if not exists max_stores integer;
alter table public.search_history add column if not exists only_priced boolean;
alter table public.search_history add column if not exists migros_parallel boolean;
alter table public.search_history add column if not exists total_results integer;
alter table public.search_history add column if not exists counts jsonb;
alter table public.search_history add column if not exists warn text;

alter table public.popular_prices add column if not exists created_at timestamptz not null default now();
alter table public.popular_prices add column if not exists updated_at timestamptz not null default now();
alter table public.popular_prices add column if not exists platform text;
alter table public.popular_prices add column if not exists city text;
alter table public.popular_prices add column if not exists product_name text;
alter table public.popular_prices add column if not exists store_key text;
alter table public.popular_prices add column if not exists store_id text;
alter table public.popular_prices add column if not exists store_title text;
alter table public.popular_prices add column if not exists last_price numeric(10,2);
alter table public.popular_prices add column if not exists last_discounted numeric(10,2);
alter table public.popular_prices add column if not exists last_seen timestamptz not null default now();
alter table public.popular_prices add column if not exists in_stock boolean;
alter table public.popular_prices add column if not exists category text;
alter table public.popular_prices add column if not exists image_url text;

insert into public.platforms (code, name, website_url)
values
    ('migros', 'Migros', 'https://www.migros.com.tr'),
    ('trendyol', 'Trendyol Go', 'https://www.trendyol.com'),
    ('getir', 'Getir', 'https://www.getir.com')
on conflict (code) do update
set
    name = excluded.name,
    website_url = excluded.website_url,
    updated_at = now();

create index if not exists idx_search_history_created_at on public.search_history (created_at desc);
create index if not exists idx_search_history_user_id on public.search_history (user_id);
create index if not exists idx_search_history_query_city on public.search_history (query, city);

create unique index if not exists uq_popular_prices_key
    on public.popular_prices (platform, city, product_name, store_key);
create index if not exists idx_popular_prices_city_product on public.popular_prices (city, product_name);
create index if not exists idx_popular_prices_last_seen on public.popular_prices (last_seen desc);

create index if not exists idx_restaurants_platform_city on public.restaurants (platform_id, city);
create index if not exists idx_restaurants_name on public.restaurants (name);

create index if not exists idx_products_canonical_name on public.products (canonical_name);
create index if not exists idx_products_normalized_name on public.products (normalized_name);

create index if not exists idx_product_offers_restaurant on public.product_offers (restaurant_id);
create index if not exists idx_product_offers_product on public.product_offers (product_id);
create index if not exists idx_product_offers_name on public.product_offers (product_name);
create index if not exists idx_product_offers_observed_at on public.product_offers (observed_at desc);

create or replace view public.restaurant_product_prices as
select
    po.id as offer_id,
    pl.code as platform,
    pl.name as platform_name,
    r.id as restaurant_id,
    r.external_id as restaurant_external_id,
    r.name as restaurant_name,
    r.city,
    r.district,
    p.id as product_id,
    p.canonical_name,
    po.product_name,
    coalesce(po.discounted_price, po.price) as effective_price,
    po.price,
    po.discounted_price,
    po.currency_code,
    po.in_stock,
    po.is_available,
    po.observed_at,
    po.last_seen_at,
    po.category,
    po.image_url
from public.product_offers po
join public.restaurants r on r.id = po.restaurant_id
join public.platforms pl on pl.id = r.platform_id
left join public.products p on p.id = po.product_id;

drop trigger if exists trg_platforms_updated_at on public.platforms;
create trigger trg_platforms_updated_at
before update on public.platforms
for each row
execute function public.set_updated_at();

drop trigger if exists trg_restaurants_updated_at on public.restaurants;
create trigger trg_restaurants_updated_at
before update on public.restaurants
for each row
execute function public.set_updated_at();

drop trigger if exists trg_products_updated_at on public.products;
create trigger trg_products_updated_at
before update on public.products
for each row
execute function public.set_updated_at();

drop trigger if exists trg_product_offers_updated_at on public.product_offers;
create trigger trg_product_offers_updated_at
before update on public.product_offers
for each row
execute function public.set_updated_at();

drop trigger if exists trg_popular_prices_updated_at on public.popular_prices;
create trigger trg_popular_prices_updated_at
before update on public.popular_prices
for each row
execute function public.set_updated_at();

-- RLS: mobil uygulama anon key ile sadece popular_prices okur.
-- Backend service_role kullanir, RLS'den etkilenmez.
alter table public.platforms       enable row level security;
alter table public.restaurants     enable row level security;
alter table public.products        enable row level security;
alter table public.product_offers  enable row level security;
alter table public.search_history  enable row level security;
alter table public.popular_prices  enable row level security;

drop policy if exists popular_prices_public_read on public.popular_prices;
create policy popular_prices_public_read on public.popular_prices
    for select to anon using (true);

-- view sahibi yetkisiyle calisip RLS'i atlamasin
alter view public.restaurant_product_prices set (security_invoker = true);
