-- Run this once in the Supabase SQL editor (Dashboard > SQL Editor > New query > paste all > Run).
-- Safe to run again: every statement is 'if not exists'.

create table if not exists public.scans (
  id                 uuid primary key default gen_random_uuid(),
  created_at         timestamptz not null default now(),
  input_mode         text not null check (input_mode in ('image', 'text')),
  category           text not null,
  pack_type          text,
  image_path         text,                 -- file name inside the label-images bucket
  raw_text           text,
  avg_ocr_confidence real,
  verdict            text not null check (verdict in ('COMPLIANT','NON_COMPLIANT','NEEDS_REVIEW','EXEMPT')),
  fail_count         int  not null default 0,
  review_count       int  not null default 0,
  result             jsonb not null        -- full ScanResult (every field + rule_reference)
);

create index if not exists scans_created_at_idx on public.scans (created_at desc);
create index if not exists scans_verdict_idx    on public.scans (verdict);

-- The backend uses the service-role key (bypasses RLS). With RLS on and no policies,
-- nobody else (anon / authenticated keys) can read or write this table.
alter table public.scans enable row level security;

-- Private bucket for uploaded label photos.
insert into storage.buckets (id, name, public)
values ('label-images', 'label-images', false)
on conflict (id) do nothing;

-- Accounts (phone + password) and per-user history. Run this block too if you ran the file before.
create table if not exists public.users (
  id         uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  phone      text not null unique,
  pw_hash    text not null
);
alter table public.users enable row level security;
alter table public.scans add column if not exists user_id uuid references public.users(id) on delete cascade;
create index if not exists scans_user_idx on public.scans (user_id, created_at desc);

-- Optional recovery email (for "Forgot password?"). Run this block too if you ran the file before.
alter table public.users add column if not exists email text;
create unique index if not exists users_email_idx on public.users (email) where email is not null;
