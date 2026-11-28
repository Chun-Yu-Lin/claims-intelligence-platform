-- Water back-up endorsement sublimit (null when the policy has no such endorsement).
ALTER TABLE policies ADD COLUMN water_backup_sublimit NUMERIC(12, 2);
