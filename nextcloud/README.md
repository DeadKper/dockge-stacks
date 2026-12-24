
## php-fpm pm decision (locked)
`pm = ondemand` (60s idle timeout, max_children 10) is permanent. Spawn latency
(~100-200ms on first request after idle) is accepted as cost of ~60M steady RAM
saving vs dynamic pm. Do not switch back to dynamic unless box serves >5
concurrent NC users with visible queueing (check Background jobs diagnostics).
