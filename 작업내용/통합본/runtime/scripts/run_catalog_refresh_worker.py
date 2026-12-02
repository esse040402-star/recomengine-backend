"""Deprecated worker; retained only for backwards compatibility with tests."""

def choose_job(due, clock):
    # Serial execution prevents two local jobs updating the same row concurrently.
    ready=[k for k in ('prices','metadata') if clock>=due[k]]
    return ready[0] if ready else None

def main():
    raise SystemExit('Legacy hourly/daily worker disabled. Use scripts.run_daily_catalog_refresh via Render Cron.')

if __name__=='__main__':main()
