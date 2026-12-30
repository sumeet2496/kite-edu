-- Two extra answers from Kite's 6-question quiz: exam pain point and work style.
-- Run after 0002_explore_leads.sql.
alter table public.explore_leads add column if not exists pain_point text;
alter table public.explore_leads add column if not exists work_style text;
