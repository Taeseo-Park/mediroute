"""Optional Render Cron Job: exact-slot wait expiry (once, exits)."""
from booking_api import now_kst
from waitlist_api import refresh_due
if __name__ == '__main__':
    refresh_due()
    print('Waitlist expiry check finished:', now_kst().isoformat())
