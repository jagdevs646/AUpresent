begin;
-- One reservation per record. Keep the receipt ID after draining, including across
-- manual corrections, so a lost response can always be retried idempotently.
alter table records add column if not exists receipt_id uuid;
update records r set receipt_id=s.id from submissions s
where r.meeting=s.meeting and r.student=s.student and r.receipt_id is null;
create unique index if not exists student_receipt on records(student,receipt_id) where receipt_id is not null;

create index if not exists member_order on members(org,identifier,id);
create table if not exists attendance_inbox(
 org uuid not null, meeting uuid not null, student uuid not null, id uuid not null,
 received timestamptz not null, evidence bytea not null,
 primary key(meeting,student), unique(student,id),
 foreign key(org,meeting,student) references records(org,meeting,student)
);
create index if not exists next_batch on attendance_inbox(org,received,student);
alter table attendance_inbox enable row level security;
drop policy if exists isolate on attendance_inbox;
create policy isolate on attendance_inbox for all to rollcall
 using(org=nullif(current_setting('app.org',true),'')::uuid);
grant select,insert,delete on attendance_inbox to rollcall;
-- PostgreSQL also requires UPDATE privilege for SELECT FOR UPDATE.
grant update(received) on attendance_inbox to rollcall;
-- Only scheduling metadata is visible before a worker sets its tenant.
create table if not exists queue_depth(
 org uuid primary key references institutions, pending integer not null check(pending>=0),
 last_served timestamptz not null default clock_timestamp()
);
grant select,insert,update on queue_depth to rollcall;
-- Lead with the exact installation key so a per-member lookup cannot scan a whole campus.
create index if not exists installation_peers on devices(key,org,member);
drop index if exists device_lookup;
commit;
