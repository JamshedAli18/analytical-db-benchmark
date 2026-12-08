-- Undo Task 10a: put the plain lineitem table back
\timing on
ALTER TABLE lineitem RENAME TO lineitem_part;
ALTER TABLE lineitem_plain RENAME TO lineitem;
DROP TABLE lineitem_part CASCADE;
