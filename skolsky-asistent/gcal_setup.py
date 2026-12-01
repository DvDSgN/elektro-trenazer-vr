"""Jednorazové prepojenie s Google Kalendárom.  Spusti:  python gcal_setup.py"""
import gcal

print("Prepojenie s Google Kalendárom – v prehliadači sa prihlás a povoľ prístup.\n")
gcal.authorize()
cid = gcal.ensure_calendar(gcal.json.loads((gcal.BASE / "config.json").read_text(encoding="utf-8-sig"))
                           .get("gcal", {}).get("calendar_name", "Škola – asistent"))
print("\nHotovo. Vytvorený kalendár „Škola – asistent“ (id: %s)." % cid)
print("Ak ešte nie je zapnuté, v config.json nastav  \"gcal\": {\"enabled\": true}  a spusti asistenta.")
