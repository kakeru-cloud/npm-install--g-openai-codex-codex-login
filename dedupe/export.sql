-- 翔工務店CRM 重複洗い出し用の書き出し（読み取り専用: SELECTのみ）
-- phpMyAdmin等で下の2つを別々に実行し、結果をCSV(UTF-8)で
--   customers.csv / deals.csv として保存してください。
-- crm_records は kind と payload(JSON) で持つ構造のため JSON_EXTRACT で取り出します。
-- ※ MariaDBで未実行です。列名エラーが出たら内容を教えてください。

-- ① customers.csv
SELECT
  id,
  JSON_UNQUOTE(JSON_EXTRACT(payload,'$.code'))           AS code,
  JSON_UNQUOTE(JSON_EXTRACT(payload,'$.name'))           AS name,
  JSON_UNQUOTE(JSON_EXTRACT(payload,'$.phone'))          AS phone,
  JSON_UNQUOTE(JSON_EXTRACT(payload,'$.secondaryPhone')) AS secondaryPhone,
  JSON_UNQUOTE(JSON_EXTRACT(payload,'$.email'))          AS email,
  JSON_UNQUOTE(JSON_EXTRACT(payload,'$.address'))        AS address,
  JSON_UNQUOTE(JSON_EXTRACT(payload,'$.createdAt'))      AS createdAt
FROM crm_records
WHERE kind='CrmCustomer' AND space='live';

-- ② deals.csv（工事はカテゴリ|現場住所|進捗を ; でつないで1列に）
SELECT
  d.id,
  JSON_UNQUOTE(JSON_EXTRACT(d.payload,'$.code'))          AS code,
  JSON_UNQUOTE(JSON_EXTRACT(d.payload,'$.customerId'))    AS customerId,
  JSON_UNQUOTE(JSON_EXTRACT(s.payload,'$.address'))       AS siteAddress,
  JSON_UNQUOTE(JSON_EXTRACT(d.payload,'$.receivedOn'))    AS receivedOn,
  JSON_UNQUOTE(JSON_EXTRACT(d.payload,'$.source'))        AS source,
  JSON_UNQUOTE(JSON_EXTRACT(d.payload,'$.archivedAt'))    AS archivedAt,
  JSON_UNQUOTE(JSON_EXTRACT(d.payload,'$.mergedIntoDealId')) AS mergedInto,
  JSON_UNQUOTE(JSON_EXTRACT(d.payload,'$.importBatchId')) AS importBatchId,
  (SELECT GROUP_CONCAT(CONCAT_WS('|',
            JSON_UNQUOTE(JSON_EXTRACT(w.payload,'$.category')),
            COALESCE(JSON_UNQUOTE(JSON_EXTRACT(w.payload,'$.siteAddress')),''),
            JSON_UNQUOTE(JSON_EXTRACT(w.payload,'$.status'))) SEPARATOR ';')
     FROM crm_records w
    WHERE w.kind='CrmWork' AND w.parentId=d.id
      AND JSON_EXTRACT(w.payload,'$.mergedIntoWorkId') IS NULL) AS works
FROM crm_records d
LEFT JOIN crm_records s
  ON s.kind='CrmSite' AND s.id=JSON_UNQUOTE(JSON_EXTRACT(d.payload,'$.siteId'))
WHERE d.kind='CrmDeal' AND d.space='live';
