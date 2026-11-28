import sqlite3

c = sqlite3.connect("db.sqlite3")
c.execute("DELETE FROM django_migrations WHERE app IN ('rooms', 'bookings')")
for table in ("bookings_booking", "rooms_room_features", "rooms_room", "rooms_feature", "rooms_roomtype"):
    c.execute(f"DROP TABLE IF EXISTS {table}")
c.commit()
c.close()
print("ok")