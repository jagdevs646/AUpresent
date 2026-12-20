begin;
alter table institutions add column if not exists timetable_zone text;
update institutions i set timetable_zone=coalesce(
 (select zone from semesters s where s.org=i.id order by s.created desc limit 1),'UTC')
where timetable_zone is null;
alter table institutions alter column timetable_zone set default 'UTC',
  alter column timetable_zone set not null;
create unique index if not exists semester_org on semesters(org,id);
-- Null periods retain the previous daily class. An empty list pauses future classes.
alter table offerings add column if not exists periods jsonb check (jsonb_typeof(periods)='array'),
  add column if not exists semester uuid,
  add column if not exists revision integer not null default 1;
do $$ begin
 if not exists (select from pg_constraint where conrelid='offerings'::regclass and conname='course_semester') then
  alter table offerings add constraint course_semester foreign key(org,semester) references semesters(org,id);
 end if;
end $$;
alter table meetings add column if not exists scheduled_for timestamptz;
create unique index if not exists one_roll_per_period on meetings(course,scheduled_for)
 where scheduled_for is not null;
commit;
