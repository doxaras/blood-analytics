SELECT count(), sum(dur), min(price), max(price), avg(dur) FROM events
SELECT country, kind, count(), avg(price) FROM events GROUP BY country, kind ORDER BY country, kind
SELECT user, uniqExact(country) AS c FROM events WHERE dur > 50000 GROUP BY user ORDER BY c DESC, user LIMIT 10
SELECT intDiv(ts, 86400000) AS d, uniqExact(user) FROM events GROUP BY d ORDER BY d
SELECT ts, user, price FROM events WHERE country = 7 AND price > 90000 ORDER BY price DESC, ts, user LIMIT 20
SELECT count() FROM events WHERE price * 2 > dur + 50000 AND (kind = 1 OR country IN (3, 5, 9))
SELECT intDiv(dur, 1000) AS b, count() FROM events GROUP BY b ORDER BY b
SELECT user, sum(price) AS s FROM events WHERE ts >= 1765411200000 AND ts < 1765497600000 GROUP BY user HAVING count() > 2 ORDER BY s DESC, user LIMIT 10
SELECT country, sumIf(price, kind = 3) / count() AS r, quantileExact(0.5)(price) FROM events GROUP BY country ORDER BY r DESC, country LIMIT 5
SELECT user, kind, count() AS c FROM events GROUP BY user, kind ORDER BY c DESC, user, kind LIMIT 10
SELECT price, count() AS c FROM events GROUP BY price ORDER BY c DESC, price LIMIT 10
SELECT max(ts), min(ts), count() FROM events WHERE user = 123456
