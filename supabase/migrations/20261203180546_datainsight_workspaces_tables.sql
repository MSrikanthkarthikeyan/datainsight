create table public.projects (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  name text not null check (char_length(name) between 1 and 120),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index projects_owner_created_idx on public.projects(owner_id, created_at desc);

create table public.datasets (
  id uuid primary key default gen_random_uuid(),
  project_id uuid not null references public.projects(id) on delete cascade,
  owner_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  name text not null check (char_length(name) between 1 and 240),
  storage_path text not null unique,
  format text not null check (format in ('csv','xls','xlsx','json')),
  size_bytes bigint not null check (size_bytes between 1 and 20971520),
  row_count bigint not null check (row_count >= 0),
  column_count integer not null check (column_count between 1 and 200),
  profile_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);
create index datasets_project_created_idx on public.datasets(project_id, created_at desc);

create table public.analysis_runs (
  id uuid primary key default gen_random_uuid(),
  project_id uuid not null references public.projects(id) on delete cascade,
  dataset_id uuid not null references public.datasets(id) on delete cascade,
  owner_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  analysis_type text not null check (analysis_type in ('eda','ml','insights')),
  config_json jsonb not null default '{}'::jsonb,
  result_json jsonb not null,
  engine_version text not null default '0.1.0',
  created_at timestamptz not null default now()
);
create index analysis_runs_project_created_idx on public.analysis_runs(project_id, created_at desc);
create index analysis_runs_dataset_created_idx on public.analysis_runs(dataset_id, created_at desc);
