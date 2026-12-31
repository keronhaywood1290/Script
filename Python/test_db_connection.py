import os
import pyodbc
from dotenv import load_dotenv
from pathlib import Path

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

connection = os.getenv("KAGGLE_STAGE_ODBC")

try:
    conn = pyodbc.connect(connection, timeout=15)

    print("Connection successful!")

    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            @@SERVERNAME AS server_name,
            DB_NAME() AS database_name,
            SUSER_SNAME() AS current_user_name
    """)

    print(cursor.fetchone())

    conn.close()

except pyodbc.Error as error:
    print("Connection failed!")
    print(error)