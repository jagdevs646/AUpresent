-- Only the serverless adapter needs this shared rate counter.
create table if not exists request_limits (
    key_hash text primary key,
    minute bigint not null,
    attempts integer not null
);
create index if not exists expired_limits on request_limits(minute);
grant select, insert, update, delete on request_limits to rollcall;
