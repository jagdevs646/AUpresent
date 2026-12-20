alter table offerings add column if not exists kind text not null default 'Lecture';
create index if not exists my_classes on enrollment(org,student,course);
create index if not exists review_records on records(org,meeting)
    where status in ('Pending verification','Flagged');
create index if not exists open_corrections on corrections(org,meeting)
    where state='Requested';
grant delete on enrollment to rollcall;
