SELECT kind, sum(dur) AS s, max(price) FROM events WHERE country < 10 GROUP BY kind ORDER BY s DESC
SELECT intDiv(ts, 60000) AS m, count() AS c FROM events WHERE kind = 2 GROUP BY m ORDER BY c DESC, m LIMIT 10
SELECT country, uniqExact(user) AS u, avg(dur) FROM events WHERE price < 5000 GROUP BY country ORDER BY u DESC, country LIMIT 10
SELECT user % 1000 AS g, sum(price * dur) AS s FROM events GROUP BY g ORDER BY s DESC, g LIMIT 10
SELECT user, max(ts) - min(ts) AS span FROM events WHERE kind = 1 GROUP BY user HAVING count() >= 20 ORDER BY span DESC, user LIMIT 10
SELECT ts, user, dur FROM events WHERE kind != 0 ORDER BY dur DESC, ts, user LIMIT 100
SELECT quantileExact(0.9)(price - dur) FROM events WHERE country = 1
SELECT countIf(price > dur), sumIf(dur, price > dur), avg(price % 100) FROM events
