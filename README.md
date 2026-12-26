# Redis in Production: Python Assignment

## Setup
```bash
docker run -d --name r -p 6379:6379 redis
pip install redis
python check.py      # all tasks
python check.py 3    # one task
```
Needs Redis 6.2+. The checker uses db 15.

Fill in the TODOs in `tasks.py` in order. For each task, answer the questions aloud before reading the answers.

## Tasks

| # | Task | Used in production for | Interview questions |
|---|------|------------------------|---------------------|
| 1 | Cache-aside | DB read offload | Why delete, not update, on write? Why jitter? |
| 2 | Stampede lock | Hot keys expiring | What if the lock holder dies? |
| 3 | Fixed window limiter | API limits | What happens at window edges? |
| 4 | Sliding window limiter | Stricter limits | What is the memory cost? |
| 5 | Distributed lock | One cron runner | Why a token? Is it fully safe? |
| 6 | OTP | Login verification | Why must it be atomic? |
| 7 | Sessions | Stateless app servers | Why not keep sessions in app memory? |
| 8 | Leaderboard | Games, trending | Complexity? How to scale it? |
| 9 | Job queue | Emails, image resizing | Delivery guarantee? Lists vs Streams? |
| 10 | Flash sale | Inventory | WATCH vs Lua under contention? |
| 11 | Idempotency | Payments, retries | What if the process crashes while pending? |
| 12 | Pub/Sub | Live notifications | What if a subscriber is offline? |

## Stretch
- Task 9: use `BLMOVE`, then rebuild it with Streams (`XADD`, `XREADGROUP`, `XACK`).
- Task 9: `recover` also grabs jobs that live workers are processing. Fix it.
- Task 10: rewrite with Lua and compare speed.
- Restart Redis with and without `--appendonly yes`. What survives?
- Set `maxmemory 2mb` and `maxmemory-policy allkeys-lru`, then insert keys until eviction starts.

## System design exercises
Explain each in 5 minutes: data structure, key names, TTL, failure case.
1. URL shortener
2. Rate limiter for 10M users
3. Chat presence (online/offline)
4. Top 10 trending hashtags in the last hour

---

## Answers (try first)

1. Concurrent writers can leave a stale value if you update the cache. Deleting is safer, though a slow reader can still re-cache old data, so keep a TTL. Jitter stops keys expiring together.
2. The lock's TTL frees it. Use a token if the work can outlast the TTL.
3. A client can send up to 2x the limit around a boundary.
4. One entry per accepted request. A sliding window counter uses less memory but is approximate.
5. The token stops you deleting someone else's lock. It isn't fully safe: pauses or failover can give two holders. Use fencing tokens when correctness matters.
6. Otherwise parallel guesses can bypass the attempt limit.
7. Any server can serve any request, and sessions survive app restarts.
8. Updates and rank lookups are O(log N). Split by region or period; a global rank across shards needs merging.
9. At-least-once with recovery, so handlers must be idempotent. Streams add consumer groups, acks and history.
10. WATCH retries a lot under contention. Lua runs once, atomically, but long scripts block Redis.
11. The key stays `pending` until it expires. Reconcile with the payment provider and pass it an idempotency key too.
12. The message is lost. Use Streams or a message broker.

## Core topics to revise
- **Why fast:** in memory, I/O multiplexing, commands executed on one thread.
- **Persistence:** RDB is snapshots (more loss, fast restart). AOF logs writes (less loss, bigger files).
- **Replication:** asynchronous, so failover can lose writes.
- **Sentinel vs Cluster:** Sentinel handles failover. Cluster also shards across 16384 hash slots.
- **Multi-key operations in Cluster:** keys must share a slot; use hash tags like `{user1}`.
- **Penetration:** missing keys hit the DB. Cache nulls or use a Bloom filter.
- **Avalanche:** many keys expire at once. Add jitter.
- **Hot key:** replicate it or cache it locally.
