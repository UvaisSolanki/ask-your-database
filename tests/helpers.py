import os

READER_URL = os.environ.get("DATABASE_URL", "postgresql://reader:reader@127.0.0.1:15433/chinook")
