begin;
alter table meetings
  add column if not exists expected_count integer check (expected_count > 0),
  add column if not exists roster_size integer check (roster_size > 0),
  add column if not exists accepted_count integer not null default 0 check (accepted_count >= 0),
  add column if not exists auto_closed boolean not null default false;

-- Migrate live windows only. Historical records and their decisions remain intact.
update meetings m set roster_size=t.size, accepted_count=t.accepted
from (select r.meeting, count(*) as size,
      count(*) filter (where status in ('Present','Late','Manually approved')) as accepted
      from records r join meetings x on x.id=r.meeting
      where x.state in ('Open','Paused') and x.roster_size is null group by r.meeting) t
where m.id=t.meeting and m.roster_size is null;

-- Call once per affected meeting, after acquiring its lock. A change of
-- state is returned exactly once, even if concurrent receipts overshoot.
create or replace function apply_attendance_delta(mid uuid, delta integer)
returns table (accepted integer, target integer)
language plpgsql security invoker set search_path = pg_catalog, public as $$
declare
    new_count integer;
    goal integer;
    should_close boolean;
begin
    select m.accepted_count + delta, least(m.expected_count,m.roster_size),
           m.state in ('Open','Paused') and m.ends > clock_timestamp()
    into new_count, goal, should_close
    from public.meetings m where m.id=mid and m.roster_size is not null for no key update;
    if not found or delta=0 then return; end if;
    should_close := should_close and delta>0 and new_count>=goal;
    update public.meetings set accepted_count=new_count,
      state=case when should_close then 'Closed' else state end,
      ends=case when should_close then least(ends,clock_timestamp()) else ends end,
      auto_closed=auto_closed or should_close
    where id=mid;
    if should_close then return query select new_count, goal; end if;
end;
$$;
revoke all on function apply_attendance_delta(uuid,integer) from public;
grant execute on function apply_attendance_delta(uuid,integer) to rollcall;

create table if not exists semesters (
    id uuid primary key default gen_random_uuid(),
    org uuid not null references institutions,
    name text not null,
    starts date not null,
    ends date not null,
    zone text not null,
    created timestamptz not null default now(),
    unique(org,name),
    check(ends-starts between 0 and 365)
);
alter table semesters enable row level security;
drop policy if exists isolate on semesters;
create policy isolate on semesters for all to rollcall
  using(org=nullif(current_setting('app.org',true),'')::uuid);
grant select,insert on semesters to rollcall;
commit;
