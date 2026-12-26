import os
import tempfile

# Set before the app is imported, so tests can never touch the live database.
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "test.db")
