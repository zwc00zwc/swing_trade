BEGIN;
SET LOCAL lock_timeout = '5s';
LOCK TABLE public.strategy_activity_cycle IN ACCESS EXCLUSIVE MODE;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM public.strategy_activity_cycle
        WHERE last_observation_date IS NOT NULL
          AND last_observation_date IS DISTINCT FROM end_date
    ) THEN
        RAISE EXCEPTION 'Conflicting cycle dates; migration 008 stopped';
    END IF;
END;
$$;

ALTER TABLE public.strategy_activity_cycle DROP COLUMN last_observation_date RESTRICT;
COMMENT ON COLUMN public.strategy_activity_cycle.end_date IS '周期结束日 T+N，建周期时确定，用于区间判重和结束校验，补跑不改变';
COMMIT;
