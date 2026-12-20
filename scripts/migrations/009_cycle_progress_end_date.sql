BEGIN;
SET LOCAL lock_timeout = '5s';
LOCK TABLE public.strategy_activity_cycle IN ACCESS EXCLUSIVE MODE;

-- 旧版观察中的周期可能含有预估结束日，不自动覆盖历史记录。
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM public.strategy_activity_cycle
        WHERE observation_status = 1 AND end_date IS NOT NULL
    ) THEN
        RAISE EXCEPTION 'Review planned end dates on open cycles before migration 009';
    END IF;
END;
$$;

ALTER TABLE public.strategy_activity_cycle ALTER COLUMN end_date DROP NOT NULL;
COMMENT ON COLUMN public.strategy_activity_cycle.end_date IS '观察中为空，进度达到 N 时写入第 N 个观察日的交易日期';
COMMIT;
