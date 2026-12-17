begin;
select 'create role rollcall login' where not exists(select from pg_roles where rolname='rollcall') \gexec
alter role rollcall password :'password';
create table if not exists institutions(id uuid primary key default gen_random_uuid(),code text unique not null,name text not null,active boolean default true,policy jsonb not null default '{"seconds":5,"minutes":10,"radius":80,"sync":60,"minimum":75,"late":7}',plan text default 'Trial',created timestamptz default now());
create table if not exists members(id uuid primary key default gen_random_uuid(),org uuid references institutions not null,identifier text not null,name text not null,role text not null check(role in ('student','faculty','admin','console')),password text not null,mfa bytea,active boolean default true,unique(org,id),unique(org,identifier));
create table if not exists logins(token text primary key,org uuid not null,member uuid not null,expires timestamptz not null,foreign key(org,member) references members(org,id));
create table if not exists offerings(id uuid primary key default gen_random_uuid(),org uuid not null,teacher uuid not null,subject text not null,code text not null,room text not null,section text not null,department text not null,campus text not null,slot time not null,duration int not null,unique(org,id),unique(org,code,section),foreign key(org,teacher) references members(org,id));
create table if not exists enrollment(org uuid not null,course uuid not null,student uuid not null,primary key(course,student),foreign key(org,course) references offerings(org,id),foreign key(org,student) references members(org,id));
create table if not exists meetings(id uuid primary key default gen_random_uuid(),org uuid not null,course uuid not null,started timestamptz default clock_timestamp(),ends timestamptz not null,state text default 'Open' check(state in ('Open','Paused','Closed','Final')),policy jsonb not null,fix bytea,kind text default 'Lecture',unique(org,id),foreign key(org,course) references offerings(org,id));
create unique index if not exists live on meetings(course) where state in ('Open','Paused');
create table if not exists devices(org uuid not null,member uuid not null,key text not null,created timestamptz default now(),trusted boolean not null,primary key(member,key),foreign key(org,member) references members(org,id));
create table if not exists records(org uuid not null,meeting uuid not null,student uuid not null,status text default 'Unmarked',device text,location text,risk text,updated timestamptz default now(),primary key(meeting,student),unique(org,meeting,student),foreign key(org,meeting) references meetings(org,id),foreign key(org,student) references members(org,id));
create table if not exists submissions(org uuid not null,id uuid not null,meeting uuid not null,student uuid not null,received timestamptz default clock_timestamp(),evidence bytea not null,offline boolean not null,result text not null,primary key(student,id),foreign key(org,meeting,student) references records(org,meeting,student));
create table if not exists corrections(org uuid not null,meeting uuid not null,student uuid not null,reason text not null,state text default 'Requested',primary key(meeting,student),foreign key(org,meeting,student) references records(org,meeting,student));
create table if not exists events(seq bigint generated always as identity primary key,org uuid not null references institutions,actor uuid,action text not null,details text not null,created timestamptz default clock_timestamp(),mac text not null);
create table if not exists leads(id uuid primary key default gen_random_uuid(),email text not null,institution text not null,created timestamptz default now());
create index if not exists roster on records(org,student);
create index if not exists history on meetings(org,started);
create index if not exists trail on events(org,seq);
create index if not exists device_lookup on devices(org,key);
do $$ declare t text; begin
foreach t in array array['members','offerings','enrollment','meetings','devices','records','submissions','corrections','events'] loop
execute format('alter table %I enable row level security',t);
execute format('drop policy if exists isolate on %I',t);
execute format('create policy isolate on %I for all to rollcall using(org=nullif(current_setting(''app.org'',true),'''')::uuid)',t);
end loop; end $$;
grant select,insert,update on institutions,members,offerings,devices,meetings,records,corrections to rollcall;
grant select,insert on enrollment,events,submissions,leads to rollcall;
grant select,insert,delete on logins to rollcall;
commit;
