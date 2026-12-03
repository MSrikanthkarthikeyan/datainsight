alter table public.projects enable row level security;
alter table public.datasets enable row level security;
alter table public.analysis_runs enable row level security;

grant select, insert, update, delete on public.projects to authenticated;
grant select, insert, update, delete on public.datasets to authenticated;
grant select, insert, update, delete on public.analysis_runs to authenticated;
grant usage on schema public to authenticated;

create policy "owners manage projects" on public.projects
for all to authenticated
using ((select auth.uid()) = owner_id)
with check ((select auth.uid()) = owner_id);

create policy "owners manage project datasets" on public.datasets
for all to authenticated
using ((select auth.uid()) = owner_id)
with check (
  (select auth.uid()) = owner_id
  and exists (
    select 1 from public.projects p
    where p.id = project_id and p.owner_id = (select auth.uid())
  )
);

create policy "owners manage analysis history" on public.analysis_runs
for all to authenticated
using ((select auth.uid()) = owner_id)
with check (
  (select auth.uid()) = owner_id
  and exists (
    select 1 from public.projects p
    where p.id = project_id and p.owner_id = (select auth.uid())
  )
  and exists (
    select 1 from public.datasets d
    where d.id = dataset_id and d.project_id = project_id and d.owner_id = (select auth.uid())
  )
);

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
  'business-datasets',
  'business-datasets',
  false,
  20971520,
  array['text/csv','application/csv','application/vnd.ms-excel','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','application/json','text/plain']
);

create policy "users read own dataset files" on storage.objects
for select to authenticated
using (
  bucket_id = 'business-datasets'
  and (storage.foldername(name))[1] = (select auth.uid())::text
);
create policy "users upload own dataset files" on storage.objects
for insert to authenticated
with check (
  bucket_id = 'business-datasets'
  and (storage.foldername(name))[1] = (select auth.uid())::text
);
create policy "users delete own dataset files" on storage.objects
for delete to authenticated
using (
  bucket_id = 'business-datasets'
  and (storage.foldername(name))[1] = (select auth.uid())::text
);
