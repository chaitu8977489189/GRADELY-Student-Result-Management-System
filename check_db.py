
import sqlite3

connection = sqlite3.connect("instance/gradely.db")

cursor = connection.cursor()

cursor.execute("PRAGMA table_info(user)")

columns = cursor.fetchall()

print("USER TABLE COLUMNS:")

for column in columns:
    print(column[1])

connection.close()
