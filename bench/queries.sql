SELECT count() FROM events WHERE dur > 30000
SELECT sum(price) FROM events WHERE kind = 3
SELECT country, count(), sum(price), max(dur) FROM events GROUP BY country ORDER BY country
SELECT count(), sum(price) FROM events WHERE ts >= 1765411200000 AND ts < 1765497600000 AND kind = 3
SELECT user, count() AS c, sum(price) FROM events GROUP BY user ORDER BY c DESC, user LIMIT 10
SELECT uniqExact(user) FROM events WHERE kind = 3
SELECT kind, quantileExact(0.99)(dur) FROM events GROUP BY kind ORDER BY kind
SELECT intDiv(ts, 3600000) AS h, count(), sum(price) FROM events GROUP BY h ORDER BY h
