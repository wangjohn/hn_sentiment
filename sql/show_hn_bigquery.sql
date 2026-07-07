-- Alternative data path: pull Show HN posts + top-level comments from the
-- BigQuery public dataset instead of the Algolia API. Useful if you want
-- the full population rather than a sample, or want dead/deleted flags.
--
-- Dataset: bigquery-public-data.hacker_news.full (all items since 2006, updated daily)

WITH show_hn AS (
  SELECT
    id AS story_id,
    title,
    score,
    EXTRACT(YEAR FROM timestamp) AS year
  FROM `bigquery-public-data.hacker_news.full`
  WHERE type = 'story'
    AND LOWER(title) LIKE 'show hn:%'
    AND EXTRACT(YEAR FROM timestamp) BETWEEN 2012 AND 2025
    AND descendants >= 3
)
SELECT
  s.story_id,
  s.title AS story_title,
  s.score AS story_points,
  s.year,
  c.id AS comment_id,
  c.`by` AS author,
  c.text,
  c.dead,
  c.deleted
FROM show_hn s
JOIN `bigquery-public-data.hacker_news.full` c
  ON c.parent = s.story_id AND c.type = 'comment'
-- Note: comments flagged dead/deleted are included here (where retained) so
-- you can measure moderation survivorship — the Algolia path silently drops them.
