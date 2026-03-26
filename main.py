#!/usr/bin/env python3
"""
SubCloudy AI News Agent
Autonomous agent that collects AI news, rewrites them in Russian,
and publishes to the Telegram channel.

Usage:
    python main.py run       # Smart scheduler (posts at 9:00, 13:00, 17:00, 20:00)
    python main.py once      # One cycle: collect + publish directly
    python main.py preview   # Collect + send previews to admin for approval
    python main.py approve   # Listen for admin approvals and publish
    python main.py test      # Dry-run without publishing
    python main.py summary   # Send daily stats to admin
    python main.py api       # Start REST API server (port from .env)
"""

import sys
import signal
from datetime import datetime

import db
from pipeline.collector import collect_all
from pipeline.filter import filter_and_score
from pipeline.rewriter import rewrite_batch
from pipeline.publisher import publish_batch
from utils.logger import setup_logger
from config import POST_SCHEDULE_HOURS, ADMIN_TELEGRAM_ID

logger = setup_logger("main")


def run_pipeline(dry_run=False):
    """Execute the full pipeline: collect -> filter -> rewrite -> publish."""
    mode = "TEST" if dry_run else "LIVE"
    logger.info(f"{'='*50}")
    logger.info(f"Pipeline started [{mode}] at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"{'='*50}")

    # Step 1: Collect
    logger.info("[1/4] Collecting articles from RSS feeds...")
    new_count = collect_all()
    logger.info(f"       >> {new_count} new articles collected")

    # Step 2: Filter
    logger.info("[2/4] Filtering and scoring articles...")
    candidates = filter_and_score(limit=10)
    logger.info(f"       >> {len(candidates)} candidates passed filter")

    if not candidates:
        logger.info("No candidates to process. Done.")
        return

    # Step 3: Rewrite (top 3 candidates)
    top_candidates = candidates[:3]
    logger.info(f"[3/4] Rewriting top {len(top_candidates)} articles with Claude...")
    rewritten = rewrite_batch(top_candidates)
    logger.info(f"       >> {rewritten} articles rewritten")

    if rewritten == 0:
        logger.info("No articles rewritten. Done.")
        return

    # Step 4: Publish
    logger.info("[4/4] Publishing to Telegram...")
    published = publish_batch(dry_run=dry_run)
    logger.info(f"       >> {published} articles {'shown (dry-run)' if dry_run else 'published'}")

    # Summary
    today_count = db.get_today_publish_count()
    logger.info(f"{'='*50}")
    logger.info(f"Pipeline complete. Today's posts: {today_count}")
    logger.info(f"{'='*50}")


def run_preview_pipeline():
    """Collect, filter, rewrite, generate images, send previews to admin."""
    from pipeline.preview import prepare_and_preview

    logger.info(f"{'='*50}")
    logger.info(f"Preview pipeline at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"{'='*50}")

    # Step 1: Collect
    logger.info("[1/3] Collecting articles...")
    collect_all()

    # Step 2: Filter
    logger.info("[2/3] Filtering...")
    candidates = filter_and_score(limit=5)
    logger.info(f"       >> {len(candidates)} candidates")

    if not candidates:
        logger.info("No candidates. Done.")
        return

    # Step 3: Rewrite + generate images + send previews
    top = candidates[:3]
    logger.info(f"[3/3] Preparing {len(top)} previews for admin...")
    previewed = prepare_and_preview(top)
    logger.info(f"       >> {previewed} previews sent to admin")
    logger.info("Use 'python main.py approve' or tap buttons in Telegram to approve.")


def run_approval_listener():
    """Listen for admin button presses to approve/reject posts."""
    from pipeline.preview import poll_for_approvals

    logger.info("Listening for approvals from admin...")
    logger.info("Press Ctrl+C to stop.")
    poll_for_approvals(timeout=600)  # 10 minutes


def start_smart_scheduler():
    """Start scheduler that posts at optimal times."""
    from apscheduler.schedulers.blocking import BlockingScheduler
    from apscheduler.triggers.cron import CronTrigger

    scheduler = BlockingScheduler()

    hours_str = ",".join(str(h) for h in POST_SCHEDULE_HOURS)

    # Collect articles every 2 hours (background)
    scheduler.add_job(
        lambda: (collect_all(), filter_and_score(limit=20)),
        trigger=CronTrigger(hour="*/2", minute=30),
        id="collector",
        name="Collect & Filter",
    )

    # Send previews to admin 30 min before each scheduled post time
    preview_hours = ",".join(str(h - 1 if h > 0 else 23) for h in POST_SCHEDULE_HOURS)
    scheduler.add_job(
        run_preview_pipeline,
        trigger=CronTrigger(hour=preview_hours, minute=30),
        id="preview",
        name="Preview Pipeline",
        next_run_time=datetime.now(),  # Run immediately on start
    )

    # Also listen for approvals continuously
    scheduler.add_job(
        lambda: __import__("pipeline.preview", fromlist=["poll_for_approvals"]).poll_for_approvals(timeout=120),
        trigger=CronTrigger(hour=hours_str, minute=0),
        id="approvals",
        name="Process Approvals",
    )

    # Daily summary at 22:00
    scheduler.add_job(
        lambda: __import__("pipeline.summary", fromlist=["send_daily_summary"]).send_daily_summary(),
        trigger=CronTrigger(hour=22, minute=0),
        id="daily_summary",
        name="Daily Summary",
    )

    def shutdown(signum, frame):
        logger.info("Shutting down scheduler...")
        scheduler.shutdown(wait=False)
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    logger.info(f"Smart scheduler started.")
    logger.info(f"Post times: {hours_str}:00")
    logger.info(f"Previews sent to admin ID: {ADMIN_TELEGRAM_ID}")
    logger.info("Press Ctrl+C to stop.")

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler stopped.")


def main():
    db.init_db()

    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    command = sys.argv[1].lower()

    if command == "run":
        start_smart_scheduler()
    elif command == "once":
        run_pipeline(dry_run=False)
    elif command == "preview":
        run_preview_pipeline()
    elif command == "approve":
        run_approval_listener()
    elif command == "test":
        run_pipeline(dry_run=True)
    elif command == "summary":
        from pipeline.summary import send_daily_summary
        send_daily_summary()
    elif command == "api":
        from api.server import start_server
        start_server()
    else:
        print(f"Unknown command: {command}")
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
