-- PET Alert · Migración 7: "Volvieron a casa" (decisión de Daniela, 2026-11-18).
--
-- Cuando una mascota vuelve con su familia, ambos reportes quedan 'resolved' y dejan de verse.
-- Si el DUEÑO lo acepta, su reporte de mascota perdida aparece como historia de reencuentro
-- (foto, especie, color, zona y fecha; nunca contactos ni comentarios).
-- La lista y el contador los entrega el backend; aquí solo se guarda el consentimiento.

BEGIN;

ALTER TABLE public.reports ADD COLUMN reunion_shared_at timestamptz;
-- Solo un reporte de mascota PERDIDA y ya RESUELTO puede compartirse.
ALTER TABLE public.reports ADD CONSTRAINT reports_reunion_shared
    CHECK (reunion_shared_at IS NULL OR (type = 'lost' AND status = 'resolved'));
CREATE INDEX reports_reunion_idx ON public.reports (reunion_shared_at DESC)
    WHERE reunion_shared_at IS NOT NULL;

-- El dueño comparte (o deja de compartir) su reencuentro. La columna no está en los permisos
-- de UPDATE de la app: solo se cambia con esta función.
CREATE FUNCTION public.share_reunion(p_report_id uuid, p_share boolean)
RETURNS timestamptz
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    v_owner  uuid;
    v_type   text;
    v_status text;
    v_at     timestamptz;
BEGIN
    IF auth.uid() IS NULL OR public.is_anonymous_user() THEN
        RAISE EXCEPTION 'Debes iniciar sesión con tu cuenta' USING ERRCODE = '42501';
    END IF;
    SELECT user_id, type, status INTO v_owner, v_type, v_status
      FROM public.reports WHERE id = p_report_id FOR UPDATE;
    IF v_owner IS NULL OR v_owner <> auth.uid() THEN
        RAISE EXCEPTION 'Reporte no encontrado' USING ERRCODE = '42501';
    END IF;
    IF v_type <> 'lost' OR v_status <> 'resolved' THEN
        RAISE EXCEPTION 'Solo se puede compartir el reencuentro de una mascota perdida que ya volvió a casa';
    END IF;
    UPDATE public.reports
       SET reunion_shared_at = CASE WHEN p_share THEN coalesce(reunion_shared_at, now()) END
     WHERE id = p_report_id
    RETURNING reunion_shared_at INTO v_at;
    RETURN v_at;
END;
$$;

REVOKE ALL ON FUNCTION public.share_reunion(uuid, boolean) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.share_reunion(uuid, boolean) TO authenticated;

COMMIT;
