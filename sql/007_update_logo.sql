UPDATE platform_settings
SET value = '/static/logo.png', updated_at = CAST(CURRENT_TIMESTAMP AS TEXT)
WHERE key = 'logo_url' AND value <> '/static/logo.png';
