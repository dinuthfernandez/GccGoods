UPDATE platform_settings
SET value = 'GCC FIND GOODS', updated_at = CAST(CURRENT_TIMESTAMP AS TEXT)
WHERE key = 'site_name' AND value <> 'GCC FIND GOODS';

UPDATE platform_settings
SET value = 'جي سي سي فايند جودز', updated_at = CAST(CURRENT_TIMESTAMP AS TEXT)
WHERE key = 'site_name_ar' AND value <> 'جي سي سي فايند جودز';

UPDATE platform_settings
SET value = REPLACE(value, 'BAHRAIN DEALS', 'GCC FIND GOODS'),
    updated_at = CAST(CURRENT_TIMESTAMP AS TEXT)
WHERE key = 'seo_title_en' AND value LIKE '%BAHRAIN DEALS%';

UPDATE platform_settings
SET value = REPLACE(value, 'صفقات البحرين', 'جي سي سي فايند جودز'),
    updated_at = CAST(CURRENT_TIMESTAMP AS TEXT)
WHERE key = 'seo_title_ar' AND value LIKE '%صفقات البحرين%';

UPDATE static_pages
SET content_en = REPLACE(content_en, 'BAHRAIN DEALS', 'GCC FIND GOODS'),
    content_ar = REPLACE(content_ar, 'صفقات البحرين', 'جي سي سي فايند جودز'),
    updated_at = CAST(CURRENT_TIMESTAMP AS TEXT)
WHERE slug IN ('about', 'terms')
  AND (content_en LIKE '%BAHRAIN DEALS%' OR content_ar LIKE '%صفقات البحرين%');

UPDATE notifications
SET title_en = REPLACE(title_en, 'BAHRAIN DEALS', 'GCC FIND GOODS'),
    title_ar = REPLACE(title_ar, 'صفقات البحرين', 'جي سي سي فايند جودز')
WHERE type IN ('welcome', 'email_verification')
  AND (title_en LIKE '%BAHRAIN DEALS%' OR title_ar LIKE '%صفقات البحرين%');
