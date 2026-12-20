BEGIN;
SET LOCAL lock_timeout = '5s';
LOCK TABLE public.strategy_activity_cycle IN ACCESS EXCLUSIVE MODE;

-- 已有周期需要按跟踪记录核对进度，不能统一初始化为零。
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM public.strategy_activity_cycle) THEN
        RAISE EXCEPTION 'Existing cycles require a progress backfill before migration 007';
    END IF;
END;
$$;

ALTER TABLE public.strategy_activity_cycle
    ADD COLUMN observation_progress integer NOT NULL DEFAULT 0,
    ADD COLUMN last_observation_date date;

COMMENT ON COLUMN public.strategy_activity_cycle.observation_progress IS '已连续完成的观察日序号，范围 0 至 N';
COMMENT ON COLUMN public.strategy_activity_cycle.end_date IS '计划到期日 T+N，用于周期判重';
COMMENT ON COLUMN public.strategy_activity_cycle.last_observation_date IS '观察结束时写入第 N 个观察日的交易日期';
COMMIT;
