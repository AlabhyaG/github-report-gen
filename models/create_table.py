from models.db import engine, Base
from models.tables import Report, ReportSection, DLQ

Base.metadata.create_all(bind=engine)
print("Tables created.")